# Handoff — back side (William), 2026-11-07

Everything decided in the Devin back session, so work can continue from Claude Code without loss.
Read with docs/PROJECT-PLAN.md, CLAUDE.md / AGENTS.md, PLAN.md and `contrat/` (contrat/ wins over the project plan).

## 0. Working rules (from William)

- **Never open a PR and never merge without William's explicit OK.** Achille reviews every `contrat/` PR.
- One workstream = one worktree in `.worktrees/<ID>` (gitignored) = one branch = one PR.
- **Writes on the live décors** (H agent run, `POST /api/scenario/*`, manual clicks): announce in the
  William/Achille chat first, then Reset. Agent tests on the live décors only in wave 3, except one planned
  test per décor for W3. Dev runs against the fake décors (`MODE=simule`).
- Everything Senna shows and every identifier is in English; SAEIV / SIV / main courante stay in French.

## 1. State on GitHub

Everything is merged in `main` (checked on `main` at 4f98a02: back `uv run pytest -q` 27 passed, `app/rapport` 13,
`app/regles` 51, `app/cerveau` 14; front `npm run build` OK; `uv run contrat/validate.py` OK):
- contract: v1 (#1), `decors.status` + real pass-order label (#5), v1.1 (#8: real SIV and main courante paths,
  `LIBELLES.md` copies, Linkup dropped), `POST /api/question` + `incident.close` + recap timing (#19);
- back: W1 socle (#6), W4a safety rule (#7, not wired yet), W2a procedures + brain fallback (#17),
  D1 incident report (#4, router mounted at `/api/report/{incident_id}[.pdf]`), `bus.on_event` (#21);
- front: A1 cockpit (#3), contract-v1.1 fix (#15), A2 call window (#18), A3 thread (#16). A4 (actions, block, recap)
  is still running on the front side;
- audio: the 10 call voices (#9), `audio/gladia.json`.

Dropped: D2 Linkup, D3 Stripe (`recap.billing` = `{"status": "unavailable"}`).

Wave 2 worktrees are ready, up to date with `main`, no commit yet: `.worktrees/W2` (`back/w2-cerveau`),
`.worktrees/W3` (`back/w3-executeur`), `.worktrees/W4` (`back/w4-appels`). Start each with
`git fetch origin && git merge origin/main`.

## 2. Facts verified on the live décors

- SAEIV routes: Senna uses `POST {SAEIV_URL}/api/scenario/<step>` (JSON body `{}`), the human `/admin` page uses
  `/admin/scenario/<step>`. Steps: `reset`, `panne_1022`, `demande_franchissement_1015`, `retour_normal`,
  `franchissement_1015`, `arret_1015` (+ `vitesse`, `demo_auto`, `pause`, `reprise`, never touched by Senna).
- Captured states (reset → panne → demande → at signal → franchissement → arrêt) are in
  `back/app/regles/tests/fixtures/cap_*.json`; the fake SAEIV (`back/app/sim/decors.py`) replays them.
- `panne_1022`: `sections_occupees = [{"ligne":"T2","voie":1,"de":"REP","a":"DRA"}]`, rame 1022 REP→DRA `etat: "panne"`,
  `alerte` "18:42 Appel urgent du conducteur du véhicule 1022 (SV T209)".
- `demande_franchissement_1015` is two-phase: `demande_1015_en_attente: true` while 1015 runs to the signal, then
  `etape` changes (≈1 simulated minute).
- `franchissement_1015`: top-level `ordres` gets
  `{"id":"o1","type":"franchissement","heure":"HH:MM","libelle":"Franchissement 1015 - République V1 - Reprise normale (radio)","params":{"parc":"1015","signal":"République V1","mode":"Reprise normale","source":"radio","operateur":"regul43"}}`;
  the tram's own `rames[].ordres` stays empty. After `arret_1015` the order stays (cancel it with 'Annuler un ordre…'),
  1015 `etat: "arret_signal"`.
- SIV and main courante labels and click paths: `contrat/libelles-siv.md`, `contrat/libelles-main-courante.md`.
- Gladia live config: `audio/gladia.json` (model `solaria-1`, vocabulary, spelling).

## 3. Decisions already taken by William (do not re-ask)

Demo content
- Passenger message: fixed English text typed by the agent (no SIV template), on **'Toute la ligne T2'**, supports
  'BIV TRAM', 'BIV WEB', 'VEH TTS' (exact path in `contrat/scenario_demo.jsonl`, action `act_passenger_message`).
- Main courante: 'Matériel/Infrastructure' > 'PANNE TRAM > DÉFAUT TRACTION', parc 1022, perte d'exploitation
  'Matériel' / 'Panne matériel' / **12** 'KM PERDU', then 'DIFFUSION GROUPE'. **The event stays open.**
- Report in English, PDF with reportlab. Handover notes ("consignes") typed by a regulator: later, if time allows.

W2 brain
- **Templates + Claude**: the exact H-agent instructions come from coded templates with the verified labels; Claude only
  writes what the regulator reads (procedure summary, each action's `reason`, `/api/question` answers). Fallback
  `back/app/cerveau/secours.json` if Claude fails, times out (15 s) or returns invalid JSON; no API key → fallback.
- **Held tram computed** from the SAEIV state at proposal time (docs/PROJECT-PLAN.md rule: next tram behind 1022 on the same line /
  direction / track, held at the **next stop ahead of it**, `position` / `vers`); fallback 1003 at 'GOD - Godrans Les Halles'.
  Partial termini: small table per blocked section, `REP-DRA` → `REP - République` (A - Aller) and `NAT - Nation`
  (R - Retour) — no turn-back data exists in the décors.
- **Recap: manual close only** ("Close incident" card, `incident.close`, PR #19); the automatic recap stays behind
  `RECAP_AUTO=1`, off by default (William, after the UI test: it hid the closing card). Keep the thread question field
  (`POST /api/question`, PR #19).

W3 H executor
- **The software actions run in parallel, cap 3** (`H_MAX_PARALLEL`, default 3: the H Free plan allows 3 concurrent sessions). On top of the cap, **one session per décor at a time**: the two SAEIV actions (hold, partial terminus, cancel order) run one after the other, while SAEIV, SIV and main courante still run together. A waiting action stays `approved` (it publishes `running` only when its session really starts), still answers `action.stop` (-> `stopped`), and is dropped silently by `demo.reset`. If H refuses to create a session because of its concurrency limit, the back waits and retries a few times (`H_CONCURRENCY_TRIES`=3, `H_CONCURRENCY_WAIT_S`=5) without burning the attempt.
- **Budget per software**: SAEIV 20 steps / 90 s (raised from 15 after the first live test: the partial termini used 15 of 15), SIV 25 / 120 s, main courante 30 / 150 s (the project plan's 15/90 is too
  short for the SIV and main courante paths).
- **Pre-filled address from the first attempt, on the three décors** (SAEIV since #43; SIV and main courante since the speed
  branch): the agent opens `?agent=1&…` with every field in the address, retypes nothing, checks the summary line
  (SAEIV: starts with 'PRÊT À VALIDER'; SIV '… · PRÊT À ENVOYER'; main courante '… · PRÊT À ENREGISTRER'), calls
  `request_confirmation`, clicks the final button once (main courante: only 'Enregistrer – Perte d'exploitation', never
  'Enregistrer – Évènement'). Measured live: SIV 3 steps / 24 s instead of 12-13 steps / 62 s. The manual path only remains
  when the SIV bornes are not a whole line. Décors of 7 November evening (saeiv af70fb6, main-courante 0dbe424, siv 4f602ee):
  the two partial termini go in **one** SAEIV address (`arret2`/`sens2`, one 'Valider', one confirmation) and the agent answers
  on the green banner '✓ ORDRES CRÉÉS : …' without ever clicking the summary (real run: 8 clicks on it); the main courante
  address carries `diffusion=1` (automatic login, broadcast card first and ON: one click, answer on 'ENVOYÉE (CLOS) · 4 lignes
  ROBOT'); the SIV agent answers from 'ENVOYÉ : msg-… · … · 42 bornes'.
- **H agent profile** (`H_PROFILE`, env table in `back/app/executeur/README.md`): `fast` (default) builds an inline agent per
  session (`holo4-35b-a3b`, `reasoning_effort: low`, browser 1280x800, `settle_s` 0.5, `start_url` = the action's pre-filled
  address, so the instruction says the page is already open); measured 15.7-17 s / 2 steps against 24-25 s / 3 steps for
  `h/web-surfer-flash`. `flash` keeps `h/web-surfer-flash` (`H_AGENT`) exactly as before. Never `reasoning_effort: disabled`
  (the agent said "Clicking Envoyer now" without clicking, 2 runs out of 3). Budgets unchanged.
- **Tool knowledge** (`H_KNOWLEDGE`, env, default `on`; table in `back/app/executeur/README.md`): the inline `fast` agent gets a
  standing sheet per tool in its `instructions` (`back/app/executeur/knowledge/{saeiv,siv,main_courante}.md`, sourced from the
  décors' AGENT-MODE / LIBELLES and our own instruction texts): screen at 1280x800, final button, look-alikes never to click,
  success texts, general rules. The generic sentences (agent mode explanation, no developer tools, never retype, the plain-text
  look-alikes) left the per-action instructions, which kept the address, field values, summary check, confirmation and success
  text; `secours.json`, `contrat/scenario_demo.jsonl` and `events.md` follow. `H_KNOWLEDGE=off` restores the agent definition as
  before (no `instructions`), but not the removed generic sentences: for an exact old baseline use the commit before this change.
- **One validation per tool, `AUTO_APPROVE`** (env, default `on`; `off` for tests and manual runs; `back/app/auto_approve.py`, wired
  in `main.py`; table in `back/app/executeur/README.md`; decided by William): no separate "approve the actions" step. On
  `action.proposed` for an action still `proposed`, Senna dispatches the internal `action.approve` itself (bus, no HTTP), once per
  action id: a relaunch of a stopped / failed action stays the regulator's Retry (the ids are forgotten by `demo.reset`). The
  executor targets start at once (per-décor lock + 3 H sessions keep them in order); the supervisor call waits until no call is
  ringing / active (+ `AUTO_APPROVE_CALL_SETTLE_S`, default 1 s); `act_cancel_pass_1015` is auto-approved too. The regulator's only
  click per tool is the final click (`action.confirmation_requested`, 60 s timeout, unchanged, for ALL tools). Proposals are still
  published (the front shows them, already `approved`); `demo_driver`'s "all five done" rule and `flows.py` are untouched.
  `back/tests/conftest.py` and `app/cerveau/tests/conftest.py` set `AUTO_APPROVE=off` by default (the cerveau and executor tests
  expect proposals to stay proposed); `app/executeur/tests/test_auto_approve.py` turns it on. Not in `MODE=rejeu`.
- **Agent reasoning** (`action.thought`, additive event + `Action.thoughts`, last 30; `back/app/executeur/thoughts.py`, table in
  `back/app/executeur/README.md`): every H `policy_event` carries `reasoning_content` ("thinking") and `content` ("saying"); they are
  cleaned (no markdown, no tool-call syntax, no JSON, never the confirmation payload, <= 600 chars), deduplicated per run and
  published `{action_id, index, kind, text}` (`index` = 0-based policy step of the run; a relaunch resets them like the steps).
  `FakeHClient` sends 2 to 3 per run. The front reads exactly these names (`contrat/events.md` v1.7).
- **Pinned hold** (`HOLD_PIN`, env, `back/app/cerveau/settings.py`): default `1003@GOD` always proposes "Hold tram 1003 at Godrans Les
  Halles" (`plan.DEFAULT_HOLD`: Rame `1003 - T204`, Arrêt `GOD - Godrans Les Halles`, id `act_hold_1003`), whatever the tram
  positions when the 1022 call ends (the SAEIV clock runs in real time after `panne_1022`: with real-length calls the live choice
  was 1030 at CAR). The real SAEIV accepts that order wherever the trams are. `HOLD_PIN=off` (or `live`) keeps the choice from
  the live state (`plan.find_hold_tram`). The five actions then equal `contrat/scenario_demo.jsonl` / `secours.json` in every case.

W4 calls + safety
- Block explanation: **fixed coded text** (W4a's template, with `{"1022": 80}` passengers), never Claude (must show < 1 s).
- `POST /api/scenario/franchissement_1015` is **always** sent at the end of the last turn of `call_1015` ("Copy, passing
  the signal."), whatever the regulator said (deterministic demo).
- **Automatic stop of the dangerous tram** (`BLOCK_AUTO_STOP_S`, env read at call time, `back/app/appels/flows.py`; decision by
  William): the cockpit shows a big STOP button with a countdown; if the regulator has not decided within the delay, Senna stops
  tram 1015 by itself. Default `10` (seconds); `0`, `off`, `false` or an invalid value disables it (`Block.auto_stop_s` is then
  `null`); never armed in `MODE=rejeu`. `block.alert` carries `auto_stop_s` (the countdown the front displays, it starts when the
  alert is received); the back arms a timer of the same length. When it ends with the block still `active`, it runs exactly the
  path of `block.stop` (recall call, `arret_1015` with its retry, `block.cleared`, cancel action), and `block.cleared` carries
  `stopped_by: "senna"` with the resolution "No decision within 10 s: Senna stopped tram 1015 by itself. The pass order was
  cancelled by radio." (the regulator's Stop gives `stopped_by: "regulator"`: "Tram 1015 stopped by the regulator and the pass
  order cancelled by radio."). `block.stop`, `block.cleared` and `demo.reset` cancel the timer; it is single-shot (if the SAEIV
  fails twice the block stays active and the regulator's Stop retries, `stopped_by: "regulator"`). `Block.stopped_by` is set by
  the reducer; the recap timeline and the incident report say who decided.

## 4. Boundaries between W2, W3, W4 (who handles what)

| Item | Owner |
|---|---|
| `call.inbound` 1022 on SAEIV `etape` → `panne_1022`, `call.inbound` 1015 on → `demande_franchissement_1015` | W4 |
| Commands `call.answer`, `call.hangup`, `call.turn_ended`, `call.transcript`; events `call.*` | W4 |
| `POST /api/gladia/session` | W4 |
| Safety rule wiring (`on_change("saeiv.ordres")` → `SafetyRule.check` → `block.alert`), `block.stop` → recall call → `arret_1015` → `block.cleared` → `action.proposed act_cancel_pass_1015` | W4 |
| Actions with `target: "call"` (`act_call_supervisor`): `action.approve` / `action.reject`, outbound `call_mercier`, then `action.updated` done + verified | W4 |
| `procedure.proposed` (on `call.updated` `current_turn: 3` for `call_1022`, at the end of the call as a fallback), `procedure.question_answered`, `procedure.confidence_updated`, `procedure.confirm` / `procedure.change`, the 5 `action.proposed`, `action.edit` (re-render the template), `POST /api/question`, `incident.close`, `recap` | W2 |
| Actions with target `saeiv` / `siv` / `main_courante` (incl. `act_cancel_pass_1015`): `action.approve` / `reject` / `stop` / `confirm_click`, events `action.updated`, `action.step`, `action.confirmation_requested`, verification, retry, fallback | W3 |

Shared files: each workstream may add **one import + one `include_router` line** in `back/app/main.py` (trivial merge
conflicts are expected). Dependencies via `uv add` (W2 `anthropic`, W3 the H SDK); if `uv.lock` conflicts after merging
main, take main's lock and re-run your `uv add`. Ports: W2 8002, W3 8003, W4 8004.

## 5. Tickets

Common preamble: read docs/PROJECT-PLAN.md, CLAUDE.md/AGENTS.md, PLAN.md, this file and `contrat/` in full. Work only in your
folder. Code against the bus (`back/app/bus.py`: `publish`, `on_event`, `on_command`, `on_change`, `on_reset`,
`decor_state`, `now_ts`, `get_state`, `get_chronology`). Validate every published event (the bus does). Tests with
no network (mock Claude / H / Gladia / décors). Run `cd back && uv sync && uv run pytest -q`. Small commits.
**Stop before pushing / opening the PR and ask William.**

### W2 — brain (`back/app/cerveau/`, `procedures/`)
1. `on_event("call.updated")`: as soon as the driver's second message is over (`call_1022`, `current_turn: 3`;
   `PROPOSAL_TURN`, `0` = only at the end), build `procedure.proposed` (`proc_tram_breakdown`) once per incident
   (a declined call, or one that ends before turn 3, proposes when it ends): questions and steps verbatim from
   `procedures/tram_breakdown.md` / `secours.json`; Claude writes the `summary`, `facts`, `severity` and scores the
   procedure (`confidence` 0-100, `confidence_why` <= 140 chars, `alternatives` = the other `procedures/*.md` with their
   own score) in one call over the transcript heard so far + SAEIV state (structured JSON output, 15 s timeout,
   fallback). Model id configurable (`ANTHROPIC_MODEL`). Each field is validated on its own (ints clamped, ids must
   exist, titles read from the markdown); fallback confidence = coded rule `60 + 35 x answered/questions`
   (`cerveau/confidence.py`), alternatives at a fixed 10.
   Answers are scanned after each driver turn: `procedure.question_answered` once per answer (also while the procedure is
   shown, `Procedure.answers` in `state.full` follows), then `procedure.confidence_updated` (coded rule, no LLM call, never
   lower, `procedure.proposed` is not re-sent) when the score goes up. Final state after the call: 5/5 answers, 95 at least
   with the coded rule.
2. `procedure.confirm` → `procedure.confirmed`, then the 5 `action.proposed` (ids, targets, titles and field names as in
   `contrat/scenario_demo.jsonl`); `instruction` rendered from templates; held tram + stop computed (see §3);
   Claude writes `reason` (fallback: `secours.json`). `procedure.change`: only one procedure in the demo → re-propose it.
3. `action.edit` (only while `proposed`): update `fields`, re-render `instruction`, publish `action.proposed` again
   (same id, the reducer replaces it).
4. `POST /api/question` (contract #19): Claude answers from `procedures/*.md` in < 10 s, else fixed answer with
   `fallback: true`, never an error.
5. Recap: once per incident, built from `bus.get_chronology(incident_id)` (English timeline labels, actions from the
   state, `duration_s`, `report_url` = `/api/report/{incident_id}`, `billing` = `{"status":"unavailable"}`). Sent on
   `incident.close`; with `RECAP_AUTO=1` (off by default) also automatic when every action is terminal (`done`/`failed`/`rejected`/`stopped`) **and** the block is cleared **and**, if a block
   exists, the `act_cancel_pass_*` action exists and is terminal — otherwise the recap would fire at `block.cleared`,
   before W4 proposes the cancel action.
6. `on_reset`: clear everything.
Tests: full flow on the bus with fake call/action events; Claude mocked (ok / timeout / invalid JSON / no key).

### W3 — H executor (`back/app/executeur/`)
1. On `action.approve` for targets `saeiv` / `siv` / `main_courante`: `approved`, then a **new H session per action**
   (SDK and agent id per docs/PROJECT-PLAN.md §10 W3, check the catalogue), instruction = the action's current `instruction` (read
   from `bus.get_state()`), budget per software (§3), publish `running` with `live_url` as soon as known, relay each
   step as `action.step` (1-based, continuous across a retry).
2. Custom tool `request_confirmation(summary, fields)`: publish `awaiting_confirmation` + `action.confirmation_requested`,
   wait for `action.confirm_click` (60 s max, then treated as refused → `stopped`). Approved → back to `running`.
3. After the session: **verify in the décor state** (`bus.decor_state(...)`, poll a few seconds), never trust the agent:
   SAEIV `ordres` / `terminus_partiels` (hold, partial termini, cancelled order gone), SIV `messages[0]`
   (`actif: "Oui"`, `lignes: ["T2"]`, supports), main courante new `evenements` entry (parc 1022, category, actions
   `clos: true`, `journal_robot` 4 lines). Publish `done` + `verified`.
4. Failure: one retry, then fallback through the décor's own API if it exists (`mode: "fallback"`, `live_url: null`),
   else `failed`. `action.stop` cancels the session → `stopped`. `action.reject` on a proposed action → `rejected`.
5. Parallel runs (cap 3, one session per décor). `H_MODE=fake` (default in `MODE=simule`: the H cloud cannot reach localhost): simulated steps
   from the scenario labels, confirmation round-trip, then `done`.
6. Unknown so far: the SAEIV state shape after 'Retenue à quai…' and whether the décors expose action API routes for the
   fallback — discover with the one planned test per décor (announce it first, Reset after).

### W4 — calls + safety wiring (`back/app/appels/`, `back/app/regles/`)
1. Calls engine: load `audio/*/script.json` (mp3s are in `audio/`), map to contract `Call` objects (`call_1022`,
   `call_1015`, `call_recall_1015`, `call_mercier`). Triggers in §4. `call.answer` → `active`, `current_turn` 0;
   `call.turn_ended(index)` → next turn or `ended`; outbound calls go `active` by themselves and play all turns.
   `call.transcript` command → re-publish as event (controller turns only), final text stored by the reducer.
2. End of the last turn of `call_1015` → `POST {SAEIV_URL}/api/scenario/franchissement_1015` (JSON `{}`, 2 s timeout).
3. Safety rule (`app.regles.SafetyRule`, already merged): on `on_change("saeiv.ordres")` →
   `rule.check(bus.decor_state("saeiv"), {"1022": 80})` → `publish("block.alert", block)`; `rule.reset()` on reset.
4. `block.stop` → `call.outbound` `call_recall_1015`; at the end of Senna's turn (index 0) →
   `POST {SAEIV_URL}/api/scenario/arret_1015`, `block.cleared`, then `action.proposed act_cancel_pass_1015` (as in the
   scenario; 'Ordre' option = `"HH:MM - <libelle>"` read from SAEIV `ordres`).
5. `act_call_supervisor`: `action.approve` → `approved`, `running`, `call.outbound call_mercier`; when it ends → `done`,
   `verified: true`. `action.reject` → `rejected`.
6. `POST /api/gladia/session`: create a Gladia live session with `audio/gladia.json` (key stays in the back), return its
   URL; on failure return an error the front can fall back from (it then shows the scripted text).
   **Match the merged front** (`front/src/call/gladia.ts`): it POSTs with no body, 3 s timeout, reads
   `{"url": "wss://..."}` (also accepts `session_url` / `websocket_url` or a bare string), opens that WebSocket, streams
   raw PCM16 mono at 16 kHz, reads messages `{"type": "transcript", "data": {"is_final", "utterance": {"text"}}}` and
   sends `{"type": "stop_recording"}`. So the session must be created with PCM 16-bit / 16000 Hz / 1 channel, partial
   transcripts enabled, model / language / vocabulary / spelling from `audio/gladia.json` (vocabulary and spelling go
   under `realtime_processing`, see the `_note` in that file). Check the field names in Gladia's live API docs.
7. `on_reset`: clear calls and the rule. Every SAEIV call: 2 s max.
Tests: full 1022 call, 1015 call → franchissement POST (mocked) → block → recall → arrêt → cleared → cancel action,
supervisor call action; `MODE=simule` end-to-end on the fake SAEIV.

## 6. To tell Achille (not sent yet)

- #19 is merged (William merged it without your review, please have a look): A4 can add the "Close incident" button
  (`incident.close {incident_id}`); A3's question field already matches `POST /api/question` (`{question}` -> `{answer,
  procedure_id, fallback}`).
- `recap` timing is now documented in `contrat/events.md` (manual `incident.close` only; automatic only with
  `RECAP_AUTO=1`).
- W4 will implement `POST /api/gladia/session` to match `front/src/call/gladia.ts` (`{"url": ...}`, PCM16 16 kHz).

## 7. Prompts for Claude Code

Open Claude Code at the repo root (`/Users/williamtchen/Dev/Senna Systems H Company Hackathon`). It reads `CLAUDE.md`
(-> `AGENTS.md`) by itself.

**Prompt 1 — orchestrator (first message):**

> Read docs/HANDOFF.md, PLAN.md, docs/PROJECT-PLAN.md, CLAUDE.md, AGENTS.md and the whole contrat/ folder. Then give me, in French,
> a short status: what is merged, what is running, what is left for the back (W2, W3, W4 per HANDOFF section 5).
> Do not code anything yet. Rules: never push to main, never open a PR or merge without my explicit OK, announce any
> write on the live décors before doing it. Ask me questions before building each brick if a decision is not already
> in HANDOFF section 3.

**Prompt 2 — launch wave 2 (after reading the status):**

> Launch W2, W3 and W4 in parallel, each as its own sub-agent in its existing worktree (.worktrees/W2 on
> back/w2-cerveau, .worktrees/W3 on back/w3-executeur, .worktrees/W4 on back/w4-appels). Give each sub-agent the
> common preamble and its ticket from docs/HANDOFF.md section 5, the decisions of section 3 and the ownership table of
> section 4, verbatim. Each one first runs `git fetch origin && git merge origin/main`, works only in its folders,
> tests with no network, commits on its branch and stops before pushing. When one finishes, review its full diff and
> its test output yourself, then ask me before pushing and opening its PR. Keep PLAN.md up to date through small
> docs/plan-* PRs (with my OK).

**Prompt 3 — integration (wave 3, once W2/W3/W4 and A4 are merged):**

> Wave 3 (I1): on a branch integration/i1 in .worktrees/I1, run the back in MODE=simule on 8000 and the front on 5173,
> and play the whole demo scenario of docs/PROJECT-PLAN.md section 3 end to end; list every break, fix them in small commits, and ask
> me before any PR. Then prepare the run on the real décors (MODE=reel): tell me exactly which writes on the live décors
> it needs so I can announce them to Achille first.

## 8. Demo driver (one-button demo) — `back/app/demo_driver.py`

The jury only presses "Start the demo" (cockpit button: separate front task); nothing else needs a trigger
outside Senna. Tests: `back/tests/test_demo_driver.py`.

- `POST /api/demo/start` (HTTP 200 always): `demo.reset` path (Senna + fake décors + `POST /api/scenario/reset` on
  SAEIV / SIV / main courante), SAEIV `reset` again only if the first one failed (2 s timeout, one retry), waits up
  to 3 s for the observer to see `etape: "reset"` (a stale `panne_1022` snapshot would swallow the new breakdown),
  then SAEIV `panne_1022` (one retry). `{"ok": true}` or `{"ok": false, "error": "…"}`; a second call during the
  first is ignored (`{"ok": true, "ignored": true}`). `MODE=rejeu`: reset only (the replay restarts by itself).
  `MODE=reel` writes on the live décors (`SAEIV_URL`): announce it first, as for any live reset.
- Automatic 1015 request: per incident, once, only when the flow is complete: procedure confirmed AND all its actions
  (saeiv / siv / main_courante + the supervisor call action) `done`. `stopped|failed|rejected` or an unapproved action never
  trigger it (with `AUTO_APPROVE` on the five actions start by themselves, so "unapproved" only means rejected or held back by the
  supervisor call waiting for the line). Then, with no call `ringing` / `active` (the supervisor call may outlast the actions: the countdown restarts
  when it ends), `DEMO_PASS_DELAY_S` (default `5`) seconds later, POST `demande_franchissement_1015` on the SAEIV.
  Cancelled by a reset, a new incident, an action leaving `done` (Retry; re-armed when all are done again), a call
  starting; re-checked when the delay ends (a call active then postpones by 3 s, up to 60 s, then it fires anyway);
  skipped if `call_1015` or a block is in the state or the SAEIV is already past the request (by hand).
  `DEMO_AUTO_PASS=off` (default `on`) for tests and manual runs; never in `MODE=rejeu`.
  `back/tests/conftest.py` sets `DEMO_AUTO_PASS=off` by default. The SAEIV `/admin` buttons keep working.
- `GET /api/demo/status` (always 200, no side effect): `pass` = `off|idle|waiting_actions|waiting_call|countdown|fired|cancelled`,
  `seconds_left`, `done`/`total`, `blocked_by` (actions not `done`, with their status). `cancelled` = the automatic send
  failed. Details in `contrat/events.md`.
- `POST /api/demo/pass-now` ("Continue anyway"): fires the request now; `{"ok": false, "error": "…"}` (HTTP 200) when no
  incident, a call is active, an action is approved / running / awaiting confirmation, already made, or the SAEIV did
  not answer. Works with `DEMO_AUTO_PASS=off`, not in `MODE=rejeu`.
- A failed automatic request is retried once; a later action event re-arms it; otherwise press the `/admin` button.
