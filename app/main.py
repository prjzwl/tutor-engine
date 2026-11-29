"""FastAPI application entry point."""
from __future__ import annotations

import asyncio
import hmac
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import ai, chat, modules, sessions, speaking, speech
from app.config_loader import BASE_DIR, ConfigError, load_ai_settings, load_settings, load_speech_settings
from app.deps import AppContext
from app.llm import LLMError, LLMManager
from app.policy_engine import load_global_policies
from app.session_manager import SessionManager
from app.skill_loader import load_modules
from app.speech.errors import SpeechError
from app.speech.stt_manager import STTManager
from app.speech.tts_manager import TTSManager

log = logging.getLogger("app")
FRONTEND_DIR = BASE_DIR / "frontend"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def build_context() -> AppContext:
    settings = load_settings()
    ai_settings = load_ai_settings()
    speech_settings = load_speech_settings()
    return AppContext(
        settings=settings,
        ai_settings=ai_settings,
        speech_settings=speech_settings,
        modules=load_modules(),
        policies=load_global_policies(settings),
        sessions=SessionManager(settings.sessions),
        llm=LLMManager(ai_settings),
        stt=STTManager(speech_settings),
        tts=TTSManager(speech_settings),
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        ctx = build_context()  # fails fast with a clear ConfigError
    except ConfigError as exc:
        log.error("Configuration error: %s", exc)
        raise SystemExit(f"\nConfiguration error: {exc}\n") from exc
    app.state.ctx = ctx
    log.info("Loaded modules: %s", ", ".join(ctx.modules))
    for st in await ctx.llm.status_all():
        if st.available:
            log.info("AI provider '%s' ready.", st.id)
        else:
            log.warning("AI provider '%s' not ready: %s", st.id, st.detail)

    stt_ready = await asyncio.to_thread(ctx.stt.try_startup_load)
    tts_ready = await asyncio.to_thread(ctx.tts.try_startup_load)
    log.info(
        "Speech providers configured -> STT: %s (%s), TTS: %s (%s)",
        ctx.stt.provider_name,
        "ready" if stt_ready else "unavailable",
        ctx.tts.provider_name,
        "ready" if tts_ready else "unavailable",
    )
    try:
        yield
    finally:
        await asyncio.to_thread(ctx.stt.unload)
        await asyncio.to_thread(ctx.tts.unload)


def create_app() -> FastAPI:
    load_dotenv(BASE_DIR / ".env")
    serve_demo_ui = _env_bool("SERVE_DEMO_UI", default=True)
    internal_api_key = os.environ.get("INTERNAL_API_KEY", "").strip()
    cors_origins = [
        o.strip() for o in os.environ.get("CORS_ALLOW_ORIGINS", "").split(",") if o.strip()
    ]

    app = FastAPI(title="AI Learning Platform", lifespan=lifespan)

    if internal_api_key:

        @app.middleware("http")
        async def internal_api_key_guard(request: Request, call_next):
            path = request.url.path
            if request.method != "OPTIONS" and path.startswith("/api/") and path != "/api/health":
                supplied = request.headers.get("x-internal-api-key", "")
                if not hmac.compare_digest(supplied, internal_api_key):
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Invalid or missing X-Internal-API-Key header."},
                    )
            return await call_next(request)

    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.exception_handler(LLMError)
    async def llm_error_handler(request: Request, exc: LLMError) -> JSONResponse:
        log.error("LLM error: %s", exc)  # internal details only in logs
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.public_message})

    @app.exception_handler(SpeechError)
    async def speech_error_handler(request: Request, exc: SpeechError) -> JSONResponse:
        log.error("Speech error: %s", exc)  # internal details only in logs
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.public_message})

    app.include_router(ai.router)
    app.include_router(modules.router)
    app.include_router(sessions.router)
    app.include_router(chat.router)
    app.include_router(speech.router)
    app.include_router(speaking.router)
    if serve_demo_ui and FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    else:

        @app.get("/", include_in_schema=False)
        async def api_root() -> dict[str, str]:
            return {
                "service": "AI Learning Platform",
                "mode": "api-only",
                "docs": "/docs",
                "health": "/api/health",
            }

    return app


app = create_app()


def main() -> None:
    settings = load_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        log_level="debug" if settings.app.debug else "info",
    )


if __name__ == "__main__":
    main()
