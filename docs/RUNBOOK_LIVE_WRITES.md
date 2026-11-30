# Writes on the live décors (`MODE=reel`)

Everything Senna (or an H agent working for it) can write on the shared live décors, who triggers it
and how to undo it. Built from the code merged in `main` at `ace91b6` (W2, W3, W4), **not run yet**.
Rule (HANDOFF §0): announce any write on the live décors to William and Achille first, then Reset.

Live décors: SAEIV `https://saeiv-production.up.railway.app`, SIV
`https://information-voyageur-production.up.railway.app`, main courante
`https://main-courante-production.up.railway.app` (login `regul43` / `demo`).

## 1. What writes nothing

- **Starting the back in `MODE=reel`**: the observers only `GET {URL}/api/state` once per second on the
  three décors. No write at startup, and nothing resets by itself.
- **Careful**: `back/.env` is copied from `.env.example`, whose default is `MODE=reel`. Starting the back
  without `MODE=simule` points it at the shared décors (reads only). The e2e drivers refuse any host that
  is not localhost.

## 2. Direct writes by Senna's back

| # | Write | Trigger | Effect | Undo |
|---|---|---|---|---|
| 1 | `POST /api/scenario/reset` on **SAEIV, SIV and main courante** (never `/admin/scenario/reset`; demo auto and speed untouched) | The `demo.reset` command only (cockpit button or `POST /api/demo/reset`). Never automatic. | Resets the three décors | n/a (it is the undo) |
| 2 | `POST {SAEIV}/api/scenario/franchissement_1015` (JSON `{}`, 2 s) | Always, at the end of the last turn of `call_1015` | Creates the pass order in the SAEIV `ordres` | Reset, or the 'Annuler un ordre…' action |
| 3 | `POST {SAEIV}/api/scenario/arret_1015` (2 s, one retry) | End of Senna's turn in the 1015 recall call (or a second `block.stop` if both attempts failed) | Stops tram 1015 (`etat: "arret_signal"`); the order stays | Reset |

No other direct write: the real fallback registry of W3 is empty on purpose (no décor action route known).

## 3. Writes by the H agents (through the décor UI, from the H cloud)

Only after the regulator clicks *Authorize*, and each agent asks for confirmation before its final click.

| # | Décor | What the agent does | Left behind until Reset |
|---|---|---|---|
| 4 | SAEIV | 'Régulation' > 'Retenue à quai…': `1003 - T204`, `GOD - Godrans Les Halles`, 10 minutes | A hold on tram 1003 |
| 5 | SAEIV | 'Terminus partiel…' twice: `T2` / `REP - République` / `A - Aller`, then `T2` / `NAT - Nation` / `R - Retour` | Two partial termini |
| 6 | SIV | Types the passenger message on 'Toute la ligne T2', supports BIV TRAM, BIV WEB, VEH TTS, 'Envoyer' | An active message on the stops (borne) and on `/info-trafic` |
| 7 | Main courante | Logs in (`regul43` / `demo`), creates 'Matériel/Infrastructure' > 'PANNE TRAM > DÉFAUT TRACTION', parc 1022, perte d'exploitation 'Matériel' / 'Panne matériel' / 12 'KM PERDU', then 'DIFFUSION GROUPE' (the ROBOT journal simulates 4 e-mails, no real e-mail) | An **open** event (it is never closed) |
| 8 | SAEIV | 'Annuler un ordre…': the 1015 pass order (`"HH:MM - Franchissement 1015 - République V1 - Reprise normale (radio)"`), only after write 2 | The order is gone from `ordres` |

A failed agent run is retried once (the retry instruction says not to duplicate and to do only what is
missing). A duplicate is still possible if a failed attempt had already done everything.

## 4. Data sent to external services (no effect on the décors)

- **Anthropic (Haiku, `claude-haiku-5-5`)**: call transcripts and the SAEIV state, for the procedure summary,
  the action reasons and `/api/question`. No key, error or timeout falls back to `secours.json`.
- **Gladia**: the regulator's microphone audio, one live session per push-to-talk.
- **H Company**: the agent instructions, which contain the demo main courante login (`regul43` / `demo`,
  public values from the contract). `HAI_API_KEY` must belong to the platform of the API host used (the SDK
  defaults to the EU host `https://agp.eu.hcompany.ai`, override with `H_BASE_URL`).

## 5. Proposed live test (W3 ticket, item 6), to announce first

Each step ends with a Reset. One décor at a time.

| Step | What happens | What it must tell us |
|---|---|---|
| T0 | Reset of the 3 décors | The three answer OK |
| T1 SAEIV | William starts `panne_1022` from `/admin`. One agent does the hold, then the partial termini. | State shape after each action (`ordres`, `journal`, `terminus_partiels`: assumed `{ligne, arret, sens}`), format of the Agent View URL, SDK points below |
| T2 SIV | One agent sends the passenger message. | Delay before `messages[0]` and `affichage_bornes` update (verification window is 6 s) |
| T3 Main courante | One agent creates the event and the group broadcast. | `evenements[0]` entry and the 4 ROBOT lines (about 8 s, window 15 s) |
| T4 | Cancel order, only in the full scenario (the order exists only after write 2) | The order leaves `ordres` |

SDK points to settle in T1 to T3: `max_steps` / `max_time_s` accepted on `start_session`; the confirmation
tool runs during `session.stream()`; the real `agent_view_url` (absolute or relative); the step labels.

## 6. Announcement to send first

> Achille, je vais faire des écritures sur nos décors partagés pour tester les agents H (SAEIV, SIV et main
> courante). Pendant ce temps, merci de ne pas utiliser les décors ni de cliquer Reset. Ce que je vais faire :
> Reset des 3 décors, panne 1022 depuis `/admin`, retenue à quai de la 1003 et terminus partiels (SAEIV), un
> message sur T2 (SIV), un événement ouvert (main courante). Je remets tout à zéro à la fin de chaque test. Je
> te préviens quand c'est fini. Dis-moi si ça te gêne.

## 7. Open points

- Achille's answer (relayed by William, 2026-11-07): OK for the announcement. His front stays in simulated /
  local replay mode, nobody touches the décors or clicks Reset during the live tests, and he wants to be told
  when the tests are over. The cockpit's Reset button is a write on the live décors, so it stays unused on his side.
- When the tests end, tell Achille (William relays) and run a final Reset.
- Run so far on the live décors (2026-11-07): T0 (Reset of the 3 décors, all `ok`) and T1 (SAEIV): the H agents did the
  hold on tram 1003 (11 steps, 57 s) and the two partial termini (15 steps, 62 s), both verified in the décor state.
  Observed shapes: `journal` and `ordres` get one entry per command (`retenue_quai` with `{parc, arret, duree}`),
  `terminus_partiels` gets `{ordre_id, ligne, arret, sens}`, and a new `sections_coupees` key appears. The partial
  termini used the whole 15-step SAEIV budget, which is too tight. The Agent View URL is absolute
  (`https://platform.hcompany.ai/agents/sessions/<id>`). Haiku wrote the summary and the reasons (no fallback).
- T2 (SIV), T3 (main courante), the full 1015 scenario with the cancel order, Gladia (microphone) and the supervisor call
  are not covered here yet: results will be added in a follow-up.
