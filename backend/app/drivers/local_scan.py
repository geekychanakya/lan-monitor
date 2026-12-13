from __future__ import annotations

import platform
import re
import socket
import subprocess
import time
from ipaddress import IPv4Address, IPv4Network

from app.domain import (
    BlockState,
    ConnectionKind,
    Device,
    DiscoverySource,
    DriverCapabilities,
    DriverHealth,
    Presence,
    UnsupportedError,
)
from app.identity import identify, normalize_mac

_ARP_LINE = re.compile(
    r"^\S+\s+\((?P<ip>\d+\.\d+\.\d+\.\d+)\)\s+at\s+(?P<mac>[0-9a-f:]+)",
    re.IGNORECASE,
)
_ARP_INCOMPLETE = re.compile(r"incomplete", re.IGNORECASE)


def _is_usable_lan_host(*, ip: str, mac: str | None) -> bool:
    try:
        address = IPv4Address(ip)
    except ValueError:
        return False
    if address.is_multicast or address.is_loopback or address.is_unspecified:
        return False
    if address.is_reserved:
        return False
    if int(address) & 0xFF == 0xFF:
        return False
    if mac is None:
        return True
    if mac == "ff:ff:ff:ff:ff:ff":
        return False
    if mac.startswith("01:00:5e:"):
        return False
    return True


def _scanned_device(
    *,
    ip: str,
    mac: str | None,
    hostname: str | None,
    presence: Presence,
    sources: list[DiscoverySource],
    now: float,
) -> Device:
    identity = identify(hostname=hostname, mac=mac, ip=ip)
    return Device(
        id=mac or f"ip:{ip}",
        ip=ip,
        mac=mac,
        hostname=identity.hostname,
        device_type=identity.device_type,
        friendly_name=identity.friendly_name,
        vendor=identity.vendor,
        connection_kind=ConnectionKind.UNKNOWN,
        presence=presence,
        block_state=BlockState.UNKNOWN,
        last_seen_at=now,
        sources=sources,
    )


class LocalScanDriver:
    name = "local_scan"

    def __init__(
        self,
        *,
        subnet_hint: str = "auto",
        enable_mdns: bool = True,
        enable_sweep: bool = False,
    ) -> None:
        self.subnet_hint = subnet_hint
        self.enable_mdns = enable_mdns
        self.enable_sweep = enable_sweep

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            list_clients=True,
            block=False,
            unblock=False,
            per_device_bandwidth=False,
            wifi_radio_toggle=False,
            notes=(
                "macOS ARP/mDNS discovery only. "
                "Block/unblock require a router driver."
            ),
        )

    def health(self) -> DriverHealth:
        if platform.system() != "Darwin":
            return DriverHealth(
                ok=False,
                driver=self.name,
                detail=f"intended for macOS; got {platform.system()}",
            )
        return DriverHealth(ok=True, driver=self.name, detail="local scan ready")

    def list_clients(self) -> list[Device]:
        now = time.time()
        by_id: dict[str, Device] = {}

        for ip, mac, hostname in self._parse_arp():
            if not _is_usable_lan_host(ip=ip, mac=mac):
                continue
            device = _scanned_device(
                ip=ip,
                mac=mac,
                hostname=hostname,
                presence=Presence.ONLINE if mac else Presence.IDLE,
                sources=[DiscoverySource.ARP],
                now=now,
            )
            by_id[device.id] = device

        if self.enable_mdns:
            for hostname, ip in self._mdns_browse():
                if not _is_usable_lan_host(ip=ip, mac=None):
                    continue
                existing = next((d for d in by_id.values() if d.ip == ip), None)
                device = _scanned_device(
                    ip=ip,
                    mac=existing.mac if existing else None,
                    hostname=hostname,
                    presence=Presence.ONLINE,
                    sources=list(
                        dict.fromkeys(
                            [*(existing.sources if existing else []), DiscoverySource.MDNS]
                        )
                    ),
                    now=now,
                )
                by_id[device.id] = device

        if self.enable_sweep:
            for ip in self._active_sweep():
                if not _is_usable_lan_host(ip=ip, mac=None):
                    continue
                if any(d.ip == ip for d in by_id.values()):
                    continue
                device = _scanned_device(
                    ip=ip,
                    mac=None,
                    hostname=None,
                    presence=Presence.IDLE,
                    sources=[DiscoverySource.SWEEP],
                    now=now,
                )
                by_id[device.id] = device

        return sorted(by_id.values(), key=lambda d: d.ip)

    def block(self, mac: str) -> None:
        raise UnsupportedError(
            "block",
            "LocalScanDriver cannot enforce blocks. "
            "Use a router driver such as zte_f670 or a bridge-mode third-party router.",
        )

    def unblock(self, mac: str) -> None:
        raise UnsupportedError(
            "unblock",
            "LocalScanDriver cannot restore access. "
            "Use a router driver such as zte_f670 or a bridge-mode third-party router.",
        )

    def close(self) -> None:
        pass

    def _parse_arp(self) -> list[tuple[str, str | None, str | None]]:
        try:
            result = subprocess.run(
                ["arp", "-a"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []

        rows: list[tuple[str, str | None, str | None]] = []
        for line in result.stdout.splitlines():
            match = _ARP_LINE.search(line)
            if not match:
                continue
            ip = match.group("ip")
            mac_raw = match.group("mac")
            if _ARP_INCOMPLETE.search(line):
                mac = None
            else:
                mac = normalize_mac(mac_raw)
            hostname = None
            head = line.split("(")[0].strip()
            if head and head != "?":
                hostname = head
            rows.append((ip, mac, hostname))
        return rows

    def _local_subnet(self) -> IPv4Network | None:
        if self.subnet_hint != "auto":
            try:
                return IPv4Network(self.subnet_hint, strict=False)
            except ValueError:
                return None
        try:
            hostname = socket.gethostname()
            ip = socket.gethostbyname(hostname)
            return IPv4Network(f"{ip}/24", strict=False)
        except OSError:
            return None

    def _active_sweep(self) -> list[str]:
        network = self._local_subnet()
        if network is None:
            return []
        found: list[str] = []
        hosts = list(network.hosts())[:64]
        for addr in hosts:
            ip = str(addr)
            try:
                with socket.create_connection((ip, 80), timeout=0.05):
                    found.append(ip)
            except OSError:
                try:
                    with socket.create_connection((ip, 443), timeout=0.05):
                        found.append(ip)
                except OSError:
                    continue
        return found

    def _mdns_browse(self) -> list[tuple[str | None, str]]:
        if platform.system() != "Darwin":
            return []
        try:
            result = subprocess.run(
                ["dns-sd", "-B", "_http._tcp", "local."],
                capture_output=True,
                text=True,
                timeout=2.5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []

        names: list[str] = []
        for line in result.stdout.splitlines():
            if "Add" not in line:
                continue
            parts = line.split()
            if len(parts) >= 7:
                names.append(parts[-1])

        resolved: list[tuple[str | None, str]] = []
        for name in names[:12]:
            ip = self._resolve_mdns_name(name)
            if ip:
                resolved.append((name.rstrip("."), ip))
        return resolved

    def _resolve_mdns_name(self, name: str) -> str | None:
        try:
            result = subprocess.run(
                ["dns-sd", "-G", "v4", f"{name}.local"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        for line in result.stdout.splitlines():
            for token in line.split():
                try:
                    IPv4Address(token)
                    return token
                except ValueError:
                    continue
        return None
