# `app.appels` — calls + safety wiring (W4)

Calls engine, scenario wiring of the coded safety rule, and `POST /api/gladia/session`.
Importing the package registers its bus handlers (`main.py` has one import + one `include_router`).

| File | What |
|---|---|
| `scripts.py` | `audio/*/script.json` → contract `Call` (`call_1022`, `call_1015`, `call_recall_1015`, `call_mercier`) |
| `engine.py` | ringing → active → ended. Commands `call.answer`, `call.turn_ended`, `call.hangup`, `call.transcript`. Hooks `on_turn_ended` / `on_call_ended` |
| `flows.py` | SAEIV triggers, safety rule, `block.stop` recall, `act_call_supervisor`, `act_cancel_pass_1015` |
| `saeiv.py` | `POST {SAEIV_URL}/api/scenario/<step>` (JSON `{}`, 2 s, never raises) |
| `gladia.py`, `router.py` | Gladia live session; the key stays in the back |
| `e2e_simule.py` | End-to-end driver against a local `MODE=simule` back |

## Flow

```
saeiv.etape == panne_1022                  -> incident.detected, call.inbound call_1022
call.answer / call.turn_ended(i) ...       -> call.updated (active, current_turn) ... ended
saeiv.etape == demande_franchissement_1015 -> call.inbound call_1015
  end of its last turn                     -> POST franchissement_1015 (always, whatever was said)
saeiv.ordres / sections_occupees change    -> SafetyRule.check(state, {"1022": 80}) -> block.alert
block.alert                                -> auto-stop timer (BLOCK_AUTO_STOP_S, default 10 s, off/0 = disabled, never in rejeu)
block.stop (or the timer: stopped_by senna) -> call.outbound call_recall_1015 (active, turn 0 by itself)
  end of Senna's turn 0                    -> POST arret_1015 (1 retry), block.cleared, action.proposed act_cancel_pass_1015
action.approve act_call_supervisor         -> approved, running, call.outbound call_mercier
  call ends                                -> action.updated done, verified true
```

Rules: only an exact `call.turn_ended` for the current turn advances a call (duplicates and stale
indexes are ignored). `call.transcript` is republished for `controller` turns only. Actions whose
`target` is not `call` are ignored (W3). `demo.reset` clears the calls and the rule.
A hang-up before the end of the supervisor call ends the action `failed` (`verified: false`);
`action.stop` on it hangs up and ends it `stopped`. A hang-up never triggers the SAEIV side effects.
If `arret_1015` fails twice, nothing is published: the block stays `active` and no cancel action is
proposed. Once the recall call is over, a new `block.stop` retries the POST (no new call), then clears
the block and proposes the action; `block.cleared` / `act_cancel_pass_1015` are never published twice.

`act_cancel_pass_1015`: `fields.Ordre` = `"HH:MM - <libelle>"` read from the SAEIV `ordres`
(fallback: `block.order`).

## Gladia

`POST /api/gladia/session` (no body) → `200 {"url": "wss://...", "session_id": "..."}`; any failure →
`503 {"error": "gladia_unavailable"}` (the front then shows the scripted text). Upstream:
`POST https://api.gladia.io/v2/live`, header `x-gladia-key`, body: `encoding: "wav/pcm"`,
`bit_depth: 16`, `sample_rate: 16000`, `channels: 1`, `model`, `language_config.languages`,
`messages_config.receive_partial_transcripts/receive_final_transcripts: true`,
`realtime_processing.custom_vocabulary(_config)` and `custom_spelling(_config)` from
`audio/gladia.json`. Checked against https://docs.gladia.io/api-reference/v2/live/init
(read-only; no authenticated call was made).

## Tests / local run

```bash
cd back && uv sync && uv run pytest -q          # tests/test_appels.py, tests/test_appels_gladia.py
MODE=simule PORT=8004 SIM_SPEED=30 uv run uvicorn app.main:app --port 8004
uv run python -m app.appels.e2e_simule          # in another terminal
```
