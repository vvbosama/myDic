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
    url = f"{settings.dictionary_api_base_url.rstrip('/')}/{quote(clean, safe='')}"
    try:
        async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
            response = await client.get(url, headers={"accept": "application/json", "user-agent": "personal-expression-network/0.3"})
    except httpx.HTTPError as exc:
        raise _provider_error("词典服务暂时不可用，请稍后重试") from exc
    if response.status_code == 404:
        return DictionaryEntry(expression=clean, found=False, queried_at=datetime.now(timezone.utc))
    if response.status_code >= 400:
        raise _provider_error("词典服务返回错误，请稍后重试")
    try:
        payload = response.json()
        first = payload[0]
        phonetic = first.get("phonetic") or next((item.get("text") for item in first.get("phonetics", []) if item.get("text")), "")
        audio = next((item.get("audio") for item in first.get("phonetics", []) if item.get("audio")), None)
        parts = []
        for meaning in first.get("meanings", []):
            senses = [
                DictionarySense(definition=item.get("definition", ""), examples=[item["example"]] if item.get("example") else [])
                for item in meaning.get("definitions", [])
                if item.get("definition")
            ]
            if senses:
                parts.append(DictionaryPartOfSpeech(type=meaning.get("partOfSpeech") or "unknown", senses=senses))
        return DictionaryEntry(expression=first.get("word") or clean, phonetic=phonetic, audio=audio, parts_of_speech=parts, found=bool(parts), queried_at=datetime.now(timezone.utc))
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise _provider_error("词典返回格式无法识别，请稍后重试") from exc


def _require_ai_config() -> tuple[str, str, str]:
    settings = get_settings()
    if not settings.doubao_api_key or not settings.doubao_model:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="豆包 AI 尚未配置，请先设置 API Key 和模型")
    return settings.doubao_api_base_url.rstrip("/"), settings.doubao_api_key, settings.doubao_model


async def _chat(system: str, user: str) -> str:
    base_url, api_key, model = _require_ai_config()
    try:
        async with httpx.AsyncClient(timeout=get_settings().provider_timeout_seconds) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "temperature": 0.2, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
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
