<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
    <img src="docs/assets/hero-light.svg" alt="Senna Systems: the AI copilot for tram control centres" width="100%">
  </picture>
</p>

<p align="center">
  <b>A driver calls the control centre. Senna listens, proposes the plan, and AI agents operate the old software for you.<br>You decide everything.</b>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/stack-dark.svg">
    <img src="docs/assets/stack-light.svg" alt="Partners: H Company (computer-use agents), Claude (brain), Gladia (live speech-to-text), 42AI (hackathon). Stack: Python 3.12, FastAPI (back), React (cockpit), TypeScript, Vite, Docker, Railway (hosting), Playwright (screenshots)" width="820">
  </picture>
</p>

<p align="center">
  <a href="#the-idea-in-30-seconds">Idea</a> ·
  <a href="#why-it-is-hard-the-ai-knows-nothing">Why it is hard</a> ·
  <a href="#features">Features</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#partners-and-stack">Stack</a> ·
  <a href="#try-it">Try it</a> ·
  <a href="#run-it-locally">Run it</a> ·
  <a href="#limits-what-is-scripted-and-what-is-real">Limits</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## The idea in 30 seconds

When a tram breaks down, the person in the control centre (the **regulator**) has to talk to the driver, remember the procedure, and then click through three separate, old, French-language tools to hold trams, cut the line, inform passengers and log the event. Under stress, that is where mistakes happen.

**Senna Systems** is a copilot that sits next to the regulator:

| | What happens | Who decides |
|---|---|---|
| **1. Listen** | The driver's call comes in on the radio. The regulator speaks with push-to-talk and Senna transcribes live. | Human talks |
| **2. Understand** | Senna builds the context from the call, picks a procedure and says **how sure it is**. | Human confirms ("Context approval") |
| **3. Act** | Five actions are proposed. AI agents open the legacy tools, fill the forms and click, **on screen, like a person would**. | Human validates the key clicks |
| **4. Protect** | When a dangerous order is given, a coded rule raises a red **STOP** within a second. | Human stops, or Senna stops it after 10 s |
| **5. Close** | One click closes the incident. Senna produces a recap and a PDF incident report. | Human closes |

The demo scenario: **tram 1022** loses traction between two stops with about 80 passengers on board. Later **tram 1015** calls and asks to pass a red signal. The section ahead is occupied by 1022. That is the trap.

