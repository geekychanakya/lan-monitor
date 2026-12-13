from __future__ import annotations

import time

from app.domain import (
    BlockState,
    ConnectionKind,
    Device,
    DeviceType,
    DiscoverySource,
    DriverCapabilities,
    DriverHealth,
    Presence,
    UnsupportedError,
)


class MockDriver:
    name = "mock"

    def __init__(self) -> None:
        now = time.time()
        self._blocked: set[str] = set()
        self._seed: list[Device] = [
            Device(
                id="aa:bb:cc:dd:ee:01",
                ip="192.168.1.10",
                mac="aa:bb:cc:dd:ee:01",
                hostname="macbook-pro",
                device_type=DeviceType.LAPTOP,
                friendly_name="Arnab MacBook",
                vendor="Apple",
                connection_kind=ConnectionKind.WIFI5,
                presence=Presence.ONLINE,
                block_state=BlockState.ALLOWED,
                last_seen_at=now,
                sources=[DiscoverySource.MOCK],
            ),
            Device(
                id="aa:bb:cc:dd:ee:02",
                ip="192.168.1.22",
                mac="aa:bb:cc:dd:ee:02",
                hostname="pixel-8",
                device_type=DeviceType.PHONE,
                friendly_name="Pixel Phone",
                vendor="Google",
                connection_kind=ConnectionKind.WIFI5,
                presence=Presence.ONLINE,
                block_state=BlockState.ALLOWED,
                last_seen_at=now,
                sources=[DiscoverySource.MOCK],
            ),
            Device(
                id="aa:bb:cc:dd:ee:03",
                ip="192.168.1.45",
                mac="aa:bb:cc:dd:ee:03",
                hostname="smart-tv",
                device_type=DeviceType.TV,
                friendly_name="Living Room TV",
                vendor="Samsung",
                connection_kind=ConnectionKind.WIFI24,
                presence=Presence.IDLE,
                block_state=BlockState.ALLOWED,
                last_seen_at=now - 120,
                sources=[DiscoverySource.MOCK],
            ),
            Device(
                id="aa:bb:cc:dd:ee:04",
                ip="192.168.1.50",
                mac="aa:bb:cc:dd:ee:04",
                hostname="nas",
                device_type=DeviceType.UNKNOWN,
                friendly_name="Home NAS",
                vendor="Synology",
                connection_kind=ConnectionKind.ETHERNET,
                presence=Presence.ONLINE,
                block_state=BlockState.ALLOWED,
                last_seen_at=now,
                sources=[DiscoverySource.MOCK],
            ),
            Device(
                id="aa:bb:cc:dd:ee:05",
                ip="192.168.1.77",
                mac="aa:bb:cc:dd:ee:05",
                hostname="guest-ipad",
                device_type=DeviceType.TABLET,
                friendly_name="Guest iPad",
                vendor="Apple",
                connection_kind=ConnectionKind.WIFI5,
                presence=Presence.UNSEEN,
                block_state=BlockState.ALLOWED,
                last_seen_at=now - 3600,
                sources=[DiscoverySource.MOCK],
            ),
        ]

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            list_clients=True,
            block=True,
            unblock=True,
            per_device_bandwidth=False,
            wifi_radio_toggle=False,
            notes="In-memory demo driver. Block state is local only.",
        )

    def health(self) -> DriverHealth:
        return DriverHealth(ok=True, driver=self.name, detail="mock ready")

    def list_clients(self) -> list[Device]:
        now = time.time()
        out: list[Device] = []
        for device in self._seed:
            mac = device.mac or device.id
            block_state = (
                BlockState.BLOCKED if mac in self._blocked else BlockState.ALLOWED
            )
            out.append(
                device.model_copy(
                    update={
                        "block_state": block_state,
                        "last_seen_at": now
                        if device.presence != Presence.UNSEEN
                        else device.last_seen_at,
                    }
                )
            )
        return out

    def block(self, mac: str) -> None:
        normalized = mac.lower()
        if not any((d.mac or d.id) == normalized for d in self._seed):
            raise UnsupportedError("block", f"unknown mac {mac}")
        self._blocked.add(normalized)

    def unblock(self, mac: str) -> None:
        self._blocked.discard(mac.lower())

    def close(self) -> None:
        pass
