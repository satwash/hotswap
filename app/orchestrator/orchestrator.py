from __future__ import annotations

import time
import uuid
from typing import Any

from app.orchestrator.agents import AGENTS, FALLBACK, AgentSpec, ModelSpec, ResolvedModels, simulate_answer
from app.orchestrator.router import score_query

ORCHESTRATOR_BASE_MS = 300


def route(
    query: str,
    flags: dict[str, bool],
    *,
    values: dict[str, str] | None = None,
    llm: Any = None,
    flag_source: str = "",
    degraded: bool = False,
    request_id: str | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    request_id = request_id or uuid.uuid4().hex[:12]
    values = values or {}
    scores = score_query(query)
    agent_on = {a.id: bool(flags.get(a.flag_key, False)) for a in AGENTS}
    resolved: dict[str, ResolvedModels] = {a.id: a.resolve(values.get(a.flag_key), flags) for a in AGENTS}
    by_id = sorted(scores, key=lambda s: s.agent_id)

    steps: list[dict[str, Any]] = [
        {"type": "received", "label": "Request received by the orchestrator"},
        {"type": "scored", "label": "Scored agents: " + ", ".join(f"{s.agent.name.split()[0]}={s.score}" for s in by_id)},
    ]

    skipped: list[dict[str, Any]] = []
    chosen: AgentSpec | None = None
    model: ModelSpec | None = None
    for s in scores:
        if s.score == 0:
            break
        agent = s.agent
        if not agent_on[agent.id]:
            skipped.append({"agent": agent.id, "score": s.score, "flag": agent.flag_key, "reason": "agent-flag-off"})
            steps.append({"type": "skipped", "agent": agent.id, "label": f"{agent.name} matched (score {s.score}) but its flag ({agent.flag_key}) is OFF: skipped"})
            continue
        if not resolved[agent.id].models:
            switched_off = bool(resolved[agent.id].off)
            skipped.append({"agent": agent.id, "score": s.score, "flag": agent.flag_key, "reason": "no-enabled-model" if switched_off else "no-usable-model"})
            why = "every one of its models is switched off" if switched_off else "its flag value lists no usable model"
            steps.append({"type": "skipped", "agent": agent.id, "label": f"{agent.name} matched (score {s.score}) but {why}: skipped"})
            continue
        chosen, model = agent, resolved[agent.id].models[0]
        break

    fallback: str | None = None
    call: dict[str, Any] | None = None
    error: str | None = None
    if chosen is not None and model is not None:
        handled_by = chosen.id
        steps.append({"type": "dispatched", "agent": chosen.id, "label": f"Dispatched to {chosen.name} ({chosen.specialty})"})
        for problem in resolved[chosen.id].problems:
            steps.append({"type": "model_ignored", "agent": chosen.id, "label": f"{chosen.name}: {problem}"})
        passed_over = [m for m in resolved[chosen.id].off if m.priority < model.priority]
        for m in passed_over:
            steps.append({"type": "model_skipped", "agent": chosen.id, "model": m.id, "label": f"{chosen.name}: {m.name} is switched OFF (flag {m.flag_key}): skipped"})
        why = "the first model in its flag value that is switched on" if passed_over else "the first model in its flag value"
        steps.append({"type": "model_selected", "agent": chosen.id, "model": model.id, "label": f"{chosen.name} uses {model.name} ({model.role}), {why}"})
        if llm is None:
            text, latency = simulate_answer(chosen, model, query, request_id)
            steps.append({"type": "responded", "agent": chosen.id, "model": model.id, "label": f"{model.name} responded for {chosen.name}"})
        else:
            result = llm.call(model.name, [{"role": "system", "content": chosen.system_prompt}, {"role": "user", "content": query}])
            call, error, latency = result.to_trace(), result.error, result.latency_ms
            if result.ok:
                text = result.text
                steps.append({"type": "responded", "agent": chosen.id, "model": model.id, "label": f"{model.name} responded for {chosen.name}"})
            else:
                text = f"{model.name} could not answer: {result.error}"
                steps.append({"type": "failed", "agent": chosen.id, "model": model.id, "label": f"{model.name} failed for {chosen.name}: {result.error}"})
    else:
        fallback = (
            "all matching agents are unavailable (switched off by a flag, or no usable model in the flag value)" if skipped else "no specialised agent matched"
        )
        handled_by = "orchestrator"
        own = FALLBACK.resolve(values.get(FALLBACK.flag_key), flags)
        use_llm = llm is not None and bool(flags.get(FALLBACK.flag_key, False)) and bool(own.models)
        if use_llm:
            model = own.models[0]
            result = llm.call(model.name, [{"role": "system", "content": FALLBACK.system_prompt}, {"role": "user", "content": query}])
            call, error, latency = result.to_trace(), result.error, result.latency_ms
            text = result.text if result.ok else f"{model.name} could not answer: {result.error}"
            label = f"Orchestrator answers directly with {model.name}: {fallback}" + ("" if result.ok else f" (the call failed: {result.error})")
        else:
            text = f"Orchestrator{', simulated' if llm is None else ''} I handled \"{query}\" myself because {fallback}."
            latency = ORCHESTRATOR_BASE_MS
            label = f"Orchestrator answers directly: {fallback}"
        steps.append({"type": "fallback", "label": label})
        if use_llm:
            steps.extend({"type": "model_ignored", "agent": "orchestrator", "label": f"{FALLBACK.name}: {p}"} for p in own.problems)
    steps.append({"type": "replied", "label": "Reply returned to the user"})

    return {
        "requestId": request_id,
        "query": query,
        "handledBy": handled_by,
        "model": {"id": model.id, "name": model.name, "role": model.role, "provider": model.provider_label} if model else None,
        "fallback": fallback,
        "skipped": skipped,
        "scores": [{"agent": s.agent.id, "score": s.score, "matched": list(s.matched), "enabled": agent_on[s.agent.id]} for s in by_id],
        "steps": steps,
        "answer": text,
        "simulated": llm is None,
        "llm": call,
        "error": error,
        "latencyMs": latency + ORCHESTRATOR_BASE_MS // 3 if llm is None else round((time.perf_counter() - started) * 1000),
        "flagSource": flag_source,
        "degraded": degraded,
    }