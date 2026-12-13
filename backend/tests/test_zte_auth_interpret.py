from __future__ import annotations

import hashlib
from urllib.parse import parse_qs

import httpx
import pytest

from app.config import RouterConfig
from app.drivers.zte_f670 import ZteF670Driver
from app.zte_client import ZteF670Client, interpret_login_payload

_CHALLENGE = "4242"
_EMPTY_XML = "<ajax_response_xml_root></ajax_response_xml_root>"


def _fake_router(password: str, login_posts: list[str]) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        tag = params.get("_tag")
        if request.method == "GET" and tag is None:
            return httpx.Response(200, text="<html></html>")
        if request.method == "GET" and tag == "login_entry":
            return httpx.Response(200, json={"sess_token": "s1", "lockingTime": "0"})
        if request.method == "GET" and tag == "login_token":
            return httpx.Response(200, text=f"<ajax_response_xml_root>{_CHALLENGE}</ajax_response_xml_root>")
        if request.method == "GET" and params.get("_type") == "menuView":
            return httpx.Response(200, text='var _sessionTmpToken = "t1";')
        if request.method == "GET":
            return httpx.Response(200, text=_EMPTY_XML)
        login_posts.append(tag or "")
        form = parse_qs(request.content.decode())
        expected = hashlib.sha256(f"{password}{_CHALLENGE}".encode()).hexdigest()
        if form["Password"] == [expected] and form["_sessionTOKEN"] == ["s1"]:
            return httpx.Response(200, json={"login_need_refresh": True, "lockingTime": "0"})
        return httpx.Response(200, json={"loginErrMsg": "bad password", "lockingTime": "0"})

    return httpx.MockTransport(handle)


@pytest.fixture
def login_posts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    posts: list[str] = []

    def session(self: ZteF670Client) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(base_url=self.base, transport=_fake_router("secret", posts))
        return self._client

    monkeypatch.setattr(ZteF670Client, "_session", session)
    return posts


def _client(password: str) -> ZteF670Client:
    return ZteF670Client(host="192.168.1.1", username="admin", password=password)


def test_login_accepts_right_password(login_posts: list[str]) -> None:
    assert _client("secret").login().ok is True


def test_login_rejects_wrong_password(login_posts: list[str]) -> None:
    result = _client("nope").login()
    assert (result.ok, result.detail) == (False, "bad password")


def test_login_requires_credentials(login_posts: list[str]) -> None:
    assert _client("").login().ok is False
    assert login_posts == []


def test_sign_in_keeps_its_session_for_polling(login_posts: list[str]) -> None:
    driver, detail = ZteF670Driver.sign_in(
        RouterConfig(host="192.168.1.1", username="admin", password="secret")
    )
    assert driver is not None, detail
    assert driver.list_clients() == []
    assert len(login_posts) == 1


def test_sign_in_with_wrong_password_returns_no_driver(login_posts: list[str]) -> None:
    driver, detail = ZteF670Driver.sign_in(
        RouterConfig(host="192.168.1.1", username="admin", password="nope")
    )
    assert (driver, detail) == (None, "bad password")


def test_wrong_password_is_not_authenticated() -> None:
    result = interpret_login_payload(
        {
            "lockingTime": -1,
            "loginErrMsg": "Username or password is error. ",
            "promptMsg": "",
            "sess_token": "abc",
        }
    )
    assert result.ok is False
    assert "password" in result.detail.lower() or "error" in result.detail.lower()


def test_prelogin_status_is_not_authenticated() -> None:
    result = interpret_login_payload(
        {
            "lockingTime": 0,
            "loginErrMsg": "",
            "promptMsg": "",
            "sess_token": "abc",
        }
    )
    assert result.ok is False


def test_success_requires_login_need_refresh() -> None:
    result = interpret_login_payload(
        {
            "lockingTime": 0,
            "loginErrMsg": "",
            "promptMsg": "",
            "sess_token": "abc",
            "login_need_refresh": True,
        }
    )
    assert result.ok is True
