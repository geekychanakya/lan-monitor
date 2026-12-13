from __future__ import annotations

import base64
import hashlib
import re
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, TypeVar
from urllib.parse import quote
from xml.etree import ElementTree

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

from app.domain import ConnectionKind
from app.identity import normalize_mac


_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
}

# Firewall > Filter Criteria on F670LV9.0. The router answers menuData only after
# its menuView loads in the same session, and every post needs the
# _sessionTmpToken from that view plus a Check header holding the
# RSA-encrypted sha256 of the body (commConf.IntegCheck in the admin UI).
_FILTER_VIEW = "filterCriteria"
_FILTER_GLOBAL_TAG = "firewall_filterglobal_lua.lua"
_MAC_FILTER_TAG = "firewall_macfilterv3_lua.lua"
_PAGE_TOKEN_RE = re.compile(r'_sessionTmpToken\s*=\s*"([^"]*)"')
_PUBLIC_KEY_RE = re.compile(
    r'var pubKey = "(-----BEGIN PUBLIC KEY-----.*?-----END PUBLIC KEY-----)"',
    re.DOTALL,
)
_URI_COMPONENT_SAFE = "-_.!~*'()"
_CHALLENGE_RE = re.compile(r">(\d+)<")
_T = TypeVar("_T")


@dataclass(frozen=True)
class ZteLoginResult:
    ok: bool
    detail: str
    sess_token: str | None = None


class _SessionExpired(RuntimeError):
    pass


@dataclass(frozen=True)
class ZteClientRow:
    ip: str
    mac: str
    hostname: str | None
    alias: str | None
    current_mode: str | None
    rssi: int | None
    rx_rate_kbps: int | None
    tx_rate_kbps: int | None
    rx_bytes: int | None
    tx_bytes: int | None
    medium: str


class MacFilterMode(str, Enum):
    BLACKLIST = "Discard"
    WHITELIST = "Permit"


@dataclass(frozen=True)
class ZteMacFilterRule:
    inst_id: str
    name: str
    mac: str


@dataclass(frozen=True)
class ZteMacFilter:
    enabled: bool
    mode: MacFilterMode
    rules: tuple[ZteMacFilterRule, ...]

    def lists(self, mac: str) -> bool:
        return any(rule.mac == mac for rule in self.rules)


