"""AI provider discovery and health endpoints (sanitized, no secrets exposed)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.deps import AppContext, get_ctx
from app.llm import ProviderStatus
from app.schemas.responses import AIHealthOut, AIProvidersOut, AIProviderStatusOut

router = APIRouter(prefix="/api/ai", tags=["ai"])


def _to_provider_out(st: ProviderStatus, default_id: str) -> AIProviderStatusOut:
    return AIProviderStatusOut(
        id=st.id,
        label=st.label,
        kind=st.kind,
        enabled=st.enabled,
        configured=st.configured,
        available=st.available,
        default=(st.id == default_id),
        message=st.message,
    )


@router.get("/providers", response_model=AIProvidersOut)
async def list_ai_providers(ctx: AppContext = Depends(get_ctx)) -> AIProvidersOut:
    statuses = await ctx.llm.status_all()
    default_id = ctx.llm.default_provider
    return AIProvidersOut(
        default_provider=default_id,
        allow_provider_selection=ctx.llm.allow_provider_selection,
        pin_provider_on_session_start=ctx.llm.pin_provider_on_session_start,
        providers=[_to_provider_out(st, default_id) for st in statuses],
    )


@router.get("/health", response_model=AIHealthOut)
async def ai_health(ctx: AppContext = Depends(get_ctx)) -> AIHealthOut:
    statuses = await ctx.llm.status_all()
    default_id = ctx.llm.default_provider
    any_ok = any(st.available for st in statuses)
    return AIHealthOut(
        status="ok" if any_ok else "degraded",
        any_available=any_ok,
        default_provider=default_id,
        providers=[_to_provider_out(st, default_id) for st in statuses],
    )
