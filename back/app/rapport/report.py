"""Incident report (chantier D1): build, Markdown and PDF rendering.

Input: the chronology of one incident, i.e. the contract event envelopes
{"type", "ts", "data"} broadcast by the back (contrat/events.md), state.full excluded.
Everything is in English; legacy French UI labels quoted inside actions stay verbatim.
"""

from __future__ import annotations

import copy
import io
import json
import re
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

REPO_ROOT = Path(__file__).resolve().parents[3]
SHARED_DATA = REPO_ROOT / "contrat" / "donnees-communes.json"

NETWORK = "Emirates network (Réseau Emirates Multimodalité)"

SOFTWARE = {
    "saeiv": "SAEIV",
    "siv": "SIV",
    "main_courante": "main courante",
    "passation": "handover sheet",
    "call": "phone call",
}

# Targets whose final click Senna validates itself (executeur AUTO_CONFIRM_TARGETS default): no
# confirmation card for the regulator, the agent's work is checked by Senna.
AUTO_CONFIRM_TARGETS = ("siv", "main_courante")
LEGACY_TARGETS = ("saeiv", "siv", "main_courante")
CANCEL_ACTION_ID = "act_cancel_pass_1015"  # proposed by the back once the safety block is cleared

SPEAKERS = {"driver": "Driver", "supervisor": "Field supervisor", "senna": "Senna", "controller": "Controller"}

# A finished report never says that something is still pending: such sentences are dropped.
_STALE = re.compile(r"\b(pending|not yet|yet|in progress|ongoing|unknown)\b", re.I)

STATUS_LABEL = {
    "proposed": "proposed",
    "approved": "approved",
    "running": "running",
    "awaiting_confirmation": "awaiting confirmation",
    "done": "done",
    "failed": "failed",
    "rejected": "rejected",
    "stopped": "stopped",
}


# ---------------------------------------------------------------- helpers


@lru_cache(maxsize=1)
def _shared_data() -> dict:
    try:
        return json.loads(SHARED_DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _line_of(vehicle: str | None) -> str | None:
    for tram in _shared_data().get("rames", []):
        if tram.get("parc") == vehicle:
            return tram.get("ligne")
    return None


def _seconds(ts: str) -> int:
    h, m, s = (int(x) for x in ts.split(":"))
    return h * 3600 + m * 60 + s


def _duration_s(start: str | None, end: str | None) -> int:
    if not start or not end:
        return 0
    d = _seconds(end) - _seconds(start)
    return d + 86400 if d < 0 else d


def _fmt_duration(seconds: int) -> str:
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h} h {m:02d} min {s:02d} s"
    return f"{m} min {s:02d} s"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _yes_no(verified: bool | None) -> str:
    return {True: "yes", False: "no"}.get(verified, "unknown")


def _person(call: dict | None) -> str:
    if not call:
        return "unknown caller"
    who = f"{call.get('role', 'caller')} {call.get('caller', '')}".strip()
    vehicle = call.get("vehicle")
    return f"{who} (tram {vehicle})" if vehicle else who


