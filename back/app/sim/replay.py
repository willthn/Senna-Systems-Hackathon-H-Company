"""MODE=rejeu: replay contrat/scenario_demo.jsonl through bus.publish(),
respecting the ts deltas divided by REPLAY_SPEED. demo.reset restarts it."""

import asyncio
import json
import logging

from .. import bus, config

logger = logging.getLogger(__name__)

SCENARIO_PATH = config.REPO_ROOT / "contrat" / "scenario_demo.jsonl"

_task: asyncio.Task | None = None
_active = False


def _ts_to_seconds(ts: str) -> int:
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


async def _run() -> None:
    lines = [
        line
        for line in SCENARIO_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    prev: int | None = None
    for line in lines:
        event = json.loads(line)
        ts = str(event["ts"])
        cur = _ts_to_seconds(ts)
        if prev is not None and cur > prev:
            await asyncio.sleep((cur - prev) / config.REPLAY_SPEED)
        bus.set_clock(ts)
        await bus.publish(str(event["type"]), event["data"])
        prev = cur
    logger.info("replay finished (%d events)", len(lines))


def start() -> None:
    global _task, _active
    _active = True
    if _task is None or _task.done():
        _task = asyncio.create_task(_run())


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
        _task = None


@bus.on_reset
async def _restart() -> None:
    if not _active:
        return  # replay never started (tests, other modes)
    await stop()
    start()
