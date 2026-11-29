from __future__ import annotations

from fastapi import APIRouter, Depends

from app.deps import AppContext, get_ctx, get_module
from app.schemas.responses import HealthOut, ItemsOut, ModuleOut

router = APIRouter(prefix="/api", tags=["modules"])


@router.get("/health", response_model=HealthOut)
async def health(ctx: AppContext = Depends(get_ctx)) -> HealthOut:
    statuses = await ctx.llm.status_all()  # details stay in server logs
    any_available = any(st.available for st in statuses)
    if any_available:
        return HealthOut(status="ok", ai_available=True, message="Ready.")
    return HealthOut(
        status="degraded",
        ai_available=False,
        message="No AI provider is currently available. Check Ollama or configure GEMINI_API_KEY.",
    )


@router.get("/modules", response_model=list[ModuleOut])
async def list_modules(ctx: AppContext = Depends(get_ctx)) -> list[ModuleOut]:
    return [
        ModuleOut(
            id=m.id,
            name=m.name,
            description=m.description,
            kind=m.kind,
            has_solved_flag=m.config.session.use_solved_flag,
            allow_item_switching=m.config.session.allow_problem_switching,
        )
        for m in ctx.modules.values()
    ]


@router.get("/modules/{module_id}/items", response_model=ItemsOut)
async def list_items(module_id: str, ctx: AppContext = Depends(get_ctx)) -> ItemsOut:
    module = get_module(ctx, module_id)
    return ItemsOut(module_id=module.id, items=module.public_items())
