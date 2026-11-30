# Hosting Senna on Railway

One Docker image = the FastAPI back **and** the built cockpit, one service, one `https://` address. A login protects the API. The same image also runs as a **replay backup** (`MODE=rejeu`). Nothing here is deployed yet: this is what to click and paste.

```
 juror's browser ──https──▶  Railway service "senna"  (one replica, one process)
                              ├─ /            the cockpit (built React app, same origin)
                              ├─ /api/*, /ws  the back (login cookie required when DEMO_LOGIN_* is set)
                              └─ /audio/*     call audio (open)
                                    │ polls + H agents click
                                    ▼
                        the three décors (SAEIV, SIV, main courante), deployed separately
```

## 0. What William does by hand (summary)

1. Push the branch you want to host (**nothing is pushed by Claude**: Railway auto-deploys on push).
2. Create a `staging` branch if you want a staging service (§2.1).
3. In the Railway project, create the services of §3 from the GitHub repo (§2.2) and paste the variables of §4.
4. Generate the secrets yourself (`SESSION_SECRET`, the login password) and keep them in your password manager.
5. Create the second copy of each décor for staging (§3) and put their URLs in the staging service.
6. Generate the public domain (§2.4), run the smoke test (§6), share the URL and the login with the jury.
7. At the freeze, follow §7 (no deploy during jury testing).

## 1. What is in the image

