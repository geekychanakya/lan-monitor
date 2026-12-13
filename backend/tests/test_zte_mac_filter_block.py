from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import build_router
from app.domain import BlockAction, BlockResult, BlockState, UnsupportedError
from app.config import AppConfig
from app.drivers.mock import MockDriver
from app.drivers.zte_f670 import ZteF670Driver, block_state_for
from app.drivers.base import RouterDriver
from app.store import DeviceStore
from app.zte_client import (
    MacFilterMode,
    ZteClientRow,
    ZteF670Client,
    ZteMacFilter,
    ZteMacFilterRule,
    _parse_mac_filter,
    _parse_router_xml,
)

GUEST_MAC = "c6:37:31:e3:dd:68"
GUEST_IP = "192.168.1.11"
SELF_MAC = "16:32:ed:82:06:65"
SELF_IP = "192.168.1.5"


def _row(mac: str, ip: str) -> ZteClientRow:
    return ZteClientRow(
        ip=ip,
        mac=mac,
        hostname=None,
        alias="SSID5",
        current_mode="11ac",
        rssi=-50,
        rx_rate_kbps=None,
        tx_rate_kbps=None,
        rx_bytes=None,
        tx_bytes=None,
        medium="wlan",
    )


class _FakeZte:
    def __init__(
        self,
        *,
        enabled: bool = False,
        mode: MacFilterMode = MacFilterMode.BLACKLIST,
        rules: tuple[ZteMacFilterRule, ...] = (),
    ) -> None:
        self.rows = [_row(GUEST_MAC, GUEST_IP), _row(SELF_MAC, SELF_IP)]
        self.filter = ZteMacFilter(enabled=enabled, mode=mode, rules=rules)
        self._next_id = 1
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def list_associated_clients(self) -> list[ZteClientRow]:
        return self.rows

    def read_mac_filter(self) -> ZteMacFilter:
        return self.filter

    def add_mac_filter_rule(self, *, mac: str, name: str) -> None:
        rule = ZteMacFilterRule(inst_id=f"DEV.FW.CHAIN1.MACF{self._next_id}", name=name, mac=mac)
        self._next_id += 1
        self.filter = replace(self.filter, rules=(*self.filter.rules, rule))

    def delete_mac_filter_rule(self, inst_id: str) -> None:
        rules = tuple(r for r in self.filter.rules if r.inst_id != inst_id)
        self.filter = replace(self.filter, rules=rules)

    def enable_mac_blacklist(self) -> None:
        self.filter = replace(self.filter, enabled=True, mode=MacFilterMode.BLACKLIST)


def _driver(fake: _FakeZte) -> ZteF670Driver:
    return ZteF670Driver(host="192.168.1.1", client=fake)


def _states(driver: ZteF670Driver) -> dict[str, BlockState]:
    return {d.mac or "": d.block_state for d in driver.list_clients()}


def test_block_adds_rule_and_enables_blacklist_then_unblock_restores() -> None:
    fake = _FakeZte()
    driver = _driver(fake)
    assert _states(driver)[GUEST_MAC] is BlockState.ALLOWED
    assert driver.capabilities().block and driver.capabilities().unblock

    driver.block(GUEST_MAC)
    assert fake.filter.enabled and fake.filter.mode is MacFilterMode.BLACKLIST
    assert [r.mac for r in fake.filter.rules] == [GUEST_MAC]
    assert _states(driver) == {GUEST_MAC: BlockState.BLOCKED, SELF_MAC: BlockState.ALLOWED}

    driver.block(GUEST_MAC)
    assert len(fake.filter.rules) == 1

    driver.unblock(GUEST_MAC)
    assert fake.filter.rules == ()
    assert _states(driver)[GUEST_MAC] is BlockState.ALLOWED


def test_unblock_removes_every_rule_for_the_mac() -> None:
    rules = (
        ZteMacFilterRule(inst_id="A", name="manual", mac=GUEST_MAC),
        ZteMacFilterRule(inst_id="B", name="lanmon", mac=GUEST_MAC),
    )
    fake = _FakeZte(enabled=True, rules=rules)
    _driver(fake).unblock(GUEST_MAC)
    assert fake.filter.rules == ()


