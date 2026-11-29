from __future__ import annotations

from dataclasses import dataclass

from app.flags.audit import model_states
from app.flags.client import FlagsmithClient
from app.flags.definitions import FLAG_DEFINITIONS
from app.orchestrator.agents import AGENT_BY_ID, AGENTS, FALLBACK


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str


def run_checks(client: FlagsmithClient) -> list[Check]:
    snap = client.snapshot()
    results: list[Check] = []
    if snap.source == "safe-defaults" or snap.source.endswith("(stale)"):
        results.append(Check("Flagsmith reachable", "FAIL", f"{snap.error} (the app would use stale or safe flags)"))
    else:
        results.append(Check("Flagsmith reachable", "PASS", f"source: {snap.source}"))

    for d in FLAG_DEFINITIONS:
        agent = AGENT_BY_ID[d.agent_id]
        shape = "a feature with a text value" if d.kind == "agent" else "a standard feature"
        what = agent.name if d.kind == "agent" else f"{agent.name} may use {d.model}"
        if d.key in snap.missing:
            results.append(Check(f"feature {d.key}", "FAIL", f"missing in Flagsmith: create {shape}, {'enabled' if d.default_enabled else 'disabled'}"))
        elif snap.flags[d.key]:
            results.append(Check(f"feature {d.key}", "PASS", f"{what}" if d.kind == "model" else f"{agent.name} is ON"))
        else:
            results.append(Check(f"feature {d.key}", "WARN", f"{what}: switched OFF in this environment (intended?)" if d.kind == "model" else f"{agent.name} is OFF in this environment (intended?)"))

    for agent, resolved in model_states(snap):
        if resolved.defaulted:
            results.append(Check(f"models {agent.id}", "WARN", f"{agent.flag_key} has no value: using the defaults. Set its value to the models you want, comma separated"))
        for problem in resolved.problems:
            results.append(Check(f"models {agent.id}", "WARN", problem))
        if resolved.models:
            listed = ", ".join(m.label for m in resolved.models)
            if resolved.off:
                listed += f"; switched off: {', '.join(m.name for m in resolved.off)}"
            results.append(Check(f"models {agent.id}", "PASS", listed))
        elif snap.flags[agent.flag_key]:
            effect = "It will reply with a fixed message" if agent is FALLBACK else "It will be skipped"
            why = "every one of its models is switched off" if resolved.off else "its flag value lists no usable model"
            results.append(Check(f"agent {agent.id}", "WARN", f"{agent.name} is ON but {why}: {effect}"))
    if snap.orphans:
        results.append(Check("leftover flags", "WARN", f"{len(snap.orphans)} flag(s) this app no longer uses ({', '.join(snap.orphans)}): run 'python scripts/flags.py audit'"))
    if not any(snap.flags[a.flag_key] for a in AGENTS):
        results.append(Check("posture", "WARN", "every agent is OFF: the orchestrator answers everything itself"))
    return results


def format_checks(results: list[Check]) -> str:
    width = max(len(r.name) for r in results)
    lines = [f"  {r.status:<6}  {r.name:<{width}}  {r.detail}" for r in results]
    ok = not any(r.status == "FAIL" for r in results)
    lines += ["", "Result: OK (no failures)" if ok else "Result: FAILED (fix the FAIL lines above)"]
    return "\n".join(lines)
