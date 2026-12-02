from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.parse import quote

import httpx
from fastapi import HTTPException, status

from app.config import get_settings
from app.models import RelationType
from app.schemas import (
    AiAssociationResponse,
    AiCompareResponse,
    AiExplainResponse,
    AiSuggestionRead,
    DictionaryEntry,
    DictionaryPartOfSpeech,
    DictionarySense,
)


def _provider_error(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message)


async def lookup_dictionary(expression: str) -> DictionaryEntry:
    settings = get_settings()
    clean = expression.strip()
    url = f"{settings.dictionary_api_base_url.rstrip('/')}?word={quote(clean, safe='')}"
    try:
        async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
            response = await client.get(url, headers={"accept": "application/json", "user-agent": "personal-expression-network/0.3"})
    except httpx.HTTPError as exc:
        raise _provider_error("词典服务暂时不可用，请稍后重试") from exc
    if response.status_code >= 400:
        raise _provider_error("词典服务返回错误，请稍后重试")
    try:
        payload = response.json()
        queried_at = datetime.now(timezone.utc)
        if payload.get("code") == -2 or not payload.get("data"):
            return DictionaryEntry(expression=clean, found=False, source="XXAPI 英语单词详解", queried_at=queried_at)
        if payload.get("code") != 200 or not isinstance(payload.get("data"), dict):
            raise _provider_error("词典服务返回错误，请稍后重试")
        data = payload["data"]
        sentences = [item.get("s_content", "").strip() for item in data.get("sentences", []) if item.get("s_content")]
        parts: list[DictionaryPartOfSpeech] = []
        translations = data.get("translations", [])
        for translation in translations:
            definition = str(translation.get("tran_cn", "")).strip()
            if definition:
                parts.append(DictionaryPartOfSpeech(
                    type=str(translation.get("pos") or "translation"),
                    senses=[DictionarySense(definition=definition, examples=sentences)],
                ))
        phrases = [item for item in data.get("phrases", []) if item.get("p_content")]
        if phrases:
            parts.append(DictionaryPartOfSpeech(
                type="phrases",
                senses=[DictionarySense(definition=str(item.get("p_cn", "")).strip() or "常见短语", examples=[str(item["p_content"])]) for item in phrases],
            ))
        synonyms = [str(item.get("tran", "")).strip() for item in data.get("synonyms", []) if item.get("tran")]
        if synonyms:
            parts.append(DictionaryPartOfSpeech(
                type="synonyms",
                senses=[DictionarySense(definition=item, examples=[]) for item in synonyms],
            ))
        related = [word.get("hwd") for group in data.get("relWords", []) for word in group.get("Hwds", []) if word.get("hwd")]
        if related:
            parts.append(DictionaryPartOfSpeech(
                type="word family",
                senses=[DictionarySense(definition=str(item), examples=[]) for item in related],
            ))
        return DictionaryEntry(
            expression=str(data.get("word") or clean),
            phonetic=str(data.get("ukphone") or data.get("usphone") or ""),
            audio=data.get("ukspeech") or data.get("usspeech"),
            parts_of_speech=parts,
            found=bool(parts),
            source="XXAPI 英语单词详解",
            queried_at=queried_at,
        )
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise _provider_error("词典返回格式无法识别，请稍后重试") from exc


_cloudflare_ai_binding = None


def configure_cloudflare_ai(binding, model: str) -> None:
    global _cloudflare_ai_binding
    _cloudflare_ai_binding = (binding, model)


def _require_doubao_config() -> tuple[str, str, str]:
    settings = get_settings()
    if not settings.effective_doubao_api_key or not settings.doubao_model:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="豆包 AI 尚未配置，请先设置 ARK_API_KEY 和模型")
    return settings.doubao_api_base_url.rstrip("/"), settings.effective_doubao_api_key, settings.doubao_model


