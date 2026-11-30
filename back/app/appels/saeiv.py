"""POSTs to the SAEIV scenario routes (2 s timeout, never raises into the bus)."""

import logging

import httpx

from .. import config

logger = logging.getLogger(__name__)

TIMEOUT_S = 2.0

_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT_S))
    return _client


def set_client(client: httpx.AsyncClient | None) -> None:
    """Inject the httpx client (tests: MockTransport / ASGITransport)."""
    global _client
    _client = client


async def post_scenario(step: str) -> bool:
    """POST {SAEIV_URL}/api/scenario/<step> with a JSON {} body. True when it succeeded."""
    url = f"{config.SAEIV_URL}/api/scenario/{step}"
    try:
        response = await _get_client().post(url, json={}, timeout=TIMEOUT_S)
        response.raise_for_status()
        logger.info("SAEIV scenario %s ok", step)
        return True
    except Exception as exc:
        logger.warning("SAEIV scenario %s failed: %s", step, exc)
        return False
