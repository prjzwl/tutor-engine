"""FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import chat, modules, sessions
from app.config_loader import BASE_DIR, ConfigError, load_settings
from app.deps import AppContext
from app.llm_manager import LLMError, OllamaClient
from app.policy_engine import load_global_policies
from app.session_manager import SessionManager
from app.skill_loader import load_modules

log = logging.getLogger("app")
FRONTEND_DIR = BASE_DIR / "frontend"


def build_context() -> AppContext:
    settings = load_settings()
    return AppContext(
        settings=settings,
        modules=load_modules(),
        policies=load_global_policies(settings),
        sessions=SessionManager(settings.sessions),
        llm=OllamaClient(settings),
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
    reachable, available, detail = await ctx.llm.status()
    if available:
        log.info("Ollama reachable; configured model '%s' is available.", ctx.settings.model.name)
    else:
        log.error("LLM not ready: %s (chat requests will fail until fixed)", detail)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="AI Learning Platform", lifespan=lifespan)

    @app.exception_handler(LLMError)
    async def llm_error_handler(request: Request, exc: LLMError) -> JSONResponse:
        log.error("LLM error: %s", exc)  # internal details only in logs
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.public_message})

    app.include_router(modules.router)
    app.include_router(sessions.router)
    app.include_router(chat.router)
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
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
