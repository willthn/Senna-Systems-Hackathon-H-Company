"""W3 executor settings (env-driven, mutable so tests can patch them).

H_MODE: `fake` simulates the H agent in-process (default when MODE=simule|rejeu:
the H cloud cannot reach localhost) | `real` calls the H Agents API (`hai-agents`).
"""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .. import config  # noqa: F401  (loads back/.env before we read the environment)


@dataclass(frozen=True)
class Budget:
    max_steps: int
    max_time_s: float
    verify_timeout_s: float  # how long we poll the décor state after the session


# Decided by William (HANDOFF §3): per software. verify_timeout_s is ours: the main
# courante 'DIFFUSION GROUPE' journal takes ~8 s to fill after the click.
# SAEIV steps raised from 15 to 20 after the first live test: the two partial termini
# used exactly 15 of 15 steps (62 s), with no margin for a misclick.
DEFAULT_BUDGETS: dict[str, Budget] = {
    "saeiv": Budget(max_steps=20, max_time_s=90, verify_timeout_s=6),
    "siv": Budget(max_steps=25, max_time_s=120, verify_timeout_s=6),
    "main_courante": Budget(max_steps=30, max_time_s=150, verify_timeout_s=15),
}

# Targets the executor owns; "call" is W4's, "passation" is not implemented (bonus).
EXECUTOR_TARGETS = ("saeiv", "siv", "main_courante")


def _default_h_mode() -> str:
    return "fake" if config.MODE in ("simule", "rejeu") else "real"


# H_PROFILE=fast: an inline agent built per session (docs: hub.hcompany.ai/agents-api/optimize-for-speed).
# Measured on the live SIV with the pre-filled page (7 November): 15.7-17 s / 2 steps, 3 runs out of 3,
# against 24-25 s / 3 steps for `h/web-surfer-flash`. `reasoning_effort` stays "low": with "disabled"
# the agent answered "Clicking Envoyer now" without clicking, 2 runs out of 3.
H_PROFILES = ("fast", "flash")
FAST_MODEL = "holo4-35b-a3b"
FAST_REASONING_EFFORT = "low"
FAST_BROWSER = {"kind": "web", "mode": {"type": "visual", "width": 1280, "height": 800}, "settle_s": 0.5}


def _h_profile() -> str:
    profile = (os.environ.get("H_PROFILE") or "fast").strip().lower()
    return profile if profile in H_PROFILES else "fast"


# H_KNOWLEDGE (default on): the inline fast agent carries a standing knowledge sheet of its tool in its
# `instructions` field (appended to the system prompt, docs: hub.hcompany.ai/agents-api/agents/overview).
# `off` = the agent definition exactly as before, for A/B measurements. The `flash` catalogue agent takes none.
KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"
KNOWLEDGE_MAX_WORDS = 400


def knowledge_enabled() -> bool:
    return (os.environ.get("H_KNOWLEDGE") or "on").strip().lower() not in ("off", "0", "false", "no")


@lru_cache(maxsize=None)
def knowledge_sheet(target: str) -> str:
    """The sheet of a target (`knowledge/<target>.md`, loaded once); '' when there is none."""
    path = KNOWLEDGE_DIR / f"{target}.md"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def fast_agent(target: str, start_url: str | None) -> dict:
    """The inline agent of the fast profile; the browser opens on `start_url` when the action has one."""
    browser = {"id": "browser", **FAST_BROWSER}
    if start_url:
        browser["start_url"] = start_url
    agent = {
        # H agent names: lowercase letters, digits and hyphens only ("main_courante" was refused, 422)
        "name": "senna-fast-" + target.replace("_", "-"),
        "description": "Senna PCC copilot: fills one pre-filled form of a legacy web tool and clicks its final button.",
        "model": FAST_MODEL,
        "reasoning_effort": FAST_REASONING_EFFORT,
        "environments": [browser],
    }
    sheet = knowledge_sheet(target) if knowledge_enabled() else ""
    if sheet:
        agent["instructions"] = sheet
    return agent


DEFAULT_AUTO_CONFIRM_TARGETS = "siv,main_courante"


def _auto_confirm_targets(raw: str | None) -> frozenset[str]:
    """`AUTO_CONFIRM_TARGETS`: unset -> the default; set but empty -> nothing is auto-confirmed."""
    if raw is None:
        raw = DEFAULT_AUTO_CONFIRM_TARGETS
    return frozenset(t.strip() for t in raw.split(",") if t.strip())


@dataclass
class Settings:
    h_mode: str = field(default_factory=lambda: os.environ.get("H_MODE") or _default_h_mode())
    # fast (default): inline agent per session (`fast_agent`) | flash: the catalogue agent `h_agent`.
    h_profile: str = field(default_factory=_h_profile)
    # Catalogue id checked on https://hub.hcompany.ai/agents-api/introduction (2026-11-07).
    h_agent: str = field(default_factory=lambda: os.environ.get("H_AGENT", "h/web-surfer-flash"))
    # H Free plan: 3 concurrent agent sessions. At most one session per décor on top of this.
    max_parallel: int = field(default_factory=lambda: int(os.environ.get("H_MAX_PARALLEL", "3")))
    retries: int = field(default_factory=lambda: int(os.environ.get("H_RETRIES", "1")))
    confirm_timeout_s: float = field(
        default_factory=lambda: float(os.environ.get("H_CONFIRM_TIMEOUT_S", "60"))
    )
    # Targets whose final click needs no regulator 'Yes' (low-risk): the executor answers the agent
    # 'confirmed' by itself. Comma-separated target ids; empty = ask for everything.
    auto_confirm_targets: frozenset[str] = field(
        default_factory=lambda: _auto_confirm_targets(os.environ.get("AUTO_CONFIRM_TARGETS"))
    )
    verify_poll_s: float = field(
        default_factory=lambda: float(os.environ.get("H_VERIFY_POLL_S", "0.5"))
    )
    # H refuses to create a session when the plan's concurrency limit is reached: that is not
    # a failed attempt. Tries to create the session (first one included), seconds between tries.
    concurrency_tries: int = field(
        default_factory=lambda: int(os.environ.get("H_CONCURRENCY_TRIES", "3"))
    )
    concurrency_wait_s: float = field(
        default_factory=lambda: float(os.environ.get("H_CONCURRENCY_WAIT_S", "5"))
    )
    # Seconds added to max_time_s before our own watchdog cancels the session.
    watchdog_grace_s: float = field(
        default_factory=lambda: float(os.environ.get("H_WATCHDOG_GRACE_S", "15"))
    )
    # fake mode only
    fake_step_delay_s: float = field(
        default_factory=lambda: float(os.environ.get("H_FAKE_STEP_DELAY_S", "0.8"))
    )
    fake_live_url: str = field(
        default_factory=lambda: os.environ.get(
            "H_FAKE_LIVE_URL", "https://example.com/agent-view/{action_id}"
        )
    )
    budgets: dict[str, Budget] = field(default_factory=lambda: dict(DEFAULT_BUDGETS))

    def budget(self, target: str) -> Budget:
        return self.budgets[target]

    def agent_for(self, target: str, start_url: str | None) -> str | dict:
        """What `RunSpec.agent` carries: the inline fast agent, or the catalogue id (flash)."""
        if self.h_profile == "flash":
            return self.h_agent
        return fast_agent(target, start_url)


settings = Settings()
