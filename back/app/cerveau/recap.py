"""Recap of an incident, built from the bus chronology (event envelopes) and the State."""

import re

from ..contract import Billing, Recap, RecapAction, State, TimelineEntry

SOFTWARE = {"saeiv": "SAEIV", "siv": "SIV", "main_courante": "main courante"}
TERMINAL = ("done", "failed", "rejected", "stopped")


def seconds(ts: str | None) -> int | None:
    match = re.match(r"^(\d{2}):(\d{2}):(\d{2})", ts or "")
    return int(match[1]) * 3600 + int(match[2]) * 60 + int(match[3]) if match else None


def duration_s(start: str | None, end: str | None) -> int:
    a, b = seconds(start), seconds(end)
    if a is None or b is None:
        return 0
    return (b - a) % 86400  # an incident running over midnight stays positive


def _action_label(action: dict, status: str, mode: str, verified: bool | None) -> str:
    title = action["title"]
    software = SOFTWARE.get(action["target"])
    if status == "done":
        checked = ""
        if verified and software:
            how = "executed by fallback, " if mode == "fallback" else ""
            checked = f" ({how}verified in {software})"
        elif mode == "fallback":
            checked = " (executed by fallback)"
        return f"Action done: {title}{checked}"
    return f"Action {status}: {title}"


RESUME_MAX, NOTE_MAX = 40, 500


def clean_text(raw: str | None, limit: int) -> str | None:
    """One line, trimmed, cut at `limit`; None when empty (the optional closing fields)."""
    text = " ".join((raw or "").split())
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _block_cleared_label(block: dict | None, cleared: dict) -> str:
    """Who stopped the dangerous tram: "…by the regulator" / "…by Senna after 10 s without a decision"."""
    vehicle = (block or {}).get("vehicle")
    who = cleared.get("stopped_by")
    if vehicle and who == "regulator":
        return f"Block cleared: tram {vehicle} stopped by the regulator"
    if vehicle and who == "senna":
        delay = (block or {}).get("auto_stop_s")
        after = f" after {delay:g} s" if delay else ""
        return f"Block cleared: tram {vehicle} stopped by Senna{after} without a decision"
    return f"Block cleared: {cleared['resolution']}"


def build_timeline(
    chronology: list[dict],
    closed_ts: str,
    resume_time: str | None = None,
    handover_note: str | None = None,
) -> list[TimelineEntry]:
    """English one-line-per-fact timeline from the logged envelopes.

    `resume_time` / `handover_note` (incident.close, typed by the regulator) are recorded at the
    closing time, just before the closing line: "19:05" is when the service resumes, which is not
    the time it was written down, so it goes in the label, not in `ts`.
    """
    calls: dict[str, dict] = {}
    actions: dict[str, dict] = {}
    procedure_title = ""
    seen_active: set[str] = set()
    seen_action_status: set[tuple[str, str]] = set()
    entries: list[tuple[str, str]] = []
    blocks: dict[str, dict] = {}

    for env in chronology:
        kind, ts, data = env["type"], env["ts"], env["data"]
        if kind == "incident.detected":
            entries.append((ts, f"Incident detected: {data['title']}"))
        elif kind in ("call.inbound", "call.outbound"):
            calls[data["id"]] = data
        elif kind == "call.updated":
            call = calls.get(data["call_id"])
            if call is None:
                continue
            who = f"{call['role']} {call['caller']} (tram {call['vehicle']})"
            if data["status"] == "active" and data["call_id"] not in seen_active:
                seen_active.add(data["call_id"])
                verb = "Call answered" if call["direction"] == "inbound" else "Call connected"
                entries.append((ts, f"{verb}: {who}"))
            elif data["status"] == "ended":
                entries.append((ts, f"Call with {call['role']} {call['caller']} ended"))
        elif kind == "procedure.proposed":
            procedure_title = data["title"]
        elif kind == "procedure.confirmed":
            entries.append((ts, f"Procedure '{procedure_title or data['procedure_id']}' confirmed"))
        elif kind == "action.proposed":
            actions[data["id"]] = data
        elif kind == "action.updated":
            action = actions.get(data["action_id"])
            key = (data["action_id"], data["status"])
            if action is None or data["status"] not in TERMINAL or key in seen_action_status:
                continue
            seen_action_status.add(key)
            entries.append((ts, _action_label(action, data["status"], data["mode"], data["verified"])))
        elif kind == "block.alert":
            blocks[data["block_id"]] = data
            entries.append((ts, f"Dangerous order detected for tram {data['vehicle']}: {data['order']}"))
        elif kind == "block.cleared":
            entries.append((ts, _block_cleared_label(blocks.get(data["block_id"]), data)))

    resume = clean_text(resume_time, RESUME_MAX)
    if resume:
        entries.append((closed_ts, f"Service resumed at {resume}"))
    note = clean_text(handover_note, NOTE_MAX)
    if note:
        entries.append((closed_ts, f"Handover note: {note}"))
    entries.append((closed_ts, "Incident closed, recap generated"))
    return [TimelineEntry(ts=ts, label=label) for ts, label in entries]


def build_recap(
    incident_id: str,
    chronology: list[dict],
    state: State,
    closed_ts: str,
    resume_time: str | None = None,
    handover_note: str | None = None,
) -> Recap:
    start = next((e["ts"] for e in chronology if e["type"] == "incident.detected"), None) or (
        chronology[0]["ts"] if chronology else None
    )
    return Recap(
        incident_id=incident_id,
        duration_s=duration_s(start, closed_ts),
        timeline=build_timeline(chronology, closed_ts, resume_time, handover_note),
        actions=[
            RecapAction(
                action_id=a.id,
                title=a.title,
                target=a.target,
                status=a.status,
                mode=a.mode,
                verified=a.verified,
            )
            for a in state.actions
        ],
        report_url=f"/api/report/{incident_id}",
        billing=Billing(status="unavailable"),
    )
