from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

from app.config import RouterConfig
from app.device_names import load_device_names, save_device_names
from app.domain import (
    BandwidthQuality,
    BandwidthSample,
    BlockAction,
    BlockResult,
    Device,
    DeviceNotFound,
    DriverCapabilities,
    DriverHealth,
    RouterView,
    Snapshot,
    UnsupportedError,
    WanHealthSample,
)
from app.drivers.base import RouterDriver


class DeviceStore:
    def __init__(
        self,
        *,
        driver: RouterDriver,
        router: RouterConfig | None = None,
        poll_interval_seconds: float = 5.0,
        names_path: Path | None = None,
        protected_ips: Callable[[str], frozenset[str]] = lambda _host: frozenset(),
    ) -> None:
        self._driver = driver
        self.router = router or RouterConfig()
        self._resolve_protected_ips = protected_ips
        self._protected_ips = protected_ips(self.router.host)
        self._poll_interval = poll_interval_seconds
        self._names_path = names_path
        self._custom_names = load_device_names(names_path) if names_path else {}
        self._devices: dict[str, Device] = {}
        self._bandwidth: dict[str, BandwidthSample] = {}
        self._wan: WanHealthSample | None = None
        self._subscribers: list[asyncio.Queue[str]] = []
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

    async def replace_driver(self, driver: RouterDriver, *, router: RouterConfig) -> None:
        protected = await asyncio.to_thread(self._resolve_protected_ips, router.host)
        async with self._lock:
            previous = self._driver
            self._driver = driver
            self.router = router
            self._protected_ips = protected
            self._devices = {}
            self._bandwidth = {}
        await asyncio.to_thread(previous.close)
        await self.refresh()

    def capabilities(self) -> DriverCapabilities:
        return self._driver.capabilities()

    def health(self) -> DriverHealth:
        return self._driver.health()

    def snapshot(self) -> Snapshot:
        capabilities = self.capabilities()
        health = self.health()
        host = self.router.host
        return Snapshot(
            devices=list(self._devices.values()),
            bandwidth=list(self._bandwidth.values()),
            wan=self._wan,
            capabilities=capabilities,
            health=health,
            driver=self._driver.name,
            at=time.time(),
            router=RouterView(
                host=host,
                username=self.router.username,
                has_password=bool(self.router.password),
                authenticated=capabilities.requires_credentials and health.ok,
                detail=health.detail,
                admin_url=host if host.startswith("http") else f"http://{host}/",
            ),
        )

    async def start(self) -> None:
        await self.refresh()
        self._task = asyncio.create_task(self._poll_loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await asyncio.to_thread(self._driver.close)

    async def refresh(self) -> None:
        driver = self._driver
        try:
            clients = await asyncio.to_thread(driver.list_clients)
        except UnsupportedError:
            clients = []
        except Exception:
            await self._publish()
            return

        async with self._lock:
            if driver is not self._driver:
                return
            named = [
                _with_custom_name(device, self._custom_names).model_copy(
                    update={"block_protected": device.ip in self._protected_ips}
                )
                for device in clients
            ]
            self._devices = {d.id: d for d in named}
            now = time.time()
            for device in named:
                if device.id not in self._bandwidth:
                    self._bandwidth[device.id] = BandwidthSample(
                        device_id=device.id,
                        rx_bps=None,
                        tx_bps=None,
                        quality=BandwidthQuality.UNAVAILABLE,
                        at=now,
                    )
            stale = set(self._bandwidth) - set(self._devices)
            for key in stale:
                del self._bandwidth[key]
        await self._publish()

    async def set_custom_name(self, *, device_id: str, name: str | None) -> Device:
        async with self._lock:
            device = self._devices.get(device_id)
            if device is None:
                raise DeviceNotFound(device_id)
            cleaned = name.strip() if name else ""
            if cleaned:
                self._custom_names[device_id] = cleaned
                custom = cleaned
            else:
                self._custom_names.pop(device_id, None)
                custom = None
            updated = device.model_copy(update={"custom_name": custom})
            self._devices[device_id] = updated
            names_snapshot = dict(self._custom_names)
            names_path = self._names_path
        if names_path is not None:
            await asyncio.to_thread(save_device_names, names_path, names_snapshot)
        await self._publish()
        return updated

    async def set_wan(self, sample: WanHealthSample) -> None:
        async with self._lock:
            self._wan = sample
        await self._publish()

    async def block(self, *, device_id: str, action: BlockAction) -> BlockResult:
        device = self._devices.get(device_id)
        if device is None:
            raise DeviceNotFound(device_id)
        if action is BlockAction.BLOCK and device.ip in self._protected_ips:
            return BlockResult(
                status="error",
                device_id=device_id,
                action=action,
                detail="refusing to block this computer or the router",
            )
        mac = device.mac
        if not mac:
            return BlockResult(
                status="error",
                device_id=device_id,
                action=action,
                detail="device has no MAC; router filter requires MAC",
            )

        try:
            if action is BlockAction.BLOCK:
                await asyncio.to_thread(self._driver.block, mac)
            else:
                await asyncio.to_thread(self._driver.unblock, mac)
        except UnsupportedError as exc:
            return BlockResult(
                status="unsupported",
                device_id=device_id,
                action=action,
                detail=exc.reason,
            )
        except Exception as exc:
            return BlockResult(
                status="error",
                device_id=device_id,
                action=action,
                detail=str(exc),
            )

        await self.refresh()
        return BlockResult(
            status="ok",
            device_id=device_id,
            action=action,
            detail="applied",
        )

    def subscribe(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=8)
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    async def _poll_loop(self) -> None:
        while True:
            await asyncio.sleep(self._poll_interval)
            await self.refresh()

    async def _publish(self) -> None:
        payload = self.snapshot().model_dump_json()
        dead: list[asyncio.Queue[str]] = []
        for queue in self._subscribers:
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                try:
                    _ = queue.get_nowait()
                    queue.put_nowait(payload)
                except Exception:
                    dead.append(queue)
        for queue in dead:
            self.unsubscribe(queue)


def _with_custom_name(device: Device, names: dict[str, str]) -> Device:
    custom = names.get(device.id)
    if custom == device.custom_name:
        return device
    return device.model_copy(update={"custom_name": custom})
