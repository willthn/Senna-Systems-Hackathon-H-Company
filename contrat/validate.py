# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2,<3"]
# ///
"""Validate contrat/scenario_demo.jsonl and the examples in contrat/events.md.

Run from the repo root:  uv run contrat/validate.py [scenario.jsonl] [events.md]

contrat/types.py shadows the stdlib `types` module, so this script removes its own
directory (contrat/) from sys.path and puts the repo root on it instead, then imports
`contrat.types` as a namespace package.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent          # contrat/
ROOT = Path(__file__).resolve().parent.parent   # repo root

sys.path = [p for p in sys.path
            if p and Path(p).resolve() != HERE and Path(p).resolve() != Path.cwd()]
sys.path.insert(0, str(ROOT))

from contrat.types import CommandAdapter, EVENTS, COMMANDS, EventAdapter  # noqa: E402

SCENARIO = ROOT / "contrat" / "scenario_demo.jsonl"
EVENTS_MD = ROOT / "contrat" / "events.md"

TS_MIN, TS_MAX = "18:40:00", "18:52:59"
SCRIPT_FIELDS = ["id", "direction", "caller", "role", "vehicle", "service", "stop"]
TURN_FIELDS = ["index", "speaker", "audio", "text"]

errors = []


def err(where, msg):
    errors.append(f"{where}: {msg}")


def script_for(call_id):
    folder = call_id.removeprefix("call_")
    path = ROOT / "audio" / folder / "script.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


THOUGHT_MAX_CHARS = 600


def check_thought_text(text):
    """Why an action.thought text breaks the contract (empty, too long, markdown noise, raw JSON), else None."""
    if not text.strip():
        return "text is empty"
    if len(text) > THOUGHT_MAX_CHARS:
        return f"text is {len(text)} chars, over {THOUGHT_MAX_CHARS}"
    if text != " ".join(text.split()):
        return "text has uncollapsed whitespace"
    if re.search(r"\*\*|```|<tool_call|\{\s*[\"']", text):
        return "text holds markdown or tool-call / JSON syntax"
    return None


def check_scenario(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    parsed = []
    for i, line in enumerate(lines, 1):
        where = f"{path.name}:{i}"
        if not line.strip():
            err(where, "empty line")
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            err(where, f"invalid JSON: {e}")
            continue
        try:
            EventAdapter.validate_python(obj)
        except Exception as e:
            err(where, f"event validation failed: {e}")
            continue
        parsed.append((i, obj))

    if not parsed:
        err(path.name, "no valid events")
        return

    # envelope order / ts window
    first_i, first = parsed[0]
    if first["type"] != "state.full" or first["ts"] != "18:40:00":
        err(f"{path.name}:{first_i}", "first line must be state.full at 18:40:00")
    last_i, last = parsed[-1]
    if last["type"] != "recap":
        err(f"{path.name}:{last_i}", "last line must be recap")
    prev_ts = None
    for i, obj in parsed:
        ts = obj.get("ts", "")
        if not (TS_MIN <= ts <= TS_MAX):
            err(f"{path.name}:{i}", f"ts {ts!r} outside {TS_MIN}–{TS_MAX}")
        if prev_ts is not None and ts < prev_ts:
            err(f"{path.name}:{i}", f"ts {ts} goes backwards (previous {prev_ts})")
        prev_ts = ts

    # calls match audio/*/script.json
    calls = {}  # call_id -> Call data, in introduction order
    for i, obj in parsed:
        if obj["type"] in ("call.inbound", "call.outbound"):
            data = obj["data"]
            calls[data["id"]] = (i, data)
            script = script_for(data["id"])
            if script is None:
                err(f"{path.name}:{i}", f"no audio script for {data['id']}")
                continue
            for k in SCRIPT_FIELDS:
                if data.get(k) != script.get(k):
                    err(f"{path.name}:{i}", f"call.{k} {data.get(k)!r} != script {script.get(k)!r}")
            s_turns = script["turns"]
            c_turns = data["turns"]
            if len(c_turns) != len(s_turns):
                err(f"{path.name}:{i}", f"turn count {len(c_turns)} != script {len(s_turns)}")
            for j, (ct, st) in enumerate(zip(c_turns, s_turns)):
                for k in TURN_FIELDS:
                    if ct.get(k) != st.get(k):
                        err(f"{path.name}:{i}", f"turn {j} {k} {ct.get(k)!r} != script {st.get(k)!r}")

    # references introduced earlier
    introduced_calls = set(calls)
    introduced_actions = set()
    introduced_procedures = set()
    introduced_blocks = set()
    # state.full may also introduce objects
    for i, obj in parsed:
        t = obj["type"]
        d = obj["data"]
        if t == "state.full":
            for c in d.get("calls", []):
                introduced_calls.add(c["id"])
            for a in d.get("actions", []):
                introduced_actions.add(a["id"])
            if d.get("procedure"):
                introduced_procedures.add(d["procedure"]["procedure_id"])
            if d.get("block"):
                introduced_blocks.add(d["block"]["block_id"])
        elif t in ("call.inbound", "call.outbound"):
            introduced_calls.add(d["id"])
        elif t == "action.proposed":
            introduced_actions.add(d["id"])
        elif t == "procedure.proposed":
            introduced_procedures.add(d["procedure_id"])
        elif t == "block.alert":
            introduced_blocks.add(d["block_id"])

        # ids are introduced by the event that creates them; references must point to an id seen so far
        refs = []
        if t in ("call.updated", "call.transcript"):
            refs.append(("call_id", d["call_id"], introduced_calls))
        if t in ("action.updated", "action.step", "action.thought", "action.confirmation_requested"):
            refs.append(("action_id", d["action_id"], introduced_actions))
        if t in ("procedure.confirmed", "procedure.question_answered", "procedure.step_updated",
                 "procedure.confidence_updated"):
            refs.append(("procedure_id", d["procedure_id"], introduced_procedures))
        if t == "block.cleared":
            refs.append(("block_id", d["block_id"], introduced_blocks))
        for kind, ref, pool in refs:
            if ref not in pool:
                err(f"{path.name}:{i}", f"{t} references unknown {kind} {ref!r}")

        # automatic stop of the dangerous tram: countdown on the alert, who decided on the clearing
        if t == "block.alert":
            auto = d.get("auto_stop_s")
            if auto is not None and not auto > 0:
                err(f"{path.name}:{i}", f"block.alert auto_stop_s must be > 0 or null, got {auto!r}")
        if t == "block.cleared":
            who = d.get("stopped_by")
            if who not in ("regulator", "senna"):
                err(f"{path.name}:{i}", f"block.cleared stopped_by must be 'regulator' or 'senna', got {who!r}")
            elif who == "senna" and not d["resolution"].startswith("No decision within"):
                err(f"{path.name}:{i}", "block.cleared stopped_by 'senna': resolution must say Senna decided alone")
            elif who == "regulator" and "by the regulator" not in d["resolution"]:
                err(f"{path.name}:{i}", "block.cleared stopped_by 'regulator': resolution must say the regulator decided")
        if t == "action.thought":
            err_text = check_thought_text(d["text"])
            if err_text:
                err(f"{path.name}:{i}", f"action.thought {err_text}")

        # call.transcript index must be a controller turn
        if t == "call.transcript":
            call = calls.get(d["call_id"], (None, None))[1]
            if call is not None:
                idx = d["index"]
                turn = next((x for x in call["turns"] if x["index"] == idx), None)
                if turn is None:
                    err(f"{path.name}:{i}", f"call.transcript index {idx} not a turn of {d['call_id']}")
                elif turn["speaker"] != "controller":
                    err(f"{path.name}:{i}",
                        f"call.transcript index {idx} is a {turn['speaker']!r} turn, expected 'controller'")

    # action.proposed counts + terminal state
    first_block_idx = next((i for i, o in parsed if o["type"] == "block.alert"), None)
    proposed = [(i, o["data"]["id"]) for i, o in parsed if o["type"] == "action.proposed"]
    before = [a for i, a in proposed if first_block_idx is not None and i < first_block_idx]
    if first_block_idx is None:
        err(path.name, "no block.alert found")
    elif len(before) != 5:
        err(path.name, f"expected 5 action.proposed before first block.alert, got {len(before)}")
    if len(proposed) != 6:
        err(path.name, f"expected 6 action.proposed total, got {len(proposed)}")

    last_status = {}
    for i, o in parsed:
        if o["type"] == "action.updated":
            last_status[o["data"]["action_id"]] = (i, o["data"])
    for i, aid in proposed:
        if aid not in last_status:
            err(f"{path.name}:{i}", f"action {aid} has no action.updated")
        else:
            li, d = last_status[aid]
            if not (d["status"] == "done" and d["verified"] is True):
                err(f"{path.name}:{li}",
                    f"action {aid} does not end done+verified (last: {d['status']}, verified={d['verified']})")


def fenced_blocks(md_text):
    """Yield (lineno, lang, body) for each fenced code block."""
    for m in re.finditer(r"^```(\w*)\s*\n(.*?)^```", md_text, re.M | re.S):
        lang = m.group(1)
        body = m.group(2)
        lineno = md_text[:m.start()].count("\n") + 1
        yield lineno, lang, body


def check_events_md(path):
    text = path.read_text(encoding="utf-8")
    seen_events = set()
    seen_commands = set()
    n_examples = 0
    for lineno, lang, body in fenced_blocks(text):
        if lang != "json":
            continue  # jsonc and other fences are skipped
        try:
            obj = json.loads(body)
        except json.JSONDecodeError as e:
            err(f"{path.name}:{lineno}", f"```json block is not valid JSON: {e}")
            continue
        if not isinstance(obj, dict):
            err(f"{path.name}:{lineno}", "```json block must be a single object")
            continue
        n_examples += 1
        try:
            if "ts" in obj:
                EventAdapter.validate_python(obj)
                seen_events.add(obj.get("type"))
                if obj.get("type") == "action.thought":
                    bad = check_thought_text(obj["data"]["text"])
                    if bad:
                        err(f"{path.name}:{lineno}", f"action.thought example {bad}")
            else:
                CommandAdapter.validate_python(obj)
                seen_commands.add(obj.get("type"))
        except Exception as e:
            err(f"{path.name}:{lineno}", f"example validation failed: {e}")
    for k in EVENTS:
        if k not in seen_events:
            err(path.name, f"no validated example for event {k!r}")
    for k in COMMANDS:
        if k not in seen_commands:
            err(path.name, f"no validated example for command {k!r}")
    return n_examples


def main():
    scenario = Path(sys.argv[1]) if len(sys.argv) > 1 else SCENARIO
    events_md = Path(sys.argv[2]) if len(sys.argv) > 2 else EVENTS_MD

    check_scenario(scenario)
    n_md = 0
    if events_md.exists():
        n_md = check_events_md(events_md)
    else:
        err(str(events_md), "file not found")

    if errors:
        print(f"FAILED — {len(errors)} problem(s):")
        for e in errors:
            print(f"  {e}")
        sys.exit(1)

    lines = scenario.read_text(encoding="utf-8").splitlines()
    counts = Counter(json.loads(l)["type"] for l in lines if l.strip())
    print(f"OK — {len(lines)} scenario events, {n_md} events.md examples validated")
    for k, v in counts.most_common():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
