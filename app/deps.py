"""Shared application context and request-scoped helpers."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException, Request

from app.config_loader import AISettings, Settings, SpeechSettings
from app.llm import LLMManager
from app.policy_engine import GlobalPolicies
from app.schemas.responses import EvaluationOut, MessageOut, SessionOut
from app.session_manager import Session, SessionManager
from app.skill_loader import Module
from app.speech.stt_manager import STTManager
from app.speech.tts_manager import TTSManager


@dataclass
class AppContext:
    settings: Settings
    ai_settings: AISettings
    speech_settings: SpeechSettings
    modules: dict[str, Module]
    policies: GlobalPolicies
    sessions: SessionManager
    llm: LLMManager
    stt: STTManager
    tts: TTSManager


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def get_module(ctx: AppContext, module_id: str) -> Module:
    module = ctx.modules.get(module_id)
    if module is None:
        raise HTTPException(404, f"Unknown module '{module_id}'")
    return module


def get_session(ctx: AppContext, session_id: str) -> Session:
    session = ctx.sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "Session not found (it may have expired or the server restarted)")
    return session


def session_out(session: Session, ctx: AppContext | None = None) -> SessionOut:
    ev = session.last_evaluation
    label = ctx.llm.provider_label(session.ai_provider) if ctx is not None else session.ai_provider
    return SessionOut(
        session_id=session.id,
        module_id=session.module_id,
        item_id=session.item_id,
        solved=session.solved,
        attempts=session.attempts,
        ai_provider=session.ai_provider,
        ai_provider_label=label,
        messages=[MessageOut(**m) for m in session.history],
        evaluation=EvaluationOut(**ev) if ev else None,
    )
