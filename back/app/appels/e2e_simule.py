"""End-to-end run of the W4 scenario against a local back in MODE=simule (fake décors only).

    MODE=simule PORT=8004 SIM_SPEED=30 uv run uvicorn app.main:app --port 8004
    uv run python -m app.appels.e2e_simule            # BACK_URL defaults to http://localhost:8004

Plays the front: answers the calls and reports every finished turn, then prints the events
(chronology). Refuses to run against anything but localhost: it POSTs scenario steps.
"""

import os
import sys
import time

import httpx

BACK = os.environ.get("BACK_URL", "http://localhost:8004").rstrip("/")


def _fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


if not BACK.startswith(("http://localhost", "http://127.0.0.1")):
    _fail(f"BACK_URL must be localhost (fake décors only), got {BACK}")

http = httpx.Client(base_url=BACK, timeout=5.0)


def state() -> dict:
    return http.get("/api/state").json()


def cmd(type_: str, **data) -> None:
    http.post("/api/command", json={"type": type_, "data": data}).raise_for_status()


def call(call_id: str) -> dict | None:
    return next((c for c in state()["calls"] if c["id"] == call_id), None)


def wait(what: str, check, timeout: float = 40.0):
    end = time.time() + timeout
    while time.time() < end:
        value = check()
        if value:
            return value
        time.sleep(0.3)
    _fail(f"timeout waiting for {what}")


def play(call_id: str) -> None:
    """Answer an inbound call if ringing, then finish every turn (the front's job)."""
    c = wait(f"{call_id} present", lambda: call(call_id))
    if c["status"] == "ringing":
        cmd("call.answer", call_id=call_id)
    for turn in c["turns"]:
        cmd("call.turn_ended", call_id=call_id, index=turn["index"])
    wait(f"{call_id} ended", lambda: (call(call_id) or {}).get("status") == "ended")


def main() -> None:
    http.post("/api/demo/reset").raise_for_status()
    print("1. waiting for the SAEIV breakdown -> call_1022")
    wait("call_1022 ringing", lambda: (call("call_1022") or {}).get("status") == "ringing")
    play("call_1022")

    print("2. 1015 pass request on the fake SAEIV (/admin button equivalent)")
    http.post("/sim/saeiv/api/scenario/demande_franchissement_1015", json={}).raise_for_status()
    wait("call_1015 ringing", lambda: (call("call_1015") or {}).get("status") == "ringing")
    play("call_1015")  # last turn -> POST franchissement_1015 -> coded rule -> block.alert

    print("3. block.alert, regulator stops the 1015")
    block = wait("block.alert", lambda: state()["block"])
    assert block["status"] == "active", block
    cmd("block.stop", block_id=block["block_id"])
    play("call_recall_1015")  # Senna's turn -> arret_1015 -> block.cleared -> action.proposed

    final = state()
    assert final["block"]["status"] == "cleared", final["block"]
    (cancel,) = [a for a in final["actions"] if a["id"] == "act_cancel_pass_1015"]
    print("   cancel action:", cancel["fields"])
    saeiv = http.get("/sim/saeiv/api/state").json()
    assert saeiv["etape"] == "arret_1015", saeiv["etape"]

    print("4. regulator closes the incident (the recap is manual only, RECAP_AUTO off)")
    cmd("incident.close", incident_id="inc_1022", resume_time="19:05",
        handover_note="Tram 1022 towed to the depot.")
    recap = wait("recap", lambda: state()["recap"])
    print("   recap:", recap["timeline"][-1]["label"])

    print("\nchronology:")
    for e in http.get("/api/incidents/inc_1022/chronology").json():
        d = e["data"]
        extra = d.get("call_id") or d.get("id") or d.get("block_id") or ""
        print(f"  {e['ts']} {e['type']:<16} {extra} {d.get('status', '')} {d.get('current_turn', '')}")
    print("\nOK")


main()
