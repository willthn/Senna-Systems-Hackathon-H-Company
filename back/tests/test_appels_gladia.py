"""POST /api/gladia/session: Gladia live init (mocked, no network, no real key)."""

import json
import logging

import httpx
import pytest

from app import config
from app.appels import gladia
from app.main import app

KEY = "test-key-not-real"


@pytest.fixture(autouse=True)
def reset_gladia(monkeypatch):
    monkeypatch.setattr(config, "GLADIA_API_KEY", KEY)
    yield
    gladia.set_client(None)


@pytest.fixture
def front():
    """The front's call: POST with no body."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def mock_gladia(handler) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    gladia.set_client(httpx.AsyncClient(transport=httpx.MockTransport(wrapped)))
    return seen


async def test_session_returns_the_websocket_url(front):
    seen = mock_gladia(
        lambda r: httpx.Response(
            201, json={"id": "abc", "created_at": "x", "url": "wss://api.gladia.io/v2/live?token=tok"}
        )
    )
    response = await front.post("/api/gladia/session")
    assert response.status_code == 200
    assert response.json()["url"] == "wss://api.gladia.io/v2/live?token=tok"  # what gladia.ts reads

    (request,) = seen
    assert request.method == "POST" and str(request.url) == "https://api.gladia.io/v2/live"
    assert request.headers["x-gladia-key"] == KEY
    body = json.loads(request.content)
    # raw PCM16 mono 16 kHz, as streamed by front/src/call/gladia.ts
    assert (body["encoding"], body["bit_depth"], body["sample_rate"], body["channels"]) == (
        "wav/pcm", 16, 16000, 1,
    )
    assert body["model"] == "solaria-1"
    assert body["language_config"] == {"languages": ["en"], "code_switching": False}
    assert body["messages_config"]["receive_partial_transcripts"] is True
    assert body["messages_config"]["receive_final_transcripts"] is True
    rt = body["realtime_processing"]
    assert rt["custom_vocabulary"] is True and rt["custom_spelling"] is True
    values = [v["value"] for v in rt["custom_vocabulary_config"]["vocabulary"]]
    assert {"République", "Drapeau", "Valmy"} <= set(values)
    assert rt["custom_spelling_config"]["spelling_dictionary"]["1022"]
    assert not any(k.startswith("_") for k in body)


async def test_no_key_gives_503_the_front_can_fall_back_from(front, monkeypatch):
    monkeypatch.setattr(config, "GLADIA_API_KEY", "")
    seen = mock_gladia(lambda r: httpx.Response(201, json={"url": "wss://x"}))
    response = await front.post("/api/gladia/session")
    assert response.status_code == 503
    assert response.json()["error"] == "gladia_unavailable"
    assert seen == []  # nothing sent without a key


@pytest.mark.parametrize(
    "handler",
    [
        lambda r: httpx.Response(500, text="boom"),
        lambda r: httpx.Response(401, json={"message": "bad key"}),
        lambda r: httpx.Response(201, json={"id": "no-url"}),
        lambda r: httpx.Response(201, text="not json"),
        lambda r: (_ for _ in ()).throw(httpx.ConnectTimeout("slow")),
    ],
)
async def test_gladia_failures_give_503(front, handler, caplog):
    mock_gladia(handler)
    with caplog.at_level(logging.DEBUG):
        response = await front.post("/api/gladia/session")
    assert response.status_code == 503
    assert KEY not in response.text and KEY not in caplog.text
