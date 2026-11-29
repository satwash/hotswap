from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent


def _is_loopback_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").strip("[]")
    except ValueError:
        return False
    return host == "localhost" or host == "::1" or host.startswith("127.")


@dataclass(frozen=True)
class FlagsmithSettings:
    mode: str
    environment_document: Path
    api_url: str
    env_key: str
    allow_remote: bool
    timeout_seconds: float
    cache_seconds: float
    dashboard_url: str


@dataclass(frozen=True)
class LLMSettings:
    mode: str
    timeout_seconds: float
    max_tokens: int


@dataclass(frozen=True)
class Settings:
    flagsmith: FlagsmithSettings
    llm: LLMSettings
    data_dir: Path
    audit_path: Path
    host: str
    port: int


def read_dotenv(path: Path) -> dict[str, str]:
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if value:
            values[key] = value
    return values


def load_dotenv(path: Path | None = None) -> list[str]:
    loaded = []
    for key, value in read_dotenv(path or ROOT / ".env").items():
        if key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded


def load_settings(env: Mapping[str, str] | None = None, *, dotenv_path: Path | None = None, **overrides: object) -> Settings:
    if env is None:
        load_dotenv(dotenv_path)
    e = os.environ if env is None else env
    mode = str(overrides.get("mode", e.get("FLAGSMITH_MODE", "offline")))
    api_url = str(overrides.get("api_url", e.get("FLAGSMITH_API_URL", "http://localhost:8000/api/v1/")))
    if not api_url.endswith("/"):
        api_url += "/"
    dashboard = str(overrides.get("dashboard_url", e.get("FLAGSMITH_DASHBOARD_URL", "")))
    if mode == "server" and not dashboard:
        dashboard = api_url.removesuffix("api/v1/")
    data_dir = Path(str(overrides.get("data_dir", e.get("POC_DATA_DIR", ROOT / "data"))))
    fs = FlagsmithSettings(
        mode=mode,
        environment_document=Path(
            str(overrides.get("environment_document", e.get("FLAGSMITH_ENV_DOC", ROOT / "config" / "environment.json")))
        ),
        api_url=api_url,
        env_key=str(overrides.get("env_key", e.get("FLAGSMITH_ENV_KEY", ""))),
        allow_remote=bool(overrides.get("allow_remote", e.get("FLAGSMITH_ALLOW_REMOTE", "") == "true")),
        timeout_seconds=float(overrides.get("timeout_seconds", e.get("FLAGSMITH_TIMEOUT_SECONDS", 2))),
        cache_seconds=float(overrides.get("cache_seconds", e.get("FLAGSMITH_CACHE_SECONDS", 1))),
        dashboard_url=dashboard,
    )
    llm = LLMSettings(
        mode=str(overrides.get("llm_mode", e.get("LLM_MODE", "simulated"))),
        timeout_seconds=float(overrides.get("llm_timeout_seconds", e.get("LLM_TIMEOUT_SECONDS", 60))),
        max_tokens=int(overrides.get("llm_max_tokens", e.get("LLM_MAX_TOKENS", 1024))),
    )
    settings = Settings(
        flagsmith=fs,
        llm=llm,
        data_dir=data_dir,
        audit_path=Path(str(overrides.get("audit_path", data_dir / "audit.jsonl"))),
        host="127.0.0.1",
        port=int(overrides.get("port", e.get("PORT", 8765))),
    )
    _validate(settings)
    return settings


def _validate(s: Settings) -> None:
    llm = s.llm
    if llm.mode not in ("live", "simulated"):
        raise ValueError(f"LLM_MODE must be 'live' or 'simulated', got '{llm.mode}'")
    if not (llm.timeout_seconds > 0 and llm.max_tokens > 0):
        raise ValueError("LLM_TIMEOUT_SECONDS and LLM_MAX_TOKENS must be positive")
    fs = s.flagsmith
    if fs.mode not in ("offline", "server"):
        raise ValueError(f"FLAGSMITH_MODE must be 'offline' or 'server', got '{fs.mode}'")
    if fs.mode == "server":
        if not fs.env_key:
            raise ValueError("FLAGSMITH_ENV_KEY is required in server mode")
        if not fs.allow_remote and not _is_loopback_url(fs.api_url):
            raise ValueError(
                f"Refusing non-loopback Flagsmith URL '{fs.api_url}'. Set FLAGSMITH_ALLOW_REMOTE=true to allow it."
            )
    if not (fs.timeout_seconds > 0):
        raise ValueError("FLAGSMITH_TIMEOUT_SECONDS must be positive")