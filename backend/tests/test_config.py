from __future__ import annotations

from pathlib import Path

from app.config import load_config


def test_env_wins_over_yaml_and_yaml_keeps_local_prefs(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        "driver: local_scan\n"
        "poll_interval_seconds: 7\n"
        "router:\n  host: 10.0.0.1\n  username: yaml-user\n",
        encoding="utf-8",
    )
    config = load_config(
        path,
        env={
            "LAN_MONITOR_DRIVER": "zte_f670",
            "LAN_MONITOR_ROUTER_HOST": "192.168.1.1",
            "LAN_MONITOR_ROUTER_PASSWORD": "from-env",
        },
    )
    assert config.driver == "zte_f670"
    assert config.router.host == "192.168.1.1"
    assert config.router.username == "yaml-user"
    assert config.router.password == "from-env"
    assert config.poll_interval_seconds == 7


def test_missing_yaml_and_env_runs_mock(tmp_path: Path) -> None:
    config = load_config(tmp_path / "absent.yaml", env={})
    assert config.driver == "mock"
    assert config.router.password == ""


def test_env_fills_router_section_absent_from_yaml(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("router:\n", encoding="utf-8")
    config = load_config(path, env={"LAN_MONITOR_ROUTER_USERNAME": "root"})
    assert config.router.username == "root"


def test_dotenv_file_supplies_router_settings(tmp_path: Path, monkeypatch) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "LAN_MONITOR_DRIVER=zte_f670\n"
        "LAN_MONITOR_ROUTER_HOST=192.168.0.1\n"
        "LAN_MONITOR_ROUTER_USERNAME=admin\n"
        "LAN_MONITOR_ROUTER_PASSWORD=secret-from-dotenv\n",
        encoding="utf-8",
    )
    for key in (
        "LAN_MONITOR_DRIVER",
        "LAN_MONITOR_ROUTER_HOST",
        "LAN_MONITOR_ROUTER_USERNAME",
        "LAN_MONITOR_ROUTER_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)

    config = load_config(tmp_path / "absent.yaml", dotenv_path=dotenv)
    assert config.driver == "zte_f670"
    assert config.router.host == "192.168.0.1"
    assert config.router.username == "admin"
    assert config.router.password == "secret-from-dotenv"


def test_process_env_wins_over_dotenv(tmp_path: Path, monkeypatch) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "LAN_MONITOR_DRIVER=mock\nLAN_MONITOR_ROUTER_PASSWORD=from-file\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LAN_MONITOR_DRIVER", "local_scan")
    monkeypatch.setenv("LAN_MONITOR_ROUTER_PASSWORD", "from-shell")
    config = load_config(tmp_path / "absent.yaml", dotenv_path=dotenv)
    assert config.driver == "local_scan"
    assert config.router.password == "from-shell"
