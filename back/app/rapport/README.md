# Incident report (chantier D1)

Turns the chronology of one incident (the contract event envelopes `{"type", "ts", "data"}`
of `contrat/events.md`, `state.full` excluded) into an English incident report, in Markdown
and PDF. Legacy French UI labels quoted in actions stay verbatim.

Report sections: header (network, line, vehicle, location, date, start, end, duration),
summary (incident, procedure, outcome), timeline minute by minute, actions table (software,
final status, mode, verified, agent steps), safety block, handover notes.

## API

```python
from app.rapport import build_report, render_markdown, render_pdf, make_router

report = build_report("inc_1022", chronology, handover_notes=None)  # -> dict
md: str = render_markdown(report)
pdf: bytes = render_pdf(report)
```

HTTP routes (from `make_router(get_chronology)`, the chronology provider is injected):

| Route | Response |
|---|---|
| `GET /api/report/{incident_id}.pdf` | `application/pdf` |
| `GET /api/report/{incident_id}` | `text/markdown; charset=utf-8` |

404 when `get_chronology(incident_id)` returns `None` or an empty list. The provider may be
sync or async.

## Mount (W1)

```python
from app.rapport import make_router

app.include_router(make_router(bus.get_chronology))
```

## Dependencies

- `fastapi>=0.115,<1`
- `reportlab>=4.2,<5` (pure Python, built-in Helvetica, no system deps)
- tests only: `httpx>=0.27,<1`, `pytest>=8,<9` (`pydantic>=2,<3` comes with FastAPI)

The line and date come from `contrat/donnees-communes.json` (`rames`, `date_demo`), read
from the repo root. No network calls.

## Test

From `back/`:

```bash
uv run --no-project --python 3.12 --with "fastapi>=0.115,<1" --with "httpx>=0.27,<1" \
  --with "reportlab>=4.2,<5" --with "pydantic>=2,<3" --with "pytest>=8,<9" pytest app/rapport -q
```

## PDF design

`render_pdf` draws an A4 document: header band with the Senna logo (vector, from
`assets/senna-logo.svg`, a copy of `front/src/live/senna-logo.svg`, parsed by `logo.py` with no
extra dependency), key-facts grid, summary, minute-by-minute timeline with subtle category chips,
actions table (status chip, verification mark), safety block in a red tint, handover notes, and a
footer with "Senna Systems · incident report" and "Page x of y". Fonts are the built-in Helvetica
(cp1252: é è à ’ “ ” — render correctly).
