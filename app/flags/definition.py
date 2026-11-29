from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

DEFAULT_MODELS: dict[str, tuple[str, ...]] = {
    "a": ("claude-sonnet-4-6", "gpt-5.5"),
    "b": ("gpt-5.6-sol", "grok-4.5"),
    "orchestrator": ("gpt-5.5",),
}
FALLBACK_ID = "orchestrator"

TOGGLE_DEMO_AGENT_ID = "b"
EXPERIMENT_AGENT_ID = "a"

MODEL_FAMILIES: tuple[tuple[str, str, str], ...] = (
    ("claude-", "anthropic", "messages"),
    ("gpt-", "openai", "completions"),
    ("grok-", "xai", "completions"),
)

PROVIDER_LABELS = {"openai": "OpenAI", "xai": "xAI", "anthropic": "Anthropic"}
AGENT_LABELS = {"a": "Physics agent", "b": "Chemistry agent", FALLBACK_ID: "Orchestrator"}
FLAG_SLUG = {"a": "physics", "b": "chemistry"}
AGENT_ID_BY_SLUG = {slug: agent_id for agent_id, slug in FLAG_SLUG.items()}
TOGGLED_AGENTS = ("b",)

FLAG_PREFIX = "agent-"


def model_slug(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")


def flag_key_for(agent_id: str) -> str:
    return agent_id if agent_id == FALLBACK_ID else f"{FLAG_PREFIX}{FLAG_SLUG[agent_id]}"


def route_for(model: str) -> tuple[str, str] | None:
    for prefix, provider, api in MODEL_FAMILIES:
        if model.startswith(prefix) and len(model) > len(prefix):
            return provider, api
    return None


def parse_models(value: str | None) -> list[str]:
    text = (value or "").strip()
    try:
        loaded = json.loads(text) if text.startswith("[") else None
    except ValueError:
        loaded = None
    items = [x for x in loaded if isinstance(x, str)] if isinstance(loaded, list) else re.split(r"[,\s]+", text)
    return list(dict.fromkeys(n for n in (i.strip() for i in items) if n))


def usable_models(names: Iterable[str]) -> tuple[list[str], list[str]]:
    keep, problems, used = [], [], {}
    for name in names:
        route = route_for(name)
        if route is None:
            prefixes = ", ".join(p for p, _, _ in MODEL_FAMILIES)
            problems.append(f"'{name}' ignored: no provider route (model ids start with {prefixes})")
        elif route[0] in used:
            problems.append(
                f"'{name}' ignored: the agent already uses {PROVIDER_LABELS[route[0]]} ({used[route[0]]}); "
                "an agent's models must come from different providers"
            )
        else:
            used[route[0]] = name
            keep.append(name)
    return keep, problems


@dataclass(frozen=True)
class FlagDefinition:
    key: str
    agent_id: str
    description: str
    tags: tuple[str, ...]
    default_enabled: bool
    safe_enabled: bool
    default_value: str
    kind: str = "agent"
    model: str | None = None


def _build() -> tuple[FlagDefinition, ...]:
    agents = tuple(
        FlagDefinition(
            key=flag_key_for(agent_id),
            agent_id=agent_id,
            description=(
                "Lets the orchestrator answer with an LLM when no agent can serve. Disable and it replies with a fixed message."
                if agent_id == FALLBACK_ID
                else f"Lets the {AGENT_LABELS[agent_id]} serve traffic. Disable to stop routing to it."
            )
            + " Its value lists the models it uses, comma separated and in priority order: the first is used, the rest are standby.",
            tags=("orchestrator",) if agent_id == FALLBACK_ID else ("agent",),
            default_enabled=True,
            safe_enabled=False,
            default_value=",".join(models),
        )
        for agent_id, models in DEFAULT_MODELS.items()
    )
    toggles = tuple(
        FlagDefinition(
            key=f"{flag_key_for(agent_id)}-{model_slug(model)}",
            agent_id=agent_id,
            description=(
                f"Lets the {AGENT_LABELS[agent_id]} use {model} ({PROVIDER_LABELS.get((route_for(model) or ('', ''))[0], 'unknown provider')}). "
                "The agent uses the first model in its value whose switch is on, so switching this off moves the agent to its next model."
            ),
            tags=("model",),
            default_enabled=True,
            safe_enabled=True,
            default_value="",
            kind="model",
            model=model,
        )
        for agent_id in TOGGLED_AGENTS
        for model in DEFAULT_MODELS[agent_id]
    )
    return agents + toggles


FLAG_DEFINITIONS: tuple[FlagDefinition, ...] = _build()


FLAG_KEY_BY_AGENT: dict[str, str] = {d.agent_id: d.key for d in FLAG_DEFINITIONS if d.kind == "agent"}
MODEL_TOGGLE_KEYS: dict[tuple[str, str], str] = {(d.agent_id, d.model or ""): d.key for d in FLAG_DEFINITIONS if d.kind == "model"}
SAFE_FLAGS: dict[str, bool] = {d.key: d.safe_enabled for d in FLAG_DEFINITIONS}
ALL_FLAG_KEYS: frozenset[str] = frozenset(d.key for d in FLAG_DEFINITIONS)


def validate_definitions() -> None:
    keys = [d.key for d in FLAG_DEFINITIONS]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate flag keys in FLAG_DEFINITIONS")
    for d in FLAG_DEFINITIONS:
        if d.kind != "agent":
            continue
        names = parse_models(d.default_value)
        keep, problems = usable_models(names)
        if not names or problems or keep != names:
            raise ValueError(f"default models for agent '{d.agent_id}' are not usable: {'; '.join(problems) or 'none listed'}")


validate_definitions()