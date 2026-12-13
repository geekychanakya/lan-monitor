from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, Field

ENV_OVERRIDES: dict[str, tuple[str, ...]] = {
    "LAN_MONITOR_DRIVER": ("driver",),
    "LAN_MONITOR_ROUTER_HOST": ("router", "host"),
    "LAN_MONITOR_ROUTER_USERNAME": ("router", "username"),
    "LAN_MONITOR_ROUTER_PASSWORD": ("router", "password"),
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _dotenv_map(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for key, value in dotenv_values(path).items():
        if key and value is not None and value != "":
            values[key] = value
    return values


def _resolve_env(
    env: Mapping[str, str] | None, dotenv_path: Path | None
) -> Mapping[str, str]:
    """Merge `.env` under process env. Explicit `env=` skips both for tests."""
    if env is not None:
        return env
    candidate = dotenv_path if dotenv_path is not None else _repo_root() / ".env"
    merged = _dotenv_map(candidate)
    merged.update(os.environ)
    return merged


class RouterConfig(BaseModel):
    host: str = "192.168.1.1"
    username: str = "admin"
    password: str = ""


class LocalScanConfig(BaseModel):
    subnet_hint: str = "auto"
    enable_mdns: bool = True
    enable_sweep: bool = False


class WanProbeConfig(BaseModel):
    enabled: bool = True
    target: str = "1.1.1.1"
    interval_seconds: float = 10.0


class AppConfig(BaseModel):
    driver: str = "mock"
    poll_interval_seconds: float = 5.0
    router: RouterConfig = Field(default_factory=RouterConfig)
    local_scan: LocalScanConfig = Field(default_factory=LocalScanConfig)
    wan_probe: WanProbeConfig = Field(default_factory=WanProbeConfig)


def _default_config_paths() -> list[Path]:
    root = _repo_root()
    return [root / "config.yaml", Path.cwd() / "config.yaml"]


def load_config(
    path: Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
    dotenv_path: Path | None = None,
) -> AppConfig:
    """YAML holds local preferences; LAN_MONITOR_* env (and `.env`) win over it.

    Precedence: process environment → `.env` → config.yaml → defaults.
    Pass `env={...}` in tests to skip the live process environment and `.env`.
    """
    resolved = _resolve_env(env, dotenv_path)
    candidates = [path] if path is not None else _default_config_paths()
    raw: dict[str, Any] = {}
    for candidate in candidates:
        if candidate is not None and candidate.is_file():
            raw = _read_yaml(candidate)
            break
    for name, (*parents, leaf) in ENV_OVERRIDES.items():
        value = resolved.get(name)
        if value:
            section = raw
            for key in parents:
                section[key] = section.get(key) or {}
                section = section[key]
            section[leaf] = value
    return AppConfig.model_validate(raw)


def save_router_login(path: Path, *, driver: str, router: RouterConfig) -> None:
    data: dict[str, Any] = _read_yaml(path) if path.is_file() else {}
    data["driver"] = driver
    data["router"] = router.model_dump()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(data, handle, default_flow_style=False, sort_keys=False)


def clear_router_password(path: Path) -> None:
    if not path.is_file():
        return
    data = _read_yaml(path)
    router = data.get("router")
    if not isinstance(router, dict) or not router.get("password"):
        return
    router["password"] = ""
    with path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(data, handle, default_flow_style=False, sort_keys=False)


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config root must be a mapping: {path}")
    return data
