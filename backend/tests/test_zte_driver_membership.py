from __future__ import annotations

from app.domain import ConnectionKind, Presence
from app.drivers.zte_f670 import ZteF670Driver
from app.zte_client import ZteClientRow


def _row(mac: str, ip: str, *, rssi: int | None = -50) -> ZteClientRow:
    return ZteClientRow(
        ip=ip,
        mac=mac,
        hostname=None,
        alias="SSID5",
        current_mode="11ac",
        rssi=rssi,
        rx_rate_kbps=780000,
        tx_rate_kbps=780000,
        rx_bytes=1000,
        tx_bytes=1000,
        medium="wlan",
    )


class _FakeClient:
    def __init__(self, rows: list[ZteClientRow]) -> None:
        self.rows = rows

    def list_associated_clients(self) -> list[ZteClientRow]:
        return self.rows


def _driver(rows: list[ZteClientRow]) -> tuple[ZteF670Driver, _FakeClient]:
    fake = _FakeClient(rows)
    driver = ZteF670Driver(host="192.168.1.1", client=fake)
    return driver, fake


def test_associated_clients_stay_listed_and_online_across_polls() -> None:
    rows = [
        _row("6e:ad:4b:f9:91:08", "192.168.1.240"),
        _row("16:32:ed:82:06:65", "192.168.1.241", rssi=None),
    ]
    driver, _fake = _driver(rows)
    for _ in range(10):
        devices = driver.list_clients()
        assert [d.mac for d in devices] == ["16:32:ed:82:06:65", "6e:ad:4b:f9:91:08"]
        assert {d.presence for d in devices} == {Presence.ONLINE}
        assert {d.connection_kind for d in devices} == {ConnectionKind.WIFI5}


def test_client_drops_only_when_router_stops_listing_it() -> None:
    driver, fake = _driver([_row("aa:00:00:00:00:01", "192.168.1.240"), _row("aa:00:00:00:00:02", "192.168.1.241")])
    driver.list_clients()
    fake.rows = fake.rows[:1]
    assert [d.mac for d in driver.list_clients()] == ["aa:00:00:00:00:01"]