async def _chat(system: str, user: str) -> str:
    settings = get_settings()
    if settings.ai_provider == "cloudflare-workers-ai":
        if not _cloudflare_ai_binding:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Cloudflare Workers AI 尚未绑定")
        binding, model = _cloudflare_ai_binding
        try:
            result = await binding.run(model, {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            if isinstance(result, dict):
                content = result.get("response") or result.get("content") or result.get("text")
                if content:
                    return str(content)
            content = getattr(result, "response", None) or getattr(result, "content", None)
            if content:
                return str(content)
            raise _provider_error("Cloudflare Workers AI 返回格式无法识别，请重试")
        except HTTPException:
            raise
        except Exception as exc:
            raise _provider_error("Cloudflare Workers AI 暂时不可用，请稍后重试") from exc

    base_url, api_key, model = _require_doubao_config()
    try:
        async with httpx.AsyncClient(timeout=get_settings().provider_timeout_seconds) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "temperature": 0.2, "response_format": {"type": "json_object"}, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
            )
    except httpx.HTTPError as exc:
        raise _provider_error("AI 服务暂时不可用，请稍后重试") from exc
    if response.status_code >= 400:
        raise _provider_error("AI 服务返回错误，请稍后重试")
    try:
        content = response.json()["choices"][0]["message"]["content"]
        return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise _provider_error("AI 返回格式无法识别，请稍后重试") from exc


def _json_content(content: str) -> dict | list:
    clean = content.strip().removeprefix("```").removesuffix("```").strip()
    if clean.startswith("json"):
        clean = clean[4:].strip()
    try:
        value = json.loads(clean)
    except json.JSONDecodeError as exc:
        raise _provider_error("AI 未返回结构化结果，请重试") from exc
    if not isinstance(value, (dict, list)):
        raise _provider_error("AI 返回结果类型错误，请重试")
    return value


async def explain_expression(expression: str) -> AiExplainResponse:
    content = await _chat(
        "你是英语表达学习助手。只返回 JSON，不要 Markdown。JSON 必须包含 summary、usage、memoryTip 三个字符串字段。默认使用中文。",
        f"请解释英语表达 {expression} 的核心感觉、使用场景和记忆提示。",
    )
    value = _json_content(content)
    if not isinstance(value, dict):
        raise _provider_error("AI Explain 返回格式错误")
    return AiExplainResponse(summary=str(value.get("summary", "")), usage=str(value.get("usage", "")), memory_tip=str(value.get("memoryTip", value.get("memory_tip", ""))))


async def suggest_relations(expression: str) -> AiAssociationResponse:
    content = await _chat(
        "你是英语表达关系助手。只返回 JSON 数组，不要 Markdown。每项必须包含 expression、relationType、reason。relationType 只能是 Synonym、Contrast、Related、Extension、Scenario、Custom。默认使用中文。",
        f"请为英语表达 {expression} 推荐最多 5 个关联表达，并说明原因。",
    )
    value = _json_content(content)
    if not isinstance(value, list):
        raise _provider_error("AI Association 返回格式错误")
    items = []
    for item in value[:5]:
        if not isinstance(item, dict) or not item.get("expression") or item.get("relationType") not in {item.value for item in RelationType}:
            continue
        items.append(AiSuggestionRead(expression=str(item["expression"]), relation=item["relationType"], reason=str(item.get("reason", ""))))
    return AiAssociationResponse(items=items)


async def compare_expressions(left: str, right: str) -> AiCompareResponse:
    content = await _chat(
        "你是英语表达辨析助手。只返回 JSON，不要 Markdown。JSON 必须包含 result 字符串字段。默认使用中文。",
        f"请比较 {left} 和 {right} 的共同点、差异、正式程度、搭配和使用场景。",
    )
    value = _json_content(content)
    if not isinstance(value, dict):
        raise _provider_error("AI Compare 返回格式错误")
    return AiCompareResponse(result=str(value.get("result", "")))
