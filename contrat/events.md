# Senna contract — events & commands (v1)

Reference for the front/back contract. Types: `contrat/types.py` (Pydantic v2, back) and
`contrat/types.ts` (TypeScript, front) — keep them in sync. Worked example:
`contrat/scenario_demo.jsonl`, checked by `uv run contrat/validate.py`.

## Transport

- **Events** back → front: WebSocket `ws://localhost:8000/ws`. Each message is an envelope
  `{"type": "...", "ts": "18:42:03", "data": {...}}`. `ts` is the simulated SAEIV clock
  (`HH:MM:SS`).
- `state.full` is sent once on connect with the whole current state, so reloading the page
  loses nothing.
- **Commands** front → back: `POST http://localhost:8000/api/command` with
  `{"type": "...", "data": {...}}` (no `ts`).
- `POST /api/gladia/session` returns the Gladia realtime session URL; the API key stays in
  the back.
- `POST /api/question` — the regulator asks Senna a free question in the thread ("what does
  the procedure say if…"). Plain HTTP request/response, **not** an event: the answer is not
  part of `State` and is not broadcast. Body `QuestionRequest`, response `QuestionAnswer`
  (`types.py` / `types.ts`). The back answers from `procedures/*.md` with Claude in under 10 s;
  if Claude fails or is too slow it returns a fixed answer with `fallback: true`, never an
  error. `reference` points at the part of the procedure the answer relies on (shown under the
  answer); `null` when there is none.

```jsonc
// POST /api/question
{ "question": "What does the procedure say if a passenger feels unwell on board?" }
// 200
{ "answer": "Tell the driver to keep the doors closed and send the field supervisor; ...",
  "procedure_id": "proc_tram_breakdown",
  "fallback": false,
  "reference": "Tram broken down on the line · step 6" }
```

- **Agent frames** (live mini player; plain HTTP, **not** events, not part of `State`). H has no
  video, only one screenshot per agent step; the back keeps the last 12 of the current run:
  - `GET /api/actions/{action_id}/frames` → `{action_id, run, frames: [{index, url, ts, next_action}]}`
    (`url` = `/api/actions/<id>/frames/<index>.png?run=<run>`, `ts` the back clock `HH:MM:SS`,
    `next_action` = what the agent did on that screen, `null` on the last frame until its next decision:
    `{kind: click|type|scroll|wait|open|key|answer|other, label, x, y}` with `label` the step text of
    `action.step` and `x`,`y` normalized 0 to 1 or `null`). `404` while the action has no frame.
  - `GET /api/actions/{action_id}/frames/{index}.png` → `image/png`, immutable
    (`Cache-Control: public, max-age=3600, immutable`); `404` once the frame is gone or `run` is not the
    current run. `GET /api/actions/{action_id}/screenshot` is an alias of the latest frame (`no-store`).
  - The frames stay after the action ends; a relaunch starts a new `run`; `demo.reset` clears them.
    In `MODE=simule|rejeu` (fake H client) there are none: every route answers `404`.

- **Start the demo** — `POST /api/demo/start` (plain HTTP, no body, **not** an event). Does what `demo.reset`
  does (Senna state and the three décors), then starts the breakdown on the SAEIV (`panne_1022`), so the
  jury needs no trigger outside Senna. Always HTTP 200, quickly: `{"ok": true}`, or
  `{"ok": false, "error": "The SAEIV did not start the breakdown."}` (short English reason, to show as is).
  A second call while the first is running answers `{"ok": true, "ignored": true}` and does nothing.
  The `call.inbound` of the 1022 driver then follows as usual.
  - **Automatic 1015 request.** Once per incident, only when the flow is complete: `procedure.confirmed` and
    **all** its actions (`saeiv` / `siv` / `main_courante` and the supervisor `call` action) are `done`;
    `stopped`, `failed`, `rejected` or an unapproved action never trigger it. Then, once no call is `ringing` /
    `active`, `DEMO_PASS_DELAY_S` seconds later (env, default `5`) the back triggers the SAEIV scenario
    `demande_franchissement_1015` and the `call.inbound` of the 1015 driver follows (a last check postpones up
    to 60 s while a call is active). Cancelled by a reset, a new incident, an action that leaves `done` (Retry:
    re-armed when all are done again) or a call that starts; skipped if the request was already made by hand
    (`/admin`). `DEMO_AUTO_PASS` (env, default `on`; `off` for tests and manual runs) switches it; never fires in
    `MODE=rejeu`. No new event or field.
- **Request status** — `GET /api/demo/status` (cheap, no side effect, always 200), for the cockpit countdown:
  `{"pass": "off"|"idle"|"waiting_actions"|"waiting_call"|"countdown"|"fired"|"cancelled", "seconds_left": float|null,
  "done": int, "total": int, "blocked_by": [{"action_id": "act_hold_1003", "status": "stopped"}]}`.
  `idle`: no confirmed procedure yet; `waiting_actions`: confirmed, actions not all `done` (`blocked_by` lists the
  others, `done`/`total` count the flow's actions, 5 in the demo); `waiting_call`: all done, a call is still on;
  `countdown`: `seconds_left` until the request; `fired`: made (by Senna, by hand or by `pass-now`); `cancelled`:
  the automatic send failed (the SAEIV did not answer), `pass-now` or `/admin` still work; `off`:
  `DEMO_AUTO_PASS=off` or `MODE=rejeu`.
- **Continue anyway** — `POST /api/demo/pass-now` (plain HTTP, no body): sends the 1015 request now (cockpit button
  when some actions are stopped / rejected and nothing runs). Always 200: `{"ok": true}` or
  `{"ok": false, "error": "…"}` with a short English reason when there is no incident, a call is `ringing` /
  `active`, an action is `approved` / `running` / `awaiting_confirmation`, the request was already made (once per
  incident) or the SAEIV did not answer.

## Language rule

Everything Senna shows and every identifier in this contract is **in English**. Exception:
the legacy PCC software (SAEIV, SIV, main courante) stays **in French** — its UI labels and
API fields are kept verbatim inside `instruction`, `fields`, `steps`, `order`, etc.
("Régulation", "Retenue à quai…", "1003 - T204", "Perte d'exploitation", "18:44 -
Franchissement 1015 - République V1 - Reprise normale (radio)").

### Renamed from README section 7

| README (French) | Contract (English) |
|---|---|
| `/api/commande` | `POST /api/command` |
| `/api/rapport/{incident_id}` | `/api/report/{incident_id}` |
| `etat.complet` | `state.full` |
| `incident.detecte` | `incident.detected` |
| `appel.entrant` | `call.inbound` |
| `appel.sortant` | `call.outbound` |
| `appel.maj` | `call.updated` |
| `appel.transcription` | `call.transcript` |
| `procedure.proposee` | `procedure.proposed` |
| `procedure.confirmee` | `procedure.confirmed` |
| `contexte.linkup` | `context.linkup` |
| `action.proposee` | `action.proposed` |
| `action.maj` | `action.updated` |
| `action.etape` | `action.step` |
| `action.validation_demandee` | `action.confirmation_requested` |
| `blocage.alerte` | `block.alert` |
| `blocage.leve` | `block.cleared` |
| `recap` | `recap` |
| `appel.decrocher` | `call.answer` |
| `appel.raccrocher` | `call.hangup` |
| `appel.tour_termine` | `call.turn_ended` |
| `procedure.confirmer` | `procedure.confirm` |
| `procedure.changer` | `procedure.change` |
| `action.autoriser` | `action.approve` |
| `action.refuser` | `action.reject` |
| `action.arreter` | `action.stop` |
| `action.modifier` | `action.edit` |
| `action.valider_clic` | `action.confirm_click` |
| `blocage.arreter` | `block.stop` |
| `demo.reset` | `demo.reset` |
| tool `demander_validation` | tool `request_confirmation` |
| speaker `pcc` | speaker `controller` |
| speaker `conducteur` | speaker `driver` |
| speaker `agent_maitrise` | speaker `supervisor` |
| `sens` (`entrant`/`sortant`) | `direction` (`inbound`/`outbound`) |
| `interlocuteur` | `caller` |
| `rame` | `vehicle` |
| `sv` | `service` |
| `arret` | `stop` |
| `tours` | `turns` |
| `qui` | `speaker` |
| `texte` | `text` |
| `transcription` | `transcript` |
| `statut` (`sonne`/`en_cours`/`termine`) | `status` (`ringing`/`active`/`ended`) |
| `cible` (`appel`/`saeiv`/`siv`/`main_courante`/`passation`) | `target` (`call`/`saeiv`/`siv`/`main_courante`/`passation`) |
| `titre` | `title` |
| `pourquoi` | `reason` |
| `lien_direct` | `live_url` |
| `etapes` | `steps` |
| `verifie` | `verified` |
| `champs` | `fields` |
| `accord` | `approved` |
| `tour_courant` | `current_turn` |
| `libelle` | `label` |
| `lieu` | `location` |
| `heure` | `time` |
| `resume` | `summary` |
| `itineraires` | `routes` (`line`, `from_stop`, `to_stop`, `advice`) |
| `comment` | `resolution` |
| `duree` | `duration_s` |
| `chronologie` | `timeline` |
| `facturation` | `billing` |
| `appel_id` | `call_id` |
| `blocage_id` | `block_id` |
| action `statut` (`proposee`/`autorisee`/`en_cours`/`validation`/`terminee`/`echouee`/`refusee`/`arretee`) | action `status` (`proposed`/`approved`/`running`/`awaiting_confirmation`/`done`/`failed`/`rejected`/`stopped`) |
| action `mode` (`agent`/`secours`) | action `mode` (`agent`/`fallback`) |

Additions vs README section 7: `Action.fields` (editable values keyed by legacy UI label),
`Procedure.status`, `Block.status` + `Block.source`, `Block.auto_stop_s` + `Block.stopped_by` (+ `BlockCleared.stopped_by`), `LinkupContext.passenger_message`,
`Recap.incident_id`, `Turn.transcript`, event `decors.status`.

## Objects

Payload objects carried inside `data`. Examples below are excerpts (comments mark
omissions); every field is always present — the back serialises Python defaults too.

```jsonc
// Call — a phone call (scripted turns from audio/*/script.json)
{
  "id": "call_1022",                  // same id as audio/1022/script.json
  "direction": "inbound",             // inbound | outbound
  "caller": "Julien MARCHAND",        // the person on the other end
  "role": "driver",                   // driver | supervisor
  "vehicle": "1022",
  "service": "T209",
  "stop": "Drapeau",
  "status": "ringing",                // ringing | active | ended
  "turns": [
    { "index": 0, "speaker": "driver", "audio": "/audio/1022/01.mp3",
      "text": "Control, this is tram 1022, service T209.", "transcript": null },
    { "index": 1, "speaker": "controller", "audio": null,
      "text": "1022, Control, go ahead.", "transcript": null },
    // ... one Turn per scripted line; "controller" turns are spoken live by the
    // regulator (Gladia), audio is null, transcript fills in via call.transcript
  ]
}
```

```jsonc
// Turn — one scripted line of a call
{ "index": 0, "speaker": "driver", "audio": "/audio/1022/01.mp3",
  "text": "Control, this is tram 1022, service T209.", "transcript": null }
// speaker: driver | supervisor | controller | senna
// transcript: final Gladia text of a "controller" turn, else null
```

```jsonc
// Action — something Senna wants to do in a legacy software
{
  "id": "act_hold_1003",
  "target": "saeiv",                  // saeiv | siv | main_courante | passation | call
  "title": "Hold tram 1003 at Godrans Les Halles",
  "reason": "Tram 1003 is next behind 1015 on track 1. ...",
  "instruction": "Go to https://saeiv-production.up.railway.app/?agent=1&action=retenue&rame=1003%20-%20T204&... (that is the whole address, without any final dot). ... Check that the line 'Résumé' ... starts with 'PRÊT À VALIDER' ...",
  "fields": { "Rame": "1003 - T204", "Arrêt": "GOD - Godrans Les Halles", "Durée (mn)": "10" },
  "status": "proposed",               // proposed | approved | running | awaiting_confirmation | done | failed | rejected | stopped
  "mode": "agent",                    // agent | fallback
  "live_url": null,                   // H agent-view URL once running
  "steps": [],                        // agent steps so far ("Click 'Valider'", ...)
  "thoughts": [],                     // what the agent thinks / says so far, last 30: {index, kind, text}
  "verified": null                    // true | false | null — checked in the legacy software state
}
```

```jsonc
// Incident — a detected disruption
{ "incident_id": "inc_1022",
  "title": "Tram 1022 immobilised between République and Drapeau",
  "vehicle": "1022", "location": "REP-DRA V1 (République - Drapeau, track 1)",
  "time": "18:42", "summary": "SAEIV alarm: tram 1022 (SV T209) traction fault, ...",
  "line": "T2",                       // tram line of the vehicle, shown as a badge; null if unknown
  "saeiv_url": "https://saeiv-production.up.railway.app" }  // "View in SAEIV" link; null if none
```

```jsonc
// Procedure — the playbook proposed after a call, confirmed by the regulator
{ "procedure_id": "proc_tram_breakdown", "title": "Tram broken down on the line",
  "summary": "Tram 1022 (SV T209) lost traction between République and Drapeau, ...",
  "questions": ["Where exactly is the tram?", "..."],
  "steps": ["Tell the driver to stay on board, ...", "..."],
  "status": "proposed",               // proposed | confirmed
  "severity": "high",                 // low | medium | high | critical | null (not assessed)
  "facts": ["About 80 passengers", "No injuries", "Doors closed"],  // why this procedure, from the call
  "answers": ["REP-DRA V1", "80 passengers", null, null, null],     // one per question; null = not answered yet
  "steps_done": [0],                  // 0-based indexes of steps ticked off by hand
  "confidence": 88,                   // 0-100: how well the procedure fits what the driver said so far; null = not scored
  "confidence_why": "Traction loss reported, 80 passengers, tram stopped between two stops",  // <= 140 chars
  "alternatives": [ { "procedure_id": "proc_signal_pass_request",
                      "title": "Request to pass a closed signal", "confidence": 8 } ] }  // other procedures, own 0-100 score
```

```jsonc
// LinkupContext — replacement itineraries + ready passenger message
{ "title": "Replacement routes République - Dijon Valmy",
  "routes": [ { "line": "Replacement bus", "from_stop": "République",
                "to_stop": "Dijon Valmy", "advice": "Serves the T2 stops ..." } ],
  "sources": [ { "title": "Emirates Mobilités - Traffic info", "url": "https://..." } ],
  "passenger_message": "T2 interrupted between République and Dijon Valmy. ..." }
// passenger_message < 120 chars, ready for the SIV message
```

```jsonc
// Block — a dangerous order caught by the coded safety rule
{ "block_id": "block_pass_1015",
  "title": "Dangerous order: tram 1015 cleared into an occupied section",
  "explanation": "Tram 1015 was told to pass the red signal ... Risk of collision.",
  "vehicle": "1015", "section": "REP-DRA V1",
  "order": "Franchissement 1015 - République V1 - Reprise normale (radio)",  // SAEIV ordres[].libelle, verbatim
  "source": "radio",                  // radio | saeiv — SAEIV ordres[].params.source
  "status": "active",                 // active | cleared
  "auto_stop_s": 10.0,                // optional, default null: countdown (s) shown next to the Stop button; if the regulator
                                      // has not decided by then, Senna stops the tram by itself. null = no automatic stop
  "stopped_by": null }                // optional, default null: "regulator" | "senna", set when the block is cleared
```

```jsonc
// DecorsStatus — connection status of the three legacy décors, as seen by the back observers
{ "saeiv":         { "ok": true,  "last_ok_ts": "18:42:03" },
  "siv":           { "ok": true,  "last_ok_ts": "18:42:03" },
  "main_courante": { "ok": false, "last_ok_ts": "18:41:50" } }
// ok: last GET /api/state succeeded; last_ok_ts: SAEIV clock of the last success, null if never
```

```jsonc
// Recap — end-of-incident summary (also the payload of the "recap" event)
{ "incident_id": "inc_1022", "duration_s": 600,
  "timeline": [ { "ts": "18:42:00", "label": "Incident detected: ..." } ],
  "actions": [ { "action_id": "act_hold_1003", "title": "...", "target": "saeiv",
                 "status": "done", "mode": "agent", "verified": true } ],
  "report_url": "/api/report/inc_1022",
  "billing": { "status": "ok", "customer": "Emirates Network (pilot)",
               "meter": "incidents_handled", "monthly_quantity": 1,
               "estimated_amount": 49.0, "currency": "eur",
               "dashboard_url": "https://dashboard.stripe.com/test/customers" } }
// billing.status: ok | unavailable — when "unavailable" the other billing fields are omitted
```

## Events (back → front, WebSocket `/ws`)

Envelope: `{"type": "...", "ts": "HH:MM:SS", "data": {...}}`.

### `state.full`

Sent once when the front opens the WebSocket — the whole current `State`, so a reload loses
nothing. All seven keys are always present (`null`/`[]` when empty).

```json
{
  "type": "state.full",
  "ts": "18:40:00",
  "data": {
    "incident": null,
    "calls": [],
    "procedure": null,
    "linkup": null,
    "actions": [],
    "block": null,
    "recap": null
  }
}
```

### `decors.status`

Connection status of the three décors (SAEIV, SIV, main courante), polled by the back
observers. Sent right after `state.full` on every WebSocket connect, then broadcast on every
change. Not part of `State`, not logged in the incident chronology. `data` is a
[`DecorsStatus`](#objects).

```json
{
  "type": "decors.status",
  "ts": "18:42:03",
  "data": {
    "saeiv": { "ok": true, "last_ok_ts": "18:42:03" },
    "siv": { "ok": true, "last_ok_ts": "18:42:03" },
    "main_courante": { "ok": false, "last_ok_ts": "18:41:50" }
  }
}
```

### `incident.detected`

Sent when the SAEIV observer sees the breakdown step (`panne_1022`). `data` is an
[`Incident`](#objects).

```json
{
  "type": "incident.detected",
  "ts": "18:42:00",
  "data": {
    "incident_id": "inc_1022",
    "title": "Tram 1022 immobilised between République and Drapeau",
    "vehicle": "1022",
    "location": "REP-DRA V1 (République - Drapeau, track 1)",
    "time": "18:42",
    "summary": "SAEIV alarm: tram 1022 (SV T209) traction fault, immobilised between REP and DRA on track 1. Urgent call from the driver pending."
  }
}
```

### `call.inbound`

Sent when an inbound call appears (the 1022 driver call, then the 1015 pass request).
`data` is a full [`Call`](#objects) with `status: "ringing"`.

```json
{
  "type": "call.inbound",
  "ts": "18:42:01",
  "data": {
    "id": "call_1022",
    "direction": "inbound",
    "caller": "Julien MARCHAND",
    "role": "driver",
    "vehicle": "1022",
    "service": "T209",
    "stop": "Drapeau",
    "status": "ringing",
    "turns": [
      { "index": 0, "speaker": "driver", "audio": "/audio/1022/01.mp3", "text": "Control, this is tram 1022, service T209.", "transcript": null },
      { "index": 1, "speaker": "controller", "audio": null, "text": "1022, Control, go ahead.", "transcript": null },
      { "index": 2, "speaker": "driver", "audio": "/audio/1022/02.mp3", "text": "I've lost traction just after République, heading to Valmy. I'm stuck between République and Drapeau with about 80 passengers on board.", "transcript": null },
      { "index": 3, "speaker": "controller", "audio": null, "text": "Copy. Any injuries? Doors?", "transcript": null },
      { "index": 4, "speaker": "driver", "audio": "/audio/1022/03.mp3", "text": "No injuries, doors closed, passengers are calm. I tried a reset, it won't restart.", "transcript": null },
      { "index": 5, "speaker": "controller", "audio": null, "text": "Copy. Stay on board, keep the doors closed, make an announcement. I'm sending someone, I'll call you back.", "transcript": null },
      { "index": 6, "speaker": "driver", "audio": "/audio/1022/04.mp3", "text": "Copy Control, staying on board.", "transcript": null }
    ]
  }
}
```

### `call.outbound`

Sent when Senna places a call itself (the 1015 recall, the field-supervisor call).
`data` is a full [`Call`](#objects) with `status: "ringing"`.

```json
{
  "type": "call.outbound",
  "ts": "18:43:08",
  "data": {
    "id": "call_mercier",
    "direction": "outbound",
    "caller": "David MERCIER",
    "role": "supervisor",
    "vehicle": "1022",
    "service": "T209",
    "stop": "Drapeau",
    "status": "ringing",
    "turns": [
      { "index": 0, "speaker": "senna", "audio": "/audio/mercier/01.mp3", "text": "David, Control. Tram 1022 has lost traction between République and Drapeau, 80 passengers, no injuries. Can you go on site?", "transcript": null },
      { "index": 1, "speaker": "supervisor", "audio": "/audio/mercier/02.mp3", "text": "Copy, leaving Darcy now, I'll be there in ten minutes.", "transcript": null }
    ]
  }
}
```

### `call.updated`

Sent on every call status/turn change: ringing → active → ended, and `current_turn`
tracking which scripted turn is playing (`null` when ended).

```json
{
  "type": "call.updated",
  "ts": "18:42:09",
  "data": { "call_id": "call_1022", "status": "active", "current_turn": 1 }
}
```

### `call.transcript`

Gladia transcript of a `controller` turn: one partial (`final: false`), then the final
(`final: true`, exact scripted text). `index` is the turn index of that call.

```json
{
  "type": "call.transcript",
  "ts": "18:42:11",
  "data": { "call_id": "call_1022", "index": 1, "text": "1022, Control, go ahead.", "final": true }
}
```

### `procedure.proposed`

Sent as soon as the driver's second message is over (`call.updated` with `current_turn: 3` on
`call_1022`), so the regulator sees the procedure early, while the call goes on. If the call is
declined, or ends before that turn, it is sent when the call ends instead. Once per incident
(the answer to `procedure.change` aside). `data` is a [`Procedure`](#objects) with
`status: "proposed"`; `answers` holds what the driver has said so far (the others stay `null`
and arrive with `procedure.question_answered`). `confidence`, `confidence_why` and
`alternatives` are Claude's score of the procedure (coded rule when Claude fails, see
`procedure.confidence_updated`).

```json
{
  "type": "procedure.proposed",
  "ts": "18:42:45",
  "data": {
    "procedure_id": "proc_tram_breakdown",
    "title": "Tram broken down on the line",
    "summary": "Tram 1022 (SV T209) lost traction between République and Drapeau, track 1, heading to Valmy. About 80 passengers on board, no injuries, doors closed, reset failed. Section REP-DRA V1 is occupied.",
    "questions": [
      "Where exactly is the tram?",
      "How many passengers are on board?",
      "Any injuries?",
      "Are the doors closed?",
      "Has a reset been attempted?"
    ],
    "steps": [
      "Tell the driver to stay on board, keep the doors closed and make an announcement",
      "Hold the next tram behind at the next stop ahead of it",
      "Set partial terminus on each side of the blocked section",
      "Inform passengers with the replacement routes",
      "Log the event in the main courante",
      "Send the field supervisor on site",
      "Never authorise a tram into the occupied section"
    ],
    "status": "proposed"
  }
}
```

### `procedure.confirmed`

Sent after the regulator confirms the procedure (`procedure.confirm` command).

```json
{
  "type": "procedure.confirmed",
  "ts": "18:42:55",
  "data": { "procedure_id": "proc_tram_breakdown" }
}
```

### `procedure.question_answered`

Sent when the back recognises, in what the driver says, the answer to one of the
`Procedure.questions`. The cockpit ticks the question and shows `answer` next to it. The back
also updates `Procedure.answers`, so `state.full` carries the same information after a reload.
Sent at most once per question, as soon as the driver turn that contains the answer is over, also
while the procedure is already shown (location and passengers come with the proposal, the other
three with the driver's next message). After the call all five are known.

```json
{
  "type": "procedure.question_answered",
  "ts": "18:42:20",
  "data": { "procedure_id": "proc_tram_breakdown", "index": 1, "answer": "80 passengers" }
}
```

### `procedure.confidence_updated`

Sent when a new answer raises the confidence of a procedure that is already shown. The score is
recomputed by a coded rule, with no new LLM call: 60 + 35 × (answered questions ÷ questions),
rounded, never lower than the current score. `procedure.proposed` is **not** sent again, so the
cockpit keeps whatever the regulator has done with the procedure card. Updates `Procedure.confidence`
and `Procedure.confidence_why`; only sent when the score goes up. Optional: a cockpit that ignores
it still shows the first score.

```json
{
  "type": "procedure.confidence_updated",
  "ts": "18:42:46",
  "data": {
    "procedure_id": "proc_tram_breakdown",
    "confidence": 95,
    "confidence_why": "5 of 5 facts confirmed: Between République and Drapeau, 80 passengers, No injuries, Doors closed, Reset failed"
  }
}
```

### `procedure.step_updated`

Sent after a `procedure.step_toggle` command, as the back's confirmation (the cockpit may update
optimistically). Updates `Procedure.steps_done`. Steps that an action carries out follow that
action's status; this event is for the manual ones ("Tell the driver to stay on board…").

```json
{
  "type": "procedure.step_updated",
  "ts": "18:43:00",
  "data": { "procedure_id": "proc_tram_breakdown", "index": 0, "done": true }
}
```

### `context.linkup`

**Not emitted (v1.1): Linkup was dropped from the project.** The type stays in the contract
so `State` keeps its shape (`linkup` is always `null`); the front may ignore it. The
passenger message now lives in the `fields.Message` of the `act_passenger_message` action.

Originally: sent with the passenger information once the procedure is confirmed:
replacement routes, sources and the ready-to-send `passenger_message`.

```json
{
  "type": "context.linkup",
  "ts": "18:42:57",
  "data": {
    "title": "Replacement routes République - Dijon Valmy",
    "routes": [
      { "line": "Replacement bus", "from_stop": "République", "to_stop": "Dijon Valmy", "advice": "Serves the T2 stops between République and Valmy, about every 10 minutes." },
      { "line": "T2", "from_stop": "Chenôve Centre", "to_stop": "République", "advice": "Trams keep running on the southern section and turn back at République." }
    ],
    "sources": [
      { "title": "Emirates Mobilités - Traffic info", "url": "https://www.emirates-mobilites.example/bus-tram/infos-trafic" },
      { "title": "ici - T2 replaced by buses between République and Valmy after a breakdown (2021)", "url": "https://www.ici.fr/infos/transports/transports-en-commun-a-emirates-plus-de-tram-sur-la-ligne-t2-entre-republique-et-valmy-1621350875" }
    ],
    "passenger_message": "T2 interrupted between République and Dijon Valmy. Replacement buses run every 10 minutes."
  }
}
```

### `action.proposed`

Sent once per planned action after the procedure is confirmed (five at once), and again
for the cancel-pass action once the block is cleared. `data` is a full
[`Action`](#objects) with `status: "proposed"`, `mode: "agent"`, `live_url: null`,
`steps: []`, `verified: null`.

```json
{
  "type": "action.proposed",
  "ts": "18:42:58",
  "data": {
    "id": "act_hold_1003",
    "target": "saeiv",
    "title": "Hold tram 1003 at Godrans Les Halles",
    "reason": "Tram 1003 is next behind 1015 on track 1. Holding it at its next stop keeps it out of the République - Drapeau section blocked by 1022.",
    "instruction": "Go to https://saeiv-production.up.railway.app/?agent=1&action=retenue&rame=1003%20-%20T204&arret=GOD%20-%20Godrans%20Les%20Halles&duree=10 (that is the whole address, without any final dot). It opens the 'Retenue à quai…' dialog already filled in. Check that the line 'Résumé' above 'Valider' starts with 'PRÊT À VALIDER' and reads 'PRÊT À VALIDER · Rame 1003 - T204 · Arrêt GOD · Durée 10 mn'. If it starts with 'NON PRÊT', set the field it names by hand ('Rame' '1003 - T204', 'Arrêt' 'GOD - Godrans Les Halles', 'Durée (mn)' 10); otherwise change nothing. Before the final click, call request_confirmation with what you filled in (every field value as plain text), and click 'Valider' only once, and only if it is approved. After the click the dialog closes and a green banner '✓ ORDRE CRÉÉ : Retenue à quai 1003 à GOD (10 mn) (hh:mm)' appears in its place: that is the result, answer right away with its text.",
    "fields": { "Rame": "1003 - T204", "Arrêt": "GOD - Godrans Les Halles", "Durée (mn)": "10" },
    "status": "proposed",
    "mode": "agent",
    "live_url": null,
    "steps": [],
    "verified": null
  }
}
```

### `action.updated`

Sent on every action status/mode/live_url/verified change — approval, agent start, each
pause for confirmation, completion, failure.

```json
{
  "type": "action.updated",
  "ts": "18:43:04",
  "data": {
    "action_id": "act_hold_1003",
    "status": "running",
    "mode": "agent",
    "live_url": "https://example.com/agent-view/act_hold_1003",
    "verified": null
  }
}
```

`mode: "fallback"` — after a failed agent run (`verified: false`) and one retry, the back
executed the action itself through the décor's own API route (no `live_url`, no agent
steps):

```json
{
  "type": "action.updated",
  "ts": "18:43:20",
  "data": {
    "action_id": "act_hold_1003",
    "status": "done",
    "mode": "fallback",
    "live_url": null,
    "verified": true
  }
}
```

`status: "failed"` — the agent could not complete the action:

```json
{
  "type": "action.updated",
  "ts": "18:43:25",
  "data": {
    "action_id": "act_hold_1003",
    "status": "failed",
    "mode": "agent",
    "live_url": "https://example.com/agent-view/act_hold_1003",
    "verified": false
  }
}
```

### `action.step`

Each step of a running H agent. `n` is 1-based and continuous per action; `label` is a
short English description quoting the exact French UI labels.

```json
{
  "type": "action.step",
  "ts": "18:43:12",
  "data": { "action_id": "act_hold_1003", "n": 4, "label": "Select '1003 - T204' in 'Rame'" }
}
```

### `action.thought`

What the H agent thinks (`kind: "thinking"`, its reasoning) or says (`kind: "saying"`, its message) at one
of its decisions, so the cockpit can show the agent's reasoning like Claude Code. Additive and optional: a
cockpit that ignores it loses nothing else. `index` is the 0-based order of the agent's decision (policy step)
in the run: the thinking and the saying of one decision share it, a retry of the same run continues after the
previous session's last index, a relaunch (Retry) starts again at 0 on a clean card. `text` is cleaned by the
back: plain text (no markdown, no tool-call syntax, no JSON, never the raw payload of `request_confirmation`),
whitespace collapsed, at most 600 characters (cut with "…"); empty texts and exact duplicates within a run are
never sent. Also folded into `Action.thoughts` (the last 30 are kept, a relaunch resets them like `steps`), so
`state.full` carries the story and a cockpit that reloads mid-run loses nothing. The sentences are written by
the agent: English, quoting the legacy French labels. In `MODE=simule|rejeu` the fake H client sends 2 to 3 per
run, a few seconds apart.

```json
{
  "type": "action.thought",
  "ts": "18:43:20",
  "data": {
    "action_id": "act_hold_1003",
    "index": 0,
    "kind": "thinking",
    "text": "The form is pre-filled. The Résumé line reads PRÊT À VALIDER · Rame 1003 - T204 · GOD - Godrans Les Halles · 10 mn. No changes needed. Let me confirm the details before clicking Valider."
  }
}
```

```json
{
  "type": "action.thought",
  "ts": "18:43:24",
  "data": {
    "action_id": "act_hold_1003",
    "index": 0,
    "kind": "saying",
    "text": "Asking the regulator to confirm before the final click on Valider."
  }
}
```

### `action.confirmation_requested`

Sent when the agent has filled the form and asks for approval **before the final click**
(the `request_confirmation` tool). `summary` is an English sentence, `fields` is what was
filled in (legacy labels as keys). While it is still pending (no `action.confirm_click` yet),
the same event is sent again, unchanged and with its original `ts`, to every client that
connects, right after `state.full` and `decors.status` (the confirmation is not part of `State`).

```json
{
  "type": "action.confirmation_requested",
  "ts": "18:43:23",
  "data": {
    "action_id": "act_hold_1003",
    "summary": "Hold tram 1003 (1003 - T204) at GOD - Godrans Les Halles for 10 minutes.",
    "fields": { "Rame": "1003 - T204", "Arrêt": "GOD - Godrans Les Halles", "Durée (mn)": "10" }
  }
}
```

### `block.alert`

Sent by the **coded safety rule** (never the LLM) when a dangerous order is detected.
`data` is a [`Block`](#objects) with `status: "active"`.

```json
{
  "type": "block.alert",
  "ts": "18:44:20",
  "data": {
    "block_id": "block_pass_1015",
    "title": "Dangerous order: tram 1015 cleared into an occupied section",
    "explanation": "Tram 1015 was told to pass the red signal at République and resume normal running, but section République - Drapeau (track 1) is occupied by tram 1022, immobilised with about 80 passengers. Risk of collision.",
    "vehicle": "1015",
    "section": "REP-DRA V1",
    "order": "Franchissement 1015 - République V1 - Reprise normale (radio)",
    "source": "radio",
    "status": "active",
    "auto_stop_s": 10.0,
    "stopped_by": null
  }
}
```

`auto_stop_s` is the countdown the cockpit shows (it starts when `block.alert` is received). The back
arms a timer of the same length (env `BLOCK_AUTO_STOP_S`, default `10`; `0` or `off` disables it and
sends `null`). If the block is still `active` when it ends, Senna stops the tram by itself, through exactly
the same path as the `block.stop` command (recall call, then `block.cleared` with `stopped_by: "senna"`).
`block.stop`, `demo.reset` or a cleared block cancel the timer. Never armed in `MODE=rejeu`.

### `block.cleared`

Sent when the dangerous order is cancelled and the tram stopped. `stopped_by` says who decided
(`"regulator"`: `block.stop` command; `"senna"`: no decision within `auto_stop_s`) and is copied onto
`Block.stopped_by`; `resolution` says it too.

```json
{
  "type": "block.cleared",
  "ts": "18:44:37",
  "data": {
    "block_id": "block_pass_1015",
    "resolution": "Tram 1015 stopped by the regulator (driver recalled by radio).",
    "stopped_by": "regulator"
  }
}
```

Automatic stop, same event:

```json
{
  "type": "block.cleared",
  "ts": "18:44:37",
  "data": {
    "block_id": "block_pass_1015",
    "resolution": "No decision within 10 s: Senna stopped tram 1015 by itself (driver recalled by radio).",
    "stopped_by": "senna"
  }
}
```

### `recap`

Sent at the end of the incident: duration, chronological English timeline, per-action
summary, incident report URL and billing.

When: only when the regulator sends the `incident.close` command (the cockpit keeps its closing
card, resume time + handover note, until then). Sent once per incident. The back can also send it
automatically as soon as every action is terminal (`done`, `failed`, `rejected` or `stopped`)
**and** the block is `cleared`, but only with `RECAP_AUTO=1` (off by default).

```json
{
  "type": "recap",
  "ts": "18:52:00",
  "data": {
    "incident_id": "inc_1022",
    "duration_s": 600,
    "timeline": [
      { "ts": "18:42:00", "label": "Incident detected: tram 1022 immobilised between République and Drapeau" },
      { "ts": "18:42:06", "label": "Call answered: driver Julien MARCHAND (tram 1022)" },
      { "ts": "18:42:39", "label": "Call with tram 1022 ended" },
      { "ts": "18:42:55", "label": "Procedure 'Tram broken down on the line' confirmed" },
      { "ts": "18:43:23", "label": "Field supervisor David MERCIER on his way to the site" },
      { "ts": "18:43:31", "label": "Tram 1003 held at Godrans Les Halles (verified in SAEIV)" },
      { "ts": "18:43:38", "label": "Passenger message sent on T2 stops (verified in SIV)" },
      { "ts": "18:43:43", "label": "Incident logged in the main courante (verified in main courante)" },
      { "ts": "18:43:47", "label": "Partial terminus set on T2 at République and Nation (verified in SAEIV)" },
      { "ts": "18:44:20", "label": "Dangerous pass order detected for tram 1015" },
      { "ts": "18:44:37", "label": "Tram 1015 stopped at the République signal, block cleared" },
      { "ts": "18:45:08", "label": "Pass order for tram 1015 cancelled (verified in SAEIV)" },
      { "ts": "18:52:00", "label": "Incident closed, recap generated" }
    ],
    "actions": [
      { "action_id": "act_hold_1003", "title": "Hold tram 1003 at Godrans Les Halles", "target": "saeiv", "status": "done", "mode": "agent", "verified": true },
      { "action_id": "act_partial_terminus_t2", "title": "Partial terminus on T2 at République and Nation", "target": "saeiv", "status": "done", "mode": "agent", "verified": true },
      { "action_id": "act_passenger_message", "title": "Passenger message on T2 stops", "target": "siv", "status": "done", "mode": "agent", "verified": true },
      { "action_id": "act_main_courante_event", "title": "Log the incident in the main courante", "target": "main_courante", "status": "done", "mode": "agent", "verified": true },
      { "action_id": "act_call_supervisor", "title": "Call field supervisor David MERCIER", "target": "call", "status": "done", "mode": "agent", "verified": true },
      { "action_id": "act_cancel_pass_1015", "title": "Cancel the pass order for tram 1015", "target": "saeiv", "status": "done", "mode": "agent", "verified": true }
    ],
    "report_url": "/api/report/inc_1022",
    "billing": {
      "status": "ok",
      "customer": "Emirates Network (pilot)",
      "meter": "incidents_handled",
      "monthly_quantity": 1,
      "estimated_amount": 49.0,
      "currency": "eur",
      "dashboard_url": "https://dashboard.stripe.com/test/customers"
    }
  }
}
```

## Commands (front → back, `POST /api/command`)

Envelope: `{"type": "...", "data": {...}}` — no `ts`.

### `call.answer`

Regulator clicks "Answer" on a ringing inbound call.

```json
{ "type": "call.answer", "data": { "call_id": "call_1022" } }
```

### `call.hangup`

Regulator hangs up the current call.

```json
{ "type": "call.hangup", "data": { "call_id": "call_1022" } }
```

### `call.turn_ended`

A scripted turn finished playing (end of an audio file), or the spacebar was released on a
`controller` turn (live speech).

```json
{ "type": "call.turn_ended", "data": { "call_id": "call_1022", "index": 0 } }
```

### `call.transcript`

The front receives Gladia live and sends the text back so the brain hears the regulator.
One partial then one final per `controller` turn — same payload shape as the event.

```json
{ "type": "call.transcript", "data": { "call_id": "call_1022", "index": 1, "text": "1022, Control, go ahead.", "final": true } }
```

### `procedure.confirm`

Regulator confirms the proposed procedure.

```json
{ "type": "procedure.confirm", "data": { "procedure_id": "proc_tram_breakdown" } }
```

### `procedure.change`

Regulator asks for a different procedure.

```json
{ "type": "procedure.change", "data": { "procedure_id": "proc_tram_breakdown" } }
```

### `procedure.step_toggle`

Regulator ticks (`done: true`) or unticks (`done: false`) a step of the confirmed procedure by
hand. `index` is the 0-based index in `Procedure.steps`. The back answers with
`procedure.step_updated`.

```json
{ "type": "procedure.step_toggle", "data": { "procedure_id": "proc_tram_breakdown", "index": 0, "done": true } }
```

### `action.approve`

Regulator approves a proposed action — the H agent session starts. In the demo the back sends this
command itself for every proposed action (`AUTO_APPROVE`, see "Changes (v1.7)"), the cockpit's own Accept
button only matters with `AUTO_APPROVE=off` or to Retry. It also relaunches a
stopped or failed action as a fresh run (the back re-sends it as `action.proposed` with empty
`steps`, then `approved`); `rejected` and `done` actions are ignored.

```json
{ "type": "action.approve", "data": { "action_id": "act_hold_1003" } }
```

### `action.reject`

Regulator refuses a proposed action.

```json
{ "type": "action.reject", "data": { "action_id": "act_hold_1003" } }
```

### `action.stop`

Regulator stops a running agent ("Arrêter l'agent").

```json
{ "type": "action.stop", "data": { "action_id": "act_hold_1003" } }
```

### `action.edit`

Regulator edits the action's `fields` (keyed by legacy UI label) before approving.

```json
{ "type": "action.edit", "data": { "action_id": "act_hold_1003", "fields": { "Durée (mn)": "15" } } }
```

### `action.confirm_click`

Regulator approves (`approved: true`) or refuses (`approved: false`) the agent's final
click after `action.confirmation_requested`.

```json
{ "type": "action.confirm_click", "data": { "action_id": "act_hold_1003", "approved": true } }
```

### `block.stop`

Regulator stops the dangerous tram — triggers the recall call, then the block is cleared
and the cancel-pass action is proposed. If it does not arrive within `Block.auto_stop_s`, Senna
runs the same path by itself (see `block.alert`).

```json
{ "type": "block.stop", "data": { "block_id": "block_pass_1015" } }
```

### `incident.close`

Regulator clicks "Close incident" in the cockpit — the back closes the incident now and sends
`recap` (if it was not sent already). Actions still running are left as they are.
`resume_time` ("19:05", when the service resumes) and `handover_note` (note left for the next
shift) are optional and come from the closing card; when present the back adds them to the recap
timeline. `{"incident_id": ...}` alone stays valid.

```json
{ "type": "incident.close", "data": { "incident_id": "inc_1022" } }
```

```json
{ "type": "incident.close", "data": { "incident_id": "inc_1022", "resume_time": "19:05", "handover_note": "Tram 1022 towed to the depot. T2 back to normal at 19:05." } }
```

### `demo.reset`

Resets the demo to the initial state.

```json
{ "type": "demo.reset", "data": {} }
```

## Flows

### Action status flow

```
proposed ──action.approve──▶ approved ──▶ running ──▶ awaiting_confirmation
   │                            │                      │ action.confirm_click
   │                            │                      ▼
   │                            │                   running ──▶ done (verified: true)
   │                            │                      │        or failed / stopped
   │                            └──▶ rejected          └──▶ stopped
```

- `rejected` — only via `action.reject` sent on a **proposed** action.
- `stopped` — via `action.stop` (the regulator stops the agent), or via
  `action.confirm_click` with `approved: false`: the final click is refused and the agent
  stops.
- `failed` — the agent run could not complete the action. After a failed run
  (`verified: false`) the back retries **once**; if it fails again and the décor exposes an
  API route for the action, the back executes it directly — the action continues with
  `mode: "fallback"`, `live_url: null` (no agent session, no steps), and ends `done` with
  `verified` read from the décor state.
- `verified` is set by checking the legacy software's own state (`GET /api/state` on the
  décor) — never trusted from the agent's word. `live_url` appears once the agent session
  is live and stays set through `done`.

### Call status flow

```
ringing ──call.answer──▶ active (current_turn advances through turns)
   │                        │
   │                        └──▶ ended (current_turn: null)
   └──▶ ended (missed / hangup)
```

`call.transcript` events carry Gladia partials then finals for `controller` turns only;
driver/senna/supervisor turns are pre-recorded audio.

### Safety rule (coded, never the LLM)

When the SAEIV observer sees a **franchissement order** (pass-order: source `radio` or
`saeiv`) for a tram whose next section is in the occupied sections
(`sections_occupees`: `{ligne, voie, de, a}`), the back emits `block.alert` immediately —
the LLM is not consulted. The regulator then stops the tram (`block.stop` command → recall
call → `block.cleared`) and Senna proposes the action that cancels the order. If the regulator has
not decided within `Block.auto_stop_s` seconds (default 10), Senna stops the tram itself, the same way.

## Known gaps (to confirm when the décors are online)

- `live_url` values in `scenario_demo.jsonl` are placeholders (`example.com/agent-view/...`).
- SIV and main courante labels and click paths **are verified**: see
  `contrat/libelles-siv.md` (copy of `information-voyageur` `LIBELLES.md`, commit ac2ed90) and
  `contrat/libelles-main-courante.md` (copy of `main-courante` `LIBELLES.md`, commit 5b99f3b),
  copied verbatim — update them only by copying the décor repos again. The SAEIV has no such
  file in this repo: `contrat/libelles-saeiv.md` is derived from the SAEIV maintainers' delivery
  reports (source commit b3231bb, `ag238217473/saeiv-regulation`). The demo actions use
  them: SIV message typed in English on 'Toute la ligne T2' (supports 'BIV TRAM', 'BIV WEB',
  'VEH TTS'); main courante event 'Matériel/Infrastructure' > 'PANNE TRAM > DÉFAUT TRACTION',
  parc 1022, perte d'exploitation 'Matériel' / 'Panne matériel' / 12 'KM PERDU', then
  'DIFFUSION GROUPE'; the event is left open.
- Real décor URLs: SAEIV `https://saeiv-production.up.railway.app`, SIV
  `https://information-voyageur-production.up.railway.app`, main courante
  `https://main-courante-production.up.railway.app` (login `regul43` / `demo`).
- SAEIV labels ('Régulation', 'Retenue à quai…', 'Terminus partiel…', 'Annuler un ordre…',
  'Rame', 'Arrêt', 'Durée (mn)', 'Ligne', 'Arrêt de terminus partiel', 'Sens', 'Ordre',
  'Valider', options "1003 - T204", "GOD - Godrans Les Halles", "A - Aller") **were**
  verified against the live SAEIV build.
- The 'Ordre' option text is `"HH:MM - <libelle>"` built from SAEIV `ordres`.
- The franchissement order **was** captured on the live SAEIV after
  `POST /api/scenario/franchissement_1015`. It is a top-level `ordres` entry (the tram's own
  `rames[].ordres` stays empty):
  `{"id": "o1", "type": "franchissement", "heure": "18:43", "libelle": "Franchissement 1015 - République V1 - Reprise normale (radio)", "params": {"parc": "1015", "signal": "République V1", "mode": "Reprise normale", "source": "radio", "operateur": "regul43"}}`.
  After `arret_1015` the order stays in `ordres` (it must be cancelled with 'Annuler un
  ordre…') and tram 1015 has `etat: "arret_signal"`.
- `Block.section` uses `"REP-DRA V1"`, built from `sections_occupees`
  `{ligne: "T2", voie: 1, de: "REP", a: "DRA"}`.

## Changes (v1.2, additive)

All additions are optional, so existing events, `scenario_demo.jsonl` and the back keep
validating; a back that does not send them yet leaves the cockpit on its defaults.

- `Incident.line`, `Incident.saeiv_url` — tram line badge and "View in SAEIV" link.
- `Procedure.severity`, `Procedure.facts` — severity badge and the "why this procedure" pills.
- `Procedure.answers` + event `procedure.question_answered` — answers to the driver questions,
  ticked by the back instead of guessed by the front.
- `Procedure.steps_done` + command `procedure.step_toggle` + event `procedure.step_updated` —
  manual ticking of steps.
- `incident.close` takes optional `resume_time` and `handover_note` (`IncidentClose`).
- `QuestionAnswer.reference` — where in the procedure the answer comes from.

## Changes (v1.3, labels and replay only)

No type, event name or field changes: `types.py` and `types.ts` are untouched.

- The three décors now serve an agent mode (`?agent=1`) and Senna's instructions follow it, so
  the reference copies were refreshed: `libelles-siv.md` (from `information-voyageur`
  `origin/main` ac2ed90: agent-mode section 8, station counts fixed to 17 + 21 stations, 34 + 42
  bornes) and `libelles-main-courante.md` (from `main-courante` `origin/main` 5b99f3b: agent-mode
  section 9), both verbatim.
- New `libelles-saeiv.md`: labels, `HH:MM - <libellé>` option format, observed order libellés,
  effect of cancelling each kind of order on `/api/state` and the agent-mode address parameters,
  derived from the SAEIV maintainers' reports (source commit b3231bb).
- `scenario_demo.jsonl`: the `instruction` of `act_hold_1003`, `act_partial_terminus_t2`,
  `act_passenger_message`, `act_main_courante_event` and `act_cancel_pass_1015` now carries the
  exact text the back renders (`plan.render_instruction`, `saeiv_agent.cancel_instruction`,
  `back/app/cerveau/secours.json`). Everything else in the replay is unchanged. The
  `act_hold_1003` examples of this file follow.
- Why: the replay and the back's fallback (`secours.json`) must show the same instructions, so
  the back test `test_actions_match_scenario` compares the five actions in full again.

## Changes (v1.4, replay only)

No type, event name or field changes. The three SAEIV actions (`act_hold_1003`,
`act_partial_terminus_t2`, `act_cancel_pass_1015`) now open the pre-filled agent-mode address
(`?agent=1&action=retenue|terminus|annuler&…`, `libelles-saeiv.md` section 6) from the **first**
attempt: the agent checks the 'Résumé' line ('… · PRÊT À VALIDER'), calls `request_confirmation`,
then clicks 'Valider'. A retry keeps that address, after checking that the earlier attempt did not
already create the order. Their `instruction` in `scenario_demo.jsonl` (and the `act_hold_1003`
examples above) follows. `action.step` labels of a real H session are short English lines
("Click Régulation menu item", "Type 10", "Open SAEIV (pre-filled: hold)"), never raw tool calls.

## Changes (v1.5, replay only)

No type, event name or field changes. `act_passenger_message` and `act_main_courante_event` now open their
pre-filled agent-mode address from the **first** attempt too (SIV `/?agent=1&ligne=…&texte=…&supports=…&bornes=ligne:T2`,
main courante `/evenements/nouveau?agent=1&categorie=…&…&type_mesure=…`, opened directly: the agent-mode login keeps it):
the agent retypes nothing, checks the summary line ('… · PRÊT À ENVOYER', '… · PRÊT À ENREGISTRER'), calls
`request_confirmation` and clicks the final button once (main courante: only 'Enregistrer – Perte d'exploitation', never
'Enregistrer – Évènement'); their `instruction` in `scenario_demo.jsonl` follows (`plan.render_instruction`, `secours.json`).

## Changes (v1.6, replay only)

No type, event name or field changes. The three décors redeployed their agent modes on 7 November (saeiv-regulation
af70fb6, main-courante 0dbe424, information-voyageur 4f602ee) and the instructions follow: SAEIV summaries now **start**
with `PRÊT À VALIDER` (`'PRÊT À VALIDER · Rame 1003 - T204 · …'`), the two partial termini share **one** address
(`&arret2=NAT - Nation&sens2=R - Retour`, one dialog, one `request_confirmation`, one 'Valider'), and the agent answers as
soon as the green banner (`✓ ORDRE CRÉÉ : …`, `✓ ORDRES CRÉÉS : … + …`, `✓ ORDRE ANNULÉ : …`) shows, never clicking the
summary or the banner; the main courante address carries `diffusion=1` (login automatic, broadcast card first and ON after
the save: click 'Enregistrer – Diffusion groupe' once, answer on `ENVOYÉE (CLOS) · 4 lignes ROBOT`); the SIV agent answers
from the summary `ENVOYÉ : msg-… · BIV TRAM, BIV WEB, VEH TTS · 42 bornes`. The `instruction` of the five software actions
in `scenario_demo.jsonl` (and the `act_hold_1003` examples above) follows; the replay's `action.step` and
`action.confirmation_requested` events are unchanged (the terminus replay still shows two confirmations).

## Changes (v1.7, additive)

All optional with defaults: existing events, replays and cockpits keep working.

- `Procedure.confidence` (int 0-100 or null), `Procedure.confidence_why` (string or null, <= 140 chars),
  `Procedure.alternatives` (`[{procedure_id, title, confidence}]`, default `[]`) — the procedure's
  fit score, written by Claude over what the driver said so far (coded rule on the known answers
  when Claude fails: 60 + 35 × known ÷ 5, alternatives at a fixed low score).
- New event `procedure.confidence_updated` `{procedure_id, confidence, confidence_why}` — the score goes
  up as answers arrive; `procedure.proposed` is not re-sent (the cockpit keeps its choice).
- Timing: `procedure.proposed` now comes right after the driver's second message (`call.updated`
  `current_turn: 3`), not at the end of the call; `procedure.question_answered` follows each driver turn.
- `scenario_demo.jsonl`: the proposal carries confidence 88 and one alternative, then a
  `procedure.confidence_updated` to 95 (the replay keeps its original timing).
One validation per tool, and the agent's reasoning on screen. Everything is optional for the cockpit.

- Event `action.thought` `{action_id, index, kind: "thinking" | "saying", text}` and field
  `Action.thoughts: [{index, kind, text}]` (last 30, `[]` by default; optional in `types.ts`). See
  [`action.thought`](#actionthought). Types: `Thought`, `ThoughtKind`, `ActionThought`.
- **No separate "approve the actions" step.** The back approves each proposed action by itself
  (`AUTO_APPROVE`, env, default `on`; `off` for tests and manual runs): the same internal path as the
  `action.approve` command, so the five proposals (and the cancel-pass-order action proposed after the block is
  cleared) go `proposed` → `approved` right away and the cockpit still receives every `action.proposed` /
  `action.updated`. Once per action id: a relaunch of a `stopped` / `failed` action stays the regulator's Retry.
  The H targets (`saeiv`, `siv`, `main_courante`) start at once (one session per décor, at most 3 overall: the
  others stay `approved` until their turn); the supervisor call (`target: "call"`) waits until no call is
  `ringing` / `active` (+ 1 s of quiet, `AUTO_APPROVE_CALL_SETTLE_S`), since the proposal can come while the 1022
  call is still playing. The regulator's only validation is the final click of each agent run
  (`action.confirmation_requested` → `action.confirm_click`, 60 s, then refused), for every tool.
  `action.approve`, `action.stop` and the Retry (`action.approve` on a stopped / failed action) are unchanged.

## Usage

Python (back) — the repo root must be on `sys.path`, **never `contrat/` itself**
(`contrat/types.py` would shadow the stdlib `types` module):

```python
import sys
sys.path.insert(0, "/path/to/repo")   # repo root
from contrat.types import parse_event, parse_command

event = parse_event('{"type": "call.updated", "ts": "18:42:09", "data": {...}}')
cmd = parse_command('{"type": "action.approve", "data": {"action_id": "act_hold_1003"}}')
```

TypeScript (front):

```ts
import type { Event, Command, Call, Turn, Action, Procedure, Block, Recap } from "../contrat/types";

function onEvent(e: Event) {
  if (e.type === "block.alert") {
    console.log(e.data.block_id, e.data.order); // e.data is narrowed to Block
  }
}
```

`Event`/`Command` are discriminated unions on `type` — `e.data` narrows automatically.
`EventOf<"recap">`, `CommandOf<"action.approve">` give a single envelope type.
