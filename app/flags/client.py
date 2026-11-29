from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any

import requests

from app.config import FlagsmithSettings
from app.flags.definitions import ALL_FLAG_KEYS, FLAG_DEFINITIONS, FLAG_PREFIX, SAFE_FLAGS
from app.flags.offline import OfflineStore, states_from_document, value_text


@dataclass(frozen=True)
class Snapshot:
    flags: dict[str, bool]
    values: dict[str, str]
    source: str
    degraded: bool
    missing: tuple[str, ...]
    orphans: tuple[str, ...]
    error: str | None
    fetched_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class FlagsmithError(RuntimeError):
    pass


class FlagsmithClient:
    def __init__(self, settings: FlagsmithSettings, *, session: requests.Session | None = None) -> None:
        self._s = settings
        self._lock = threading.Lock()
        self._last_good: Snapshot | None = None
        self._cache: tuple[float, Snapshot] | None = None
        self._store: OfflineStore | None = None
        self._session: requests.Session | None = None
        self._stand_in = False
        if settings.mode == "offline":
            self._store = OfflineStore(settings.environment_document)
        else:
            self._session = session or requests.Session()
            if not settings.allow_remote:
                self._session.trust_env = False

    def snapshot(self) -> Snapshot:
        if self._store is not None:
            return self._from_states(states_from_document(self._store.document()), "flagsmith:offline-file")
        return self._server_snapshot()

    def _server_snapshot(self) -> Snapshot:
        with self._lock:
            now = time.monotonic()
            if self._cache and now < self._cache[0]:
                return self._cache[1]
            try:
                returned = self._fetch()
                snap = self._from_states(returned, self._server_source())
                self._last_good = snap if not snap.degraded else self._last_good or snap
            except Exception as exc:
                snap = self._fallback(str(exc))
            self._cache = (now + self._s.cache_seconds, snap)
            return snap

    def _server_source(self) -> str:
        return "local-flag-console" if self._stand_in else "flagsmith:server"

    def _fetch(self) -> dict[str, tuple[bool, str]]:
        assert self._session is not None
        resp = self._session.get(
            f"{self._s.api_url}flags/",
            headers={"X-Environment-Key": self._s.env_key, "Accept": "application/json"},
            timeout=self._s.timeout_seconds,
        )
        self._stand_in = bool(resp.headers.get("X-Stand-In-Server"))
        if resp.status_code != 200:
            raise FlagsmithError(f"Flagsmith answered HTTP {resp.status_code}")
        data: Any = resp.json()
        if not isinstance(data, list):
            raise FlagsmithError("unexpected response: expected a list of flags")
        return {
            item["feature"]["name"]: (bool(item.get("enabled")), value_text(item.get("feature_state_value")))
            for item in data
            if isinstance(item, dict) and isinstance(item.get("feature"), dict) and "name" in item["feature"]
        }

    def _fallback(self, error: str) -> Snapshot:
        if self._last_good is not None:
            return replace(self._last_good, source=f"{self._server_source()} (stale)", degraded=True, error=error)
        return Snapshot(
            flags=dict(SAFE_FLAGS),
            values={d.key: "" for d in FLAG_DEFINITIONS},
            source="safe-defaults",
            degraded=True,
            missing=tuple(d.key for d in FLAG_DEFINITIONS),
            orphans=(),
            error=error,
            fetched_at=_now(),
        )

    def _from_states(self, returned: dict[str, tuple[bool, str]], source: str) -> Snapshot:
        got = {d.key: returned.get(d.key, (d.safe_enabled, "")) for d in FLAG_DEFINITIONS}
        missing = tuple(d.key for d in FLAG_DEFINITIONS if d.key not in returned)
        return Snapshot(
            flags={k: state[0] for k, state in got.items()},
            values={k: state[1] for k, state in got.items()},
            source=source,
            degraded=bool(missing),
            missing=missing,
            orphans=tuple(k for k in returned if k.startswith(FLAG_PREFIX) and k not in ALL_FLAG_KEYS),
            error=f"missing in Flagsmith: {', '.join(missing)}" if missing else None,
            fetched_at=_now(),
        )

    def health(self) -> dict[str, Any]:
        snap = self.snapshot()
        info: dict[str, Any] = {
            "mode": self._s.mode,
            "source": snap.source,
            "degraded": snap.degraded,
            "healthy": not snap.degraded,
            "error": snap.error,
            "dashboardUrl": self._s.dashboard_url or None,
            "standIn": self._stand_in,
        }
        if self._store is not None:
            offline = self._store.health()
            info["healthy"] = info["healthy"] and offline["healthy"]
            info["error"] = info["error"] or offline["error"]
            info["reloadedAt"] = offline["reloadedAt"]
        return info
