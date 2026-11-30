"""Senna back — FastAPI entry point.

uv run uvicorn app.main:app --port 8001
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import access, bus, config, hosting
from . import reset as _demo_reset  # noqa: F401  (registers the demo.reset handler)
from .cerveau import make_router as make_brain_router
from .contract import REPO_ROOT
from . import executeur  # noqa: F401  (W3: registers the action.* handlers)
from .observateurs import detection  # noqa: F401  (registers on_change/on_reset)
from .observateurs import start as start_observers
from .observateurs import stop as stop_observers
from .appels import router as appels_router  # after observateurs: incident.detected precedes call.inbound
from . import demo_driver  # POST /api/demo/start + the automatic 1015 request
from . import auto_approve  # noqa: F401  (proposed actions start by themselves; AUTO_APPROVE=off disables)
from .rapport import make_router as make_report_router
from .sim import decors as sim_decors
from .sim import replay as sim_replay

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.MODE in ("reel", "simule"):
        start_observers()
    if config.MODE == "rejeu":
        sim_replay.start()
    yield
    await stop_observers()
    await sim_replay.stop()


app = FastAPI(title="Senna", lifespan=lifespan)
access.install(app)  # login protection (hosting): only with DEMO_LOGIN_EMAIL + DEMO_LOGIN_PASSWORD; before CORS

_CORS_ORIGINS = [
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5171, 5172, 5173, 5174)
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS + hosting.cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ webSocket


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    bus.add_ws(websocket)
    try:
        await websocket.send_json(
            {
                "type": "state.full",
                "ts": bus.now_ts(),
                "data": bus.get_state().model_dump(mode="json"),
            }
        )
        # decors.status rides right after state.full once the contract has it
        status_message = bus.decors_status_message()
        if status_message is not None:
            await websocket.send_json(status_message)
        # A confirmation still pending is not part of state.full: a cockpit that reloads
        # meanwhile gets the same action.confirmation_requested again, with its original ts
        # (the back still refuses at the original deadline, so the countdown stays honest).
        for envelope in executeur.pending_confirmations():
            await websocket.send_json(envelope)
        # Commands go through POST /api/command; just hold the socket open.
        # receive_text() raises WebSocketDisconnect on a clean close.
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("websocket error")
    finally:
        bus.remove_ws(websocket)


# ------------------------------------------------------------------ http api


@app.post("/api/command")
async def command_endpoint(payload: dict):
    try:
        return await bus.dispatch_command(payload)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=jsonable_encoder(exc.errors(include_context=False, include_url=False)),
        ) from exc


@app.post("/api/demo/reset")
async def demo_reset_endpoint():
    return await bus.dispatch_command({"type": "demo.reset", "data": {}})


@app.get("/api/state")
async def state_endpoint():
    return bus.get_state().model_dump(mode="json")


@app.get("/api/decors")
async def decors_endpoint():
    return bus.decor_status()


@app.get("/api/health")
async def health_endpoint():
    return {"ok": True, "mode": config.MODE}


@app.get("/api/actions/{action_id}/frames")
async def action_frames_endpoint(action_id: str):
    entry = executeur.frames_of(action_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="no frame for this action")
    return {
        "action_id": action_id,
        "run": entry["run"],
        "frames": [
            {
                "index": f["index"],
                "url": f"/api/actions/{action_id}/frames/{f['index']}.png?run={entry['run']}",
                "ts": f["ts"],
                "next_action": f["next_action"],
            }
            for f in entry["frames"]
        ],
    }


@app.get("/api/actions/{action_id}/frames/{index:int}.png")
async def action_frame_endpoint(action_id: str, index: int, run: int | None = None):
    png = executeur.frame_png(action_id, index, run)
    if png is None:
        raise HTTPException(status_code=404, detail="frame is gone")
    # index + run are unique: the image never changes
    return Response(content=png, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=3600, immutable"})


@app.get("/api/actions/{action_id}/screenshot")
async def action_screenshot_endpoint(action_id: str):
    """Alias of the latest frame."""
    png = executeur.latest_screenshot(action_id)
    if png is None:
        raise HTTPException(status_code=404, detail="no screenshot for this action")
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/api/incidents/{incident_id}/chronology")
async def chronology_endpoint(incident_id: str):
    entries = bus.get_chronology(incident_id)
    if entries is None:
        raise HTTPException(status_code=404, detail="unknown incident")
    return entries


# ------------------------------------------------------------------ report + static + sim

app.include_router(make_report_router(bus.get_chronology))
app.include_router(make_brain_router())
app.include_router(appels_router)
app.include_router(demo_driver.router)

# Legacy call audio for the front (missing mp3 files are fine).
app.mount(
    "/audio",
    StaticFiles(directory=REPO_ROOT / "audio", check_dir=False),
    name="audio",
)

if config.MODE in ("simule", "rejeu"):
    # Fake decors: simule observers poll them; rejeu only needs them so that
    # demo.reset / scenario calls stay on localhost and never hit live decors.
    for name, sub_app in sim_decors.build_apps().items():
        app.mount(f"/sim/{name}", sub_app)

hosting.install(app)  # serves the built cockpit (front/dist) at / when it exists
