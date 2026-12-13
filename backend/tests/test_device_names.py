from __future__ import annotations

import asyncio
from pathlib import Path

from app.device_names import load_device_names, save_device_names
from app.domain import (
    ConnectionKind,
    Device,
    DeviceType,
    DiscoverySource,
    DriverCapabilities,
    DriverHealth,
    Presence,
)
from app.drivers.base import RouterDriver
from app.store import DeviceStore


class _StaticDriver:
    name = "static"

    def __init__(self, devices: list[Device]) -> None:
        self._devices = devices

    def capabilities(self):
        return DriverCapabilities(
            list_clients=True,
            block=False,
            unblock=False,
            per_device_bandwidth=False,
            wifi_radio_toggle=False,
        )

    def health(self):
        return DriverHealth(ok=True, driver=self.name, detail="ok")

    def list_clients(self) -> list[Device]:
        return list(self._devices)

    def block(self, mac: str) -> None:
        raise NotImplementedError

    def unblock(self, mac: str) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass


def _device(device_id: str, *, friendly: str) -> Device:
    return Device(
        id=device_id,
        ip="192.168.1.10",
        mac=device_id,
        hostname=None,
        device_type=DeviceType.UNKNOWN,
        friendly_name=friendly,
        connection_kind=ConnectionKind.WIFI5,
        presence=Presence.ONLINE,
        last_seen_at=0.0,
        sources=[DiscoverySource.ROUTER_DHCP],
    )


def test_save_and_load_device_names(tmp_path: Path) -> None:
    path = tmp_path / "device_names.json"
    save_device_names(path, {"aa:bb": " Kitchen TV ", "": "x", "cc:dd": ""})
    assert load_device_names(path) == {"aa:bb": "Kitchen TV"}


def test_store_applies_and_clears_custom_name(tmp_path: Path) -> None:
    async def _run() -> None:
        path = tmp_path / "device_names.json"
        driver: RouterDriver = _StaticDriver([_device("6e:ad:4b:f9:91:08", friendly="Device · 4")])
        store = DeviceStore(driver=driver, poll_interval_seconds=60, names_path=path)
        await store.refresh()
        assert not path.exists()
        assert store.snapshot().devices[0].custom_name is None
        assert store.snapshot().devices[0].friendly_name == "Device · 4"

        updated = await store.set_custom_name(
            device_id="6e:ad:4b:f9:91:08",
            name="  Arnab Phone  ",
        )
        assert updated.custom_name == "Arnab Phone"
        assert load_device_names(path) == {"6e:ad:4b:f9:91:08": "Arnab Phone"}

        await store.refresh()
        assert store.snapshot().devices[0].custom_name == "Arnab Phone"

        cleared = await store.set_custom_name(device_id="6e:ad:4b:f9:91:08", name="")
        assert cleared.custom_name is None
        assert cleared.friendly_name == "Device · 4"
        assert load_device_names(path) == {}

    asyncio.run(_run())