- `Dockerfile` (repo root, two stages): `node:22` builds the cockpit with `VITE_BACK_URL=same-origin` (the page talks to its own origin, `wss:` on https) and `VITE_MODE=real`; `python:3.12-slim` installs the back with `uv` from `back/uv.lock`, copies `contrat/`, `procedures/`, `audio/` (mp3, `script.json`, `gladia.json`), `back/app/` and the built cockpit to `/app/front/dist`, runs as a non-root user and starts `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (default 8000).
- `railway.json`: builder `DOCKERFILE`, healthcheck `/api/health`, restart `ON_FAILURE`, `numReplicas: 1`.
- **One replica, one worker, always.** The incident state (calls, actions, chronology, confirmations) lives in the process memory: a second replica would hold a different state, and a restart empties it. `numReplicas` is pinned in `railway.json` (JSON has no comments, so it is said here and in the `Dockerfile`).
- The back serves the cockpit only when the built folder exists (`FRONT_DIST`, set to `/app/front/dist` by the image); locally, without a build, nothing changes.
- Login protection is on only when `DEMO_LOGIN_EMAIL` **and** `DEMO_LOGIN_PASSWORD` are set. Then every route needs the session cookie (HttpOnly, SameSite=Lax, Secure on https, 12 h) except `/api/health`, `/api/login`, `/api/logout`, `/api/me`, `/audio/*` and the cockpit files. The WebSocket `/ws` and `/api/gladia/session` (it spends a Gladia session) are protected: without the cookie the socket is closed with code 4401. Five failed logins per minute and IP, then `429`. The cockpit's login page posts to `/api/login` when `GET /api/me` answers, and falls back to its local check when the route does not exist.

## 2. Create the service on Railway (one service; repeat for each service of §3)

Screen and field names are Railway's as of November 2026; if a label moved, use the search box of the service settings.

### 2.1 Branches

- Production: branch `main`.
- Staging: a branch named `staging` (create it from the work you want to try):

  ```bash
  git branch staging <branch-or-commit>      # or: git checkout -b staging
  git push origin staging                    # William's call: this deploys the staging service
  ```

### 2.2 New service from the GitHub repo

1. Railway dashboard → your project (create one with **New Project** if needed) → **+ Create** (or **New**) → **GitHub Repo** → pick the Senna repo. Authorise the Railway GitHub app on the repo if asked.
2. Open the new service → **Settings**:
   - **Source** → **Branch connected to production**: `main` (production), `staging` (staging) or the replay branch (§3).
   - **Source** → **Root Directory**: leave **empty** (the repo root: the `Dockerfile` copies `contrat/`, `audio/`, `front/` and `back/`, so a sub-folder would break the build).
   - **Build** → **Builder**: **Dockerfile** and **Dockerfile Path** `Dockerfile` (Railway reads `railway.json` and shows these as set by the config file; nothing to change).
   - **Deploy** → **Healthcheck Path** `/api/health`, **Restart Policy** *On Failure*, **Replicas** `1` (all from `railway.json`; check they say 1).
   - Rename the service (`senna-prod`, `senna-staging`, `senna-replay`): the name is only a label.
3. **Do not deploy yet if the variables are missing**: the first deploy starts with what is set. Open the **Variables** tab first.

### 2.3 Variables

**Variables** tab → **Raw Editor** → paste the block of the service (§4, "Paste this") → **Update Variables**. Railway redeploys on every variable change: set them all in one go. Generate the secrets on your machine:

```bash
openssl rand -hex 32        # SESSION_SECRET
openssl rand -base64 18     # a login password (or choose your own)
```

Never paste a secret into a chat, an issue or a commit. `PORT` is injected by Railway: do not set it.

### 2.4 Public address and custom domain

- **Settings** → **Networking** → **Public Networking** → **Generate Domain** → `https://<service>-production.up.railway.app`. If it asks for a target port, use the one the service logs (`Uvicorn running on http://0.0.0.0:<port>`), normally the `$PORT` Railway injected.
- Own domain (optional): same screen → **Custom Domain** → type `senna.example.com` → at your DNS provider add the `CNAME` record Railway shows (and the `TXT` verification record if it asks) → wait for the certificate (a few minutes). Nothing to change in Senna: the cockpit is same-origin, so it needs no CORS and no rebuild.

### 2.5 First deploy

**Deployments** tab → watch the build (Docker stage 1 `npm ci` + `npm run build`, stage 2 `uv sync`): about 2 to 4 minutes. The deploy is marked *Active* once `/api/health` answers. Then run the smoke test (§6).

## 3. The three services

| Service | Branch | `MODE` | Décors it talks to | Purpose |
|---|---|---|---|---|
| `senna-prod` | `main` | `reel` | the **production** décors (the three already on Railway) | the URL given to the jury |
| `senna-staging` | `staging` | `reel` | a **second copy** of each décor (recommended) | keep developing against a hosted back |
| `senna-replay` | `main`, or a `replay` branch you only move at the freeze | `rejeu` | none (it replays `contrat/scenario_demo.jsonl` against fake décors inside the process) | backup if H, Gladia, a décor or the network fails |

- **Why a second copy of the décors for staging.** The décors hold one global state shared by every user (a reset or an order is seen by everybody). If staging and production share the décors, a test on staging breaks a juror's run on production, and **your laptop does too**. Create a second copy of SAEIV, SIV and main courante in the décors' own Railway project (same repos, services named `…-staging`), and use their URLs in `senna-staging`. For local development prefer `MODE=simule` (fake décors inside the back) or the staging décors, never the production ones during the jury window.
- The back defaults `SAEIV_URL`, `SIV_URL` and `MC_URL` to the **production** décors when they are unset. On staging always set the three explicitly, so a missing variable cannot send tests to production.
- The replay needs no key and no décor URL. Give it the same login if you want it protected; without `DEMO_LOGIN_*` it is open (the cockpit then shows its own client-side login page, which is not security).
- Only one cockpit user at a time per service (one regulator, one set of décors).

## 4. Environment variables

Names and defaults are the ones read by the code (`back/app`) at this commit. "Secret" = never in git, never in a log, never in a chat.

### Required

| Name | Required | Secret | Default / example | Where it comes from |
|---|---|---|---|---|
| `MODE` | yes | no | code default `reel`; set it explicitly: `reel` (prod, staging), `rejeu` (replay), `simule` (fake décors, fake H: dry run) | choose |
| `HAI_API_KEY` | `reel` only | **yes** | `hk-…` | your H Company account (the API key of the H Agents platform) |
| `ANTHROPIC_API_KEY` | strongly (every mode but `rejeu`) | **yes** | `sk-ant-…` | console.anthropic.com → API keys. Without it the brain falls back to the hand-written plan (`cerveau/secours.json`) and free questions get a fixed answer |
| `GLADIA_API_KEY` | recommended | **yes** | — | app.gladia.io → API keys. Without it `POST /api/gladia/session` answers 503 and the cockpit shows the scripted text instead of live transcription |
| `SAEIV_URL` | `reel` | no | `https://saeiv-production.up.railway.app` (prod); staging: your copy | the décor's Railway domain, no trailing slash |
| `SIV_URL` | `reel` | no | `https://information-voyageur-production.up.railway.app` | idem |
| `MC_URL` | `reel` | no | `https://main-courante-production.up.railway.app` | idem |
| `DEMO_LOGIN_EMAIL` | yes (to protect) | no | `jury@example.com` | you choose; with the next one it switches the protection on |
| `DEMO_LOGIN_PASSWORD` | yes (to protect) | **yes** | `openssl rand -base64 18` | you choose |
| `SESSION_SECRET` | strongly | **yes** | `openssl rand -hex 32` | you generate it. Signs the session cookie; unset = random at each start, so every restart signs everybody out. Changing it, the email or the password signs everybody out |

### Optional

| Name | Secret | Default | Effect |
|---|---|---|---|
| `CORS_ORIGINS` | no | empty | comma-separated extra origins allowed by CORS (`https://a.example,https://b.example`). Localhost ports 5171-5174 are always allowed. Same-origin needs none: leave empty |
| `FRONT_DIST` | no | `/app/front/dist` (set by the image) | folder of the built cockpit; do not change on Railway |
| `PORT` | no | injected by Railway | do not set |

### Tuning

| Name | Default | Effect |
|---|---|---|
| `H_PROFILE` | `fast` | `fast`: inline H agent per session (about 16 s per action); `flash`: the catalogue agent `H_AGENT` |
| `H_KNOWLEDGE` | `on` | `off`/`0`: do not add the per-décor knowledge sheet to the fast agent (A/B tests only) |
| `HOLD_PIN` | `1003@GOD` | pins the held tram so the demo reads the same every time; `off`/`live` picks it from the live SAEIV state |
| `H_MAX_PARALLEL` | `3` | concurrent H sessions (H free plan: 3) |
| `AUTO_APPROVE` | — | **does not exist in the code** at this commit: setting it does nothing |
| `DEMO_AUTO_PASS` | `on` | automatic 1015 request once all actions are done; `off` for manual runs. Never fires in `rejeu` |
| `DEMO_PASS_DELAY_S` | `5` | seconds between the last action done and the 1015 request |
| `BLOCK_AUTO_STOP_S` | `10` | seconds before Senna stops tram 1015 itself if the regulator has not decided; `0`/`off` disables. Never armed in `rejeu` |
| `RECAP_AUTO` | `0` | `1`: recap sent automatically once all actions are terminal and the block cleared (default: only on "Close incident") |
| `RECAP_REQUIRE_BLOCK` | `1` | with `RECAP_AUTO=1`, `0` also recaps an incident that never had a block |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | model of the brain (procedure text, free questions) |
| `BRAIN_TIMEOUT_S` / `QUESTION_TIMEOUT_S` | `15` / `10` | seconds before the brain falls back to the hand-written text |
| `PROPOSAL_TURN` | `3` | driver turn after which the procedure is proposed (`0`: only at the end of the call) |
| `HOLD_MINUTES` | `10` | minutes of the hold order |
| `PASSENGER_MESSAGE_MAX` | `160` | longest passenger message a regulator may type |
| `H_MODE` | `real` for `reel`, `fake` for `simule`/`rejeu` | force the H client (`fake` = no H call) |
| `H_AGENT` | `h/web-surfer-flash` | catalogue agent used when `H_PROFILE=flash` |
| `H_BASE_URL` | `https://agp.eu.hcompany.ai` | H Agents API host |
| `H_RETRIES` | `1` | retries of a failed action before the API fallback |
| `H_CONFIRM_TIMEOUT_S` | `60` | seconds the regulator has to answer "confirm the click" before it counts as a refusal |
| `AUTO_CONFIRM_TARGETS` | `siv,main_courante` | targets whose final click Senna validates by itself (no "confirm the click" card): the low-risk SIV message and main courante log. `saeiv` always asks. Empty = ask for everything |
| `H_VERIFY_POLL_S` | `0.5` | polling period when verifying in the décor state |
| `H_CONCURRENCY_TRIES` / `H_CONCURRENCY_WAIT_S` | `3` / `5` | tries and wait when H refuses a session for its concurrency limit |
| `H_WATCHDOG_GRACE_S` | `15` | seconds added to an action's time budget before Senna cancels the session |
| `REPLAY_SPEED` | `1` | `rejeu` only: replay speed. **Use `6` for the backup service** (see §5) |
| `SIM_SPEED` | `1` | `simule` only: speed of the fake décors' clock |
| `H_FAKE_STEP_DELAY_S`, `H_FAKE_LIVE_URL`, `H_FAKE_FAIL_ATTEMPTS` | `0.8`, `https://example.com/agent-view/{action_id}`, `0` | fake H client only (`simule`/`rejeu`) |

Read by the code but unused by the hosted flow: `LINKUP_API_KEY`, `STRIPE_SECRET_KEY`, `SHEETS_URL` (those features were dropped).

### Paste this (Raw Editor)

`senna-prod`:

```
MODE=reel
HAI_API_KEY=<from H Company>
ANTHROPIC_API_KEY=<from Anthropic>
GLADIA_API_KEY=<from Gladia>
SAEIV_URL=https://saeiv-production.up.railway.app
SIV_URL=https://information-voyageur-production.up.railway.app
MC_URL=https://main-courante-production.up.railway.app
DEMO_LOGIN_EMAIL=<email you give the jury>
DEMO_LOGIN_PASSWORD=<password you give the jury>
SESSION_SECRET=<openssl rand -hex 32>
```

`senna-staging`: the same, with `SAEIV_URL`, `SIV_URL`, `MC_URL` set to **your staging copies** and a different login.

`senna-replay`:

```
MODE=rejeu
REPLAY_SPEED=6
DEMO_LOGIN_EMAIL=<same as prod, optional>
DEMO_LOGIN_PASSWORD=<same as prod, optional>
SESSION_SECRET=<openssl rand -hex 32>
```

## 5. The replay backup (`MODE=rejeu`)

Verified locally with the image's layout (no Docker): `MODE=rejeu`, no key, no décor URL, `REPLAY_SPEED=6`.

- `GET /api/health` answers `{"ok": true, "mode": "rejeu"}`: that is how you tell the backup from production.
- The cockpit at `/` is the same one. **Start the demo** replays the recorded scenario from `contrat/scenario_demo.jsonl`: incident, 1022 call, procedure, five actions, 1015 block, stop, recap (it ended with the recap 2 minutes after the click at `REPLAY_SPEED=6`). Nothing is sent to H, to the décors or to Claude; calls are the recorded audio.
- The recording is 12 minutes of simulated time and the incident only comes 2 minutes after the click, while the cockpit gives up after 25 s ("The demo did not start"): **keep `REPLAY_SPEED=6`** (the incident then lands after 20 s). At `1` the replay still runs but the button shows that error.
- Login is optional: with `DEMO_LOGIN_*` set it behaves like production; without them, `GET /api/me` answers 404 and the cockpit uses its built-in client-side check.
- The décor panel stays "not reachable": a replay runs no observer.

## 6. Smoke test

Read-only (it never starts the demo and never writes on the décors; it creates one unused Gladia session unless `--skip-gladia`, and one wrong-password attempt counts toward the 5-per-minute login limit). Plain Python 3.9+, no install:

```bash
python3 back/tools/smoke_hosted.py https://<your-service>.up.railway.app \
  --email "$SENNA_EMAIL" --password "$SENNA_PASSWORD" --expect-mode reel
```

Expected for production: every line `PASS`, except `POST /api/gladia/session` which is `PASS` (or `WARN` if `GLADIA_API_KEY` is not set) and `décors seen by the back` which is `WARN` for the few seconds after a start. Replay: `--expect-mode rejeu`; the décors line is `WARN` by design. Exit code 1 on any `FAIL`.

By hand, in a fresh browser window (https, so the mic works):

- [ ] `/api/health` shows the right `mode`.
- [ ] `/` shows the login page; a wrong password shows "Wrong email or password"; the right one opens the cockpit.
- [ ] The top bar shows the back connected and the three décors up (production and staging).
- [ ] **Start the demo** → the 1022 call rings, the audio plays, the microphone asks permission and the live transcript appears on the space bar (Gladia).
- [ ] Procedure → confirm → five actions → authorise one → the live agent view opens, the step list moves, the click confirmation appears (SAEIV only: SIV and main courante are validated by Senna, see `AUTO_CONFIRM_TARGETS`), the action ends verified.
- [ ] The 1015 request arrives by itself, the block banner appears and the stop works (or Senna stops it after `BLOCK_AUTO_STOP_S`).
- [ ] The recap shows the report link and the PDF opens (`/api/report/<incident>.pdf`).
- [ ] Reload the page mid-demo: the state comes back (`state.full`), no login asked again within 12 h.
- [ ] Sign-in from a private window works; `Reset` of the démo leaves the décors clean for the next juror.

## 7. Rules

- **One replica.** Never raise `Replicas` above 1 and never add uvicorn workers.
- **One juror at a time** per service. The décors are global: two people clicking at once corrupt each other's run.
- **A deploy resets Senna's incident state** (it lives in memory, a restart empties it) and signs everybody out if `SESSION_SECRET` is unset. The décors are only reset when someone presses **Start the demo** / **Restart demo** or the demo reset, never by a deploy. Never push while a juror is in the cockpit: the page shows "reconnecting" and loses the run.
- **Freeze.** Pick a time (before the jury window, e.g. Sunday 12:00): merge the last fix, deploy, run §6, then stop pushing to the branches Railway watches (`main`, `replay`). If you must keep working, work on other branches. Railway auto-deploys on every push to the connected branch; to be sure, detach the branch (service **Settings** → **Source**) after the last deploy.
- **No deploy during jury testing**, and none in the 15 minutes before.
- Secrets live in Railway variables only. Rotate `DEMO_LOGIN_PASSWORD` after the event.
- Test on staging first, then promote the same commit to `main`.

## 8. Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Build fails at `npm run build` | a TypeScript error in `front/` | reproduce with `cd front && npm ci && npm run build` |
| Build fails at `uv sync --frozen` | `back/pyproject.toml` and `back/uv.lock` differ | `cd back && uv lock`, commit |
| Deploy stays "Deploying", then fails the healthcheck | the app crashed at start, or `MODE` is not `reel`/`simule`/`rejeu` | **Deployments** → **View logs**; the first traceback names the variable |
| `/` answers 404 JSON | the built cockpit is missing from the image (`FRONT_DIST`) | the build stage did not run: rebuild without cache |
| Cockpit loads but stays "connecting" / "reconnecting" | WebSocket blocked or the back restarted | open DevTools → Network → WS: the status must be `101`. A custom proxy or a corporate network that strips `Upgrade` breaks it. It reconnects by itself and gets `state.full` again |
| Login page appears again and again | the session cookie is refused: HTTP (not https) with a custom proxy, third-party-cookie blocking, expired (12 h), or `SESSION_SECRET` changed / unset and the service restarted | use the https address; set `SESSION_SECRET` |
| **401** on every call, WebSocket closes with **4401** | not signed in (cookie missing or expired) | sign in again. From a script: `POST /api/login` first and keep the cookie |
| **429** on login | five failed logins in a minute from this address | wait a minute; check the password in the Variables tab |
| CORS error in the console | the page is not served by the back (another origin) | open the Railway URL itself; or add that origin to `CORS_ORIGINS` (cookies still need same-origin: use the Railway URL for the jury) |
| The microphone does nothing | the page is not https, or the permission was denied | use `https://…` (Railway domains are https; plain `http://` is not allowed to use the mic); check the site permission |
| Action step "Agent could not start: H refused the request (403). Check the H API key." | `HAI_API_KEY` missing, wrong or expired (the same message covers 401) | fix the variable, redeploy |
| Action step "Agent could not start: H is unreachable." | network or H outage | retry; if it persists use the replay service |
| `H concurrency limit …` | more than 3 agent sessions at once on the H free plan | authorise fewer actions at a time (`H_MAX_PARALLEL`), wait a few seconds |
| H **422** when creating the session | an agent name or parameter H refuses | read the step text in the action card and the logs; names must be lowercase letters, digits and hyphens (already the case in the code) |
| The agent opens the wrong décor, or acts on production from staging | `SAEIV_URL` / `SIV_URL` / `MC_URL` unset (they default to production) | set the three explicitly. Known corner: `back/app/cerveau/secours.json` still holds the production address in its hand-written instructions; the plan only falls back to it if the coded builder itself fails |
| `POST /api/gladia/session` → **503** | `GLADIA_API_KEY` missing/invalid, Gladia down, or the call took more than 2.5 s | the cockpit shows the scripted text instead; fix the key, check status.gladia.io |
| "décors down" in the top bar | décor URL wrong, décor asleep or down | open each décor's `/api/state` in a browser; check the three variables |
| Demo "did not start" on the replay | `REPLAY_SPEED` is 1 | set `REPLAY_SPEED=6` |

## 9. Reproduce without Docker (how it was tested)

There is no Docker on William's machine, so the image was reproduced by hand with the same steps:

```bash
cd front && npm ci && VITE_BACK_URL=same-origin VITE_MODE=real npm run build && cd ..
cd back && uv sync --frozen --no-dev
MODE=simule PORT=8091 DEMO_LOGIN_EMAIL=demo@senna.test DEMO_LOGIN_PASSWORD=<test password> \
  SESSION_SECRET=$(openssl rand -hex 16) DEMO_AUTO_PASS=off \
  uv run uvicorn app.main:app --host 0.0.0.0 --port 8091       # FRONT_DIST defaults to ../front/dist
python3 tools/smoke_hosted.py http://localhost:8091 --email demo@senna.test --password '<test password>'
```

With Docker, from the repo root:

```bash
docker build -t senna .
docker run --rm -p 8000:8000 -e MODE=rejeu -e REPLAY_SPEED=6 senna
```

What this could not verify: the Docker build itself (base image pulls, `npm ci` and `uv sync` inside the image, the non-root user's file permissions, `.dockerignore`), Railway's domain/port handling, the TLS `Secure` cookie and WebSocket `wss:` through Railway's proxy. Run the smoke test on the first deploy, on staging first.