![The Senna cockpit, annotated: call and transcript, Senna's question, actions, procedure and context, live agent screens](docs/assets/cockpit-annotated.svg)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Why it is hard: the AI knows nothing

This is the heart of the project. Most "AI copilot" demos quietly hand the model the data and an API. Senna does not.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/concept-dark.svg">
  <img src="docs/assets/concept-light.svg" alt="A blank AI facing complex legacy tools" width="100%">
</picture>

- **The agents start with zero knowledge of the situation.** Nobody tells them there is a breakdown, which tram, where, or what the regulator decided.
- **There is no API and no integration** between the agents and the tools. The control-centre software cannot be scripted from the outside.
- **They only see screenshots.** Each H agent looks at the screen of one of three **complex, old, French-language** tools and operates it exactly as a human would (computer use):

  | Legacy tool | What it is |
  |---|---|
  | **SAEIV** | The regulation map: hold a tram at a stop, set a partial terminus, cancel an order |
  | **SIV** | Passenger information: write a message and send it to the stops, web and on-board displays |
  | **Main courante** | The event log: record the incident and its operating loss |

  This is what the agents actually look at (click an image to enlarge):

  | SAEIV: regulation map | SIV: passenger information | Main courante: event log |
  |:---:|:---:|:---:|
  | [![SAEIV regulation map: tram network, stop timetables, alarms](docs/assets/saeiv.webp)](docs/assets/saeiv.webp) | [![SIV passenger messaging: message table, supports, stops](docs/assets/siv.webp)](docs/assets/siv.webp) | [![Main courante MyOpsEvent: list of operating events and filters](docs/assets/main-courante.webp)](docs/assets/main-courante.webp) |

- **The context is built live.** Senna's brain listens to a radio call **it has no script for** and works out what is going on, which procedure applies and what to do. It states a **confidence** (for example 88 %, rising to 95 % as the driver answers more questions).
- **A human validates every key action.** Nothing irreversible happens on the AI's word alone, and every result is checked in the tool's own state afterwards.

That is why the work is in the loop around the model: grounding, small verified steps, retries, confirmations, and a safety net that does not depend on an LLM.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Features

### Live radio call, push-to-talk, live transcription

The incoming call plays the driver's voice through a radio filter with the usual beeps. The regulator **holds <kbd>Space</kbd>** to answer. The voice streams to **Gladia** in real time and the words appear in the transcript as they are spoken. Senna can also place calls itself, with its own voice: it calls back the second tram, and it sends the field supervisor on site. If Gladia is unavailable, the cockpit shows the scripted text instead of failing.

### Context understanding, confidence and procedure proposal

While the call is still going on, Senna proposes a procedure in a black bar: **Context approval**.

- the procedure title, a **confidence score** with its reason, a severity, and the facts it relied on;
- the **questions to ask the driver**, ticked automatically as the driver answers them (location, passengers, injuries, doors, reset);
- alternatives, each with its own score, and an "other procedure" choice.

The regulator confirms, declines or picks another procedure. Once confirmed, the checklist and the context move to the **Environment** column on the right and stay visible during the whole incident.

### AI agents operating the legacy tools

After confirmation Senna proposes five actions:

| Action | Where |
|---|---|
| Hold the next tram at the next stop ahead of it | SAEIV |
| Set a partial terminus on each side of the blocked section | SAEIV |
| Send a passenger message on the line | SIV |
| Log the incident in the main courante | Main courante |
| Call the field supervisor | Senna's own voice call |

For each tool action, one H agent session works on screen:

- **Live in "Agent tabs".** The right column shows what each agent sees, one screen after the other, with its step list and what it is thinking, like watching a colleague at their desk.
- **Pre-filled pages, one click each.** The tools offer an agent-friendly address that opens the right form already filled in. The agent still reads the screen, checks the form's summary line, asks for confirmation, then clicks the final button **once**.
- **Verified, never trusted.** After the run, Senna reads the tool's state and checks that the order really exists. The agent's own report is not enough.
- **Retries and limits.** A time and step budget per tool, one automatic retry, a **Retry** button on any stopped or failed action, at most three agent sessions at once and one per tool at a time.

### Human-in-the-loop validations

The regulator keeps control with a short list of **Yes / No** questions that always appear in the same black bar above the chat box (<kbd>Enter</kbd> for Yes, <kbd>Esc</kbd> for No, no answer within 60 s counts as No):

1. **Context approval**: the procedure Senna suggests.
2. **Hold the tram** (SAEIV).
3. **Set the partial termini** (SAEIV).
4. **Cancel the dangerous pass order** (SAEIV, after the STOP).

For the low-risk tools (the passenger message and the main courante entry) Senna **auto-validates after the agent has checked the form**, then verifies the result in the tool. This is configurable (`AUTO_CONFIRM_TARGETS`).

### Safety net: dangerous-order detection and STOP

Senna watches the SAEIV state. If a **pass order** is given to a tram whose next section is **occupied** (here, tram 1015 told to pass a red signal toward the section where 1022 is stopped), a **coded rule** (no LLM, so it is instant and always the same) raises a red alert.

![The red STOP alert with its countdown](docs/assets/stop-alert.png)

The regulator presses **STOP**. If nobody decides within **10 seconds**, **Senna stops the tram by itself**. In both cases Senna calls the driver back to confirm, stops the tram in the SAEIV, and proposes an action to **cancel the pass order**, which an agent does in the SAEIV after one more validation.

### Closing, incident report and Ask Senna

- **Close incident**: one button. It produces a recap (timeline, each action with its verification) and an **incident report** in English, as Markdown and **PDF**.
- **Ask Senna**: a question box under the thread ("what if a passenger feels unwell?"). The answer is **grounded in the written procedures** and shows which part of the procedure it relies on. If the model is slow or unavailable, a fixed answer is returned instead of an error.

### Knowledge sheets for the agents

Each tool has a short **knowledge sheet** (about 400 words) given to its agent as standing instructions: how the screen is laid out, which button is final, which look-alike buttons never to click, what success looks like on screen, and the general rules (page already open, never retype, one confirmation before the final click). The per-action instruction then only carries the facts of that action. See [`back/app/executeur/knowledge/`](back/app/executeur/knowledge).

### Guided demo and hosted version

- A built-in **demo guide** (`/guide`) explains the scenario in under a minute, with the annotated cockpit. The welcome screen asks you to open it before **Start the demo**.
- A **hosted version** (one Docker image on Railway: cockpit and back on one address) is protected by a login. A **replay backup** runs the recorded scenario without any external service.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## How it works

### Architecture

The cockpit talks to one FastAPI back through a WebSocket (events) and a small HTTP API (commands). The back **reads** the three tools through their state endpoint and lets H agents **act** on them through their screens.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "DM Sans, system-ui, sans-serif", "fontSize": "14px", "primaryColor": "#181818", "primaryTextColor": "#FFFFFF", "primaryBorderColor": "#6E6E69", "lineColor": "#8A8A85", "clusterBkg": "transparent", "clusterBorder": "#8A8A85", "titleColor": "#8A8A85", "edgeLabelBackground": "#F7F7F7", "tertiaryTextColor": "#181818"}}}%%
flowchart LR
  cockpit["Cockpit<br/>React + Vite<br/>(regulator's browser)"]

  subgraph back["FastAPI back, one Docker image on Railway"]
    direction TB
    bus(("Event bus"))
    brain["Brain"]
    calls["Call engine"]
    rule["Safety rule<br/>(coded, no LLM)"]
    exec["Agent executor"]
    obs["Observers"]
    bus --- brain
    bus --- calls
    bus --- rule
    bus --- exec
    bus --- obs
  end

  claude["Anthropic Claude"]
  h["H Company agents"]
  gladia["Gladia<br/>speech-to-text"]

  subgraph tools["Legacy tools (French)"]
    direction TB
    saeiv["SAEIV"]
    siv["SIV"]
    mc["Main courante"]
  end

  cockpit <-->|"WebSocket events<br/>and POST commands"| bus
  cockpit -->|"microphone audio<br/>(session minted by the back)"| gladia
  brain --> claude
  exec -->|"one session per action"| h
  h -->|"sees screenshots,<br/>clicks and types"| tools
  obs -->|"GET /api/state every second"| tools
  exec -.->|"verifies the result"| obs
