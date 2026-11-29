"""Speech endpoints (provider health/discovery, STT transcription, TTS synthesis & audio delivery)."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.deps import AppContext, get_ctx
from app.schemas.requests import SynthesizeRequest
from app.schemas.responses import (
    SpeechHealthOut,
    SpeechProviderHealthOut,
    SpeechProvidersOut,
    SynthesizeOut,
    TranscribeOut,
)
from app.speech.audio_utils import prepare_audio_wav
from app.speech.model_manager import binary_installed, summarize_model_storage
from app.speech.stt.base import STTResult
from app.speech.tts.base import TTSResult

router = APIRouter(prefix="/api/speech", tags=["speech"])


def _transcribe_bytes(ctx: AppContext, raw_bytes: bytes, content_type: str | None) -> STTResult:
    with prepare_audio_wav(raw_bytes, content_type, ctx.speech_settings.audio) as wav_path:
        return ctx.stt.transcribe(wav_path)


def tts_result_to_out(result: TTSResult) -> SynthesizeOut:
    return SynthesizeOut(
        mode=result.mode,
        provider=result.provider,
        voice=result.voice,
        audio_url=result.audio_url,
        text=result.text,
        language=result.language,
        rate=result.rate,
        cached=result.cached,
        processing_time_ms=result.processing_time_ms,
    )


@router.get("/health", response_model=SpeechHealthOut)
async def speech_health(ctx: AppContext = Depends(get_ctx)) -> SpeechHealthOut:
    stt_h = ctx.stt.health()
    tts_h = ctx.tts.health()
    return SpeechHealthOut(
        stt=SpeechProviderHealthOut(
            provider=stt_h.provider,
            model_or_voice=stt_h.model_or_voice,
            dependency_available=stt_h.dependency_available,
            model_available=stt_h.model_available,
            loaded=stt_h.loaded,
            error=stt_h.error,
        ),
        tts=SpeechProviderHealthOut(
            provider=tts_h.provider,
            model_or_voice=tts_h.model_or_voice,
            dependency_available=tts_h.dependency_available,
            model_available=tts_h.model_available,
            loaded=tts_h.loaded,
            error=tts_h.error,
        ),
        ffmpeg_available=binary_installed("ffmpeg") is not None,
        espeak_ng_available=binary_installed("espeak-ng") is not None,
    )


@router.get("/providers", response_model=SpeechProvidersOut)
async def speech_providers(ctx: AppContext = Depends(get_ctx)) -> SpeechProvidersOut:
    return SpeechProvidersOut(
        active_stt=ctx.stt.provider_name,
        active_stt_model=ctx.stt.model_label,
        available_stt=ctx.stt.supported_providers(),
        active_tts=ctx.tts.provider_name,
        active_tts_voice=ctx.tts.voice_label,
        available_tts=ctx.tts.supported_providers(),
        storage=summarize_model_storage(ctx.speech_settings),
    )


@router.post("/transcribe", response_model=TranscribeOut)
async def transcribe_audio(
    audio: UploadFile = File(...),
    ctx: AppContext = Depends(get_ctx),
) -> TranscribeOut:
    max_bytes = ctx.speech_settings.audio.max_upload_size_mb * 1024 * 1024
    raw_bytes = await audio.read(max_bytes + 1)
    result = await asyncio.to_thread(_transcribe_bytes, ctx, raw_bytes, audio.content_type)
    return TranscribeOut(
        text=result.text,
        language=result.language,
        duration=result.duration,
        provider=result.provider,
        model=result.model,
        processing_time_ms=result.processing_time_ms,
    )


@router.post("/synthesize", response_model=SynthesizeOut)
async def synthesize_speech(
    body: SynthesizeRequest,
    ctx: AppContext = Depends(get_ctx),
) -> SynthesizeOut:
    result = await asyncio.to_thread(ctx.tts.synthesize, body.text, body.speed)
    return tts_result_to_out(result)


@router.get("/audio/{audio_id}")
async def get_audio(audio_id: str, ctx: AppContext = Depends(get_ctx)) -> FileResponse:
    path = ctx.tts.resolve_audio_file(audio_id)
    if path is None:
        raise HTTPException(404, "Audio file not found")
    return FileResponse(path=path, media_type="audio/wav")
