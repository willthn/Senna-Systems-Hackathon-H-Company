"""Senna logo for the PDF: the repo's SVG drawn as a vector reportlab form.

The logo only uses absolute M/C/L/H/V/Z path commands, so a ~30-line parser is enough:
no svglib/lxml dependency, no raster asset, nothing extra to install in the slim Docker image.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

LOGO_SVG = Path(__file__).resolve().parent / "assets" / "senna-logo.svg"
FORM_NAME = "senna_logo"

_TOKEN = re.compile(r"[MCLHVZ]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?")
_ARITY = {"M": 2, "L": 2, "C": 6, "H": 1, "V": 1, "Z": 0}


@lru_cache(maxsize=1)
def load_logo() -> tuple[tuple[float, float, float, float], list[list[tuple]]]:
    """(viewBox x, y, w, h), subpaths as [("M", x, y), ("C", x1, y1, x2, y2, x, y), ..., ("Z",)]."""
    svg = LOGO_SVG.read_text(encoding="utf-8")
    box = tuple(float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split())
    subpaths: list[list[tuple]] = []
    for d in re.findall(r'\sd="([^"]+)"', svg):
        tokens, i, cmd, x, y = _TOKEN.findall(d), 0, "", 0.0, 0.0
        current: list[tuple] = []
        while i < len(tokens):
            if tokens[i] in _ARITY:
                cmd, i = tokens[i], i + 1
                if cmd == "Z":
                    current.append(("Z",))
                    continue
            args = [float(t) for t in tokens[i:i + _ARITY[cmd]]]
            i += _ARITY[cmd]
            if cmd == "H":
                x = args[0]
                current.append(("L", x, y))
            elif cmd == "V":
                y = args[0]
                current.append(("L", x, y))
            else:
                x, y = args[-2], args[-1]
                current.append(("M" if cmd == "M" else cmd, *args))
                if cmd == "M":
                    cmd = "L"  # extra pairs after M are implicit lineto
        subpaths.append(current)
    return box, subpaths  # type: ignore[return-value]


def logo_aspect() -> float:
    _, _, w, h = load_logo()[0]
    return w / h


def define_logo_form(canvas, color) -> None:
    """Register the logo as a Form XObject (drawn once per document, reused on every page)."""
    (vx, vy, vw, vh), subpaths = load_logo()
    canvas.beginForm(FORM_NAME, 0, 0, vw, vh)
    canvas.setFillColor(color)
    for sub in subpaths:
        path = canvas.beginPath()
        for seg in sub:
            op = seg[0]
            if op == "M":
                path.moveTo(seg[1] - vx, vy + vh - seg[2])
            elif op == "L":
                path.lineTo(seg[1] - vx, vy + vh - seg[2])
            elif op == "C":
                a, b, c, d, e, f = seg[1:]
                path.curveTo(a - vx, vy + vh - b, c - vx, vy + vh - d, e - vx, vy + vh - f)
            else:
                path.close()
        canvas.drawPath(path, stroke=0, fill=1)
    canvas.endForm()


def draw_logo(canvas, x: float, y: float, width: float) -> None:
    """Draw the registered logo with its bottom-left corner at (x, y), `width` points wide."""
    vw = load_logo()[0][2]
    scale = width / vw
    canvas.saveState()
    canvas.translate(x, y)
    canvas.scale(scale, scale)
    canvas.doForm(FORM_NAME)
    canvas.restoreState()