class ZteF670Client:
    def __init__(self, *, host: str, username: str, password: str) -> None:
        self.base = _normalize_base(host)
        self.username = username
        self.password = password
        self._client: httpx.Client | None = None
        self._sess_token: str | None = None
        self._check_key: RSAPublicKey | None = None
        self._lock = threading.RLock()

    def close(self) -> None:
        with self._lock:
            self._sess_token = None
            if self._client is not None:
                self._client.close()
                self._client = None

    def login(self) -> ZteLoginResult:
        if not self.username.strip() or not self.password:
            return ZteLoginResult(ok=False, detail="username and password are required")
        with self._lock:
            try:
                return self._login()
            except httpx.HTTPError as exc:
                return ZteLoginResult(
                    ok=False, detail=f"could not reach router at {self.base}: {exc}"
                )
            except (ValueError, RuntimeError) as exc:
                return ZteLoginResult(ok=False, detail=str(exc))

    def _login(self) -> ZteLoginResult:
        client = self._session()
        home = client.get("/")
        if home.status_code >= 400:
            return ZteLoginResult(ok=False, detail=f"router home HTTP {home.status_code}")
        key_match = _PUBLIC_KEY_RE.search(home.text)
        if key_match:
            self._check_key = _load_check_key(key_match.group(1))

        entry = client.get("/?_type=loginData&_tag=login_entry")
        if entry.status_code >= 400:
            return ZteLoginResult(ok=False, detail=f"session bootstrap HTTP {entry.status_code}")
        entry_json = entry.json()
        if not isinstance(entry_json, dict):
            return ZteLoginResult(ok=False, detail="bad session bootstrap payload")
        locked_for = _to_int(str(entry_json.get("lockingTime")))
        if locked_for is not None and locked_for > 0:
            return ZteLoginResult(ok=False, detail=f"router login locked for {locked_for}s")
        sess_token = str(entry_json.get("sess_token") or "")
        if not sess_token:
            return ZteLoginResult(ok=False, detail="missing session token")

        token_resp = client.get("/?_type=loginData&_tag=login_token")
        if token_resp.status_code >= 400:
            return ZteLoginResult(ok=False, detail=f"challenge HTTP {token_resp.status_code}")
        challenge = parse_login_challenge(token_resp.text)
        if not challenge:
            return ZteLoginResult(ok=False, detail="missing login challenge")

        digest = hashlib.sha256(f"{self.password}{challenge}".encode("utf-8")).hexdigest()
        login = client.post(
            "/?_type=loginData&_tag=login_entry",
            data={
                "action": "login",
                "Username": self.username.strip(),
                "Password": digest,
                "_sessionTOKEN": sess_token,
            },
        )
        if login.status_code >= 400:
            return ZteLoginResult(ok=False, detail=f"login HTTP {login.status_code}")
        payload = login.json()
        if not isinstance(payload, dict):
            return ZteLoginResult(ok=False, detail="bad login payload")
        result = interpret_login_payload(payload)
        if result.ok:
            self._sess_token = result.sess_token or sess_token
        return result

    def list_associated_clients(self) -> list[ZteClientRow]:
        return self._in_session(self._list_associated_clients)

    def read_mac_filter(self) -> ZteMacFilter:
        def read() -> ZteMacFilter:
            self._load_filter_view()
            global_fields = self._read_filter_global()
            rules_xml = self._get_filter_data(_MAC_FILTER_TAG)
            return _parse_mac_filter(global_fields=global_fields, rules_xml=rules_xml)

        return self._in_session(read)

    def add_mac_filter_rule(self, *, mac: str, name: str) -> None:
        """Route type with protocol ALL drops the source MAC's WAN traffic only."""
        self._in_session(
            lambda: self._post_filter(
                _MAC_FILTER_TAG,
                [
                    ("IF_ACTION", "Apply"),
                    ("_InstID", "-1"),
                    ("Name", name),
                    ("Type", "Route"),
                    ("Protocol", "ALL"),
                    ("SrcMacAddr", mac),
                ],
            )
        )

    def delete_mac_filter_rule(self, inst_id: str) -> None:
        self._in_session(
            lambda: self._post_filter(
                _MAC_FILTER_TAG,
                [("IF_ACTION", "Delete"), ("_InstID", inst_id)],
            )
        )

    def enable_mac_blacklist(self) -> None:
        def enable() -> None:
            self._load_filter_view()
            fields = self._read_filter_global()
            fields["MacFilterEnable"] = "1"
            fields["MacFilterTarget"] = MacFilterMode.BLACKLIST.value
            self._post_filter(_FILTER_GLOBAL_TAG, [("IF_ACTION", "Apply"), *fields.items()])

        self._in_session(enable)

    def _in_session(self, operation: Callable[[], _T]) -> _T:
        """Reuse one admin session; the router counts every login toward its lockout."""
        with self._lock:
            if self._sess_token is None:
                self._require_login()
            try:
                return operation()
            except _SessionExpired:
                self._sess_token = None
                self.close()
                self._require_login()
                return operation()

    def _require_login(self) -> None:
        login = self.login()
        if not login.ok:
            raise RuntimeError(login.detail)

    def _load_filter_view(self) -> str:
        stamp = int(time.time() * 1000)
        view = self._session().get(
            f"/?_type=menuView&_tag={_FILTER_VIEW}&Menu3Location=0&_={stamp}"
        )
        if view.status_code >= 400:
            raise RuntimeError(f"{_FILTER_VIEW} HTTP {view.status_code}")
        tokens = _PAGE_TOKEN_RE.findall(view.text)
        if not tokens:
            raise _SessionExpired(f"{_FILTER_VIEW} page has no session token")
        return tokens[-1].encode("ascii").decode("unicode_escape")

    def _get_filter_data(self, tag: str) -> str:
        stamp = int(time.time() * 1000)
        response = self._session().get(
            f"/?_type=menuData&_tag={tag}&_={stamp}",
            headers={"Referer": f"{self.base}/?_type=menuView&_tag={_FILTER_VIEW}"},
        )
        if response.status_code >= 400:
            raise RuntimeError(f"{tag} HTTP {response.status_code}")
        return response.text

    def _read_filter_global(self) -> dict[str, str]:
        root = _parse_router_xml(self._get_filter_data(_FILTER_GLOBAL_TAG), what="filter switch")
        instance = root.find("./OBJ_FWBASE_ID/Instance")
        if instance is None:
            raise RuntimeError("router returned no MAC filter switch")
        return _instance_fields(instance)

    def _post_filter(self, tag: str, fields: list[tuple[str, str]]) -> None:
        if self._check_key is None:
            raise RuntimeError("router login page did not provide the integrity key")
        token = self._load_filter_view()
        body = "&".join(
            f"{name}={quote(value, safe=_URI_COMPONENT_SAFE)}" for name, value in fields
        )
        body += f"&_sessionTOKEN={token}"
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest().encode("ascii")
        check = base64.b64encode(self._check_key.encrypt(digest, padding.PKCS1v15()))
        response = self._session().post(
            f"/?_type=menuData&_tag={tag}",
            content=body,
            headers={
                "Referer": f"{self.base}/?_type=menuView&_tag={_FILTER_VIEW}",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Check": check.decode("ascii"),
            },
        )
        if response.status_code >= 400:
            raise RuntimeError(f"{tag} HTTP {response.status_code}")
        _parse_router_xml(response.text, what="MAC filter change")

    def _list_associated_clients(self) -> list[ZteClientRow]:
        client = self._session()
        stamp = int(time.time() * 1000)
        view = client.get(f"/?_type=menuView&_tag=localNetStatus&_={stamp}")
        if view.status_code >= 400:
            raise RuntimeError(f"localNetStatus HTTP {view.status_code}")

        rows: list[ZteClientRow] = []
        stamp = int(time.time() * 1000)
        wlan = client.get(
            f"/?_type=menuData&_tag=wlan_client_stat_lua.lua&_={stamp}",
            headers={"Referer": f"{self.base}/?_type=menuView&_tag=localNetStatus"},
        )
        if wlan.status_code < 400:
            rows.extend(_parse_access_instances(wlan.text, medium="wlan"))

        stamp = int(time.time() * 1000)
        lan = client.get(
            f"/?_type=menuData&_tag=accessdev_landevs_lua.lua&_={stamp}",
            headers={"Referer": f"{self.base}/?_type=menuView&_tag=localNetStatus"},
        )
        if lan.status_code < 400:
            rows.extend(_parse_access_instances(lan.text, medium="lan"))

        return rows

    def _session(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base,
                timeout=10.0,
                follow_redirects=False,
                headers={
                    **_BROWSER_HEADERS,
                    "Referer": f"{self.base}/",
                },
            )
        return self._client


