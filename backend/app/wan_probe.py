from __future__ import annotations

import asyncio
import statistics
import time

from app.domain import WanHealthSample
from app.store import DeviceStore


async def probe_once(target: str) -> WanHealthSample:
    samples: list[float] = []
    losses = 0
    rounds = 4
    for _ in range(rounds):
        started = time.perf_counter()
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(target, 443),
                timeout=1.5,
            )
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            del reader
            samples.append((time.perf_counter() - started) * 1000.0)
        except Exception:
            losses += 1
        await asyncio.sleep(0.05)

    if samples:
        latency = statistics.mean(samples)
        jitter = statistics.pstdev(samples) if len(samples) > 1 else 0.0
    else:
        latency = 0.0
        jitter = 0.0

    return WanHealthSample(
        latency_ms=round(latency, 2),
        jitter_ms=round(jitter, 2),
        loss_pct=round(100.0 * losses / rounds, 1),
        download_mbps=None,
        at=time.time(),
    )


async def wan_probe_loop(
    store: DeviceStore,
    *,
    target: str,
    interval_seconds: float,
) -> None:
    while True:
        try:
            sample = await probe_once(target)
            await store.set_wan(sample)
        except Exception:
            pass
        await asyncio.sleep(interval_seconds)