@pytest.mark.parametrize(
    ("mac_filter", "expected"),
    [
        (None, BlockState.UNKNOWN),
        (ZteMacFilter(False, MacFilterMode.BLACKLIST, (ZteMacFilterRule("A", "", GUEST_MAC),)), BlockState.ALLOWED),
        (ZteMacFilter(True, MacFilterMode.BLACKLIST, (ZteMacFilterRule("A", "", GUEST_MAC),)), BlockState.BLOCKED),
        (ZteMacFilter(True, MacFilterMode.BLACKLIST, ()), BlockState.ALLOWED),
        (ZteMacFilter(True, MacFilterMode.WHITELIST, (ZteMacFilterRule("A", "", GUEST_MAC),)), BlockState.ALLOWED),
        (ZteMacFilter(True, MacFilterMode.WHITELIST, ()), BlockState.BLOCKED),
    ],
)
def test_block_state_mapping(mac_filter: ZteMacFilter | None, expected: BlockState) -> None:
    assert block_state_for(GUEST_MAC, mac_filter) is expected


def test_active_whitelist_refuses_block_and_unblock() -> None:
    fake = _FakeZte(enabled=True, mode=MacFilterMode.WHITELIST)
    driver = _driver(fake)
    driver.list_clients()
    caps = driver.capabilities()
    assert not caps.block and not caps.unblock
    with pytest.raises(UnsupportedError):
        driver.block(GUEST_MAC)
    with pytest.raises(UnsupportedError):
        driver.unblock(GUEST_MAC)


def test_disabled_filter_with_foreign_rules_refuses_block_but_allows_unblock() -> None:
    other = ZteMacFilterRule(inst_id="A", name="old", mac="aa:aa:aa:aa:aa:aa")
    fake = _FakeZte(enabled=False, rules=(other,))
    driver = _driver(fake)
    driver.list_clients()
    assert not driver.capabilities().block
    assert driver.capabilities().unblock
    with pytest.raises(UnsupportedError):
        driver.block(GUEST_MAC)
    assert fake.filter.enabled is False


def test_unreadable_filter_reports_unknown_and_disables_block() -> None:
    class _Broken(_FakeZte):
        def read_mac_filter(self) -> ZteMacFilter:
            raise RuntimeError("router MAC filter list error: SessionTimeout")

    driver = _driver(_Broken())
    assert set(_states(driver).values()) == {BlockState.UNKNOWN}
    caps = driver.capabilities()
    assert not caps.block
    assert "SessionTimeout" in caps.notes


@contextmanager
def _api(driver: RouterDriver) -> Iterator[TestClient]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = DeviceStore(
            driver=driver,
            protected_ips=lambda _host: frozenset({"192.168.1.1", SELF_IP}),
        )
        await store.refresh()
        app.state.store = store
        app.state.config = AppConfig(driver="mock")
        app.state.config_path = Path(config_dir) / "config.yaml"
        yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(build_router())
    with TemporaryDirectory() as config_dir, TestClient(app) as client:
        yield client


def test_api_block_and_unblock_by_device_id() -> None:
    fake = _FakeZte()
    with _api(_driver(fake)) as api:
        blocked = api.post(f"/api/devices/{GUEST_MAC}/block", json={"action": "block"})
        after_block = {d["id"]: d for d in api.get("/api/snapshot").json()["devices"]}
        restored = api.post(f"/api/devices/{GUEST_MAC}/block", json={"action": "unblock"})
        after_restore = {d["id"]: d for d in api.get("/api/snapshot").json()["devices"]}

    assert blocked.json()["status"] == "ok"
    assert after_block[GUEST_MAC]["block_state"] == "blocked"
    assert restored.json()["status"] == "ok"
    assert after_restore[GUEST_MAC]["block_state"] == "allowed"
    assert fake.filter.rules == ()


def test_api_refuses_to_block_this_computer() -> None:
    fake = _FakeZte()
    with _api(_driver(fake)) as api:
        devices = {d["id"]: d for d in api.get("/api/snapshot").json()["devices"]}
        result = api.post(f"/api/devices/{SELF_MAC}/block", json={"action": "block"}).json()
    assert devices[SELF_MAC]["block_protected"] is True
    assert devices[GUEST_MAC]["block_protected"] is False
    assert result["status"] == "error"
    assert fake.filter.rules == ()


class _ClosingMock(MockDriver):
    closed = False

    def close(self) -> None:
        self.closed = True


