"""English Speaking Tutor routes: YAML lesson discovery, session progress, and Listen-and-Repeat."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile

from app.api.speech import tts_result_to_out
from app.deps import AppContext, get_ctx, get_module, get_session
from app.llm import InvalidAIProviderError, LLMBadResponse
from app.policy_engine import looks_suspicious
from app.prompt_builder import build_messages
from app.response_validator import (
    InvalidModelOutput,
    is_accepted,
    parse_speaking_assessment,
    parse_speaking_turn,
    speaking_final_score,
)
from app.schemas.requests import CreateSpeakingSessionRequest, SpeakingStateUpdateRequest
from app.schemas.responses import (
    MessageOut,
    RepeatFeedbackOut,
    RepeatTurnOut,
    SpeakingAssessmentOut,
    SpeakingConversationTurnOut,
    SpeakingLessonsOut,
    SpeakingSessionOut,
    SynthesizeOut,
    TranscribeOut,
    WordDiffOut,
)
from app.session_manager import Session
from app.skill_loader import Module
from app.speech.audio_utils import prepare_audio_wav
from app.speech.errors import SpeechError
from app.speech.speech_evaluator import evaluate_repeat
from app.speech.stt.base import STTResult

log = logging.getLogger("speaking")
router = APIRouter(tags=["speaking"])
SPEAKING_MODULE_ID = "english_speaking_tutor"
ASSESSMENT_DISCLAIMER = (
    "Assessment evaluates grammar, vocabulary, sentence construction, relevance, and communication "
    "effectiveness from your conversation text. It does not measure pronunciation or accent quality."
)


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


def _speaking_session_out(
    session: Session,
    module: Module,
    lesson: dict[str, Any],
    ctx: AppContext,
) -> SpeakingSessionOut:
    st = session.speaking_state or {}
    sentences = lesson.get("sentences") or []
    last_fb = st.get("last_repeat_feedback")
    return SpeakingSessionOut(
        session_id=session.id,
        module_id=module.id,
        lesson_id=lesson["id"],
        mode=str(lesson.get("mode", "")),
        ai_provider=session.ai_provider,
        ai_provider_label=ctx.llm.provider_label(session.ai_provider),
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


def _stt_to_out(res: STTResult) -> TranscribeOut:
    return TranscribeOut(
        text=res.text,
        language=res.language,
        duration=res.duration,
        provider=res.provider,
        model=res.model,
        processing_time_ms=res.processing_time_ms,
    )


async def _extract_turn_input(
    ctx: AppContext,
    message: str | None,
    audio: UploadFile | None,
) -> tuple[str, TranscribeOut | None]:
    stt_out: TranscribeOut | None = None
    transcript = ""
    if audio is not None and (audio.filename or audio.size):
        max_bytes = ctx.speech_settings.audio.max_upload_size_mb * 1024 * 1024
        raw_bytes = await audio.read(max_bytes + 1)
        stt_res = await asyncio.to_thread(_transcribe_upload, ctx, raw_bytes, audio.content_type)
        stt_out = _stt_to_out(stt_res)
        transcript = stt_res.text.strip()

    typed = (message or "").strip()
    if transcript and typed:
        combined = f"{transcript}\n{typed}"
    else:
        combined = transcript or typed

    if len(combined) > ctx.settings.sessions.max_message_chars:
        raise HTTPException(
            413,
            f"Message too long (max {ctx.settings.sessions.max_message_chars} characters)",
        )
    return combined, stt_out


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

    try:
        provider_id = ctx.llm.resolve_provider_id(body.ai_provider)
    except InvalidAIProviderError as exc:
        raise HTTPException(400, str(exc)) from exc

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
    session = ctx.sessions.create(
        module.id,
        lesson["id"],
        speaking_state=speaking_state,
        ai_provider=provider_id,
    )
    opening = lesson.get("opening_line")
    if mode in ("guided_conversation", "roleplay_assessment") and isinstance(opening, str) and opening.strip():
        ctx.sessions.append(session, "assistant", opening.strip())
    return _speaking_session_out(session, module, lesson, ctx)


@router.get("/api/speaking/sessions/{session_id}", response_model=SpeakingSessionOut)
async def read_speaking_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> SpeakingSessionOut:
    session, module, lesson = _get_speaking_session(ctx, session_id)
    return _speaking_session_out(session, module, lesson, ctx)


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
        return _speaking_session_out(session, module, lesson, ctx)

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

    return _speaking_session_out(session, module, lesson, ctx)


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

    return RepeatTurnOut(feedback=fb, session=_speaking_session_out(session, module, lesson, ctx))


@router.post("/api/speaking/sessions/{session_id}/conversation", response_model=SpeakingConversationTurnOut)
async def submit_conversation_turn(
    session_id: str,
    message: str | None = Form(None),
    audio: UploadFile | None = File(None),
    hint: bool = Form(False),
    synthesize_reply: bool = Form(True),
    ctx: AppContext = Depends(get_ctx),
) -> SpeakingConversationTurnOut:
    session, module, lesson = _get_speaking_session(ctx, session_id)
    mode = str(lesson.get("mode", ""))
    if mode not in ("guided_conversation", "roleplay_assessment"):
        raise HTTPException(400, "Conversation turns are only supported for guided_conversation and roleplay_assessment")
    if session.busy:
        raise HTTPException(409, "A request is already in progress for this session")
    assert session.speaking_state is not None

    session.busy = True
    try:
        user_text, stt_out = await _extract_turn_input(ctx, message, audio)
        if not user_text:
            if hint:
                user_text = "Please give me a short hint for what I can say next in this situation."
            else:
                raise HTTPException(422, "Provide a spoken audio recording or a non-empty text message")

        history = ctx.sessions.recent(session)
        prompt_text = (
            f"{user_text}\n[Note: the student asked for a simple hint.]"
            if hint and "hint" not in user_text.lower()
            else user_text
        )
        messages = build_messages(
            module,
            ctx.policies,
            session,
            history,
            prompt_text,
            looks_suspicious(user_text),
            speaking_action="turn",
        )
        raw_reply = await ctx.llm.chat(session.ai_provider, messages, json_mode=True)
        parsed = parse_speaking_turn(raw_reply, ctx.llm.internal_strings(session.ai_provider))

        ctx.sessions.append(session, "user", user_text)
        ctx.sessions.append(session, "assistant", parsed.reply)
        session.speaking_state["turn_count"] = int(session.speaking_state.get("turn_count", 0)) + 1
        session.attempts += 1
        if mode == "guided_conversation" and session.speaking_state["turn_count"] >= 3:
            session.speaking_state["completed"] = True

        tts_out: SynthesizeOut | None = None
        tts_error: str | None = None
        if synthesize_reply:
            try:
                tts_res = await asyncio.to_thread(ctx.tts.synthesize, parsed.reply)
                tts_out = tts_result_to_out(tts_res)
            except SpeechError as exc:
                log.warning("Conversation TTS failed: %s", exc)
                tts_error = exc.public_message
    finally:
        session.busy = False

    return SpeakingConversationTurnOut(
        user_transcript=stt_out.text if stt_out else None,
        user_message=user_text,
        reply=parsed.reply,
        correction=parsed.correction,
        explanation=parsed.explanation,
        hint=parsed.hint,
        turn_count=int(session.speaking_state["turn_count"]),
        ai_provider=session.ai_provider,
        ai_provider_label=ctx.llm.provider_label(session.ai_provider),
        stt=stt_out,
        tts=tts_out,
        tts_error=tts_error,
        session=_speaking_session_out(session, module, lesson, ctx),
    )


@router.post("/api/speaking/sessions/{session_id}/assess", response_model=SpeakingAssessmentOut)
async def assess_speaking_session(
    session_id: str,
    message: str | None = Form(None),
    audio: UploadFile | None = File(None),
    ctx: AppContext = Depends(get_ctx),
) -> SpeakingAssessmentOut:
    session, module, lesson = _get_speaking_session(ctx, session_id)
    mode = str(lesson.get("mode", ""))
    if mode not in ("guided_conversation", "roleplay_assessment"):
        raise HTTPException(400, "Assessment is only supported for conversation and roleplay lessons")
    if session.busy:
        raise HTTPException(409, "A request is already in progress for this session")
    assert session.speaking_state is not None

    speaking_cfg = module.config.speaking
    assert speaking_cfg is not None
    threshold = speaking_cfg.roleplay_pass_threshold

    session.busy = True
    try:
        user_text, _stt_out = await _extract_turn_input(ctx, message, audio)
        if user_text:
            ctx.sessions.append(session, "user", user_text)
            session.speaking_state["turn_count"] = int(session.speaking_state.get("turn_count", 0)) + 1

        user_turns = [m for m in session.history if m.get("role") == "user"]
        if not user_turns:
            raise HTTPException(400, "Speak or send at least one message before requesting an assessment")

        history = ctx.sessions.recent(session)
        assess_prompt = (
            "Please evaluate the student's English performance across the conversation turns above "
            "and return the structured JSON assessment."
        )
        messages = build_messages(
            module,
            ctx.policies,
            session,
            history,
            assess_prompt,
            suspicious=False,
            speaking_action="assess",
        )
        raw = await ctx.llm.chat(session.ai_provider, messages, json_mode=True)
        try:
            parsed = parse_speaking_assessment(raw)
        except InvalidModelOutput as first_err:
            log.warning("Invalid speaking assessment (%s); retrying once", first_err)
            retry = messages + [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": (
                        "[application note: that was not valid. Reply with ONLY one JSON object containing "
                        "breakdown (grammar, vocabulary, sentence_construction, relevance, "
                        "communication_effectiveness from 0-100), mistakes, corrected_sentences, "
                        "better_alternatives, useful_vocabulary, practice_suggestions, and summary.]"
                    ),
                },
            ]
            raw = await ctx.llm.chat(session.ai_provider, retry, json_mode=True)
            try:
                parsed = parse_speaking_assessment(raw)
            except InvalidModelOutput as exc:
                log.error("Speaking assessment rejected after retry: %s", exc)
                raise LLMBadResponse(f"speaking assessment invalid after retry: {exc}") from exc

        score = speaking_final_score(parsed)
        passed = is_accepted(score, threshold)
        breakdown_int = {
            "grammar": int(round(parsed.breakdown.grammar)),
            "vocabulary": int(round(parsed.breakdown.vocabulary)),
            "sentence_construction": int(round(parsed.breakdown.sentence_construction)),
            "relevance": int(round(parsed.breakdown.relevance)),
            "communication_effectiveness": int(round(parsed.breakdown.communication_effectiveness)),
        }
        assessment_data = {
            "score": score,
            "passed": passed,
            "threshold": threshold,
            "breakdown": breakdown_int,
            "mistakes": parsed.mistakes,
            "corrected_sentences": parsed.corrected_sentences,
            "better_alternatives": parsed.better_alternatives,
            "useful_vocabulary": parsed.useful_vocabulary,
            "practice_suggestions": parsed.practice_suggestions,
            "summary": parsed.summary,
            "disclaimer": ASSESSMENT_DISCLAIMER,
        }
        session.speaking_state["last_assessment"] = assessment_data
        session.speaking_state["completed"] = passed
    finally:
        session.busy = False

    return SpeakingAssessmentOut(
        **assessment_data,
        ai_provider=session.ai_provider,
        ai_provider_label=ctx.llm.provider_label(session.ai_provider),
        session=_speaking_session_out(session, module, lesson, ctx),
    )


@router.delete("/api/speaking/sessions/{session_id}", status_code=204)
async def delete_speaking_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> Response:
    if not ctx.sessions.delete(session_id):
        raise HTTPException(404, "Session not found")
    return Response(status_code=204)
