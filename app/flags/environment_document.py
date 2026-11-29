from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import ROOT, Settings
from app.flags.definitions import FLAG_DEFINITIONS
from app.flags.offline import validate_document, value_text, write_document


def _uuid(n: int) -> str:
    return f"00000000-0000-4000-8000-{n:012x}"


def build_environment_document(
    api_key: str = "poc-offline-environment", name: str = "orchestrator-poc"
) -> dict[str, Any]:
    feature_states = [
        {
            "feature": {"id": i + 1, "name": d.key, "type": "STANDARD"},
            "enabled": d.default_enabled,
            "django_id": 101 + i,
            "featurestate_uuid": _uuid(101 + i),
            "feature_state_value": d.default_value or None,
            "feature_segment": None,
            "multivariate_feature_state_values": [],
        }
        for i, d in enumerate(FLAG_DEFINITIONS)
    ]
    organisation = {"id": 1, "name": "poc", "feature_analytics": False, "stop_serving_flags": False, "persist_trait_data": True}
    project = {"id": 1, "name": "orchestrator", "hide_disabled_flags": False, "organisation": organisation, "segments": []}
    return {"id": 1, "api_key": api_key, "name": name, "project": project, "feature_states": feature_states, "identity_overrides": []}


def sync_environment_document(path: Path) -> list[str]:
    path = Path(path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    validate_document(doc)
    wanted = {s["feature"]["name"]: s for s in build_environment_document()["feature_states"]}
    present = {s["feature"]["name"]: s for s in doc["feature_states"]}
    added = [key for key in wanted if key not in present]
    filled = [
        key for key in wanted
        if key in present and wanted[key]["feature_state_value"] and not value_text(present[key].get("feature_state_value")).strip()
    ]
    for key in filled:
        present[key]["feature_state_value"] = wanted[key]["feature_state_value"]
    if added or filled:
        doc["feature_states"].extend(wanted[key] for key in added)
        write_document(path, doc)
    return added + filled


def ensure_environment_document(path: Path) -> tuple[str, list[str]]:
    path = Path(path)
    if not path.exists():
        doc = build_environment_document()
        path.parent.mkdir(parents=True, exist_ok=True)
        write_document(path, doc)
        return "created", [s["feature"]["name"] for s in doc["feature_states"]]
    added = sync_environment_document(path)
    return ("synced", added) if added else ("unchanged", [])


def ensure_environment_file(settings: Settings) -> None:
    doc = settings.flagsmith.environment_document
    if settings.flagsmith.mode != "offline":
        return
    shown = doc.relative_to(ROOT) if doc.is_relative_to(ROOT) else doc
    outcome, keys = ensure_environment_document(doc)
    if outcome == "created":
        print(f"created {shown} from the flag definitions")
    elif outcome == "synced":
        print(f"updated {len(keys)} flag(s) in {shown} (added, or an empty models value filled in; nothing else changed): {', '.join(keys)}")