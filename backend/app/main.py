from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api import build_router
from app.config import load_config
from app.drivers import build_driver
from app.protected_ips import protected_ips
from app.store import DeviceStore
from app.wan_probe import wan_probe_loop

ROOT = Path(__file__).resolve().parents[2]
WEB_DIST = (ROOT / "web" / "dist").resolve()
CONFIG_PATH = ROOT / "config.yaml"
DEVICE_NAMES_PATH = ROOT / "device_names.json"


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = load_config()
    store = DeviceStore(
        driver=build_driver(config),
        router=config.router,
        poll_interval_seconds=config.poll_interval_seconds,
        names_path=DEVICE_NAMES_PATH,
        protected_ips=protected_ips,
    )
    app.state.config = config
    app.state.config_path = CONFIG_PATH
    app.state.store = store
    await store.start()

    probe_task: asyncio.Task[None] | None = None
    if config.wan_probe.enabled:
        probe_task = asyncio.create_task(
            wan_probe_loop(
                store,
                target=config.wan_probe.target,
                interval_seconds=config.wan_probe.interval_seconds,
            )
        )

    yield

    if probe_task is not None:
        probe_task.cancel()
        try:
            await probe_task
        except asyncio.CancelledError:
            pass
    await store.stop()


app = FastAPI(title="LAN Monitor", lifespan=lifespan)
app.include_router(build_router())


if WEB_DIST.is_dir():

    @app.get("/{path:path}")
    async def spa(path: str) -> FileResponse:
        candidate = (WEB_DIST / path).resolve()
        if candidate.is_file() and candidate.is_relative_to(WEB_DIST):
            return FileResponse(candidate)
        return FileResponse(WEB_DIST / "index.html")
