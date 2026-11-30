# W3 — H executor (`back/app/executeur/`)

Runs the approved **saeiv / siv / main_courante** actions with H agents (`target: "call"` is W4's),
verifies them in the décor state, retries once, falls back to the décor API if one exists,
else ends `failed`. Contract: `contrat/events.md` ("Action status flow").

| File | Role |
|---|---|
| `runner.py` | `action.approve / reject / stop / confirm_click` handlers, per-action flow, parallel cap + per-décor locks, watchdog |
| `client.py` | `HClient` interface (`RunSpec`, `RunHooks`, `RunResult`): the runner never imports the SDK |
| `hai_client.py` | `RealHClient` — `hai-agents` SDK (lazy import) |
| `steps.py` | readable step labels: one H tool call (`click_web(…)`, `go_to_web(url=…)`) -> "Click Régulation menu item", "Open SAEIV (pre-filled: hold)" |
| `thoughts.py` | `clean_thought` / `thoughts_of`: the agent's reasoning and answer cleaned for `action.thought` |
| `fake_client.py` | `FakeHClient` — H_MODE=fake: steps, thoughts, confirmation round-trip, effect on the fake décor |
| `verify.py` | verification in `bus.decor_state(...)`, pure verifiers + polling |
| `fallback.py` | décor-API fallback registry (empty in real mode: no route known yet) |
| `settings.py` | env settings and per-software budgets |

## Env

| Var | Default | |
|---|---|---|
| `AUTO_APPROVE` | `on` | `back/app/auto_approve.py`: every proposed action starts by itself (same internal path as `action.approve`), the regulator only validates each agent's final click; `off` (or `0`, `false`, `no`) for tests and manual runs: the cockpit's Accept button is back. Never in `MODE=rejeu` |
| `AUTO_APPROVE_CALL_SETTLE_S` | 1 | the supervisor call action waits for no ringing / active call, plus this many seconds of quiet |
| `H_MODE` | `fake` when `MODE=simule\|rejeu`, else `real` | the H cloud cannot reach localhost |
| `H_PROFILE` | `fast` | `fast`: inline agent per session (`holo4-35b-a3b`, `reasoning_effort: low`, browser 1280x800, `settle_s` 0.5, `start_url` = the action's pre-filled address) · `flash`: the catalogue agent `H_AGENT`, instruction unchanged |
| `H_AGENT` | `h/web-surfer-flash` | catalogue id, used by `H_PROFILE=flash` |
| `H_KNOWLEDGE` | `on` | `on`: the inline `fast` agent carries the standing knowledge sheet of its tool in its `instructions` field (`knowledge/saeiv.md`, `siv.md`, `main_courante.md`); `off`: the agent definition exactly as before (for A/B runs). `flash` never takes it |
| `HAI_API_KEY` | — | real mode only |
| `H_MAX_PARALLEL` | 3 | parallel sessions (H Free plan: 3 concurrent sessions) |
| `H_CONCURRENCY_TRIES` | 3 | tries to create a session when H refuses for its concurrency limit (does not burn the attempt) |
| `H_CONCURRENCY_WAIT_S` | 5 | seconds between those tries |
| `H_RETRIES` | 1 | retries before the fallback |
| `H_CONFIRM_TIMEOUT_S` | 60 | no `confirm_click` = refused → `stopped` |
| `AUTO_CONFIRM_TARGETS` | `siv,main_courante` | targets whose final click is validated by Senna (no card, no wait); empty = ask for all |
| `H_WATCHDOG_GRACE_S` | 15 | added to `max_time_s` before we cancel the session ourselves |
| `H_FAKE_STEP_DELAY_S` | 0.8 | fake mode pace |
| `H_FAKE_FAIL_ATTEMPTS` | 0 | fake mode: first N attempts fail (rehearse retry / fallback) |

## One validation per tool (`AUTO_APPROVE`)

Nothing here asks the regulator to Accept a proposal any more: `back/app/auto_approve.py` listens to `action.proposed` and, for
an action still `proposed`, dispatches `action.approve` on the bus (`bus.dispatch_command`, no HTTP), so `_on_approve` below runs
exactly as after a click. The only validation left is the final click of each agent run (`action.confirmation_requested` →
`action.confirm_click`, 60 s, then refused → `stopped`), for every tool except those in `AUTO_CONFIRM_TARGETS`
(default `siv,main_courante`: Senna answers 'confirmed' itself, step "Senna checked the form and sent it").

- once per action id: a relaunch of a `stopped` / `failed` action (the runner re-proposes it as a clean card) and an
  `action.edit` republish are never auto-approved, only the regulator's Retry restarts a run; `demo.reset` forgets the ids;
- saeiv / siv / main_courante start at once: the per-décor lock and `H_MAX_PARALLEL` keep them in order (an action waiting for its
  turn stays `approved`);
- the supervisor call (`target: "call"`, W4's) waits until no call is `ringing` / `active` (the 1022 call may still be playing),
  then `AUTO_APPROVE_CALL_SETTLE_S` of quiet, then starts. It polls the state (every 0.25 s) rather than reacting inside the
  `call.updated` event, which is published while the calls engine holds its lock; an Accept pressed meanwhile wins and the wait
  ends;
- `act_cancel_pass_1015` (proposed after the block is cleared) is auto-approved too, its final click is still validated.

## What the agent thinks (`action.thought`)

The cockpit shows each agent's reasoning like Claude Code. A `policy_event` of an H session carries
`data.reasoning_content` (what the agent thinks) and `data.content` (what it says) next to its `tool_reqs`;
`hai_client.agent_thoughts(event)` hands both to `thoughts.clean_thought`, the runner (`ActionRun.on_thought`) publishes
`action.thought {action_id, index, kind: "thinking" | "saying", text}` and `bus.py` folds it into `Action.thoughts`.

- `index` = 0-based order of the agent's decision (policy step) in the run; thinking and saying of one decision share it; a
  retry (second session of the same run) continues after the last index shown; a relaunch (Retry) resets `thoughts` with the
  steps (the card is re-proposed clean) and starts again at 0.
- `text` is cleaned: no markdown, no `<tool_call>` / `name(arg=…)` syntax, no JSON (so never the raw payload of
  `request_confirmation`), whitespace collapsed, at most 600 characters (cut at a word, "…"). Empty texts and exact duplicates
  within a run are dropped; a `saying` equal to the `thinking` of its decision too.
- `Action.thoughts` keeps the last 30, so `state.full` carries the story (a cockpit that reloads mid-run loses nothing).
- `FakeHClient` (simulated / replay modes) sends 2 to 3 per run: it reads the summary line and says it asks for the
  confirmation (before the final click), then reads the success banner (after it). The pace follows `H_FAKE_STEP_DELAY_S`.
- Nothing new to set: it works with `H_PROFILE=fast` and `flash`. Not yet seen on a real H session (the field names come
  from the H docs and the SDK's event models): the live test must confirm `reasoning_content` is filled.

## Profiles (`H_PROFILE`)

Measured on the live SIV with its pre-filled page (7 November, no confirmation tool): `h/web-surfer-flash`
24-25 s / 3 steps; the inline agent below 15.7-17 s / 2 steps, 3 runs out of 3.

- **`fast` (default)** — `settings.fast_agent(target, start_url)` builds an inline agent for every session:
  model `holo4-35b-a3b`, `reasoning_effort: "low"`, one web environment `{"kind": "web", "mode": {"type":
  "visual", "width": 1280, "height": 800}, "settle_s": 0.5, "start_url": …}`. The SDK attaches our
  `request_confirmation` tool to the inline agent itself. `reasoning_effort: "disabled"` is **never** sent:
  2 runs out of 3 answered "Clicking Envoyer now" without clicking.
- **Knowledge sheets (`H_KNOWLEDGE`, default on)** — with `fast`, `fast_agent` adds `"instructions": <sheet of the target>`
  (H docs: appended to the agent's system prompt, no API object to create). One short English file per tool in
  `knowledge/` (at most 400 words, loaded once): what the tool is and where things sit at 1280x800, the final button and the
  look-alikes never to click, how success reads on screen, and the general rules (page pre-filled, never retype, no developer
  tools, one `request_confirmation` before the final click, wait two seconds on an empty page, stop when refused). The action
  instruction keeps only the per-action facts: address, field values, expected summary, confirmation sentence, success text.
  The first and the retry instructions are the same text with the sheet on or off, so `H_KNOWLEDGE=off` is a fair baseline
  for the sheet only if you accept that the generic sentences moved from the instruction to the sheet.
- **`flash`** — the catalogue agent `H_AGENT` (`h/web-surfer-flash`), exactly as before, as a fallback.

`start_url` (`RunSpec.start_url`): the runner takes the instruction's leading sentence "Go to <url> (that
is the whole address, without any final dot)." (`client.split_start_url`), hands the address to the inline
agent's browser and replaces the sentence with "The pre-filled page is already open in the browser (do not
navigate elsewhere). If the form looks empty, wait two seconds and look again: it fills itself." Any later
address in the text (the second partial terminus) is left for the agent to open. A retry keeps its own
first address as `start_url`. `RealHClient` publishes one step for that page ("Open SIV (pre-filled:
passenger message)") since the agent never emits a `go_to` for it. In the `flash` profile nothing is split:
the instruction keeps its "Go to …" sentence. Budgets are unchanged.

## Concurrency

- Global cap `H_MAX_PARALLEL` (default **3**: the H Free plan allows 3 concurrent agent sessions).
- **One session per décor** (`saeiv`, `siv`, `main_courante`): a lock per target, so the two SAEIV
  actions (hold, partial terminus; also cancel order) run one after the other (FIFO, in approval
  order). The three décors still run together, up to the cap. The lock is taken before the global
  slot and both are held until the action ends (retries and the décor-API fallback included),
  and released on done, failed, stopped or a crash. The SAEIV snapshot used by `verify` is taken
  once the lock is owned, so a waiting action never mistakes the previous action's changes for its own.
- A waiting action stays **`approved`** (contract flow: `running` only once a session is live, so the
  UI shows it waiting). `action.stop` -> `stopped` without ever starting; `action.reject` is not
  applicable once approved; `demo.reset` cancels waiters silently.
- If creating the H session fails because of the plan's concurrency limit (`ConcurrencyLimitError`
  raised by `RealHClient`: HTTP 429, or a message containing `concurren`, `too many` or `limit`; what
  matched is logged), the runner waits `H_CONCURRENCY_WAIT_S` and tries again, up to
  `H_CONCURRENCY_TRIES` times, without counting an attempt. Out of tries = one failed attempt
  (then the usual retry / fallback). H's exact error is not documented: confirm on a live run.

Budgets (decided): SAEIV 20 steps / 90 s (raised from 15 after the first live test), SIV 25 / 120 s, main courante 30 / 150 s.

## Run locally (fake décors only)

```bash
cd back && MODE=simule H_MODE=fake PORT=8003 uv run uvicorn app.main:app --port 8003
# W2 proposes the actions; to test alone, publish action.proposed (see tests/conftest.py)
curl -XPOST localhost:8003/api/command -H 'content-type: application/json' \
  -d '{"type":"action.approve","data":{"action_id":"act_hold_1003"}}'
```

Tests: `cd back && uv run pytest -q tests app` (executor: `app/executeur/tests`).

## Assumptions to confirm on the live décors (announce the planned test first, Reset after)

1. SAEIV state after **'Retenue à quai…'**: which of `ordres[]`, the tram's `rames[].ordres`,
   `journal[]` changes, and with what fields. `verify_saeiv_hold` is diff-based
   (a new entry mentioning the parc and the stop code) until then.
2. SAEIV state after **'Terminus partiel…'**: the shape of `terminus_partiels[]` (`ligne` / `arret` /
   `sens` assumed). `verify_saeiv_terminus` is diff-based on the stop code (+ line, + `sens` if present).
3. Does any décor expose an **action API route** (hold, terminus, cancel order, SIV message,
   main courante event)? If yes: `fallback.register_fallback(...)`.
4. **H SDK** (`hai-agents` 1.4.3, now installed; signatures checked offline): what is still unproven
   is the real tool round-trip during `stream()`, the `agent_view_url` format (absolute/relative) and the
   step labels on a real session. API host defaults to EU (`H_BASE_URL` to override).
5. SIV `affichage_bornes` / MC `journal_robot` timing: the MC verify window is 15 s (the ROBOT
   journal takes ~8 s).
