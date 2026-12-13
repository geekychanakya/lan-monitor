from __future__ import annotations

import re

from app.domain import DeviceType
from app.identity import identify


def test_missing_hostname_stays_null_and_name_avoids_mac_suffix() -> None:
    identity = identify(hostname=None, mac="a0:d0:5b:84:0f:b2", ip="192.168.1.240")
    assert identity.hostname is None
    assert not re.match(r"^Device [0-9a-f:]{8}$", identity.friendly_name)
    assert identity.friendly_name == "Samsung · 240"


def test_randomized_mac_without_name_is_unknown() -> None:
    identity = identify(hostname=None, mac="6e:ad:4b:f9:91:08", ip="192.168.1.240")
    assert identity.device_type is DeviceType.UNKNOWN
    assert identity.friendly_name == "Device · 240"


def test_router_hostname_wins() -> None:
    identity = identify(hostname="POCO-C65", mac="c6:37:31:e3:dd:68", ip="192.168.1.11")
    assert identity.hostname == "POCO-C65"
    assert identity.friendly_name == "POCO-C65"
    assert identity.device_type is DeviceType.PHONE


def test_router_vendor_alone_does_not_mean_router() -> None:
    identity = identify(hostname=None, mac="54:a0:50:00:00:01", ip="192.168.1.50")
    assert identity.vendor == "ASUS"
    assert identity.device_type is DeviceType.UNKNOWN


def test_hostname_beats_vendor_and_cam_substring_is_not_iot() -> None:
    identity = identify(hostname="Cameron-iPhone", mac="54:a0:50:00:00:01", ip="192.168.1.51")
    assert identity.device_type is DeviceType.PHONE
