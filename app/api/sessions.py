from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from app.deps import AppContext, get_ctx, get_module, get_session, session_out
from app.llm import InvalidAIProviderError
from app.schemas.requests import CreateSessionRequest, StateUpdateRequest
from app.schemas.responses import SessionOut

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post("", response_model=SessionOut, status_code=201)
async def create_session(body: CreateSessionRequest, ctx: AppContext = Depends(get_ctx)) -> SessionOut:
    module = get_module(ctx, body.module_id)
    item_id = body.item_id
    custom_item: dict | None = None
    custom_reference: dict | None = None
    if body.item_context is not None:
        item_id = item_id or str(body.item_context.get("id") or "custom")[:64]
        custom_item = {"id": item_id, **body.item_context}
        custom_reference = body.reference_context
    else:
        if item_id is None:
            if module.kind == "tutor":
                raise HTTPException(422, "item_id is required for this module")
            item_id = next(iter(module.items))
        elif module.get_item(item_id) is None:
            raise HTTPException(404, f"Unknown item '{item_id}' for module '{module.id}'")
    try:
        if body.ai_provider is not None and body.ai_provider.strip().lower() == "auto":
            provider_id = await ctx.llm.resolve_auto_provider("auto")
        else:
            provider_id = ctx.llm.resolve_provider_id(body.ai_provider)
    except InvalidAIProviderError as exc:
        raise HTTPException(400, str(exc)) from exc
    solved = body.solved if module.config.session.use_solved_flag else False
    return session_out(
        ctx.sessions.create(
            module.id,
            item_id,
            solved,
            ai_provider=provider_id,
            custom_item=custom_item,
            custom_reference=custom_reference,
        ),
        ctx,
    )


@router.get("/{session_id}", response_model=SessionOut)
async def read_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> SessionOut:
    return session_out(get_session(ctx, session_id), ctx)


@router.patch("/{session_id}/state", response_model=SessionOut)
async def update_state(session_id: str, body: StateUpdateRequest, ctx: AppContext = Depends(get_ctx)) -> SessionOut:
    session = get_session(ctx, session_id)
    module = get_module(ctx, session.module_id)
    if session.busy:
        raise HTTPException(409, "A request is in progress for this session")
    if body.item_context is not None:
        if not module.config.session.allow_problem_switching:
            raise HTTPException(409, "This module does not allow switching items; start a new session instead")
        next_id = body.item_id or str(body.item_context.get("id") or session.item_id or "custom")[:64]
        session.item_id = next_id
        session.custom_item = {"id": next_id, **body.item_context}
        session.custom_reference = body.reference_context
        ctx.sessions.clear(session)
    elif body.item_id is not None and (body.item_id != session.item_id or session.custom_item is not None):
        if not module.config.session.allow_problem_switching:
            raise HTTPException(409, "This module does not allow switching items; start a new session instead")
        if module.get_item(body.item_id) is None:
            raise HTTPException(404, f"Unknown item '{body.item_id}' for module '{module.id}'")
        session.item_id = body.item_id
        session.custom_item = None
        session.custom_reference = None
        ctx.sessions.clear(session)  # new item, fresh conversation
    if body.solved is not None:
        if not module.config.session.use_solved_flag:
            raise HTTPException(400, "This module has no solved flag")
        session.solved = body.solved  # application-provided, authoritative
    return session_out(session, ctx)


@router.post("/{session_id}/clear", response_model=SessionOut)
async def clear_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> SessionOut:
    session = get_session(ctx, session_id)
    if session.busy:
        raise HTTPException(409, "A request is in progress for this session")
    ctx.sessions.clear(session)
    return session_out(session, ctx)


@router.delete("/{session_id}", status_code=204)
async def delete_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> Response:
    if not ctx.sessions.delete(session_id):
        raise HTTPException(404, "Session not found")
    return Response(status_code=204)