```

### A full incident, from the 1022 call to the closing report

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "DM Sans, system-ui, sans-serif", "fontSize": "14px", "primaryColor": "#181818", "primaryTextColor": "#FFFFFF", "actorBkg": "#181818", "actorTextColor": "#FFFFFF", "actorBorder": "#6E6E69", "actorLineColor": "#8A8A85", "signalColor": "#8A8A85", "signalTextColor": "#8A8A85", "labelBoxBkgColor": "#181818", "labelBoxBorderColor": "#6E6E69", "labelTextColor": "#FFFFFF", "loopTextColor": "#8A8A85", "noteBkgColor": "#F7F7F7", "noteTextColor": "#181818", "noteBorderColor": "#E5E7EB", "sequenceNumberColor": "#FFFFFF"}}}%%
sequenceDiagram
  autonumber
  actor R as Regulator
  participant C as Cockpit
  participant B as Back (bus)
  participant L as Claude
  participant H as H agents
  participant T as Legacy tools

  T->>B: SAEIV state shows the breakdown (observers)
  B->>C: incident.detected, call.inbound (1022)
  R->>C: answers, holds Space to talk
  C->>B: live transcript (Gladia)
  B->>L: what the driver said so far
  L-->>B: procedure summary and confidence
  B->>C: procedure.proposed (Context approval)
  R->>C: Yes
  C->>B: procedure.confirm
  B->>C: action.proposed x5
  par one session per action
    B->>H: instruction + pre-filled page
    H->>T: look, check form, click
    H-->>B: asks confirmation before the final click
    B->>C: confirmation_requested
    R->>C: Yes
    B->>T: reads state to verify
    T-->>B: order exists, action verified
  end
  Note over B,T: all actions done, then the 1015 request comes in
  B->>C: call.inbound (1015 asks to pass a red signal)
  T-->>B: a pass order appears in the SAEIV
  B->>B: coded safety rule: section occupied
  B->>C: block.alert (red STOP, 10 s)
  R->>C: STOP (or Senna stops it after 10 s)
  B->>C: call.outbound (driver called back)
  B->>T: tram 1015 stopped
  B->>C: action.proposed (cancel the order)
  R->>C: Yes, agent cancels the order
  R->>C: Close incident
  B->>C: recap + PDF incident report
```

### The event bus and the contract

