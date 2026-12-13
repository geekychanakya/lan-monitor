from __future__ import annotations

import time
from typing import Protocol

from app.config import RouterConfig
from app.domain import (
    BlockState,
    Device,
    DiscoverySource,
    DriverCapabilities,
    DriverHealth,
    Presence,
    UnsupportedError,
)
from app.identity import identify
from app.zte_client import (
    MacFilterMode,
    ZteClientRow,
    ZteF670Client,
    ZteMacFilter,
    connection_kind_for_row,
)


class ZteClientSource(Protocol):
    def list_associated_clients(self) -> list[ZteClientRow]: ...

    def read_mac_filter(self) -> ZteMacFilter: ...

    def add_mac_filter_rule(self, *, mac: str, name: str) -> None: ...

    def delete_mac_filter_rule(self, inst_id: str) -> None: ...

    def enable_mac_blacklist(self) -> None: ...

    def close(self) -> None: ...


class ZteF670Driver:
    name = "zte_f670"

    def __init__(self, *, host: str, client: ZteClientSource) -> None:
        self.host = host
        self._client = client
        self._last_error = ""
        self._filter: ZteMacFilter | None = None
        self._filter_error = "MAC filter not read yet"

    @classmethod
    def from_credentials(cls, router: RouterConfig) -> ZteF670Driver:
        client = ZteF670Client(
            host=router.host, username=router.username, password=router.password
        )
        return cls(host=router.host, client=client)

    @classmethod
    def sign_in(cls, router: RouterConfig) -> tuple[ZteF670Driver | None, str]:
        """Log in once and keep that session; the router locks out repeated logins."""
        client = ZteF670Client(
            host=router.host, username=router.username, password=router.password
        )
        result = client.login()
        if not result.ok:
            client.close()
            return None, result.detail
        return cls(host=router.host, client=client), result.detail

    def close(self) -> None:
        self._client.close()

    def capabilities(self) -> DriverCapabilities:
        if self._filter is None:
            block_refusal = unblock_refusal = self._filter_error
        else:
            block_refusal = _blacklist_refusal(self._filter)
            unblock_refusal = _unblock_refusal(self._filter)
        return DriverCapabilities(
            list_clients=True,
            block=block_refusal is None,
            unblock=unblock_refusal is None,
            per_device_bandwidth=False,
            wifi_radio_toggle=False,
            requires_credentials=True,
            notes=block_refusal
            or unblock_refusal
            or (
                "ZTE F670L client list via admin session. "
                "Block adds a Routing rule to Firewall > MAC Filter (Black List), "
                "which cuts WAN access for that MAC. Restore deletes the rule."
            ),
        )

    def health(self) -> DriverHealth:
        if self._last_error:
            return DriverHealth(ok=False, driver=self.name, detail=self._last_error)
        return DriverHealth(
            ok=True,
            driver=self.name,
            detail=f"ZTE F670L session ready at {self.host}",
        )

    def list_clients(self) -> list[Device]:
        try:
            rows = self._client.list_associated_clients()
            self._last_error = ""
        except Exception as exc:
            self._last_error = str(exc)
            raise RuntimeError(self._last_error) from exc

        try:
            self._filter = self._client.read_mac_filter()
        except Exception as exc:
            self._filter = None
            self._filter_error = f"MAC filter unreadable: {exc}"

        by_mac: dict[str, ZteClientRow] = {}
        for row in rows:
            by_mac.setdefault(row.mac, row)
        now = time.time()
        devices = [
            _to_device(row, now=now, block_state=block_state_for(row.mac, self._filter))
            for row in by_mac.values()
        ]
        return sorted(devices, key=lambda device: (device.mac or "", device.ip))

    def block(self, mac: str) -> None:
        current = self._client.read_mac_filter()
        refusal = _blacklist_refusal(current, ignoring=mac)
        if refusal:
            raise UnsupportedError("block", refusal, capability="block")
        if not current.lists(mac):
            self._client.add_mac_filter_rule(mac=mac, name=f"lanmon-{mac.replace(':', '')}")
        if not current.enabled or current.mode is not MacFilterMode.BLACKLIST:
            self._client.enable_mac_blacklist()

    def unblock(self, mac: str) -> None:
        current = self._client.read_mac_filter()
        refusal = _unblock_refusal(current)
        if refusal:
            raise UnsupportedError("unblock", refusal, capability="unblock")
        for rule in current.rules:
            if rule.mac == mac:
                self._client.delete_mac_filter_rule(rule.inst_id)


def block_state_for(mac: str, mac_filter: ZteMacFilter | None) -> BlockState:
    if mac_filter is None:
        return BlockState.UNKNOWN
    if not mac_filter.enabled:
        return BlockState.ALLOWED
    listed = mac_filter.lists(mac)
    if mac_filter.mode is MacFilterMode.BLACKLIST:
        return BlockState.BLOCKED if listed else BlockState.ALLOWED
    return BlockState.ALLOWED if listed else BlockState.BLOCKED


_WHITELIST_REFUSAL = (
    "Router MAC filter is in White List mode; switch it to Black List in the admin UI."
)


def _unblock_refusal(mac_filter: ZteMacFilter) -> str | None:
    """Deleting an entry from an active white list would cut that device off."""
    if mac_filter.enabled and mac_filter.mode is MacFilterMode.WHITELIST:
        return _WHITELIST_REFUSAL
    return None


def _blacklist_refusal(mac_filter: ZteMacFilter, *, ignoring: str | None = None) -> str | None:
    """Why turning on the black list would change access for devices other than `ignoring`."""
    if mac_filter.enabled and mac_filter.mode is MacFilterMode.BLACKLIST:
        return None
    others = [rule for rule in mac_filter.rules if rule.mac != ignoring]
    if mac_filter.mode is MacFilterMode.WHITELIST and (mac_filter.enabled or others):
        return _WHITELIST_REFUSAL
    if others:
        return (
            "Router MAC filter is off but already lists other devices; "
            "turning it on would block them too. Clear or enable it in the admin UI."
        )
    return None


def _to_device(row: ZteClientRow, *, now: float, block_state: BlockState) -> Device:
    identity = identify(hostname=row.hostname, mac=row.mac, ip=row.ip)
    return Device(
        id=row.mac,
        ip=row.ip,
        mac=row.mac,
        hostname=identity.hostname,
        device_type=identity.device_type,
        friendly_name=identity.friendly_name,
        vendor=identity.vendor,
        connection_kind=connection_kind_for_row(row),
        presence=Presence.ONLINE,
        block_state=block_state,
        last_seen_at=now,
        sources=[DiscoverySource.ROUTER_DHCP],
        signal_dbm=row.rssi,
        link_mode=row.current_mode,
        rx_link_kbps=row.rx_rate_kbps,
        tx_link_kbps=row.tx_rate_kbps,
    )
