from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class ConnectionKind(str, Enum):
    WIFI24 = "wifi24"
    WIFI5 = "wifi5"
    ETHERNET = "ethernet"
    UNKNOWN = "unknown"


class Presence(str, Enum):
    ONLINE = "online"
    IDLE = "idle"
    UNSEEN = "unseen"


class DeviceType(str, Enum):
    PHONE = "phone"
    TABLET = "tablet"
    TV = "tv"
    LAPTOP = "laptop"
    ROUTER = "router"
    IOT = "iot"
    UNKNOWN = "unknown"


class BlockState(str, Enum):
    ALLOWED = "allowed"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


class DiscoverySource(str, Enum):
    ARP = "arp"
    SWEEP = "sweep"
    MDNS = "mdns"
    SSDP = "ssdp"
    ROUTER_DHCP = "router_dhcp"
    MOCK = "mock"


class BandwidthQuality(str, Enum):
    MEASURED = "measured"
    ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"


class Device(BaseModel):
    id: str
    ip: str
    mac: str | None = None
    hostname: str | None = None
    device_type: DeviceType
    friendly_name: str
    custom_name: str | None = None
    vendor: str | None = None
    connection_kind: ConnectionKind = ConnectionKind.UNKNOWN
    presence: Presence = Presence.UNSEEN
    block_state: BlockState = BlockState.UNKNOWN
    block_protected: bool = False
    last_seen_at: float
    sources: list[DiscoverySource] = Field(default_factory=list)
    signal_dbm: int | None = None
    link_mode: str | None = None
    rx_link_kbps: int | None = None
    tx_link_kbps: int | None = None


class BandwidthSample(BaseModel):
    device_id: str
    rx_bps: float | None = None
    tx_bps: float | None = None
    quality: BandwidthQuality
    at: float


class WanHealthSample(BaseModel):
    latency_ms: float
    jitter_ms: float
    loss_pct: float | None = None
    download_mbps: float | None = None
    at: float


class BlockAction(str, Enum):
    BLOCK = "block"
    UNBLOCK = "unblock"


class DriverCapabilities(BaseModel):
    list_clients: bool
    block: bool
    unblock: bool
    per_device_bandwidth: bool
    wifi_radio_toggle: bool
    requires_credentials: bool = False
    notes: str = ""


class DriverHealth(BaseModel):
    ok: bool
    driver: str
    detail: str = ""


class RouterView(BaseModel):
    host: str
    username: str
    has_password: bool
    authenticated: bool
    detail: str
    admin_url: str


class Snapshot(BaseModel):
    devices: list[Device]
    bandwidth: list[BandwidthSample]
    wan: WanHealthSample | None
    capabilities: DriverCapabilities
    health: DriverHealth
    driver: str
    at: float
    router: RouterView


class DeviceNotFound(LookupError):
    pass


class UnsupportedError(Exception):
    def __init__(self, operation: str, reason: str, *, capability: str | None = None) -> None:
        self.operation = operation
        self.reason = reason
        self.capability = capability or operation
        super().__init__(f"{operation} unsupported: {reason}")


BlockResultStatus = Literal["ok", "unsupported", "error"]


class BlockResult(BaseModel):
    status: BlockResultStatus
    device_id: str
    action: BlockAction
    detail: str = ""
