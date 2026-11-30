"""Gladia live (realtime) session for the controller's push-to-talk.

POST https://api.gladia.io/v2/live (header x-gladia-key) returns {"id", "url"}; the front
opens `url` (a WebSocket with a temporary token) and streams raw PCM16 mono 16 kHz.
Config (model, language, vocabulary, spelling) comes from audio/gladia.json; vocabulary and
spelling go under `realtime_processing`. The API key never leaves the back.
"""

import json
import logging

import httpx

from .. import config

logger = logging.getLogger(__name__)

GLADIA_LIVE_URL = "https://api.gladia.io/v2/live"
TIMEOUT_S = 2.5  # the front gives up after 3 s and shows the scripted text
CONFIG_FILE = config.REPO_ROOT / "audio" / "gladia.json"


class GladiaError(RuntimeError):
    """Session could not be created; the front falls back to the scripted text."""


_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT_S))
    return _client


def set_client(client: httpx.AsyncClient | None) -> None:
    global _client
    _client = client


def build_payload() -> dict:
    """Body of POST /v2/live from audio/gladia.json ("_" keys are notes)."""
    cfg = {
        k: v
        for k, v in json.loads(CONFIG_FILE.read_text(encoding="utf-8")).items()
        if not k.startswith("_")
    }
    realtime: dict = {}
    if cfg.get("custom_vocabulary_config"):
        realtime["custom_vocabulary"] = True
        realtime["custom_vocabulary_config"] = cfg["custom_vocabulary_config"]
    if cfg.get("custom_spelling_config"):
        realtime["custom_spelling"] = True
        realtime["custom_spelling_config"] = cfg["custom_spelling_config"]
    return {
        "encoding": "wav/pcm",
        "bit_depth": 16,
        "sample_rate": 16000,
        "channels": 1,
        "model": cfg.get("model", "solaria-1"),
        "language_config": {
            "languages": [cfg.get("language", "en")],
            "code_switching": False,
        },
        "realtime_processing": realtime,
        "messages_config": {
            "receive_partial_transcripts": True,
            "receive_final_transcripts": True,
            "receive_speech_events": False,
            "receive_pre_processing_events": False,
            "receive_realtime_processing_events": False,
            "receive_post_processing_events": False,
            "receive_acknowledgments": False,
            "receive_errors": True,
            "receive_lifecycle_events": False,
        },
    }


async def create_session() -> dict:
    """Create a live session -> {"url": "wss://...", "session_id": "..."}. Raises GladiaError."""
    key = config.GLADIA_API_KEY
    if not key:
        raise GladiaError("GLADIA_API_KEY is not set")
    try:
        response = await _get_client().post(
            GLADIA_LIVE_URL,
            json=build_payload(),
            headers={"x-gladia-key": key},
            timeout=TIMEOUT_S,
        )
        response.raise_for_status()
        body = response.json()
        url = body["url"]
        if not isinstance(url, str) or not url:
            raise ValueError("empty url")
        return {"url": url, "session_id": body.get("id")}
    except Exception as exc:
        # never log the key or the response body (it carries a token)
        logger.warning("Gladia session failed: %s", type(exc).__name__)
        raise GladiaError(f"Gladia session failed: {type(exc).__name__}") from exc
