"""FastAPI router for the incident report: GET /api/report/{incident_id}[.pdf]."""

from __future__ import annotations

import inspect
from typing import Callable

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from .report import build_report, render_markdown, render_pdf


def make_router(get_chronology: Callable[[str], list[dict] | None]) -> APIRouter:
    """`get_chronology(incident_id)` returns the incident's event envelopes (or None)."""
    router = APIRouter(tags=["report"])

    async def _report(incident_id: str) -> dict:
        chronology = get_chronology(incident_id)
        if inspect.isawaitable(chronology):
            chronology = await chronology
        if not chronology:
            raise HTTPException(status_code=404, detail=f"Unknown incident: {incident_id}")
        return build_report(incident_id, list(chronology))

    # Declared first: otherwise "/api/report/{incident_id}" would swallow "inc_1022.pdf".
    @router.get("/api/report/{incident_id}.pdf", response_class=Response)
    async def report_pdf(incident_id: str) -> Response:
        pdf = render_pdf(await _report(incident_id))
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="incident_report_{incident_id.upper()}.pdf"'})

    @router.get("/api/report/{incident_id}", response_class=Response)
    async def report_markdown(incident_id: str) -> Response:
        return Response(render_markdown(await _report(incident_id)), media_type="text/markdown; charset=utf-8")

    return router
