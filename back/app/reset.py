"""demo.reset — registered by W1 itself.

Resets Senna's whole state (store, chronology, current incident, simulated
replay, fake decors, on_reset handlers), then POSTs /api/scenario/reset to the
three decors (never /admin/scenario/reset, never touching demo_auto or speed),
then broadcasts state.full. One failing decor never fails the reset.
"""

import logging

import httpx

from . import bus, config

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(2.0))
    return _client


def set_client(client: httpx.AsyncClient | None) -> None:
    """Inject the httpx client used for decor calls (tests: MockTransport)."""
    global _client
    _client = client


async def reset_decors() -> dict[str, str]:
    """POST /api/scenario/reset on each decor; per-decor ok/error report."""
    results: dict[str, str] = {}
    for name, url in (
        ("saeiv", config.SAEIV_URL),
        ("siv", config.SIV_URL),
        ("mc", config.MC_URL),
    ):
        try:
            response = await _get_client().post(
                f"{url}/api/scenario/reset", json={}, timeout=2.0
            )
            response.raise_for_status()
            results[name] = "ok"
        except Exception as exc:
            logger.warning("decor %s reset failed: %s", name, exc)
            results[name] = f"error: {exc}"
    return results


async def run_demo_reset() -> dict:
    await bus.reset_state()  # store, chronology, incident, replay, fake decors, on_reset
    decors = await reset_decors()
    await bus.publish("state.full", bus.get_state())
    return {"decors": decors}


@bus.on_command("demo.reset")
async def _on_demo_reset(data) -> dict:
    return await run_demo_reset()
