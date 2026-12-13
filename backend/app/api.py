from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import RouterConfig, clear_router_password, save_router_login
from app.domain import (
    BlockAction,
    BlockResult,
    Device,
    DeviceNotFound,
    DriverCapabilities,
    DriverHealth,
    Snapshot,
)
from app.drivers import signed_out_driver
from app.drivers.zte_f670 import ZteF670Driver


class BlockBody(BaseModel):
    action: BlockAction = Field(description="block or unblock")


class DeviceNameBody(BaseModel):
    name: str | None = Field(
        default=None,
        description="Custom display name. Empty or null clears the override.",
    )


class DeviceNameResult(BaseModel):
    snapshot: Snapshot


class BlockDeviceResult(BlockResult):
    snapshot: Snapshot


class RouterLoginBody(BaseModel):
    host: str = Field(default="192.168.1.1")
    username: str = Field(default="admin")
    password: str = Field(min_length=1)
    persist: bool = True


class RouterLoginResult(BaseModel):
    ok: bool
    detail: str
    snapshot: Snapshot


def build_router() -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/health")
    async def health(request: Request) -> DriverHealth:
        return request.app.state.store.health()

    @router.get("/capabilities")
    async def capabilities(request: Request) -> DriverCapabilities:
        return request.app.state.store.capabilities()

    @router.get("/snapshot")
    async def snapshot(request: Request) -> Snapshot:
        return request.app.state.store.snapshot()

    @router.post("/router/login")
    async def router_login(body: RouterLoginBody, request: Request) -> RouterLoginResult:
        store = request.app.state.store
        credentials = RouterConfig(
            host=body.host.strip() or store.router.host,
            username=body.username.strip() or store.router.username,
            password=body.password,
        )
        driver, detail = await asyncio.to_thread(ZteF670Driver.sign_in, credentials)
        if driver is not None:
            await store.replace_driver(driver, router=credentials)
            if body.persist:
                await asyncio.to_thread(
                    save_router_login,
                    request.app.state.config_path,
                    driver=driver.name,
                    router=credentials,
                )
        return RouterLoginResult(ok=driver is not None, detail=detail, snapshot=store.snapshot())

    @router.post("/router/logout")
    async def router_logout(request: Request) -> RouterLoginResult:
        store = request.app.state.store
        signed_out = store.router.model_copy(update={"password": ""})
        await store.replace_driver(
            signed_out_driver(request.app.state.config), router=signed_out
        )
        await asyncio.to_thread(clear_router_password, request.app.state.config_path)
        return RouterLoginResult(ok=True, detail="signed out", snapshot=store.snapshot())

    @router.get("/devices")
    async def devices(request: Request) -> list[Device]:
        return request.app.state.store.snapshot().devices

    @router.post("/devices/{device_id}/block")
    async def block_device(device_id: str, body: BlockBody, request: Request) -> BlockDeviceResult:
        store = request.app.state.store
        try:
            result = await store.block(device_id=device_id, action=body.action)
        except DeviceNotFound:
            raise HTTPException(status_code=404, detail="device not found") from None
        return BlockDeviceResult(**result.model_dump(), snapshot=store.snapshot())

    @router.put("/devices/{device_id}/name")
    async def rename_device(
        device_id: str, body: DeviceNameBody, request: Request
    ) -> DeviceNameResult:
        store = request.app.state.store
        try:
            await store.set_custom_name(device_id=device_id, name=body.name)
        except DeviceNotFound:
            raise HTTPException(status_code=404, detail="device not found") from None
        return DeviceNameResult(snapshot=store.snapshot())

    @router.get("/events")
    async def events(request: Request) -> StreamingResponse:
        store = request.app.state.store

        async def event_stream():
            queue = store.subscribe()
            try:
                yield f"data: {store.snapshot().model_dump_json()}\n\n"
                while True:
                    yield f"data: {await queue.get()}\n\n"
            finally:
                store.unsubscribe(queue)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return router
