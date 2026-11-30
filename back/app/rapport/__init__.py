"""Incident report (chantier D1)."""

from .report import build_report, render_markdown, render_pdf
from .router import make_router

__all__ = ["build_report", "render_markdown", "render_pdf", "make_router"]
