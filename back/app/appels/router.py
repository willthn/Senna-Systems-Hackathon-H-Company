"""POST /api/gladia/session — what the front's call/gladia.ts expects."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from . import gladia

router = APIRouter()


@router.post("/api/gladia/session")
async def gladia_session():
    """200 {"url": "wss://..."} or 503 {"error": ...}: the front then shows the scripted text."""
    try:
        return await gladia.create_session()
    except gladia.GladiaError as exc:
        return JSONResponse(status_code=503, content={"error": "gladia_unavailable", "detail": str(exc)})
