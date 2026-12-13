from __future__ import annotations

from typing import Protocol

from app.domain import Device, DriverCapabilities, DriverHealth


class RouterDriver(Protocol):
    name: str

    def capabilities(self) -> DriverCapabilities: ...

    def health(self) -> DriverHealth: ...

    def list_clients(self) -> list[Device]: ...

    def block(self, mac: str) -> None: ...

    def unblock(self, mac: str) -> None: ...

    def close(self) -> None: ...