Everything the cockpit shows is an **event** on one in-process bus; everything the regulator does is a **command**. The shapes of both live in [`contrat/`](contrat) (the contract), shared by the back (Pydantic) and the front (TypeScript), and a script checks that the recorded demo scenario still matches them.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "DM Sans, system-ui, sans-serif", "fontSize": "14px", "primaryColor": "#181818", "primaryTextColor": "#FFFFFF", "primaryBorderColor": "#6E6E69", "lineColor": "#8A8A85", "clusterBkg": "transparent", "clusterBorder": "#8A8A85", "titleColor": "#8A8A85", "edgeLabelBackground": "#F7F7F7", "tertiaryTextColor": "#181818"}}}%%
flowchart LR
  mods["Observers · Call engine · Brain<br/>Agent executor · Safety rule"]
  bus(("Bus<br/>state + chronology"))
  cockpit["Cockpit<br/>store and screens"]
  contract[/"contrat/<br/>events.md · types.py · types.ts"/]

  mods -->|"publish events"| bus
  bus -->|"state.full, then every event<br/>(WebSocket /ws)"| cockpit
  cockpit -->|"commands<br/>(POST /api/command)"| bus
  bus -->|"on_command handlers"| mods
  contract -.->|"same shapes on both sides"| bus
  contract -.-> cockpit
```

The contract has about twenty events (`incident.detected`, `procedure.proposed`, `action.updated`, `block.alert`, `recap`, ...) and fifteen commands (`procedure.confirm`, `action.confirm_click`, `block.stop`, `incident.close`, ...). A reloaded page receives `state.full` and loses nothing. Everything Senna shows and every identifier is in English; only the legacy tools stay in French.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Partners and stack

| | Role in Senna |
|---|---|
| **[H Company](https://hcompany.ai)** | The agents platform and models behind the computer-use agents, through the [`hai-agents`](https://pypi.org/project/hai-agents/) SDK (pinned). Each action gets a fresh session that sees screenshots, clicks and types. |
| **[Anthropic Claude](https://www.anthropic.com)** | The brain. Claude writes what the regulator reads (procedure summary, why each action, confidence, answers to free questions). Default model `claude-haiku-5-5`, set by `ANTHROPIC_MODEL`. A hand-written plan takes over if the model fails or is too slow. |
| **Gladia** | Real-time speech-to-text for the regulator's voice. The back creates the session so the API key never reaches the browser. |
| **Railway** | Hosts the demo: one Docker image holding the cockpit and the back. |
| **ElevenLabs** | Voices of the scripted callers (generated once, stored as audio files). |
| **H Company × 42AI** | The hackathon, Paris, 7-8 November 2026. |
| **The "décors"** | SAEIV, SIV and main courante are the legacy tool simulators prepared for the hackathon. They live in separate repositories and are not part of this repo. |

Built with Python 3.12 and FastAPI (back), React 19, TypeScript and Vite (cockpit), Docker (one image), and Playwright (to generate the guide screenshots).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Try it

A hosted version is running, **behind a login: access is given to the jurors**. No credential and no private address are published here.

1. Sign in, then open **Read the demo guide**. It takes under a minute.
2. Press **Start the demo**. Tram 1022 breaks down and the call rings.
3. Answer the call. **Hold <kbd>Space</kbd> to talk** (allow the microphone). Say whatever you like.
4. Confirm the procedure (**Context approval**), then say **Yes** when Senna asks. Watch the **Agent tabs**.
5. Wait for tram 1015. When the red **STOP** appears, press it, or let Senna stop the tram after 10 seconds.
6. Press **Close incident** and open the incident report.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Run it locally

You need Node 20+, Python 3.12 and [`uv`](https://docs.astral.sh/uv/).

### Simulated mode: no keys, no external service

The back serves fake legacy tools and a fake agent client, so the whole demo runs on your machine. The back also serves the built cockpit, on one address, behind the same login as the hosted version: you choose a test email and password when you start it.

```bash
cd front && npm ci && VITE_BACK_URL=same-origin VITE_MODE=real npm run build
```

```bash
cd back && uv sync
MODE=simule PORT=8000 DEMO_LOGIN_EMAIL=dev@example.test DEMO_LOGIN_PASSWORD=choose-a-password uv run uvicorn app.main:app --port 8000
```

Open <http://localhost:8000> and sign in with the email and password you chose. `PORT` must match the `--port` value: the back calls its fake tools on that port. Without a Claude key the brain uses its hand-written plan, and without a Gladia key the cockpit shows the scripted text instead of live transcription.

Other back modes: `MODE=rejeu` replays the recorded scenario (use `REPLAY_SPEED=6`), `MODE=reel` (the default) drives the real tools with real agents.

### Real mode: environment variable names

Copy [`back/.env.example`](back/.env.example) to `back/.env` and fill it in. It is never committed.

| Variable | Used for |
|---|---|
| `MODE` | `reel`, `simule` or `rejeu` |
| `HAI_API_KEY` | H Company agents (real mode) |
| `ANTHROPIC_API_KEY` | the Claude brain |
| `GLADIA_API_KEY` | live transcription |
| `SAEIV_URL`, `SIV_URL`, `MC_URL` | addresses of the three legacy tools |

Real mode writes on the tools: reset them before a run. Tuning variables (`H_PROFILE`, `H_MAX_PARALLEL`, `AUTO_CONFIRM_TARGETS`, `BLOCK_AUTO_STOP_S`, ...) are listed in [`docs/HOSTING.md`](docs/HOSTING.md).

### Tests and build

```bash
cd back && uv run pytest -q tests app
cd back && uv run python ../contrat/validate.py
cd front && npm run build
```

The second command checks the recorded scenario and every example of the contract against the shared types. To build the hosted image: `docker build -t senna .`

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Repository map

```text
contrat/        the front/back contract: events.md, types.py, types.ts,
                scenario_demo.jsonl, validate.py, and the exact labels of the legacy tools
