from __future__ import annotations

import socket
from urllib.parse import urlparse


def protected_ips(router_host: str) -> frozenset[str]:
    """The router and this computer's address on the router's LAN never get blocked."""
    host = urlparse(router_host if "://" in router_host else f"http://{router_host}").hostname
    ips: set[str] = set()
    try:
        router_ip = socket.gethostbyname(host or "192.168.1.1")
    except OSError:
        return frozenset()
    ips.add(router_ip)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((router_ip, 80))
            ips.add(probe.getsockname()[0])
    except OSError:
        pass
    return frozenset(ips)