def _normalize_base(host: str) -> str:
    value = host.strip()
    if not value:
        return "http://192.168.1.1"
    if value.startswith("http://") or value.startswith("https://"):
        return value.rstrip("/")
    return f"http://{value.rstrip('/')}"


def parse_login_challenge(raw: str) -> str | None:
    text = raw.strip()
    try:
        root = ElementTree.fromstring(text)
        if root.text and root.text.strip().isdigit():
            return root.text.strip()
        for child in root.iter():
            if child.text and child.text.strip().isdigit():
                return child.text.strip()
    except ElementTree.ParseError:
        pass
    match = _CHALLENGE_RE.search(text)
    return match.group(1) if match else None


def interpret_login_payload(payload: dict[str, Any]) -> ZteLoginResult:
    """Match the F670L admin UI: only login_need_refresh means success."""
    err = str(payload.get("loginErrMsg") or "").strip()
    prompt = str(payload.get("promptMsg") or "").strip()
    need_refresh = bool(payload.get("login_need_refresh"))
    sess = str(payload.get("sess_token") or "") or None

    try:
        locking_i = int(payload.get("lockingTime"))
    except (TypeError, ValueError):
        locking_i = 0

    if need_refresh and not err and not prompt and locking_i >= 0:
        return ZteLoginResult(ok=True, detail="logged in to ZTE admin", sess_token=sess)
    if err:
        return ZteLoginResult(ok=False, detail=err, sess_token=sess)
    if prompt:
        return ZteLoginResult(ok=False, detail=prompt, sess_token=sess)
    if locking_i < 0:
        return ZteLoginResult(ok=False, detail="login rejected by router", sess_token=sess)
    if locking_i > 0:
        return ZteLoginResult(
            ok=False, detail=f"router login locked for {locking_i}s", sess_token=sess
        )
    return ZteLoginResult(
        ok=False,
        detail="login failed (router did not confirm the session)",
        sess_token=sess,
    )


