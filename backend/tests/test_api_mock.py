from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import build_router
from app.config import AppConfig, load_config
from app.drivers import build_driver
from app.drivers.local_scan import LocalScanDriver
from app.drivers.mock import MockDriver
from app.drivers.unsupported import UnsupportedRouterDriver
from app.drivers.zte_f670 import ZteF670Driver
from app.store import DeviceStore

TV = "aa:bb:cc:dd:ee:03"


@pytest.fixture
def api(tmp_path: Path) -> Iterator[TestClient]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = DeviceStore(driver=MockDriver(), names_path=tmp_path / "names.json")
        await store.refresh()
        app.state.store = store
        app.state.config = AppConfig(driver="mock")
        app.state.config_path = tmp_path / "config.yaml"
        yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(build_router())
    with TestClient(app) as client:
        yield client


def test_read_endpoints(api: TestClient) -> None:
    assert api.get("/api/health").json() == {"ok": True, "driver": "mock", "detail": "mock ready"}
    assert api.get("/api/capabilities").json()["block"] is True

    snapshot = api.get("/api/snapshot").json()
    assert snapshot["driver"] == "mock"
    assert snapshot["router"]["authenticated"] is False
    assert snapshot["router"]["admin_url"] == "http://192.168.1.1/"
    assert len(snapshot["devices"]) == 5

    devices = api.get("/api/devices").json()
    assert [d["id"] for d in devices] == [d["id"] for d in snapshot["devices"]]


def test_block_unblock_and_rename(api: TestClient) -> None:
    blocked = api.post(f"/api/devices/{TV}/block", json={"action": "block"}).json()
    assert blocked["status"] == "ok"
    assert {d["id"]: d["block_state"] for d in blocked["snapshot"]["devices"]}[TV] == "blocked"
    restored = api.post(f"/api/devices/{TV}/block", json={"action": "unblock"}).json()
    assert {d["id"]: d["block_state"] for d in restored["snapshot"]["devices"]}[TV] == "allowed"

    renamed = api.put(f"/api/devices/{TV}/name", json={"name": " Den TV "}).json()
    assert {d["id"]: d["custom_name"] for d in renamed["snapshot"]["devices"]}[TV] == "Den TV"

    assert api.post("/api/devices/nope/block", json={"action": "block"}).status_code == 404
    assert api.put("/api/devices/nope/name", json={"name": "x"}).status_code == 404


def test_logout_keeps_credentialless_driver(api: TestClient, tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("driver: zte_f670\nrouter:\n  host: 192.168.1.1\n  password: pw\n")
    body = api.post("/api/router/logout").json()
    assert body["ok"] is True
    assert body["detail"] == "signed out"
    assert body["snapshot"]["driver"] == "mock"
    assert body["snapshot"]["router"]["has_password"] is False
    saved = load_config(config_path, env={})
    assert saved.driver == "zte_f670"
    assert saved.router.password == ""


@pytest.mark.parametrize(
    ("name", "driver_type"),
    [
        ("mock", MockDriver),
        ("local_scan", LocalScanDriver),
        ("zte", ZteF670Driver),
        ("zte_f670", ZteF670Driver),
        ("F670", ZteF670Driver),
        ("zyxel", UnsupportedRouterDriver),
        ("nokia", UnsupportedRouterDriver),
    ],
)
def test_build_driver(name: str, driver_type: type) -> None:
    assert isinstance(build_driver(AppConfig(driver=name)), driver_type)


def test_build_driver_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        build_driver(AppConfig(driver="netgear"))
