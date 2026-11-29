from __future__ import annotations

from app.flags.definitions import DEFAULT_MODELS, EXPERIMENT_AGENT_ID, FLAG_DEFINITIONS, FLAG_KEY_BY_AGENT, MODEL_FAMILIES, MODEL_TOGGLE_KEYS, TOGGLE_DEMO_AGENT_ID
from app.orchestrator.agents import AGENT_BY_ID


def render_setup_guide() -> str:
    prefixes = ", ".join(f"`{p}`" for p, _, _ in MODEL_FAMILIES)
    toggle, experiment = FLAG_KEY_BY_AGENT[TOGGLE_DEMO_AGENT_ID], FLAG_KEY_BY_AGENT[EXPERIMENT_AGENT_ID]
    toggle_models = ",".join(DEFAULT_MODELS[TOGGLE_DEMO_AGENT_ID])
    toggle_first_model_key = MODEL_TOGGLE_KEYS[(TOGGLE_DEMO_AGENT_ID, DEFAULT_MODELS[TOGGLE_DEMO_AGENT_ID][0])]
    experiment_models = ",".join(DEFAULT_MODELS[EXPERIMENT_AGENT_ID])
    experiment_variant = ",".join(reversed(DEFAULT_MODELS[EXPERIMENT_AGENT_ID]))
    out = [
        "# Flagsmith setup for the Orchestrator POC",
        "",
        "Generated from `app/flags/definitions.py`. Create these in the Flagsmith dashboard, then run `python scripts/flags.py check`.",
        "",
        "## 1. Project and environment",
        "",
        "- Create a project (any name) and an environment (for example `Development`).",
        "- From Environment settings -> SDK Keys, copy an **environment key**. Keep it out of source control.",
        "- Run the app with `FLAGSMITH_MODE=server FLAGSMITH_ENV_KEY=<key> FLAGSMITH_API_URL=<your server>/api/v1/`.",
        "",
        "## 2. Features",
        "",
        "Create ONE feature per agent (a standard feature that also has a text value, i.e. a remote-config value). Names must match exactly.",
        "",
        "- **Enabled** means the agent may serve traffic; disabled means the orchestrator will not route to it.",
        "- **Value** is the agent's models, comma separated, in priority order. The agent uses the first one; the rest are its",
        "  standby. A new model is a change of this value, and a retired model is removed from it, so no flag is created or left",
        f"  behind per model. A model id starts with its provider's prefix ({prefixes}). An agent's models must come from different",
        "  providers; a second model from the same provider is ignored and reported. An empty value means the defaults below.",
        "- **Model switches (Chemistry agent only):** each of its default models also has an on/off feature of its own. The agent uses the",
        "  first model in its value whose switch is ON, so switching one off in the Flagsmith UI moves the agent to its next model. Create",
        "  them as plain enabled features with no value. A model in the value that has no switch is always on.",
        "",
        "| Feature | What it controls | Create as | Value (models) | Tags |",
        "| --- | --- | --- | --- | --- |",
    ]
    for d in FLAG_DEFINITIONS:
        agent = AGENT_BY_ID[d.agent_id]
        what = f"{agent.name} ({agent.specialty})" if d.kind == "agent" else f"{agent.name} may use {d.model}"
        value = f"`{d.default_value}`" if d.kind == "agent" else "(none)"
        out.append(f"| `{d.key}` | {what} | {'enabled' if d.default_enabled else 'disabled'} | {value} | {', '.join(d.tags)} |")
    out += ["", "## 3. What each flag does", ""]
    for d in FLAG_DEFINITIONS:
        out.append(f"- `{d.key}`: {d.description}")
    out += [
        "",
        "## 4. If Flagsmith is unreachable or a flag is missing",
        "",
        "The app keeps serving the last flags it successfully read (marked stale). If it never reached Flagsmith, every agent is",
        "treated as OFF, so the orchestrator answers on its own (safe degraded mode). A flag that Flagsmith does not return gets its",
        "safe default (OFF). The page shows a red `degraded` marker whenever this happens.",
        "",
        "## 5. Check it, and keep it clean",
        "",
        "```",
        "python scripts/flags.py check   # are the flags there, and is every model list usable?",
        "python scripts/flags.py audit   # which flags are left over (or missing), and which models are in use?",
        "```",
        "",
        "Toggle a flag or edit a value in the dashboard and the next request reflects it (within `FLAGSMITH_CACHE_SECONDS`, default 1).",
        "",
        "To keep flags from piling up: give each flag an owner and an expiry (tags or the description), turn on Flagsmith's stale-flag",
        "detection in the project settings (it tags flags nobody has changed for a set number of days), and run `audit` after any",
        "change of layout. Anything it lists as leftover can be deleted in the dashboard.",
        "",
        "## 6. The demo: one flag for each job",
        "",
        f"- **Live toggle demo: `{toggle}`.** Leave it a plain feature (not multivariate) with its value. In the Flagsmith UI, switch it off and",
        f"  on to take the {AGENT_BY_ID[TOGGLE_DEMO_AGENT_ID].name} out of and back into service; switch one of its model features off (for",
        f"  example `{toggle_first_model_key}`) to move it to its next model; or edit its value (`{toggle_models}`) to change the models.",
        "  The app follows within about a second.",
        f"- **Experiment: `{experiment}`.** Make it multivariate: its own value is the control (`{experiment_models}`); add one variant option",
        f"  whose value is `{experiment_variant}` (the same models, the other way round), and split the traffic 50/50. Create the metrics",
        "  and the experiment on this feature, set it Running, then run `python scripts/experiment_traffic.py --simulate --users 150`.",
        "- **Why two flags:** only one experiment can run per feature, and a multivariate feature answers the app's plain flag read with its",
        "  control value, so the app would not show the per-user variants. Keeping the live toggle on its own flag keeps it predictable.",
        "- When the experiment has a winner, set that flag's value to the winning model list: the app switches with no code change.",
    ]
    return "\n".join(out)