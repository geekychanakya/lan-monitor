from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain import DeviceType
from app.oui import vendor_from_mac

_TYPE_PATTERNS: list[tuple[DeviceType, re.Pattern[str]]] = [
    (DeviceType.TABLET, re.compile(r"ipad|tablet|\btab\b|galaxy-?tab|kindle")),
    (DeviceType.TV, re.compile(r"\btv\b|-tv|tv-|bravia|roku|fire-?tv|chromecast|webos|tizen|shield")),
    (DeviceType.PHONE, re.compile(r"iphone|android|pixel|galaxy|redmi|poco|vivo|oppo|oneplus|realme|xiaomi|phone")),
    (DeviceType.LAPTOP, re.compile(r"macbook|imac|laptop|thinkpad|desktop|\bpc\b|-pc|windows|ubuntu")),
    (DeviceType.ROUTER, re.compile(r"router|\bap\b|mesh|extender|deco")),
    (
        DeviceType.IOT,
        re.compile(r"\besp|tuya|shelly|sonoff|plug|bulb|\bcam\b|camera|echo|alexa|\bnest\b|raspberry|printer"),
    ),
]

_TYPE_LABELS: dict[DeviceType, str] = {
    DeviceType.PHONE: "Phone",
    DeviceType.TABLET: "Tablet",
    DeviceType.TV: "TV",
    DeviceType.LAPTOP: "Laptop",
    DeviceType.ROUTER: "Router",
    DeviceType.IOT: "IoT device",
    DeviceType.UNKNOWN: "Device",
}


@dataclass(frozen=True)
class Identity:
    hostname: str | None
    device_type: DeviceType
    friendly_name: str
    vendor: str | None


def identify(*, hostname: str | None, mac: str | None, ip: str) -> Identity:
    vendor = vendor_from_mac(mac)
    real_hostname = _clean_hostname(hostname, ip)
    device_type = _classify(real_hostname) or _classify(vendor) or DeviceType.UNKNOWN
    if real_hostname:
        friendly = real_hostname
    else:
        friendly = f"{vendor or _TYPE_LABELS[device_type]} · {ip.rsplit('.', 1)[-1]}"
    return Identity(
        hostname=real_hostname,
        device_type=device_type,
        friendly_name=friendly,
        vendor=vendor,
    )


def normalize_mac(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().lower().replace("-", ":")
    parts = cleaned.split(":")
    if len(parts) != 6:
        return None
    try:
        return ":".join(f"{int(part, 16):02x}" for part in parts)
    except ValueError:
        return None


def _clean_hostname(hostname: str | None, ip: str) -> str | None:
    if not hostname:
        return None
    cleaned = hostname.strip()
    if not cleaned or cleaned == ip:
        return None
    return cleaned


def _classify(text: str | None) -> DeviceType | None:
    if not text:
        return None
    lowered = text.lower()
    for device_type, pattern in _TYPE_PATTERNS:
        if pattern.search(lowered):
            return device_type
    return None