def test_login_swaps_in_the_signed_in_driver_and_logout_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeZte()
    sign_ins: list[str] = []

    def sign_in(cls: type[ZteF670Driver], router: object) -> tuple[ZteF670Driver, str]:
        sign_ins.append("login")
        return _driver(fake), "logged in to ZTE admin"

    monkeypatch.setattr(ZteF670Driver, "sign_in", classmethod(sign_in))
    before = _ClosingMock()
    with _api(before) as api:
        login = api.post(
            "/api/router/login",
            json={"host": "192.168.1.1", "username": "admin", "password": "pw", "persist": False},
        ).json()
        logout = api.post("/api/router/logout").json()

    assert sign_ins == ["login"]
    assert before.closed
    assert login["ok"] is True
    assert login["snapshot"]["driver"] == "zte_f670"
    assert login["snapshot"]["router"]["authenticated"] is True
    assert {d["id"] for d in login["snapshot"]["devices"]} == {GUEST_MAC, SELF_MAC}

    assert fake.closed
    assert logout["snapshot"]["driver"] == "mock"
    assert logout["snapshot"]["router"]["authenticated"] is False
    assert logout["snapshot"]["router"]["has_password"] is False


def test_store_reports_router_rejection() -> None:
    class _Rejecting(_FakeZte):
        def add_mac_filter_rule(self, *, mac: str, name: str) -> None:
            raise RuntimeError("router MAC filter change error: FAIL")

    async def run() -> BlockResult:
        store = DeviceStore(driver=_driver(_Rejecting()))
        await store.refresh()
        return await store.block(device_id=GUEST_MAC, action=BlockAction.BLOCK)

    result = asyncio.run(run())
    assert result.status == "error"
    assert "FAIL" in result.detail


def test_parse_mac_filter_from_router_xml() -> None:
    rules_xml = (
        "<ajax_response_xml_root><IF_ERRORSTR>SUCC</IF_ERRORSTR><OBJ_MACFILTER_ID><Instance>"
        "<ParaName>_InstID</ParaName><ParaValue>DEV.FW.CHAIN1.MACF1</ParaValue>"
        "<ParaName>Type</ParaName><ParaValue>Route</ParaValue>"
        "<ParaName>Protocol</ParaName><ParaValue>ALL</ParaValue>"
        "<ParaName>Name</ParaName><ParaValue>lanmon-probe</ParaValue>"
        "<ParaName>SrcMacAddr</ParaName><ParaValue>02:DE:AD:00:00:01</ParaValue>"
        "<ParaName>DstMacAddr</ParaName><ParaValue>00:00:00:00:00:00</ParaValue>"
        "</Instance></OBJ_MACFILTER_ID></ajax_response_xml_root>"
    )
    parsed = _parse_mac_filter(
        global_fields={"_InstID": "IGD", "MacFilterEnable": "1", "MacFilterTarget": "Discard"},
        rules_xml=rules_xml,
    )
    assert parsed == ZteMacFilter(
        enabled=True,
        mode=MacFilterMode.BLACKLIST,
        rules=(ZteMacFilterRule("DEV.FW.CHAIN1.MACF1", "lanmon-probe", "02:de:ad:00:00:01"),),
    )


def test_client_reuses_session_and_relogs_only_on_timeout() -> None:
    logins: list[int] = []

    class _CountingClient(ZteF670Client):
        def _require_login(self) -> None:
            logins.append(1)
            self._sess_token = "tok"

    client = _CountingClient(host="192.168.1.1", username="admin", password="x")
    assert client._in_session(lambda: "a") == "a"
    assert client._in_session(lambda: "b") == "b"
    assert len(logins) == 1

    calls: list[int] = []

    def expires_once() -> str:
        calls.append(1)
        if len(calls) == 1:
            _parse_router_xml(
                "<r><IF_ERRORSTR>SessionTimeout</IF_ERRORSTR></r>", what="device list"
            )
        return "ok"

    assert client._in_session(expires_once) == "ok"
    assert len(logins) == 2


def test_parse_mac_filter_rejects_router_error() -> None:
    with pytest.raises(RuntimeError, match="SessionTimeout"):
        _parse_mac_filter(
            global_fields={"MacFilterEnable": "0", "MacFilterTarget": "Discard"},
            rules_xml="<ajax_response_xml_root><IF_ERRORSTR>SessionTimeout</IF_ERRORSTR></ajax_response_xml_root>",
        )
