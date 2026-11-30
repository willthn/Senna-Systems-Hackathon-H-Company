# Senna — workstream plan

Live status of every workstream (docs/PROJECT-PLAN.md section 6). Updated by the orchestrator through small `docs/plan-*` PRs.
Status: `not started` / `running` / `PR open` / `merged` / `dropped`.
Worktrees live in `.worktrees/<ID>` (gitignored), removed once their PR is merged. Front ports: 5171 to 5174.

Last update: 2026-11-07 (night)

## Where we are

Back and front are merged and the whole scenario was played **through the cockpit, on the three real décors, with the
real H agents** (`MODE=reel`, front `VITE_MODE=real`): panne 1022 -> call -> procedure (5/5 answers, severity, facts) ->
Approve all (hold, partial termini, SIV message, main courante event, supervisor call; 3 H sessions at a time) -> 1015
request -> pass order by radio -> block -> Stop tram 1015 -> recall -> cancel the order -> closing card (resume time,
handover note) -> recap and PDF report. 6 of 6 actions verified in the décor state, never on the agent's word.

Timings of the last real run (from the breakdown): incident 2 s, procedure 35 s, all five actions done 91 s after
Approve all (hold 32 s, SIV 64 s, partial termini 74 s, main courante 83 s), cancel 36 s, incident closed at 4 min 15 s
(6 min 51 s before the SAEIV pre-filled first attempt).

Open: microphone + Gladia played by hand, the demo material.

## Workstreams

| Id | Owner | Branch | Folder | Status | PR | Blockers / notes |
|---|---|---|---|---|---|---|
| C0 | Achille + William | `contrat/v1` | `contrat/` | merged | #1 | — |
| C0.x | William | `contrat/decors-status` | `contrat/` | merged | #5 | Approved by Achille |
| C1.1 | William | `contrat/v1.1` | `contrat/` | merged | #8 | Approved by Achille; Linkup dropped from the contract (`context.linkup` no longer emitted) |
| C1.2 | William | `contrat/w2-question-close` | `contrat/` | merged | #19 | `POST /api/question` + `incident.close`; merged by William, Achille to re-read |
| A1 | Achille | `front/a1-cockpit` | `front/` | merged | #3 | — |
| FIX | Claude | `front/fix-contract-v11` | `front/src/bus/`, `front/src/mock/` | merged | #15 | — |
| A2 | Claude sub-agent | `front/a2-call` | `front/src/call/` | merged | #18 | Orchestration timeline hidden (kept in code) |
| A3 | Claude sub-agent | `front/a3-thread` | `front/src/thread/` | merged | #16 | Procedure / Approvals pills above the composer |
| A4 | Claude sub-agent | `front/a4-actions` | `front/src/actions/`, `front/src/block/`, `front/src/recap/` | merged | #23 | — |
| A5 | Achille | `front/design-polish` | `front/src/ui/` | merged | #28, #37 | Achille's design and the real cockpit wiring |
| C3 | Achille + William | `contract v1.2` | `contrat/` | merged | #36 | Front needs, optional additions |
| C2 | William + Achille | `claude/contrat-labels-*` | `contrat/` | merged | #40 | Agent-mode label copies (`libelles-saeiv.md` added) and replay instructions |
| V12 | Claude | `claude/back-v12-*`, `claude/h-concurrency-*` | `back/` | merged | #38, #39 | Back side of v1.2 (answers, facts, severity, step toggle, closing note, reference); cap of 3 H sessions, one per décor |
| FIX2 | Claude | `claude/back-relaunch-actions-*`, `claude/front-retry-button` | `back/`, `front/` | merged | #42, #41 | Retry on stopped/failed actions, grounded questions, manual close, closing note in the report |
| FIX3 | Claude | `claude/saeiv-prefill-steps-*`, `claude/front-recap-qa-*` | `back/`, `front/` | PR open | — | SAEIV pre-filled address on the first attempt, readable agent steps; closing note at the top of the recap, Ask Senna kept after a reload |
| W1 | William (Devin) | `back/w1-socle` | `back/` | merged | #6 | + `bus.on_event` (#21) |
| W2 | William | `back/w2-cerveau` | `back/app/cerveau/`, `procedures/` | merged | #26 | Brain: Haiku (`claude-haiku-5-5`, `ANTHROPIC_MODEL`) writes summary / reasons / answers, coded templates write every agent instruction, `secours.json` fallback |
| W3 | William | `back/w3-executeur` | `back/app/executeur/` | merged | #27 | H executor, `hai-agents` 1.4.3, verified in the décor state, one retry; real décor-API fallback registry is **empty on purpose** (computer use only, no API) |
| W4a | William | `back/w4a-regle-securite` | `back/app/regles/` | merged | #7 | — |
| W4 | William | `back/w4-appels` | `back/app/appels/`, `back/app/regles/` | merged | #25 | Calls, safety wiring, `POST /api/gladia/session` (real Gladia session never created yet) |
| AGT | Claude | `fix/agent-framing`, `feat/*-agent-mode` | `back/app/cerveau/`, `back/app/executeur/`, `back/app/saeiv_agent.py` | merged | #30, #31, #32, #33, #34 | SAEIV 20 steps; agent mode `?agent=1` on each décor; retry on the pre-filled address with cleanup of a partial result |
| DOC | Claude | `docs/live-writes` | `docs/RUNBOOK_LIVE_WRITES.md` | merged | #29 | Every write on the live décors, to announce first; Achille's OK recorded |
| D1 | Devin | `devin/d1-rapport` | `back/app/rapport/` | merged | #4 | Router mounted, `reportlab` declared |
| D2 | Devin | `devin/d2-linkup` | `back/app/linkup/` | dropped | — | Linkup dropped |
| D3 | — | `devin/d3-stripe` | `back/app/stripe/` | dropped | — | Stripe dropped |
| AUD | William | `audio/voix` | `audio/` | merged | #9 | — |
| I1 | Achille + William | `integration/i1` | all | running | — | Cockpit + back + real décors done (see above); microphone + Gladia to play by hand |

