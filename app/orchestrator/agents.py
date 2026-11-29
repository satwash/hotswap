from __future__ import annotations

import zlib
from collections.abc import Mapping
from dataclasses import dataclass

from app.flags.definitions import (
    DEFAULT_MODELS, FALLBACK_ID, FLAG_KEY_BY_AGENT, MODEL_TOGGLE_KEYS, PROVIDER_LABELS, parse_models, route_for, usable_models,
)


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    role: str
    priority: int
    provider: str
    enabled: bool = True
    flag_key: str | None = None

    @property
    def provider_label(self) -> str:
        return PROVIDER_LABELS.get(self.provider, self.provider)

    @property
    def label(self) -> str:
        return f"{self.name} ({self.provider_label}, {self.role})"


@dataclass(frozen=True)
class ResolvedModels:
    models: tuple[ModelSpec, ...]
    problems: tuple[str, ...]
    defaulted: bool
    off: tuple[ModelSpec, ...] = ()

    @property
    def listed(self) -> tuple[ModelSpec, ...]:
        return tuple(sorted((*self.models, *self.off), key=lambda m: m.priority))


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    specialty: str
    description: str
    keywords: tuple[str, ...]
    examples: tuple[str, ...]
    answer_template: str

    @property
    def flag_key(self) -> str:
        return FLAG_KEY_BY_AGENT[self.id]

    @property
    def system_prompt(self) -> str:
        if self.id == FALLBACK_ID:
            return (
                "You are the orchestrator of a multi-agent assistant. No specialist agent could take this request, "
                "so answer it yourself. You have no tools or live data. Answer concisely, in at most four sentences."
            )
        return (
            f"You are the {self.name}, a specialist in a multi-agent assistant. {self.description} "
            "You have no tools or live data. Answer simply, for a curious non-expert, in at most four sentences."
        )

    def resolve(self, value: str | None, flags: Mapping[str, bool] | None = None) -> ResolvedModels:
        names = parse_models(value)
        defaulted = not names
        if defaulted:
            names = list(DEFAULT_MODELS[self.id])
        usable, problems = usable_models(names)
        on: list[tuple[int, str, str | None]] = []
        off: list[ModelSpec] = []
        for i, name in enumerate(usable):
            key = MODEL_TOGGLE_KEYS.get((self.id, name))
            if flags is None or key is None or bool(flags.get(key, True)):
                on.append((i, name, key))
            else:
                off.append(self._spec(i, name, "off", False, key))
        models = tuple(self._spec(i, name, "primary" if n == 0 else "standby", True, key) for n, (i, name, key) in enumerate(on))
        return ResolvedModels(models=models, problems=tuple(problems), defaulted=defaulted, off=tuple(off))

    def _spec(self, index: int, name: str, role: str, enabled: bool, key: str | None) -> ModelSpec:
        return ModelSpec(
            id=f"{self.id}:{name}", name=name, role=role, priority=index + 1,
            provider=(route_for(name) or ("", ""))[0], enabled=enabled, flag_key=key,
        )


AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec(
        id="a",
        name="Physics agent",
        specialty="Mechanics, energy & waves",
        description="Answers physics questions: motion, forces, energy, waves, electricity, light and gravity.",
        keywords=(
            "physics", "force", "motion", "velocity", "speed", "acceleration", "gravity", "momentum", "newton", "wave", "light",
            "electric", "voltage", "magnet", "friction", "orbit", "quantum", "relativity", "thermodynamic", "kinetic",
            "projectile", "pendulum", "lens", "sound",
        ),
        examples=("How does gravity make a thrown ball slow down and fall back?", "What is the difference between speed and velocity?"),
        answer_template="From the physics notes: here is how physics explains \"{q}\".",
    ),
    AgentSpec(
        id="b",
        name="Chemistry agent",
        specialty="Reactions, elements & bonds",
        description="Answers chemistry questions: elements, atoms, bonds, reactions, acids and bases, and the periodic table.",
        keywords=(
            "chemistry", "chemical", "reaction", "element", "compound", "molecule", "atom", "periodic table", "acid", "alkali",
            "bond", "ionic", "covalent", "oxidation", "catalyst", "solvent", "isotope", "titration", "valence", "polymer",
            "organic", "salt",
        ),
        examples=("What happens in a chemical reaction when an acid meets a base?", "What is the difference between an ionic and a covalent bond?"),
        answer_template="From the chemistry notes: here is how chemistry explains \"{q}\".",
    ),
)

FALLBACK = AgentSpec(
    id=FALLBACK_ID,
    name="Orchestrator",
    specialty="General fallback",
    description="Answers a request itself when no specialist agent can serve it.",
    keywords=(),
    examples=(),
    answer_template="",
)

WITH_FLAGS: tuple[AgentSpec, ...] = (*AGENTS, FALLBACK)

AGENT_BY_ID: dict[str, AgentSpec] = {a.id: a for a in WITH_FLAGS}

MODEL_BASE_MS: dict[str, int] = {
    "claude-sonnet-4-6": 520,
    "gpt-5.5": 430,
    "gpt-5.6-sol": 690,
    "grok-4.5": 460,
}
DEFAULT_MODEL_MS = 500


def simulate_answer(agent: AgentSpec, model: ModelSpec, query: str, request_id: str) -> tuple[str, int]:
    jitter = zlib.crc32(f"{request_id}|{model.id}".encode()) % 120
    text = f"{agent.answer_template.format(q=query)} [answered by {model.name}, simulated]"
    return text, MODEL_BASE_MS.get(model.name, DEFAULT_MODEL_MS) + jitter