def _parse_router_xml(xml_text: str, *, what: str) -> ElementTree.Element:
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError as exc:
        raise RuntimeError(f"invalid {what} XML: {exc}") from exc

    error = (root.findtext("IF_ERRORSTR") or "").strip()
    if error == "SessionTimeout":
        raise _SessionExpired(f"router {what} error: {error}")
    if error and error not in {"SUCC", "SUCCESS", "OK"}:
        raise RuntimeError(f"router {what} error: {error}")
    return root


def _parse_mac_filter(*, global_fields: dict[str, str], rules_xml: str) -> ZteMacFilter:
    try:
        mode = MacFilterMode(global_fields.get("MacFilterTarget", ""))
    except ValueError as exc:
        raise RuntimeError(
            f"unknown MAC filter mode {global_fields.get('MacFilterTarget')!r}"
        ) from exc

    root = _parse_router_xml(rules_xml, what="MAC filter list")
    rules: list[ZteMacFilterRule] = []
    for instance in root.findall("./OBJ_MACFILTER_ID/Instance"):
        fields = _instance_fields(instance)
        mac = normalize_mac(fields.get("SrcMacAddr"))
        inst_id = (fields.get("_InstID") or "").strip()
        if mac and inst_id:
            rules.append(ZteMacFilterRule(inst_id=inst_id, name=fields.get("Name") or "", mac=mac))
    return ZteMacFilter(
        enabled=global_fields.get("MacFilterEnable") == "1",
        mode=mode,
        rules=tuple(rules),
    )


def _load_check_key(pem_js: str) -> RSAPublicKey:
    key = serialization.load_pem_public_key(pem_js.replace("\\n", "\n").encode("ascii"))
    if not isinstance(key, RSAPublicKey):
        raise RuntimeError("router integrity key is not RSA")
    return key


def _parse_access_instances(xml_text: str, *, medium: str) -> list[ZteClientRow]:
    root = _parse_router_xml(xml_text, what="device list")

    rows: list[ZteClientRow] = []
    for instance in root.findall(".//Instance"):
        fields = _instance_fields(instance)
        ip = (fields.get("IPAddress") or "").strip()
        mac = normalize_mac(fields.get("MACAddress"))
        if not ip or not mac:
            continue
        hostname = (fields.get("HostName") or "").strip() or None
        alias = (fields.get("AliasName") or "").strip() or None
        mode = (fields.get("CurrentMode") or "").strip() or None
        rows.append(
            ZteClientRow(
                ip=ip,
                mac=mac,
                hostname=hostname,
                alias=alias,
                current_mode=mode,
                rssi=_to_int(fields.get("RSSI")),
                rx_rate_kbps=_to_int(fields.get("RxRate")),
                tx_rate_kbps=_to_int(fields.get("TxRate")),
                rx_bytes=_to_int(fields.get("RXBytes")),
                tx_bytes=_to_int(fields.get("TXBytes")),
                medium=medium,
            )
        )
    return rows


def _instance_fields(instance: ElementTree.Element) -> dict[str, str]:
    fields: dict[str, str] = {}
    children = list(instance)
    for index in range(0, len(children) - 1, 2):
        name_el = children[index]
        value_el = children[index + 1]
        if name_el.tag != "ParaName" or value_el.tag != "ParaValue":
            continue
        name = (name_el.text or "").strip()
        if not name:
            continue
        fields[name] = value_el.text or ""
    return fields


def _to_int(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(float(raw))
    except ValueError:
        return None


def connection_kind_for_row(row: ZteClientRow) -> ConnectionKind:
    if row.medium == "lan":
        return ConnectionKind.ETHERNET
    mode = (row.current_mode or "").upper()
    alias = (row.alias or "").upper()
    if "11N" in mode or "11B" in mode or "11G" in mode:
        return ConnectionKind.WIFI24
    if "11AC" in mode or "11AX" in mode or "11BE" in mode:
        return ConnectionKind.WIFI5
    if any(tag in alias for tag in ("AP5", "AP6", "AP7", "AP8")):
        return ConnectionKind.WIFI5
    if any(tag in alias for tag in ("AP1", "AP2", "AP3", "AP4")):
        return ConnectionKind.WIFI24
    return ConnectionKind.UNKNOWN
