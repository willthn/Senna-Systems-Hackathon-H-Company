"""Deco observers: poll GET {URL}/api/state every second, diff watched keys,
fire bus.on_change handlers, and track decor health for GET /api/decors.

A down decor never crashes the loop — it is reported through decor status. The log gets
one warning when a decor goes down and one info line when it comes back, never one line
per failed poll (an unreachable URL would otherwise flood it twice a second).
"""

import asyncio
import logging

import httpx

from .. import bus, config
from . import detection  # noqa: F401  (registers on_change/on_reset handlers)

logger = logging.getLogger(__name__)

POLL_INTERVAL_S = 1.0
HTTP_TIMEOUT_S = 2.0

# decor -> decor state key -> bus change key
WATCHED: dict[str, dict[str, str]] = {
    "saeiv": {
        "saeiv.etape": "etape",
        "saeiv.ordres": "ordres",
        "saeiv.sections_occupees": "sections_occupees",
        "saeiv.alarmes": "alarmes",
        "saeiv.terminus_partiels": "terminus_partiels",
        "saeiv.demande_1015_en_attente": "demande_1015_en_attente",
    },
    "siv": {"siv.messages": "messages"},
    "mc": {"mc.evenements": "evenements"},
}

DECOR_URLS: dict[str, str] = {
    "saeiv": config.SAEIV_URL,
    "siv": config.SIV_URL,
    "mc": config.MC_URL,
}


async def ingest(name: str, state: dict) -> None:
    """Store a fresh decor state, fire on_change for watched keys that changed."""
    old = bus.decor_state(name)
    bus.set_decor_state(name, state)
    for key, field in WATCHED[name].items():
        new_value = state.get(field)
        old_value = old.get(field) if isinstance(old, dict) else None
        if new_value != old_value:
            await bus.fire_change(key, new_value, old_value)
    await bus.report_decor_status(name, ok=True)


_down: set[str] = set()  # decors whose last poll failed (drives the down / back log lines)


async def poll_once(name: str, url: str, client: httpx.AsyncClient) -> bool:
    """One GET /api/state: ingest it, or record the failure. Returns True when it succeeded."""
    try:
        response = await client.get(f"{url}/api/state")
        response.raise_for_status()
        state = response.json()
        if not isinstance(state, dict):
            raise ValueError(f"{name} /api/state is not a JSON object")
        await ingest(name, state)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        if name not in _down:
            _down.add(name)
            logger.warning("decor %s is down: %s", name, exc)
        else:
            logger.debug("decor %s still down: %s", name, exc)
        await bus.report_decor_status(name, ok=False, error=str(exc)[:300])
        return False
    if name in _down:
        _down.discard(name)
        logger.info("decor %s is back", name)
    return True


async def _poll(name: str, url: str, client: httpx.AsyncClient) -> None:
    while True:
        await poll_once(name, url, client)
        await asyncio.sleep(POLL_INTERVAL_S)


async def run() -> None:
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_S) as client:
        await asyncio.gather(
            *(_poll(name, url, client) for name, url in DECOR_URLS.items())
        )


_task: asyncio.Task | None = None


def start() -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(run())


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
        _task = None
