from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import AiInvocation, AiSuggestion, Expression, User
from app.schemas import AiAssociationResponse, AiSuggestionRead
from app.services.text import normalize_expression


async def start_invocation(
    session: AsyncSession,
    user: User,
    operation: str,
    input_chars: int,
    request_id: str | None,
) -> tuple[AiInvocation, int]:
    settings = get_settings()
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    used = int(await session.scalar(
        select(func.count(AiInvocation.id)).where(
            AiInvocation.user_id == user.id,
            AiInvocation.created_at >= day_start,
        )
    ) or 0)
    if used >= settings.ai_daily_limit:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="今日 AI 调用次数已用完，请明天再试")
    invocation = AiInvocation(
        user_id=user.id,
        request_id=request_id,
        operation=operation,
        provider=settings.ai_provider,
        status="running",
        input_chars=input_chars,
    )
    session.add(invocation)
    await session.commit()
    return invocation, settings.ai_daily_limit - used - 1


async def finish_invocation(
    session: AsyncSession,
    invocation: AiInvocation,
    *,
    success: bool,
    output_chars: int = 0,
    error_message: str | None = None,
) -> None:
    invocation.status = "succeeded" if success else "failed"
    invocation.output_chars = output_chars
    invocation.error_message = error_message[:2000] if error_message else None
    invocation.completed_at = datetime.now(timezone.utc)
    invocation.updated_at = invocation.completed_at
    await session.commit()


def suggestion_schema(suggestion: AiSuggestion) -> AiSuggestionRead:
    return AiSuggestionRead(
        id=suggestion.id,
        expression=suggestion.expression,
        relation=suggestion.relation_type,
        reason=suggestion.reason,
        status=suggestion.status,
    )


async def create_suggestions(
    session: AsyncSession,
    user: User,
    invocation: AiInvocation,
    source_text: str,
    items: list,
) -> list[AiSuggestion]:
    source = await session.scalar(select(Expression).where(
        Expression.user_id == user.id,
        Expression.normalized_text == normalize_expression(source_text),
        Expression.deleted_at.is_(None),
    ))
    suggestions = []
    for item in items:
        target = await session.scalar(select(Expression).where(
            Expression.user_id == user.id,
            Expression.normalized_text == normalize_expression(item.expression),
            Expression.deleted_at.is_(None),
        ))
        suggestion = AiSuggestion(
            user_id=user.id,
            invocation_id=invocation.id,
            source_expression_id=source.id if source else None,
            source_text=source_text,
            expression=item.expression.strip(),
            normalized_expression=normalize_expression(item.expression),
            target_expression_id=target.id if target else None,
            relation_type=item.relation.value,
            reason=item.reason.strip(),
            status="pending",
        )
        session.add(suggestion)
        suggestions.append(suggestion)
    await session.commit()
    return suggestions
