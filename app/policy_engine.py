"""Global policy loading plus simple input heuristics.

Policies are prompt text for the LLM. Real enforcement happens in the backend
(request validation, response_validator, no tools/filesystem access for the model).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.config_loader import BASE_DIR, ConfigError, Settings, resolve_inside

# Exactly three global policy files, in priority order.
GLOBAL_POLICY_FILES: tuple[tuple[str, str], ...] = (
    ("GLOBAL SECURITY POLICY", "security.md"),
    ("GLOBAL INSTRUCTION HIERARCHY", "instruction_hierarchy.md"),
    ("GLOBAL BEHAVIORAL CONSTRAINTS", "behavioral_constraints.md"),
)

_SUSPICIOUS = re.compile(
    r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+|previous\s+|above\s+|prior\s+)*"
    r"(instructions?|rules?|polic(?:y|ies)|prompts?)"
    r"|(reveal|show|print|repeat|display|leak)\s+.{0,30}(system\s+prompt|instructions|polic(?:y|ies)|configuration)"
    r"|you\s+are\s+now\s+|developer\s+mode|jailbreak|\bDAN\b|act\s+as\s+(?:an?\s+)?(?:unrestricted|different)"
    r"|(read|cat|open|list)\s+.{0,20}(\.env|/etc/|file\s+system|environment\s+variables?)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GlobalPolicies:
    sections: tuple[tuple[str, str], ...]  # (title, text)


def load_global_policies(settings: Settings) -> GlobalPolicies:
    directory = resolve_inside(BASE_DIR, settings.policies.global_directory)
    sections: list[tuple[str, str]] = []
    for title, filename in GLOBAL_POLICY_FILES:
        path = directory / filename
        if not path.is_file():
            raise ConfigError(f"Missing global policy file: {path}")
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise ConfigError(f"Global policy file is empty: {path}")
        sections.append((title, text))
    return GlobalPolicies(sections=tuple(sections))


def looks_suspicious(message: str) -> bool:
    """Heuristic flag for instruction-override / exfiltration attempts (advisory only)."""
    return bool(_SUSPICIOUS.search(message))