back/app/       FastAPI back
  bus.py          in-process event bus, state and chronology
  observateurs/   polling of the three legacy tools, incident detection
  cerveau/        brain: procedures, Claude calls, confidence, fallback plan
  executeur/      H agents: instructions, budgets, verification, retries, knowledge sheets
  appels/         call engine and Gladia session
  regles/         the coded safety rule
  rapport/        incident report (Markdown and PDF)
  sim/            fake legacy tools for the simulated mode
front/src/      React cockpit (live/, ui/, thread/, call/, actions/, guide/, bus/)
procedures/     the written procedures the brain relies on
audio/          call audio, scripts and transcription settings
docs/           project plan, hosting guide, hand-off notes, README images
Dockerfile      one image: the cockpit and the back
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Contract and docs

| Where | What |
|---|---|
| [`contrat/events.md`](contrat/events.md) | Every event and command, with examples and the language rule |
| [`contrat/types.py`](contrat/types.py), [`contrat/types.ts`](contrat/types.ts) | The shared types (Pydantic v2 and TypeScript) |
| [`contrat/`](contrat) labels files | Exact labels and click paths of SAEIV, SIV and main courante |
| [`front/src/guide/demo-guide.md`](front/src/guide/demo-guide.md) | The demo guide shown at `/guide` |
| [`docs/HOSTING.md`](docs/HOSTING.md) | Hosting on Railway, variables, replay backup, smoke test |
| [`docs/PROJECT-PLAN.md`](docs/PROJECT-PLAN.md) | The internal team plan (the former README) |
| [`docs/HANDOFF.md`](docs/HANDOFF.md) | Design decisions and how the back was built |
| [`procedures/`](procedures) | The procedures: tram breakdown, request to pass a closed signal |

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Limits: what is scripted and what is real

An honest list, because a hackathon demo has to be repeatable.

**Scripted**

- **The calls are sequenced.** The drivers' lines and the field supervisor are pre-recorded synthetic voices that play turn by turn. The regulator can say anything: it is transcribed live, but it does not change the script.
- **The trap is injected.** Whatever is said on the 1015 call, the driver passes the signal and the pass order is created in the SAEIV. That is what lets the safety rule be demonstrated every time.
- **The procedure is a known plan.** The brain proposes a written "tram breakdown" plan (two procedures exist in [`procedures/`](procedures), written from standard tramway practice, not from a real operator's manual). The held tram is pinned by default so the demo reads the same each time.
- **The tools are simulators.** SAEIV, SIV and main courante are hackathon replicas, not a real operator's systems.
- **Out of scope.** Replacement-route lookup and usage billing were dropped from this version.

**Real**

- The regulator's voice is transcribed **live**.
- The brain **reads** the conversation, scores its confidence and writes the summary, the reasons and the answers to free questions.
- The agents are **real computer-use agents**: they see screenshots and operate the three tools. Every result is **verified in the tool's state**.
- The safety rule, the 10-second automatic stop and the human validations are **real code paths**, not animations.
- Timings from the last real run, on 7 November: the five actions were done about 90 seconds after the plan was confirmed. The incident state lives in the process memory, so the hosted service runs a single replica.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/rail-dark.svg">
    <img src="docs/assets/rail-light.svg" alt="" width="100%">
  </picture>
</p>

## Credits

Built in 24 hours at the **H Company × 42AI hackathon** in Paris, 7-8 November 2026, by the Senna Systems team: **William** (back, agents, hosting) and **Achille** (cockpit and design), with the help of AI coding agents (Devin and Claude Code).

Thanks to H Company and 42AI for the hackathon and the agents platform, to Gladia for speech-to-text, to Anthropic for Claude, and to Railway for hosting.
