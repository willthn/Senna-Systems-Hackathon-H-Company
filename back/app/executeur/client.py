"""The small interface between the runner and an H agent.

The runner never imports the H SDK: it talks to an `HClient`. Three
implementations exist: `FakeHClient` (H_MODE=fake), `RealHClient` (hai-agents) and
whatever a test injects. One `run()` call = one fresh H session = one attempt.
"""

import re
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class RunSpec:
    action_id: str
    target: str  # saeiv | siv | main_courante
    instruction: str  # the action's instruction (+ retry note on a retry); see `split_start_url`
    fields: dict[str, str]  # the action's editable fields at approval time
    agent: str | dict  # H catalogue id (H_PROFILE=flash) or an inline agent (H_PROFILE=fast)
    max_steps: int
    max_time_s: float
    attempt: int = 1  # 1-based
    start_url: str | None = None  # the browser opens here (fast profile): the instruction's first address


# Every instruction with a pre-filled address starts with this sentence (plan.py, saeiv_agent.py).
_LEADING_URL = re.compile(r"^Go to (\S+) \(that is the whole address, without any final dot\)\.\s*")
PAGE_ALREADY_OPEN = (
    "The pre-filled page is already open in the browser (do not navigate elsewhere). If the form looks "
    "empty, wait two seconds and look again: it fills itself."
)


def split_start_url(instruction: str) -> tuple[str | None, str]:
    """(start_url, instruction) for an agent whose browser opens on the instruction's first address.

    The leading "Go to <url> (that is the whole address, without any final dot)." sentence becomes
    `PAGE_ALREADY_OPEN`; any later address in the text ("Then go to …", the second partial terminus)
    is left for the agent to open itself. Without a leading address: (None, instruction unchanged).
    """
    match = _LEADING_URL.match(instruction)
    if match is None:
        return None, instruction
    rest = instruction[match.end():]
    return match.group(1), PAGE_ALREADY_OPEN + (" " + rest if rest else "")


class RunHooks(Protocol):
    """What a client calls back while its session runs (implemented by the runner)."""

    refused: bool  # set when the regulator refused / timed out a confirmation

    async def on_live_url(self, url: str) -> None: ...

    async def on_step(self, label: str) -> None: ...

    async def on_screenshot(self, png: bytes) -> None:
        """A new screenshot of what the agent sees (one per step; some may be skipped). No-op by default."""

    async def on_agent_action(self, action: dict) -> None:
        """What the agent did on the last screenshot (`steps.describe_action`). No-op by default."""

    async def on_thought(self, index: int, kind: str, text: str) -> None:
        """What the agent thinks (`kind` "thinking") or says ("saying") at its `index`-th policy step of
        this session (0-based). The runner cleans, dedups and publishes `action.thought`. No-op by default."""

    async def request_confirmation(self, summary: str, fields: dict[str, str]) -> bool:
        """Publish awaiting_confirmation and wait for action.confirm_click (60 s max).
        Returns True if approved. False means refused/timeout: the client must NOT
        click and must stop the session."""


@dataclass
class RunResult:
    """What the H session says happened. Never trusted: `verified` comes from the décor."""

    status: str  # completed | failed | timed_out | interrupted
    answer: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)


class HClient(Protocol):
    async def run(self, spec: RunSpec, hooks: RunHooks) -> RunResult:
        """Run one session to its end. asyncio cancellation = action.stop: the client
        must cancel the remote session and re-raise."""


class ConcurrencyLimitError(Exception):
    """H refused to CREATE a session because the plan's concurrency limit is reached.
    Nothing ran on the décor: the runner waits and retries without burning an attempt."""


# H's real error is not documented: match conservatively (HTTP 429, or the wording).
_CONCURRENCY_WORDS = ("concurren", "too many", "limit")


def classify_concurrency_refusal(exc: BaseException) -> str | None:
    """Why `exc` (raised while creating a session) looks like a concurrency refusal, or None."""
    response = getattr(exc, "response", None)
    for holder in (exc, response):
        status = getattr(holder, "status_code", None) or getattr(holder, "status", None)
        if status == 429:
            return "HTTP 429"
    text = f"{type(exc).__name__} {exc}".lower()
    for word in _CONCURRENCY_WORDS:
        if word in text:
            return f"message contains {word!r}"
    return None


# ------------------------------------------------------------------ why an attempt failed

_AUTH_WORDS = ("forbidden", "unauthori", "authenticat", "api key", "apikey", "invalid key")
_NETWORK_WORDS = ("connect", "unreachable", "name resolution", "nodename", "network", "timed out",
                  "timeout", "refused", "reset by peer", "eof occurred", "ssl")


def _status_of(exc: BaseException) -> int | None:
    response = getattr(exc, "response", None)
    for holder in (exc, response):
        status = getattr(holder, "status_code", None) or getattr(holder, "status", None)
        if isinstance(status, int):
            return status
    return None


def explain_client_error(exc: BaseException) -> str:
    """One short English line for the action card when the H client raised instead of running
    a session: no stack trace, no URL, no raw server body. The common demo failures are named
    (bad key, H unreachable, missing key or SDK); anything else only quotes the exception type.
    """
    status = _status_of(exc)
    text = f"{type(exc).__name__} {exc}".lower()
    if status in (401, 403) or any(word in text for word in _AUTH_WORDS):
        code = f" ({status})" if status else ""
        return f"Agent could not start: H refused the request{code}. Check the H API key."
    if "hai_api_key" in text or "api key is not set" in text:
        return "Agent could not start: the H API key is not set."
    if "not installed" in text or isinstance(exc, ImportError):
        return "Agent could not start: the H SDK is not installed."
    if status is not None and status >= 500:
        return f"Agent could not start: H answered with an error ({status})."
    if status is not None:
        return f"Agent could not start: H rejected the request ({status})."
    if isinstance(exc, (ConnectionError, OSError)) or any(word in text for word in _NETWORK_WORDS):
        return "Agent could not start: H is unreachable."
    return f"Agent failed: H client error ({type(exc).__name__})."
