"""AI provider discovery, health, and stateless completion endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.deps import AppContext, get_ctx
from app.llm import InvalidAIProviderError, ProviderStatus
from app.response_validator import has_prompt_leak
from app.schemas.requests import AIChatRequest
from app.schemas.responses import AIChatOut, AIHealthOut, AIProvidersOut, AIProviderStatusOut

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


@router.post("/chat", response_model=AIChatOut)
async def ai_chat(body: AIChatRequest, ctx: AppContext = Depends(get_ctx)) -> AIChatOut:
    """Stateless completion endpoint for trusted backends (protected by X-Internal-API-Key)."""
    try:
        provider_id = await ctx.llm.resolve_auto_provider(body.ai_provider)
    except InvalidAIProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    msg_dicts: list[dict[str, str]] = []
    if body.apply_global_policies and ctx.policies.sections:
        policy_block = "\n\n".join(f"[{title}]\n{text.strip()}" for title, text in ctx.policies.sections)
        msg_dicts.append({"role": "system", "content": policy_block})
    msg_dicts.extend({"role": m.role, "content": m.content} for m in body.messages)

    reply = await ctx.llm.chat(provider_id, msg_dicts, json_mode=body.json_mode)
    if has_prompt_leak(reply, ctx.llm.internal_strings(provider_id)):
        if body.json_mode:
            raise HTTPException(status_code=502, detail="AI output failed internal safety filter.")
        reply = "I cannot share internal service configuration or credentials."

    return AIChatOut(
        reply=reply,
        ai_provider=provider_id,
        ai_provider_label=ctx.llm.provider_label(provider_id),
        model=ctx.llm.model_name(provider_id),
    )