## Décors (separate repos, delivered and deployed)

| Décor | Owner | Agent mode (`?agent=1`) | Notes |
|---|---|---|---|
| SIV (`information-voyageur`) | William | merged #3, deployed (`ac2ed90`) | pre-filled address, idempotent buttons, summary line; 13 steps (was 44) |
| Main courante (`main-courante`) | William | merged #4, deployed (`5b99f3b`) | pre-filled login and event address, `Activer la diffusion groupe`; 16 steps |
| SAEIV | Achille's team | deployed (`b3231bb`) | pre-filled dialogs, summary line; cancel-order effect documented; REP (A) terminus no longer turns the 1015 back |

## Known issues and next steps

1. **Microphone + Gladia**: to play by hand in Chrome (push-to-talk on the controller turns); the session route works with the real key.
2. **H plan**: Free plan (about 60 sessions per month, about 25 used) plus topped-up credits, **3 concurrent sessions**; the executor caps at 3 (`H_MAX_PARALLEL`), one session per décor. A full real run costs 6 sessions.
3. **Confirmation timeout**: 60 s per final click (`H_CONFIRM_TIMEOUT_S`); a missed one ends `stopped` with the reason in the steps, and Retry relaunches it.
4. **Demo material**: backup video, timed script, pitch, two full rehearsals. Hand-in Sunday 14:00.
5. **SAEIV open questions** (not blocking): should "Retour normal" keep lifting the partial termini; agent window size.

## Partner tech (rules)

- H Company: mandatory, used for real (W3 executor, about 25 sessions so far).
- Gladia: used (A2 live transcription, W4 session route); real session route verified with the key; microphone to play by hand.
- Linkup: dropped in contract v1.1 (#8, approved by Achille). Gladia covers the Gladia-or-Linkup rule.
- Devin: W1, W4a, W2a, D1, contracts (#5, #8, #19), `bus.on_event` (#21). Back-side handoff: `docs/HANDOFF.md`.
- Stripe: dropped.
