from __future__ import annotations

from app.config import AppConfig
from app.drivers.base import RouterDriver
from app.drivers.local_scan import LocalScanDriver
from app.drivers.mock import MockDriver
from app.drivers.unsupported import NOKIA, ZYXEL
from app.drivers.zte_f670 import ZteF670Driver


def build_driver(config: AppConfig) -> RouterDriver:
    name = config.driver.lower().strip()
    if name == "mock":
        return MockDriver()
    if name == "local_scan":
        return LocalScanDriver(
            subnet_hint=config.local_scan.subnet_hint,
            enable_mdns=config.local_scan.enable_mdns,
            enable_sweep=config.local_scan.enable_sweep,
        )
    if name in {"zte", "zte_f670", "f670"}:
        return ZteF670Driver.from_credentials(config.router)
    if name == "zyxel":
        return ZYXEL
    if name == "nokia":
        return NOKIA
    raise ValueError(f"Unknown driver: {config.driver}")


def signed_out_driver(config: AppConfig) -> RouterDriver:
    """The credential-less driver to fall back to after a router sign-out."""
    fallback = "mock" if config.driver == "mock" else "local_scan"
    return build_driver(config.model_copy(update={"driver": fallback}))
