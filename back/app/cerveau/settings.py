"""Brain settings, read from the environment at call time (so tests can patch them).

ANTHROPIC_API_KEY comes from app.config (back/.env). Everything else is optional.
"""

import os

from .. import config

DEFAULT_MODEL = "claude-haiku-5-5"  # cheapest; override with ANTHROPIC_MODEL


def model() -> str:
    return os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL


def api_key() -> str:
    return config.ANTHROPIC_API_KEY or os.environ.get("ANTHROPIC_API_KEY", "")


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def proposal_timeout_s() -> float:
    """Procedure summary + action reasons: docs/PROJECT-PLAN.md says 15 s, then fallback."""
    return _float("BRAIN_TIMEOUT_S", 15.0)


def question_timeout_s() -> float:
    """POST /api/question: contract says < 10 s, then fixed answer."""
    return _float("QUESTION_TIMEOUT_S", 10.0)


def proposal_turn() -> int:
    """The procedure is proposed once the driver turn before this one is over (call_1022: turn 2, the
    second driver message, is over when turn 3 starts). 0 or less: only when the call ends."""
    return int(_float("PROPOSAL_TURN", 3))


def proposal_wait_s() -> float:
    """How long the early proposal (mid-call) waits for Claude before it goes out with the coded text.

    The popup shows the title, the confidence and the severity only, so it must not wait for a slow
    Claude call (up to BRAIN_TIMEOUT_S): when Claude is late the proposal goes out with secours.json
    values and Claude's score arrives afterwards as procedure.confidence_updated. 0 or less: wait for
    Claude (up to BRAIN_TIMEOUT_S), as before.
    """
    return _float("PROPOSAL_WAIT_S", 3.0)


def hold_minutes() -> str:
    return str(int(_float("HOLD_MINUTES", 10)))


def hold_pinned() -> bool:
    """HOLD_PIN: default `1003@GOD` pins the held tram to 1003 at Godrans (`plan.DEFAULT_HOLD`), so the
    demo reads the same every time; `off` or `live` picks the tram from the live SAEIV state at the
    moment the 1022 call ends (the simulation clock then moves the trams: 1003 at GOD or 1030 at CAR)."""
    return os.environ.get("HOLD_PIN", "1003@GOD").strip().lower() not in ("off", "live", "0", "false", "no")


def passenger_message_max() -> int:
    """Longest passenger message the regulator may type in action.edit."""
    return int(_float("PASSENGER_MESSAGE_MAX", 160))


def recap_auto() -> bool:
    """False (default): the recap goes out only on the regulator's `incident.close`, so the
    cockpit keeps its closing card (resume time + handover note) until the regulator closes.
    True: also sent automatically once every action is terminal and the block cleared."""
    return os.environ.get("RECAP_AUTO", "0").lower() in ("1", "true", "yes")


def recap_require_block() -> bool:
    """Only with RECAP_AUTO. True (default): automatic recap needs a cleared block + terminal cancel action.

    False: an incident that never had a block recaps as soon as every action is terminal.
    Default True because the demo raises its block *after* the five actions are done:
    without it the recap would fire before the 1015 scenario starts.
    """
    return os.environ.get("RECAP_REQUIRE_BLOCK", "1").lower() not in ("0", "false", "no")
