"""Module registration, discovery and standard skill-file loading."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.config_loader import BASE_DIR, ConfigError, read_yaml, resolve_inside

REGISTRY_PATH = BASE_DIR / "config" / "skills.yaml"
REQUIRED_FILES = ("skill.md", "config.yaml", "examples.yaml", "policy.md")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SkillMeta(_Strict):
    id: str
    enabled: bool
    kind: Literal["tutor", "interview", "speaking"]


class SessionOpts(_Strict):
    allow_problem_switching: bool
    use_solved_flag: bool = False


class ResponseOpts(_Strict):
    concise: bool = True
    use_markdown: bool = True


class ItemsOpts(_Strict):
    content_dir: str = Field("problems", min_length=1)
    public_fields: list[str] = Field(min_length=1)
    optional_public_fields: list[str] = []
    reference_requires_solved: bool = True


class SpeakingThresholds(_Strict):
    correct: float = Field(0.90, ge=0.5, le=1.0)
    almost_correct: float = Field(0.70, ge=0.2, le=0.99)

    @model_validator(mode="after")
    def _ordered(self) -> "SpeakingThresholds":
        if self.almost_correct >= self.correct:
            raise ValueError("speaking.thresholds.almost_correct must be < speaking.thresholds.correct")
        return self


class SpeakingOpts(_Strict):
    modes: list[Literal["listen_repeat", "guided_conversation", "roleplay_assessment"]] = Field(min_length=1)
    allow_contractions: bool = True
    thresholds: SpeakingThresholds = SpeakingThresholds()
    roleplay_pass_threshold: int = Field(70, ge=0, le=100)


class ExamplesOpts(_Strict):
    max_included: int = Field(4, ge=0, le=20)


class EnforcementOpts(_Strict):
    max_code_lines_unsolved: int | None = Field(None, ge=0)


class Scoring(_Strict):
    correctness: int = Field(ge=0, le=100)
    completeness: int = Field(ge=0, le=100)
    clarity: int = Field(ge=0, le=100)


class EvalBehavior(_Strict):
    explain_missing_concepts: bool
    allow_retry: bool
    reveal_reference_answer: bool


class Evaluation(_Strict):
    threshold: int = Field(ge=0, le=100)
    scoring: Scoring
    behavior: EvalBehavior

    @model_validator(mode="after")
    def _weights_sum(self) -> "Evaluation":
        total = self.scoring.correctness + self.scoring.completeness + self.scoring.clarity
        if total != 100:
            raise ValueError(f"evaluation.scoring weights must add up to 100 (got {total})")
        return self


class ModuleConfig(_Strict):
    skill: SkillMeta
    behavior: dict[str, bool] = {}
    session: SessionOpts
    response: ResponseOpts = ResponseOpts()
    items: ItemsOpts
    examples: ExamplesOpts = ExamplesOpts()
    enforcement: EnforcementOpts = EnforcementOpts()
    evaluation: Evaluation | None = None
    speaking: SpeakingOpts | None = None

    @model_validator(mode="after")
    def _kind_rules(self) -> "ModuleConfig":
        if self.skill.kind == "interview" and self.evaluation is None:
            raise ValueError("kind 'interview' requires an 'evaluation' section")
        if self.skill.kind == "speaking" and self.speaking is None:
            raise ValueError("kind 'speaking' requires a 'speaking' section")
        return self


@dataclass
class Module:
    id: str
    name: str
    description: str
    path: Path
    skill_text: str
    policy_text: str
    config: ModuleConfig
    examples: list[dict[str, Any]]
    items: dict[str, dict[str, Any]] = field(default_factory=dict)  # ordered by id
    references: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def kind(self) -> str:
        return self.config.skill.kind

    def public_item(self, item: dict[str, Any]) -> dict[str, Any]:
        fields = list(self.config.items.public_fields) + list(self.config.items.optional_public_fields)
        return {k: item[k] for k in fields if k in item}

    def public_items(self) -> list[dict[str, Any]]:
        return [self.public_item(item) for item in self.items.values()]

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        return self.items.get(item_id)


def _read_text(path: Path) -> str:
    if not path.is_file():
        raise ConfigError(f"Required module file missing: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ConfigError(f"Module file is empty: {path}")
    return text


def _load_yaml_any(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc


def _load_examples(path: Path) -> list[dict[str, Any]]:
    data = read_yaml(path)
    examples = data.get("examples")
    if not isinstance(examples, list) or not examples:
        raise ConfigError(f"{path} must contain a non-empty 'examples' list")
    for ex in examples:
        if not isinstance(ex, dict) or not isinstance(ex.get("turns"), list) or not ex["turns"]:
            raise ConfigError(f"{path}: each example needs a non-empty 'turns' list")
    return examples


def _collect_items(problems_dir: Path, module_root: Path) -> dict[str, dict[str, Any]]:
    """Read every *.yaml under `problems_dir` (excluding `reference/`). A file holds
    one item (mapping with 'id') or a 'questions' list of items."""
    items: dict[str, dict[str, Any]] = {}
    if not problems_dir.is_dir():
        raise ConfigError(f"Required module folder missing: {problems_dir}")
    for file in sorted(problems_dir.rglob("*.yaml")):
        rel = file.relative_to(module_root)
        if "reference" in rel.parts or any(part.startswith(".") for part in rel.parts):
            continue
        resolve_inside(module_root, rel)  # symlink escape check
        data = _load_yaml_any(file)
        entries = data.get("questions") if isinstance(data, dict) and "questions" in data else [data]
        for entry in entries or []:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                raise ConfigError(f"{file}: every item must be a mapping with a string 'id'")
            if entry["id"] in items:
                raise ConfigError(f"{file}: duplicate item id '{entry['id']}'")
            items[entry["id"]] = entry
    if not items:
        raise ConfigError(f"No problems or questions found in {problems_dir}")
    return items


def _load_references(problems_dir: Path, module_root: Path) -> dict[str, dict[str, Any]]:
    refs: dict[str, dict[str, Any]] = {}
    ref_dir = problems_dir / "reference"
    if ref_dir.is_dir():
        for file in sorted(ref_dir.glob("*.yaml")):
            resolve_inside(module_root, file.relative_to(module_root))
            data = _load_yaml_any(file)
            if not isinstance(data, dict):
                raise ConfigError(f"{file} must contain a mapping")
            refs[file.stem] = data
    return refs


def _load_module(entry: dict[str, Any], skills_root: Path) -> Module:
    mid = entry["id"]
    module_root = resolve_inside(BASE_DIR, entry["path"])
    if module_root != skills_root and not module_root.is_relative_to(skills_root):
        raise ConfigError(f"Module '{mid}': path '{entry['path']}' is outside the skills directory")
    if not module_root.is_dir():
        raise ConfigError(f"Module '{mid}': folder not found: {module_root}")

    for name in REQUIRED_FILES:
        resolve_inside(module_root, name)

    raw_cfg = read_yaml(module_root / "config.yaml")
    try:
        cfg = ModuleConfig.model_validate(raw_cfg)
    except ValidationError as exc:
        raise ConfigError(f"Module '{mid}': invalid {module_root / 'config.yaml'}:\n{exc}") from exc
    if cfg.skill.id != mid:
        raise ConfigError(f"Module '{mid}': config.yaml skill.id is '{cfg.skill.id}' (must match registry id)")

    problems_dir = resolve_inside(module_root, cfg.items.content_dir)
    items = _collect_items(problems_dir, module_root)
    for item in items.values():
        missing = [f for f in cfg.items.public_fields if f not in item]
        if missing:
            raise ConfigError(f"Module '{mid}': item '{item['id']}' lacks public fields {missing}")
    refs = _load_references(problems_dir, module_root)
    if cfg.items.reference_requires_solved:
        unknown = set(refs) - set(items)
        if unknown:
            raise ConfigError(f"Module '{mid}': reference files without matching item: {sorted(unknown)}")

    return Module(
        id=mid,
        name=entry["name"],
        description=entry["description"],
        path=module_root,
        skill_text=_read_text(module_root / "skill.md"),
        policy_text=_read_text(module_root / "policy.md"),
        config=cfg,
        examples=_load_examples(module_root / "examples.yaml"),
        items=items,
        references=refs,
    )


def load_modules() -> dict[str, Module]:
    """Read config/skills.yaml and load all enabled modules (fails fast on errors)."""
    registry = read_yaml(REGISTRY_PATH)
    skills_root = resolve_inside(BASE_DIR, registry.get("skills_root", "skills"))
    entries = registry.get("modules")
    if not isinstance(entries, list) or not entries:
        raise ConfigError(f"{REGISTRY_PATH} must define a non-empty 'modules' list")

    modules: dict[str, Module] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ConfigError(f"{REGISTRY_PATH}: each module entry must be a mapping")
        missing = [k for k in ("id", "name", "description", "path", "enabled") if k not in entry]
        if missing:
            raise ConfigError(f"{REGISTRY_PATH}: module entry {entry.get('id', '?')} missing keys {missing}")
        if not isinstance(entry["enabled"], bool):
            raise ConfigError(f"{REGISTRY_PATH}: 'enabled' for '{entry['id']}' must be true or false")
        if not entry["enabled"]:
            continue
        if entry["id"] in modules:
            raise ConfigError(f"{REGISTRY_PATH}: duplicate module id '{entry['id']}'")
        modules[entry["id"]] = _load_module(entry, skills_root)
    if not modules:
        raise ConfigError("No enabled modules are registered in config/skills.yaml")
    return modules
