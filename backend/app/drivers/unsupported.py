from __future__ import annotations

from app.domain import Device, DriverCapabilities, DriverHealth, UnsupportedError


class UnsupportedRouterDriver:
    """Placeholder for a known router family whose admin session is not wired yet."""

    def __init__(self, *, name: str, notes: str) -> None:
        self.name = name
        self._notes = notes

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            list_clients=False,
            block=False,
            unblock=False,
            per_device_bandwidth=False,
            wifi_radio_toggle=False,
            requires_credentials=True,
            notes=self._notes,
        )

    def health(self) -> DriverHealth:
        return DriverHealth(ok=False, driver=self.name, detail=f"{self.name} is a stub")

    def list_clients(self) -> list[Device]:
        raise UnsupportedError("list_clients", self._notes)

    def block(self, mac: str) -> None:
        raise UnsupportedError("block", self._notes)

    def unblock(self, mac: str) -> None:
        raise UnsupportedError("unblock", self._notes)

    def close(self) -> None:
        pass


ZYXEL = UnsupportedRouterDriver(
    name="zyxel",
    notes="Zyxel driver is a stub. MD5 challenge login and ParentalControl.cgi are not wired.",
)
NOKIA = UnsupportedRouterDriver(
    name="nokia",
    notes="Nokia G-2425G-A driver is a stub. Its encrypted admin session is not wired.",
)
