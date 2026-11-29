"""English Speaking Tutor routes: YAML lesson discovery, session progress, and Listen-and-Repeat."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile

from app.deps import AppContext, get_ctx, get_module, get_session
from app.schemas.requests import CreateSpeakingSessionRequest, SpeakingStateUpdateRequest
from app.schemas.responses import (
    MessageOut,
    RepeatFeedbackOut,
    RepeatTurnOut,
    SpeakingLessonsOut,
    SpeakingSessionOut,
    WordDiffOut,
)
from app.session_manager import Session
from app.skill_loader import Module
from app.speech.audio_utils import prepare_audio_wav
from app.speech.speech_evaluator import evaluate_repeat
from app.speech.stt.base import STTResult

router = APIRouter(tags=["speaking"])
SPEAKING_MODULE_ID = "english_speaking_tutor"


def _get_speaking_module(ctx: AppContext) -> Module:
    module = ctx.modules.get(SPEAKING_MODULE_ID)
    if module is None:
        for candidate in ctx.modules.values():
            if candidate.kind == "speaking":
                return candidate
        raise HTTPException(404, f"Unknown module '{SPEAKING_MODULE_ID}'")
    return module


def _get_speaking_session(ctx: AppContext, session_id: str) -> tuple[Session, Module, dict[str, Any]]:
    session = get_session(ctx, session_id)
    module = get_module(ctx, session.module_id)
    if module.kind != "speaking" or session.speaking_state is None:
        raise HTTPException(400, "Session is not a speaking session")
    lesson = module.get_item(session.item_id or "")
    if lesson is None:
        raise HTTPException(404, "Lesson for this session was not found")
    return session, module, lesson


def _speaking_session_out(session: Session, module: Module, lesson: dict[str, Any]) -> SpeakingSessionOut:
    st = session.speaking_state or {}
    sentences = lesson.get("sentences") or []
    last_fb = st.get("last_repeat_feedback")
    return SpeakingSessionOut(
        session_id=session.id,
        module_id=module.id,
        lesson_id=lesson["id"],
        mode=str(lesson.get("mode", "")),
        lesson=module.public_item(lesson),
        sentence_index=int(st.get("sentence_index", 0)),
        total_sentences=len(sentences),
        completed_sentences=list(st.get("completed_sentences", [])),
        completed=bool(st.get("completed", False)),
        turn_count=int(st.get("turn_count", 0)),
        messages=[MessageOut(**m) for m in session.history],
        last_repeat_feedback=RepeatFeedbackOut(**last_fb) if last_fb else None,
        last_assessment=st.get("last_assessment"),
    )


def _transcribe_upload(ctx: AppContext, raw_bytes: bytes, content_type: str | None) -> STTResult:
    with prepare_audio_wav(raw_bytes, content_type, ctx.speech_settings.audio) as wav_path:
        return ctx.stt.transcribe(wav_path)


@router.get("/api/modules/english_speaking_tutor/lessons", response_model=SpeakingLessonsOut)
async def list_lessons(
    mode: str | None = Query(None),
    ctx: AppContext = Depends(get_ctx),
) -> SpeakingLessonsOut:
    module = _get_speaking_module(ctx)
    lessons = module.public_items()
    if mode is not None:
        lessons = [item for item in lessons if item.get("mode") == mode]
    return SpeakingLessonsOut(module_id=module.id, lessons=lessons)


@router.get("/api/modules/english_speaking_tutor/lessons/{lesson_id}")
async def get_lesson(lesson_id: str, ctx: AppContext = Depends(get_ctx)) -> dict[str, Any]:
    module = _get_speaking_module(ctx)
    lesson = module.get_item(lesson_id)
    if lesson is None:
        raise HTTPException(404, f"Unknown lesson '{lesson_id}'")
    return module.public_item(lesson)


@router.post("/api/speaking/sessions", response_model=SpeakingSessionOut, status_code=201)
async def create_speaking_session(
    body: CreateSpeakingSessionRequest,
    ctx: AppContext = Depends(get_ctx),
) -> SpeakingSessionOut:
    module = _get_speaking_module(ctx)
    lesson = module.get_item(body.lesson_id)
    if lesson is None:
        raise HTTPException(404, f"Unknown lesson '{body.lesson_id}'")

    mode = str(lesson.get("mode", "listen_repeat"))
    speaking_state: dict[str, Any] = {
        "mode": mode,
        "sentence_index": 0,
        "completed_sentences": [],
        "completed": False,
        "turn_count": 0,
        "last_repeat_feedback": None,
        "last_assessment": None,
    }
    session = ctx.sessions.create(module.id, lesson["id"], speaking_state=speaking_state)
    opening = lesson.get("opening_line")
    if mode in ("guided_conversation", "roleplay_assessment") and isinstance(opening, str) and opening.strip():
        ctx.sessions.append(session, "assistant", opening.strip())
    return _speaking_session_out(session, module, lesson)


@router.get("/api/speaking/sessions/{session_id}", response_model=SpeakingSessionOut)
async def read_speaking_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> SpeakingSessionOut:
    session, module, lesson = _get_speaking_session(ctx, session_id)
    return _speaking_session_out(session, module, lesson)


@router.patch("/api/speaking/sessions/{session_id}", response_model=SpeakingSessionOut)
async def update_speaking_session(
    session_id: str,
    body: SpeakingStateUpdateRequest,
    ctx: AppContext = Depends(get_ctx),
) -> SpeakingSessionOut:
    session, module, lesson = _get_speaking_session(ctx, session_id)
    if session.busy:
        raise HTTPException(409, "A request is in progress for this session")
    assert session.speaking_state is not None

    sentences = lesson.get("sentences") or []
    total = len(sentences)
    cur = int(session.speaking_state.get("sentence_index", 0))

    if body.action == "reset":
        ctx.sessions.clear(session)
        opening = lesson.get("opening_line")
        if lesson.get("mode") in ("guided_conversation", "roleplay_assessment") and isinstance(opening, str) and opening.strip():
            ctx.sessions.append(session, "assistant", opening.strip())
        return _speaking_session_out(session, module, lesson)

    if body.sentence_index is not None:
        if total == 0:
            raise HTTPException(400, "This lesson does not have indexed sentences")
        if body.sentence_index >= total:
            raise HTTPException(422, f"sentence_index must be between 0 and {total - 1}")
        session.speaking_state["sentence_index"] = body.sentence_index
        session.speaking_state["last_repeat_feedback"] = None
    elif body.action == "next":
        if total > 0:
            session.speaking_state["sentence_index"] = min(total - 1, cur + 1)
            session.speaking_state["last_repeat_feedback"] = None
    elif body.action == "prev":
        if total > 0:
            session.speaking_state["sentence_index"] = max(0, cur - 1)
            session.speaking_state["last_repeat_feedback"] = None

    return _speaking_session_out(session, module, lesson)


@router.post("/api/speaking/sessions/{session_id}/repeat", response_model=RepeatTurnOut)
async def submit_repeat_attempt(
    session_id: str,
    audio: UploadFile = File(...),
    sentence_id: str | None = Form(None),
    ctx: AppContext = Depends(get_ctx),
) -> RepeatTurnOut:
    session, module, lesson = _get_speaking_session(ctx, session_id)
    if lesson.get("mode") != "listen_repeat":
        raise HTTPException(400, "Repeat evaluation is only supported for listen_repeat lessons")
    if session.busy:
        raise HTTPException(409, "A request is already in progress for this session")
    assert session.speaking_state is not None

    sentences = lesson.get("sentences") or []
    if not sentences:
        raise HTTPException(400, "This lesson has no sentences")

    idx = int(session.speaking_state.get("sentence_index", 0))
    if sentence_id is not None:
        match = next(((i, s) for i, s in enumerate(sentences) if s.get("id") == sentence_id), None)
        if match is None:
            raise HTTPException(404, f"Unknown sentence_id '{sentence_id}'")
        idx, target = match
        session.speaking_state["sentence_index"] = idx
    else:
        if idx >= len(sentences):
            idx = len(sentences) - 1
            session.speaking_state["sentence_index"] = idx
        target = sentences[idx]

    max_bytes = ctx.speech_settings.audio.max_upload_size_mb * 1024 * 1024
    raw_bytes = await audio.read(max_bytes + 1)

    speaking_cfg = module.config.speaking
    assert speaking_cfg is not None

    session.busy = True
    try:
        stt_res = await asyncio.to_thread(_transcribe_upload, ctx, raw_bytes, audio.content_type)
        ev = evaluate_repeat(
            str(target.get("text", "")),
            stt_res.text,
            allow_contractions=speaking_cfg.allow_contractions,
            correct_threshold=speaking_cfg.thresholds.correct,
            almost_threshold=speaking_cfg.thresholds.almost_correct,
        )
        fb = RepeatFeedbackOut(
            status=ev.status,
            status_label=ev.status_label,
            similarity_percent=ev.similarity_percent,
            expected_sentence=ev.expected_sentence,
            recognized_transcript=ev.recognized_transcript,
            normalized_expected=ev.normalized_expected,
            normalized_actual=ev.normalized_actual,
            missing_words=ev.missing_words,
            extra_words=ev.extra_words,
            substituted_words=ev.substituted_words,
            word_diff=[WordDiffOut(**d) for d in ev.word_diff],
            feedback=ev.feedback,
            disclaimer=ev.disclaimer,
            stt_provider=stt_res.provider,
            stt_model=stt_res.model,
            processing_time_ms=stt_res.processing_time_ms,
            audio_duration=stt_res.duration,
        )
        session.speaking_state["last_repeat_feedback"] = fb.model_dump()
        completed_list = list(session.speaking_state.get("completed_sentences", []))
        sid = str(target.get("id", f"sentence_{idx + 1}"))
        if ev.status == "correct" and sid not in completed_list:
            completed_list.append(sid)
        session.speaking_state["completed_sentences"] = completed_list
        session.speaking_state["completed"] = len(completed_list) >= len(sentences)
        session.attempts += 1
    finally:
        session.busy = False

    return RepeatTurnOut(feedback=fb, session=_speaking_session_out(session, module, lesson))


@router.delete("/api/speaking/sessions/{session_id}", status_code=204)
async def delete_speaking_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> Response:
    if not ctx.sessions.delete(session_id):
        raise HTTPException(404, "Session not found")
    return Response(status_code=204)
