from __future__ import annotations


_OUI: dict[str, str] = {
    "001A11": "Google",
    "3C22FB": "Apple",
    "F0D1A9": "Apple",
    "A4B197": "Apple",
    "ACBC32": "Apple",
    "B827EB": "Raspberry Pi",
    "DCA632": "Raspberry Pi",
    "DC4427": "Samsung",
    "001B44": "Samsung",
    "FCF136": "Samsung",
    "A0D05B": "Samsung",
    "2818FD": "Xiaomi / Redmi",
    "C63731": "Xiaomi / POCO",
    "64CC2E": "Xiaomi",
    "EC937D": "Vivo",
    "EA6164": "Vivo",
    "34243E": "ZTE",
    "001E73": "ZTE",
    "0019C6": "ZTE",
    "F4F5E8": "Google",
    "54A050": "ASUS",
    "2C4D54": "ASUS",
    "B0BE76": "TP-Link",
    "50C7BF": "TP-Link",
    "001D0F": "TP-Link",
    "18D6C7": "TP-Link",
    "3C5AB4": "Google",
    "F4F5D8": "Google",
    "94EB2C": "Google",
}


def vendor_from_mac(mac: str | None) -> str | None:
    if not mac:
        return None
    oui = mac.replace(":", "").replace("-", "").upper()[:6]
    if len(oui) < 6:
        return None
    return _OUI.get(oui)
