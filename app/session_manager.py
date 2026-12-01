"""In-memory, isolated sessions with bounded history."""
from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Any

from app.config_loader import SessionsSection


@dataclass
class Session:
    id: str
    module_id: str
    item_id: str | None
    solved: bool = False
    history: list[dict[str, str]] = field(default_factory=list)  # {"role","content"}
    last_evaluation: dict[str, Any] | None = None
    attempts: int = 0
    busy: bool = False  # guards against concurrent turns on one session
    speaking_state: dict[str, Any] | None = None
    ai_provider: str = "ollama"
    custom_item: dict[str, Any] | None = None
    custom_reference: dict[str, Any] | None = None


class SessionManager:
    def __init__(self, cfg: SessionsSection) -> None:
        self._cfg = cfg
        self._sessions: dict[str, Session] = {}

    def create(
        self,
        module_id: str,
        item_id: str | None,
        solved: bool = False,
        speaking_state: dict[str, Any] | None = None,
        ai_provider: str = "ollama",
        custom_item: dict[str, Any] | None = None,
        custom_reference: dict[str, Any] | None = None,
    ) -> Session:
        while len(self._sessions) >= self._cfg.max_sessions:
            self._sessions.pop(next(iter(self._sessions)))  # evict oldest
        sid = secrets.token_urlsafe(16)
        session = Session(
            id=sid,
            module_id=module_id,
            item_id=item_id,
            solved=solved,
            speaking_state=speaking_state,
            ai_provider=ai_provider,
            custom_item=custom_item,
            custom_reference=custom_reference,
        )
        self._sessions[sid] = session
        return session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def delete(self, session_id: str) -> bool:
        return self._sessions.pop(session_id, None) is not None

    def clear(self, session: Session) -> None:
        """Clear the conversation; keep module, item and solved flag."""
        session.history.clear()
        session.last_evaluation = None
        session.attempts = 0
        if session.speaking_state is not None:
            session.speaking_state["sentence_index"] = 0
            session.speaking_state["completed_sentences"] = []
            session.speaking_state["completed"] = False
            session.speaking_state["turn_count"] = 0
            session.speaking_state["last_repeat_feedback"] = None
            session.speaking_state["last_assessment"] = None

    def append(self, session: Session, role: str, content: str) -> None:
        session.history.append({"role": role, "content": content})
        # Store at most 2x the limit so the UI can still show recent context.
        cap = max(self._cfg.history_limit * 2, 2)
        if len(session.history) > cap:
            del session.history[: len(session.history) - cap]

    def recent(self, session: Session) -> list[dict[str, str]]:
        """History window sent to the model."""
        limit = self._cfg.history_limit
        return [dict(m) for m in session.history[-limit:]] if limit else []