def _sentences(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+", text or "") if p.strip()]


def _fresh_summary(text: str, confirmed: str) -> str:
    """The agent's summary without the sentences that were only true while the call was going on
    ("Urgent call pending", "the call is still in progress, injuries ... not yet known").
    When some were dropped, what the driver finally confirmed is appended."""
    kept = [x for x in _sentences(text) if not _STALE.search(x)]
    if len(kept) < len(_sentences(text)) and confirmed:
        kept.append(confirmed)
    return " ".join(kept)


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _stop_codes(location: str) -> list[tuple[str, str]]:
    """'REP-DRA V1 (République - Drapeau, track 1)' -> [('REP', 'République'), ('DRA', 'Drapeau')]."""
    m = re.match(r"\s*([A-Z]{2,4})-([A-Z]{2,4})\b.*?\(([^,()]+?)\s+-\s+([^,()]+?)(?:,[^()]*)?\)", location or "")
    return [(m.group(1), m.group(3).strip()), (m.group(2), m.group(4).strip())] if m else []


def _turn_line(call: dict, turn: dict) -> str:
    who, caller = SPEAKERS.get(turn.get("speaker"), str(turn.get("speaker", "")).capitalize()), call.get("caller", "")
    text = f"\u201c{turn.get('transcript') or turn.get('text', '')}\u201d"
    if turn.get("speaker") == "senna":
        return f"Senna to {caller}: {text}"
    return f"{who} {caller}: {text}".replace("  ", " ")


def _verification(action: dict, verified: bool | None) -> str:
    software = SOFTWARE.get(action.get("target"), action.get("target") or "software")
    if verified is True:
        return "verified" if action.get("target") == "call" else f"verified in {software}"
    if verified is False:
        return f"NOT verified in {software}"
    return "verification unknown"


# ---------------------------------------------------------------- build


def _safety_line(row: dict, block: dict) -> str:
    """'Dangerous order: tram 1015 cleared into an occupied section. Tram 1015 stopped by the regulator.'"""
    if row["status"] != "cleared":
        return f"{row['title']}. Not cleared."
    return f"{row['title']}. {_cap(_block_cleared_line(block, block).removeprefix('Block cleared: '))}."


def _cleared_text(block: dict) -> str:
    text = block["resolution"]
    return f"{text.rstrip('.')} (at {block['cleared_at']})" if block["cleared_at"] else text


def _pass_order(action: dict | None) -> str | None:
    """What became of the cancel action: it carries its own time (the agent does it after the block)."""
    if not action:
        return None
    status, ts = action["status"], action.get("done_ts") or action.get("last_ts")
    when = f" at {ts}" if ts else ""
    if status == "done":
        return f"Cancelled in the SAEIV{when} ({_verification(action, action['verified'])})"
    return f"Cancel action {STATUS_LABEL.get(status, status)}{when}"


def _decided_by(block: dict) -> str | None:
    """"the regulator" / "Senna, after 10 s without a decision": who stopped the dangerous tram."""
    who = block.get("stopped_by")
    if who == "regulator":
        return "the regulator"
    if who == "senna":
        delay = block.get("auto_stop_s")
        return f"Senna, after {delay:g} s without a decision" if delay else "Senna, without a decision"
    return None


def _block_cleared_line(block: dict, cleared: dict) -> str:
    vehicle = block.get("vehicle")
    who = cleared.get("stopped_by")
    if vehicle and who == "regulator":
        return f"Block cleared: tram {vehicle} stopped by the regulator"
    if vehicle and who == "senna":
        return f"Block cleared: tram {vehicle} stopped by {_decided_by(block)}"
    return f"Block cleared: {cleared.get('resolution', '')}"


def build_report(incident_id: str, chronology: list[dict], handover_notes: list[str] | None = None) -> dict:
    """Turn an incident chronology (contract event envelopes) into a report dict."""
    events = [e for e in chronology if e.get("type") not in ("state.full", "decors.status")]

    incident: dict = {}
    procedure: dict = {}
    calls: dict[str, dict] = {}
    call_status: dict[str, str] = {}
    actions: dict[str, dict] = {}  # insertion order = proposal order
    blocks: dict[str, dict] = {}
    recap_ts: str | None = None
    recap_notes: list[str] = []
    entries: list[tuple[str, str]] = []
    spoken: set[tuple[str, int]] = set()  # (call_id, turn index) already written to the timeline
    finals: set[tuple[str, int]] = set()  # final transcripts already written (a resend is ignored)
    answers: dict[int, str] = {}  # procedure.question_answered: question index -> driver's answer

    def action(action_id: str) -> dict:
        if action_id not in actions:
            actions[action_id] = {
                "action_id": action_id, "title": action_id, "target": None,
                "status": "proposed", "mode": "agent", "verified": None, "steps": set(),
                "fallback_noted": False, "checked_noted": False, "done_ts": None, "last_ts": None,
            }
        return actions[action_id]

    for event in events:
        etype, ts, data = event.get("type"), event.get("ts", ""), event.get("data") or {}
        line: str | None = None
        extra: list[str] = []  # more lines at the same time, after `line`

        if etype == "incident.detected":
            incident = data
            line = f"Incident detected: {data.get('title', '')}"
            if data.get("location"):
                line += f" \u2014 {data['location']}"

        elif etype in ("call.inbound", "call.outbound"):
            calls[data.get("id", "")] = data
            call_status[data.get("id", "")] = data.get("status", "ringing")
            if etype == "call.inbound":
                line = f"Inbound call from {_person(data)}"
            else:
                line = f"Outbound call placed by Senna to {_person(data)}"

        elif etype == "call.updated":
            cid, status = data.get("call_id", ""), data.get("status")
            previous = call_status.get(cid)
            call_status[cid] = status
            call = calls.get(cid)
            if status == "active" and previous != "active":
                verb = "answered" if (call or {}).get("direction", "inbound") == "inbound" else "connected"
                line = f"Call {verb}: {_person(call)}"
            elif status == "ended" and previous != "ended":
                line = f"Call with {_person(call)} ended"
            turn_no = data.get("current_turn")
            if status == "active" and turn_no is not None and (cid, turn_no) not in spoken:
                spoken.add((cid, turn_no))  # the driver's / supervisor's / Senna's line, when it is heard
                turn = next((t for t in (call or {}).get("turns", []) if t.get("index") == turn_no), None)
                if turn and turn.get("speaker") != "controller":  # the controller's come with the transcript
                    extra.append(_turn_line(call or {}, turn))

        elif etype == "call.transcript" and data.get("final"):
            key = (data.get("call_id", ""), data.get("index"))
            if key in finals:
                continue
            finals.add(key)
            call = calls.get(data.get("call_id", ""))
            speaker = "Controller"
            for turn in (call or {}).get("turns", []):
                if turn.get("index") == data.get("index"):
                    speaker = (turn.get("speaker") or "controller").capitalize()
            target = (call or {}).get("caller") or data.get("call_id", "")
            line = f"{speaker} to {target}: \u201c{data.get('text', '')}\u201d"

        elif etype == "procedure.proposed":
            procedure = dict(data)
            line = f"Procedure proposed: '{data.get('title', '')}'"

        elif etype == "procedure.question_answered":
            if isinstance(data.get("index"), int) and data.get("answer"):
                answers[data["index"]] = str(data["answer"])

        elif etype == "procedure.confirmed":
            procedure["status"] = "confirmed"
            title = procedure.get("title") or data.get("procedure_id", "")
            line = f"Procedure '{title}' confirmed by the controller"

        elif etype == "context.linkup":
            n_routes, n_sources = len(data.get("routes", [])), len(data.get("sources", []))
            line = (f"Replacement routes found with Linkup: {_plural(n_routes, 'route')}, "
                    f"{_plural(n_sources, 'source')}")

        elif etype == "action.proposed":
            a = action(data.get("id", ""))
            a.update(title=data.get("title", a["title"]), target=data.get("target"),
                     status=data.get("status", "proposed"), mode=data.get("mode", "agent"),
                     verified=data.get("verified"))
            software = SOFTWARE.get(a["target"], a["target"])
            line = f"Action proposed: {a['title']} ({software})"

        elif etype == "action.updated":
            a = action(data.get("action_id", ""))
            previous = a["status"]
            status, mode = data.get("status", previous), data.get("mode", a["mode"])
            a.update(status=status, mode=mode, verified=data.get("verified"), last_ts=ts)
            if status == "done":
                a["done_ts"] = ts
            software = SOFTWARE.get(a["target"], a["target"])
            auto_confirmed = a["target"] in AUTO_CONFIRM_TARGETS
            if mode == "fallback" and not a["fallback_noted"]:
                a["fallback_noted"] = True
                if status != "done":
                    line = (f"Fallback: Senna executes '{a['title']}' directly through the "
                            f"{software} API (no agent)")
            if line is None and status != previous:
                if status == "approved":
                    line = f"Action started automatically by Senna: {a['title']}"
                elif status == "running" and previous == "awaiting_confirmation":
                    a["checked_noted"] = True
                    who = "checked and validated by Senna" if auto_confirmed else "validated by the controller"
                    line = f"Final click {who}: {a['title']}"
                elif status == "done":
                    if auto_confirmed and not a["checked_noted"]:
                        a["checked_noted"] = True
                        entries.append((ts, f"Final click checked and validated by Senna: {a['title']}"))
                    how = " in fallback mode (direct API, no agent)" if mode == "fallback" else ""
                    line = f"Action done{how}: {a['title']} \u2014 {_verification(a, a['verified'])}"
                elif status == "failed":
                    line = f"Action failed: {a['title']} \u2014 {_verification(a, a['verified'])}"
                elif status == "rejected":
                    line = f"Action rejected by the controller: {a['title']}"
                elif status == "stopped":
                    line = f"Action stopped: {a['title']}"

        elif etype == "action.step":
            action(data.get("action_id", ""))["steps"].add(data.get("n"))

        elif etype == "action.confirmation_requested":
            a = action(data.get("action_id", ""))
            asked = "Senna" if a["target"] in AUTO_CONFIRM_TARGETS else "the controller"
            line = (f"Agent asked {asked} for confirmation before the final click ({a['title']}): "
                    f"{data.get('summary', '')}")

        elif etype == "block.alert":
            blocks[data.get("block_id", "")] = dict(data, detected_at=ts, cleared_at=None, resolution=None)
            line = (f"SAFETY BLOCK: {data.get('title', '')} \u2014 order "
                    f"\u201c{data.get('order', '')}\u201d, section {data.get('section', '')}")

        elif etype == "block.cleared":
            b = blocks.setdefault(data.get("block_id", ""), {"block_id": data.get("block_id", "")})
            b.update(status="cleared", cleared_at=ts, resolution=data.get("resolution"),
                     stopped_by=data.get("stopped_by"))
            line = _block_cleared_line(b, data)

        elif etype == "recap":
            recap_ts = ts
            line = "Incident closed, recap generated"
            # the regulator's closing card (incident.close), carried by the recap timeline;
            # a recap sent again with a new note replaces the previous one
            recap_notes = [
                label.removeprefix("Handover note: ")
                for label in (str(t.get("label", "")) for t in data.get("timeline") or [])
                if label.startswith(("Service resumed at ", "Handover note: "))
            ]

        if line:
            entries.append((ts, line))
        entries.extend((ts, text) for text in extra)

    # header
    start = events[0].get("ts") if events else None
    end = recap_ts or (events[-1].get("ts") if events else None)
    duration = _duration_s(start, end)
    vehicle = incident.get("vehicle")
    header = {
        "incident_id": incident_id,
        "reference": incident_id.upper(),  # shown everywhere (title, footer, file name, metadata)
        "title": incident.get("title") or f"Incident {incident_id}",
        "network": NETWORK,
        "line": _line_of(vehicle) or "unknown",
        "vehicle": vehicle or "unknown",
        "location": incident.get("location") or "unknown",
        "date": _shared_data().get("date_demo") or "unknown",
        "start": start or "unknown",
        "end": end or "unknown",
        "duration_s": duration,
        "duration": _fmt_duration(duration),
    }
    codes = _stop_codes(header["location"])

    # timeline, minute by minute
    timeline: list[dict] = []
    for ts, text in entries:
        minute = ts[:5]
        if not timeline or timeline[-1]["minute"] != minute:
            timeline.append({"minute": minute, "entries": []})
        timeline[-1]["entries"].append({"ts": ts, "text": text})

    # actions table
    action_rows = [
        {
            "action_id": a["action_id"],
            "title": a["title"],
            "target": a["target"],
            "software": SOFTWARE.get(a["target"], a["target"] or "unknown"),
            "target": a["target"],
            "status": STATUS_LABEL.get(a["status"], a["status"]),
            "mode": "\u2013" if a["target"] == "call" else a["mode"],  # a phone call has no agent mode
            "verified": _yes_no(a["verified"]),
            "agent_steps": len([n for n in a["steps"] if n is not None]),
        }
        for a in actions.values()
    ]

    block_rows = [
        {
            "block_id": b.get("block_id"),
            "title": b.get("title", ""),
            "explanation": b.get("explanation", ""),
            "vehicle": b.get("vehicle", ""),
            "order": b.get("order", ""),
            "section": b.get("section", ""),
            "source": {"saeiv": "SAEIV order", "radio": "radio order"}.get(b.get("source"), b.get("source", "")),
            "status": b.get("status", "active"),
            "detected_at": b.get("detected_at"),
            "cleared_at": b.get("cleared_at"),
            "resolution": b.get("resolution") or "Not cleared.",
            "decided_by": _decided_by(b),
            "pass_order": _pass_order(actions.get(CANCEL_ACTION_ID)),
        }
        for b in blocks.values()
    ]

    done = sum(r["status"] == "done" for r in action_rows)
    legacy = [r for r in action_rows if r["target"] in LEGACY_TARGETS]
    calls_n = sum(r["target"] == "call" for r in action_rows)
    verified = sum(r["verified"] == "yes" for r in legacy)
    outcome = f"{_plural(len(action_rows), 'action')}: {done} done."
    if legacy:
        outcome += f" {verified} of {len(legacy)} legacy-software actions verified"
        outcome += f", {_plural(calls_n, 'phone call')}." if calls_n else "."
    elif calls_n:
        outcome += f" {_plural(calls_n, 'phone call')}."
    safety = ""
    if block_rows:
        cleared = sum(b["status"] == "cleared" for b in block_rows)
        outcome += (f" {_plural(len(block_rows), 'dangerous order')} blocked by the safety rule, "
                    f"{cleared} cleared.")
        safety = " ".join(_safety_line(b, blocks[b["block_id"]]) for b in block_rows)

    # Summary rebuilt from the final facts: the texts written while the call was still going on
    # ("urgent call pending", "injuries not yet known") are cleaned, the driver's answers added.
    confirmed_list = [answers[i] for i in sorted(answers)] or [
        str(x) for x in procedure.get("answers") or [] if x] or [str(x) for x in procedure.get("facts") or [] if x]
    confirmed = f"Confirmed by the driver: {'; '.join(confirmed_list)}." if confirmed_list else ""

    return {
        "header": header,
        "summary": {
            "incident": _fresh_summary(incident.get("summary") or "", confirmed) or incident.get("title")
            or "No incident summary recorded.",
            "procedure_title": procedure.get("title"),
            "procedure_status": procedure.get("status"),
            "procedure": _fresh_summary(procedure.get("summary") or "", confirmed)
            or confirmed or "No procedure recorded.",
            "outcome": outcome,
            "safety": safety,
        },
        "timeline": timeline,
        "actions": action_rows,
        "blocks": block_rows,
        "stop_codes": codes,
        "handover_notes": [n for n in [*(handover_notes or []), *recap_notes] if n and n.strip()],
    }


# ---------------------------------------------------------------- markdown


def _md_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


HEADER_ROWS = [
    ("Network", "network"), ("Line", "line"), ("Vehicle", "vehicle"), ("Location", "location"),
    ("Date", "date"), ("Start", "start"), ("End", "end"), ("Duration", "duration"),
]


def render_markdown(report: dict) -> str:
    h, s = report["header"], report["summary"]
    out = [f"# Incident report \u2014 {h['reference']}", "", f"**{h['title']}**", "",
           "| Field | Value |", "|---|---|"]
    out += [f"| {label} | {_md_cell(h[key])} |" for label, key in HEADER_ROWS]

    out += ["", "## Summary", "", f"**Incident.** {s['incident']}", ""]
    proc = "**Procedure"
    if s.get("procedure_title"):
        proc += f" \u2014 {s['procedure_title']}"
        if s.get("procedure_status"):
            proc += f" ({s['procedure_status']})"
    out += [f"{proc}.** {s['procedure']}", "", f"**Outcome.** {s['outcome']}"]
    if s.get("safety"):
        out += ["", f"**Safety.** {s['safety']}"]

    out += ["", "## Timeline", ""]
    if not report["timeline"]:
        out.append("No events recorded.")
    for group in report["timeline"]:
        out += [f"### {group['minute']}", ""]
        out += [f"- `{e['ts']}` {e['text']}" for e in group["entries"]]
        out.append("")

    out += ["## Actions", ""]
    if report["actions"]:
        out += ["| Action | Software | Status | Mode | Verified | Agent steps |",
                "|---|---|---|---|---|---|"]
        out += [f"| {_md_cell(a['title'])} | {_md_cell(a['software'])} | {a['status']} | {a['mode']} "
                f"| {a['verified']} | {a['agent_steps']} |" for a in report["actions"]]
    else:
        out.append("No actions recorded.")

    out += ["", "## Safety block", ""]
    if not report["blocks"]:
        out.append("No safety block raised.")
    for b in report["blocks"]:
        out += [f"### {b['title']}", "", b["explanation"], "",
                f"- **Order:** {b['order']}",
                f"- **Section:** {b['section']}",
                f"- **Vehicle:** {b['vehicle']}",
                f"- **Source:** {b['source']}",
                f"- **Detected at:** {b['detected_at'] or 'unknown'}",
                f"- **Status:** {b['status']}",
                *([f"- **Decided by:** {b['decided_by']}"] if b["decided_by"] else []),
                *([f"- **Pass order:** {b['pass_order']}"] if b.get("pass_order") else []),
                f"- **How it was cleared:** {_cleared_text(b)}", ""]

    if out[-1]:
        out.append("")
    out += ["## Handover notes", ""]
    if report["handover_notes"]:
        out += [f"- {n}" for n in report["handover_notes"]]
    else:
        out.append("None recorded.")
    out += ["", "---", "", "_Generated by Senna from the incident chronology._", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- pdf

# Built-in Helvetica uses WinAnsi (cp1252): map the few common characters outside it.
_PDF_REPLACEMENTS = {
    "\u2192": "->", "\u2190": "<-", "\u2194": "<->", "\u25b6": ">", "\u2713": "v",
    "\u2714": "v", "\u2717": "x", "\u2212": "-", "\u2009": " ", "\u202f": " ", "\u2011": "-",
}


def _cp1252(value: object) -> str:
    text = str(value if value is not None else "")
    for src, dst in _PDF_REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _pdf_text(value: object) -> str:
    """cp1252-safe text, XML-escaped for reportlab Paragraph markup."""
    return escape(_cp1252(value))


# Palette: restrained, one navy accent, red only for the safety block.
INK, MUTED, FAINT = "#14181F", "#667085", "#98A2B3"
RULE, TINT, NAVY = "#E4E7EC", "#F4F6F9", "#12233F"
RED, RED_TINT, RED_RULE = "#B42318", "#FEF3F2", "#F6D1CD"

# (text colour, background) of the small chips
CHIP_NEUTRAL = ("#475467", "#EEF0F3")
CHIP_GREEN = ("#1B6B3A", "#E4F3EA")
CHIP_AMBER = ("#8A5A00", "#FFF1D6")
CHIP_RED = ("#A12A2A", "#FCE7E5")
CHIP_BLUE = ("#26437D", "#E7EDFA")
CHIP_TEAL = ("#0B6666", "#E1F2F1")
CHIP_VIOLET = ("#54399A", "#EDE8FA")

STATUS_CHIP = {"done": CHIP_GREEN, "failed": CHIP_RED, "rejected": CHIP_RED, "stopped": CHIP_RED,
               "running": CHIP_AMBER, "approved": CHIP_AMBER, "awaiting confirmation": CHIP_AMBER}


def _timeline_kind(text: str) -> tuple[str, tuple[str, str]]:
    """Subtle category chip of a timeline line, derived from its wording (the report dict is unchanged)."""
    if text.startswith(("SAFETY BLOCK", "Block cleared")):
        return "SAFETY", CHIP_RED
    if text.startswith("Incident detected"):
        return "INCIDENT", CHIP_BLUE
    if text.startswith("Incident closed"):
        return "CLOSED", CHIP_NEUTRAL
    if text.startswith(("Inbound call", "Outbound call", "Call ")) or ": \u201c" in text:
        return "CALL", CHIP_TEAL
    if text.startswith("Procedure"):
        return "PROCEDURE", CHIP_VIOLET
    if text.startswith("Replacement routes"):
        return "CONTEXT", CHIP_NEUTRAL
    if text.startswith(("Action", "Agent asked", "Fallback", "Final click")):
        return "ACTION", CHIP_BLUE
    return "EVENT", CHIP_NEUTRAL


def render_pdf(report: dict) -> bytes:
    """A4 PDF: header band with the Senna logo, key facts, summary, timeline, actions, safety block."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import (CondPageBreak, Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    from .logo import define_logo_form, draw_logo, logo_aspect

    h, s = report["header"], report["summary"]
    hx = colors.HexColor
    page_w, page_h = A4
    margin = 20 * mm
    content_w = page_w - 2 * margin
    pad = 6  # platypus Frame default padding, compensated in the doc margins so content starts at `margin`

    def style(name: str, **kw) -> ParagraphStyle:
        base = dict(fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=hx(INK), spaceAfter=0)
        return ParagraphStyle(name, **{**base, **kw})

    body = style("body", spaceAfter=4)
    title = style("title", fontName="Helvetica-Bold", fontSize=18, leading=23, spaceAfter=12)
    cell = style("cell", fontSize=8.8, leading=11.5)
    cell_bold = style("cell_bold", fontName="Helvetica-Bold", fontSize=8.8, leading=11.5)
    label = style("label", fontName="Helvetica-Bold", fontSize=6.6, leading=8, textColor=hx(MUTED))
    fact = style("fact", fontName="Helvetica-Bold", fontSize=10.5, leading=13)
    th = style("th", fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=hx(MUTED))
    minute_style = style("minute", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=hx(NAVY))
    time_style = style("time", fontSize=8.3, leading=11.5, textColor=hx(MUTED))
    P = lambda text, st=body: Paragraph(_pdf_text(text), st)  # noqa: E731
    caps = lambda text: _pdf_text(str(text).upper())  # noqa: E731

    class Section(Flowable):
        """Section heading: navy title and a hairline rule."""

        def __init__(self, text: str):
            super().__init__()
            self.text = text

        def wrap(self, aw, ah):
            self.width = aw
            return aw, 11 * mm

        def draw(self):
            c = self.canv
            c.setFillColor(hx(NAVY))
            c.setFont("Helvetica-Bold", 11.5)
            c.drawString(0, 4.6 * mm, _cp1252(self.text))
            c.setStrokeColor(hx(RULE))
            c.setLineWidth(0.6)
            c.line(0, 2.4 * mm, self.width, 2.4 * mm)

        def getSpaceBefore(self):
            return 6 * mm

    class Chip(Flowable):
        """Small rounded label (status / category)."""

        def __init__(self, text: str, palette: tuple[str, str], size: float = 6.4):
            super().__init__()
            self.text, self.palette, self.size = _cp1252(text.upper()), palette, size
            self.w = stringWidth(self.text, "Helvetica-Bold", size) + 7 + len(self.text) * 0.35

        def wrap(self, aw, ah):
            return self.w, 11.5

        def draw(self):
            c = self.canv
            c.setFillColor(hx(self.palette[1]))
            c.roundRect(0, 0, self.w, 11.5, 5.75, stroke=0, fill=1)
            c.setFillColor(hx(self.palette[0]))
            c.setFont("Helvetica-Bold", self.size)
            t = c.beginText(3.5, 3.9)
            t.setFont("Helvetica-Bold", self.size)
            t.setCharSpace(0.35)
            t.textOut(self.text)
            t.setCharSpace(0)
            c.drawText(t)

    class Verification(Flowable):
        """Vector check / cross mark followed by the verification label."""

        TEXT = {"yes": ("Verified", "#1B6B3A"), "no": ("Not verified", RED), "unknown": ("Unknown", MUTED)}

        def __init__(self, value: str):
            super().__init__()
            self.value = value if value in self.TEXT else "unknown"

        def wrap(self, aw, ah):
            return aw, 11.5

        def draw(self):
            c = self.canv
            text, color = self.TEXT[self.value]
            c.setStrokeColor(hx(color))
            c.setFillColor(hx(color))
            c.setLineWidth(1.3)
            c.setLineCap(1)
            c.setLineJoin(1)
            if self.value == "yes":
                c.lines([(0.6, 4.6, 2.8, 2.2), (2.8, 2.2, 7, 7.6)])
            elif self.value == "no":
                c.lines([(1, 2, 6.6, 7.6), (1, 7.6, 6.6, 2)])
            else:
                c.line(1, 4.8, 6.6, 4.8)
            c.setFont("Helvetica", 8.8)
            c.drawString(11, 2.5, text)

    class MinuteTable(Table):
        """One minute of the timeline: when it runs over a page, the repeated minute header says 'continued'."""

        minute = ""

        def split(self, aw, ah):
            parts = super().split(aw, ah)
            for later in parts[1:]:
                if isinstance(later, MinuteTable) or getattr(later, "_cellvalues", None):
                    later.minute = self.minute
                    later._cellvalues[0] = [Paragraph(f"{_pdf_text(self.minute)}  <font color='{MUTED}'>(continued)</font>",
                                                      minute_style), "", ""]
            return parts

    # ---- key facts: a tidy grid of label / value cells
    def fact_cell(name: str, value: object):
        return [Paragraph(caps(name), label), Paragraph(_pdf_text(value), fact)]

    unit = content_w / 6
    facts = Table(
        [[fact_cell("Network", h["network"]), "", "", fact_cell("Line", h["line"]),
          fact_cell("Tram", h["vehicle"]), fact_cell("Date", h["date"])],
         [fact_cell("Location", h["location"]), "", "", fact_cell("Start", h["start"]),
          fact_cell("End", h["end"]), fact_cell("Duration", h["duration"])]],
        colWidths=[unit] * 6)
    facts.setStyle(TableStyle([
        ("SPAN", (0, 0), (2, 0)), ("SPAN", (0, 1), (2, 1)),
        ("BACKGROUND", (0, 0), (-1, -1), hx(TINT)),
        ("LINEAFTER", (2, 0), (2, -1), 0.6, colors.white), ("LINEAFTER", (3, 0), (4, -1), 0.6, colors.white),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))

    story: list = [Spacer(1, 13 * mm), Paragraph(_pdf_text(h["title"]), title), facts]
    prose = " ".join([s["incident"], s["procedure"], *(e["text"] for g in report["timeline"] for e in g["entries"])])
    legend = [f"{code} = {name}" for code, name in report.get("stop_codes") or []
              if re.search(rf"\b{re.escape(code)}\b", prose)]
    if legend:  # the stop codes of the SAEIV, explained once
        story.append(Paragraph(_pdf_text(" \u00b7 ".join(legend)), style("legend", fontSize=7.5, leading=10,
                                                                         textColor=hx(MUTED), spaceBefore=3)))

    # ---- summary
    proc_label = "Procedure"
    if s.get("procedure_title"):
        proc_label += f" \u2014 {s['procedure_title']}"
        if s.get("procedure_status"):
            proc_label += f" ({s['procedure_status']})"
    summary = Table([[Paragraph(caps(name), label), Paragraph(_pdf_text(text), body)] for name, text in (
        ("Incident", s["incident"]), (proc_label, s["procedure"]), ("Outcome", s["outcome"]),
        *([("Safety", s["safety"])] if s.get("safety") else []))],
        colWidths=[34 * mm, content_w - 34 * mm])
    summary.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4, hx(RULE)),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, 0), 2), ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (0, -1), 8),
    ]))
    story += [CondPageBreak(45 * mm), Section("Summary"), summary]

    # ---- timeline, one small table per minute
    story += [CondPageBreak(45 * mm), Section("Timeline"), ]
    if not report["timeline"]:
        story.append(P("No events recorded."))
    for group in report["timeline"]:
        rows = [[Paragraph(_pdf_text(group["minute"]), minute_style), "", ""]]  # replaced by MinuteTable.split
        for e in group["entries"]:
            kind, palette = _timeline_kind(e["text"])
            rows.append([Paragraph(_pdf_text(e["ts"]), time_style), Chip(kind, palette),
                         Paragraph(_pdf_text(e["text"]), cell)])
        table = MinuteTable(rows, colWidths=[18 * mm, 21 * mm, content_w - 39 * mm], repeatRows=1)
        table.minute = group["minute"]
        table.setStyle(TableStyle([
            ("SPAN", (0, 0), (-1, 0)),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, hx(NAVY)),
            ("LINEBELOW", (0, 1), (-1, -2), 0.4, hx(RULE)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, 0), (-1, 0), 3),
            ("TOPPADDING", (0, 1), (-1, -1), 3.6), ("BOTTOMPADDING", (0, 1), (-1, -1), 3.6),
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (1, 1), (1, -1), 4.4),
        ]))
        story += [table, Spacer(1, 3 * mm)]

    # ---- actions
    story += [CondPageBreak(45 * mm), Section("Actions"), ]
    if report["actions"]:
        def verified(value: str):
            return Verification(value)

        rows = [[Paragraph(caps(c), th) for c in ("Action", "Software", "Status", "Mode", "Verification", "Steps")]]
        for a in report["actions"]:
            rows.append([Paragraph(_pdf_text(a["title"]), cell_bold), Paragraph(_pdf_text(a["software"]), cell),
                         Chip(a["status"], STATUS_CHIP.get(a["status"], CHIP_NEUTRAL)),
                         Paragraph(_pdf_text(a["mode"]), cell), verified(a["verified"]),
                         Paragraph(str(a["agent_steps"]) if a["agent_steps"] else "\u2013", cell)])
        widths = [58 * mm, 24 * mm, 25 * mm, 15 * mm, 30 * mm]
        table = Table(rows, colWidths=[*widths, content_w - sum(widths)], repeatRows=1)
        table.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, hx(NAVY)),
            ("LINEBELOW", (0, 1), (-1, -2), 0.4, hx(RULE)), ("LINEBELOW", (0, -1), (-1, -1), 0.4, hx(RULE)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (2, 1), (2, -1), 5.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 4),
        ]))
        story.append(table)
    else:
        story.append(P("No actions recorded."))

    # ---- safety block: restrained red tint
    story += [CondPageBreak(45 * mm), Section("Safety block"), ]
    if not report["blocks"]:
        story.append(P("No safety block raised."))
    for b in report["blocks"]:
        cleared = _cleared_text(b)
        details = Table([[Paragraph(caps(k), label), Paragraph(_pdf_text(v), cell)] for k, v in (
            ("Order", b["order"]), ("Section", b["section"]), ("Tram", b["vehicle"]),
            ("Source", b["source"]), ("Detected at", b["detected_at"] or "unknown"),
            ("Status", b["status"]), *([("Decided by", b["decided_by"])] if b["decided_by"] else []),
            *([("Pass order", b["pass_order"])] if b.get("pass_order") else []),
            ("How it was cleared", cleared))], colWidths=[34 * mm, content_w - 34 * mm - 28 - 3])
        details.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4, hx(RED_RULE)),
            ("TOPPADDING", (0, 0), (-1, -1), 3.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
            ("TOPPADDING", (0, 0), (0, -1), 4.2), ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        box = Table([[[Paragraph(caps("Dangerous order blocked"), style("bl", fontName="Helvetica-Bold",
                                                                            fontSize=6.6, leading=8,
                                                                            textColor=hx(RED), spaceAfter=3)),
                       Paragraph(_pdf_text(b["title"]), style("bt", fontName="Helvetica-Bold", fontSize=11,
                                                              leading=14, textColor=hx(RED), spaceAfter=4)),
                       Paragraph(_pdf_text(b["explanation"]), body), Spacer(1, 2 * mm), details]]],
                    colWidths=[content_w])
        box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), hx(RED_TINT)), ("BOX", (0, 0), (-1, -1), 0.6, hx(RED_RULE)),
            ("LINEBEFORE", (0, 0), (0, -1), 3, hx(RED)),
            ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 14),
            ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story += [KeepTogether([box])]

    # ---- handover notes
    story += [CondPageBreak(22 * mm), Section("Handover notes"), ]
    if report["handover_notes"]:
        bullet = style("bullet", leftIndent=10, bulletIndent=0, spaceAfter=3)
        story += [Paragraph(_pdf_text(n), bullet, bulletText="\u2022") for n in report["handover_notes"]]
    else:
        story.append(P("None recorded."))
    story += [Spacer(1, 3 * mm),
              Paragraph("Generated by Senna from the incident chronology.",
                        style("gen", fontSize=8, leading=10, textColor=hx(FAINT)))]

    # ---- page furniture
    ref = _cp1252(h.get("reference") or h["incident_id"].upper())
    logo_w = 44 * mm
    logo_h = logo_w / logo_aspect()
    state = {"form": False, "total": 0}

    def draw_chrome(canvas, doc):
        canvas.saveState()
        if not state["form"]:
            define_logo_form(canvas, hx(INK))
            state["form"] = True
        if doc.page == 1:  # header band: logo, report label, incident reference
            band = 31 * mm
            canvas.setFillColor(hx(TINT))
            canvas.rect(0, page_h - band, page_w, band, stroke=0, fill=1)
            canvas.setFillColor(hx(NAVY))
            canvas.rect(0, page_h - 1.6 * mm, page_w, 1.6 * mm, stroke=0, fill=1)
            canvas.setStrokeColor(hx(RULE))
            canvas.setLineWidth(0.6)
            canvas.line(0, page_h - band, page_w, page_h - band)
            draw_logo(canvas, margin, page_h - band / 2 - logo_h / 2 - 0.8 * mm, logo_w)
            right = page_w - margin
            canvas.setFillColor(hx(MUTED))
            t = canvas.beginText()
            t.setTextOrigin(right - stringWidth("INCIDENT REPORT", "Helvetica-Bold", 7.5) - 14 * 0.15, page_h - 12.5 * mm)
            t.setFont("Helvetica-Bold", 7.5)
            t.setCharSpace(1.0)
            t.textOut("INCIDENT REPORT")
            t.setCharSpace(0)
            canvas.drawText(t)
            canvas.setFillColor(hx(INK))
            canvas.setFont("Helvetica-Bold", 16)
            canvas.drawRightString(right, page_h - 19.5 * mm, ref)
            canvas.setFillColor(hx(MUTED))
            canvas.setFont("Helvetica", 8.5)
            canvas.drawRightString(right, page_h - 25 * mm, _cp1252(f"{h['date']}  \u00b7  Line {h['line']}"))
        else:  # compact running header
            draw_logo(canvas, margin, page_h - 14 * mm, 26 * mm)
            canvas.setFillColor(hx(MUTED))
            canvas.setFont("Helvetica", 8)
            canvas.drawRightString(page_w - margin, page_h - 13 * mm, _cp1252(f"Incident report \u00b7 {ref}"))
            canvas.setStrokeColor(hx(RULE))
            canvas.setLineWidth(0.5)
            canvas.line(margin, page_h - 17 * mm, page_w - margin, page_h - 17 * mm)
        # footer
        canvas.setStrokeColor(hx(RULE))
        canvas.setLineWidth(0.5)
        canvas.line(margin, 15 * mm, page_w - margin, 15 * mm)
        canvas.setFillColor(hx(MUTED))
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(margin, 10.5 * mm, _cp1252("Senna Systems \u00b7 incident report"))
        of = f" of {state['total']}" if state["total"] else ""
        canvas.drawRightString(page_w - margin, 10.5 * mm, _cp1252(f"{ref}  \u00b7  Page {doc.page}{of}"))
        canvas.restoreState()

    def build() -> tuple[bytes, int]:
        state["form"] = False
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=margin - pad, rightMargin=margin - pad,
                                topMargin=24 * mm - pad, bottomMargin=22 * mm - pad, invariant=1,
                                title=f"Incident report {ref}", author="Senna Systems")
        doc.build(copy.deepcopy(story), onFirstPage=draw_chrome, onLaterPages=draw_chrome)
        return buffer.getvalue(), doc.page

    _, pages = build()  # first pass counts pages for "Page x of y"
    state["total"] = pages
    return build()[0]
