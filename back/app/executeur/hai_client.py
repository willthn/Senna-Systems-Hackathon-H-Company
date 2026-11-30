"""H_MODE=real — the H Agents API through the `hai-agents` SDK (PyPI, v1.4.3 checked
2026-11-07; docs https://hub.hcompany.ai/agents-api/introduction).

The SDK is imported lazily so the rest of the back (and every test) works without it.

Checked offline against the installed SDK (signatures and models, no network):
  * `start_session(..., tools=[fn], max_steps=, max_time_s=)` — both budgets are valid
    `CreateSessionParams`; the handle keeps the tools and `handle.stream()` runs them by
    default, so the confirmation tool executes while we stream.
  * events are typed pydantic objects (`.type`, `.data`, `data.kind == "policy_event"` with
    `tool_reqs[].tool_name/args`); `LiveViewUrlEvent.data.live_view_url`.
  * `agent_view_url` is a field of `Session`, i.e. `handle.get().agent_view_url`;
    `handle.cancel()` interrupts; `wait_for_completion()` returns `answer/error/outcome` and
    `final_changes.status`.
  * the SDK's default API host is EU (`https://agp.eu.hcompany.ai`).
NOT yet run against the H cloud (no live run before William's announced test): the real
behaviour of the tool round-trip, the `agent_view_url` format (absolute or relative) and
the step labels on a real session are what the live test must confirm.
"""

import asyncio
import base64
import binascii
import concurrent.futures
import logging
import os
import threading
from urllib.parse import urljoin, urlparse

import httpx

from .client import ConcurrencyLimitError, RunHooks, RunResult, RunSpec, classify_concurrency_refusal
from .steps import describe_action, describe_url, readable_step
from .thoughts import thoughts_of

logger = logging.getLogger(__name__)

H_BASE_URL = os.environ.get("H_BASE_URL", "https://agp.eu.hcompany.ai")  # SDK default host (EU)


def _get(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def describe_event(event) -> str | None:
    """One short step label per agent decision (`policy_event`), else None.

    Event shape per the H docs: envelope {type, data, timestamp}; for type "AgentEvent",
    data.kind == "policy_event" carries the chosen actions in `tool_reqs`
    ([{tool_name, args, ...}]), turned into short English lines by `steps.readable_step`
    ("Click Régulation menu item", "Type 10", "Open SAEIV (pre-filled: hold)"). The
    confirmation tool is skipped (the runner publishes that step itself).
    """
    if _get(event, "type") != "AgentEvent":
        return None
    data = _get(event, "data") or {}
    if _get(data, "kind") != "policy_event":
        return None
    labels = []
    for req in _get(data, "tool_reqs") or []:
        name = _get(req, "tool_name") or "action"
        if name == "request_confirmation":
            continue
        labels.append(readable_step(name, _get(req, "args") or {}))
    return "; ".join(labels) or None


def agent_action(event) -> dict | None:
    """What the agent decided on the screen it just saw (first tool request of a `policy_event`,
    the confirmation tool excepted), as `steps.describe_action`, else None."""
    if _get(event, "type") != "AgentEvent":
        return None
    data = _get(event, "data") or {}
    if _get(data, "kind") != "policy_event":
        return None
    for req in _get(data, "tool_reqs") or []:
        name = _get(req, "tool_name") or "action"
        if name != "request_confirmation":
            return describe_action(name, _get(req, "args") or {})
    return None


def is_policy_event(event) -> bool:
    """One agent decision (the unit `action.thought` indexes)."""
    return _get(event, "type") == "AgentEvent" and _get(_get(event, "data") or {}, "kind") == "policy_event"


def agent_thoughts(event) -> list[tuple[str, str]]:
    """[("thinking", text), ("saying", text)] of a `policy_event`: `reasoning_content` and `content`,
    cleaned by `thoughts.clean_thought` (no markdown, no tool-call syntax, no raw JSON, <= 600 chars).
    Empty for any other event or when the agent wrote nothing readable."""
    if not is_policy_event(event):
        return []
    data = _get(event, "data") or {}
    return thoughts_of(_get(data, "reasoning_content"), _get(data, "content"))


def live_view_url(event) -> str | None:
    """`LiveViewUrlEvent` (documented event type); payload field name assumed `url`."""
    if _get(event, "type") != "LiveViewUrlEvent":
        return None
    data = _get(event, "data") or {}
    return _get(data, "url") or _get(data, "live_view_url")


SCREENSHOT_TIMEOUT_S = 5.0
SCREENSHOT_WAIT_S = 3.0  # at the end of a session, how long the last screenshots may still be delivered


def observation_image(event) -> tuple[str, str] | None:
    """(type, source) of the screenshot carried by an observation event (`data.kind ==
    "observation_event"`, `data.image = {source, type, media_type}`), else None.
    type is "url" (a platform URL to fetch with the API key) or "base64" (inline image)."""
    if _get(event, "type") != "AgentEvent":
        return None
    data = _get(event, "data") or {}
    if _get(data, "kind") != "observation_event":
        return None
    image = _get(data, "image")
    source = _get(image, "source") if image else None
    kind = _get(image, "type") if image else None
    kind = str(getattr(kind, "value", kind) or "")
    if not source or kind not in ("url", "base64"):
        return None
    return kind, str(source)


def fetch_screenshot(kind: str, source: str, api_key: str, client: httpx.Client | None = None) -> bytes | None:
    """The PNG bytes of a screenshot, or None on any problem (logged at debug, never raised).

    A platform URL is fetched with the API key (5 s timeout) — the key only goes to an
    hcompany.ai host. A base64 image (optionally a data: URI) is decoded in place."""
    try:
        if kind == "base64":
            payload = source.split(",", 1)[1] if source.startswith("data:") else source
            return base64.b64decode(payload, validate=False) or None
        parsed = urlparse(source)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return None
        headers = {}
        if parsed.hostname == "hcompany.ai" or parsed.hostname.endswith(".hcompany.ai"):
            headers["Authorization"] = f"Bearer {api_key}"
        owned = client is None
        client = client or httpx.Client(timeout=SCREENSHOT_TIMEOUT_S)
        try:
            response = client.get(source, headers=headers, timeout=SCREENSHOT_TIMEOUT_S, follow_redirects=False)
            # H answers with a 302 to a presigned S3 URL (seen on real sessions): follow it WITHOUT the
            # API key, which must only go to hcompany.ai hosts.
            if response.is_redirect and response.headers.get("location"):
                target = urljoin(source, response.headers["location"])
                tp = urlparse(target)
                if tp.scheme not in ("http", "https") or not tp.hostname:
                    return None
                target_headers = {}
                if tp.hostname == "hcompany.ai" or tp.hostname.endswith(".hcompany.ai"):
                    target_headers = headers
                response = client.get(target, headers=target_headers, timeout=SCREENSHOT_TIMEOUT_S, follow_redirects=False)
            response.raise_for_status()
            return response.content or None
        finally:
            if owned:
                client.close()
    except (httpx.HTTPError, binascii.Error, ValueError, OSError) as exc:
        logger.debug("screenshot fetch failed: %r", exc)
    except Exception as exc:  # noqa: BLE001 - a thumbnail is a nicety, never fatal
        logger.debug("screenshot fetch crashed: %r", exc)
    return None


def _absolute(url: str) -> str:
    return url if url.startswith("http") else H_BASE_URL.rstrip("/") + url


def _agent_view_url(client, session) -> str | None:
    """The Agent View link: `Session.agent_view_url`, else the public share link."""
    try:
        url = _get(session.get(), "agent_view_url")
        if url:
            return _absolute(url)
    except Exception:  # noqa: BLE001 - the link is a nicety, never fatal
        logger.warning("could not read agent_view_url of session %s", getattr(session, "id", "?"))
    try:
        return _absolute(client.sessions.share_session(session.id).share_url)
    except Exception:  # noqa: BLE001
        logger.warning("no live view url for session %s", getattr(session, "id", "?"))
        return None


class RealHClient:
    def __init__(self, api_key: str | None = None):
        self._api_key = api_key or os.environ.get("HAI_API_KEY", "")

    async def run(self, spec: RunSpec, hooks: RunHooks) -> RunResult:
        if not self._api_key:
            raise RuntimeError("HAI_API_KEY is not set (H_MODE=real needs it)")
        loop = asyncio.get_running_loop()
        cancel = threading.Event()
        bridged: list[concurrent.futures.Future] = []
        worker = loop.run_in_executor(
            None, self._run_blocking, spec, hooks, loop, cancel, bridged
        )
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            cancel.set()  # the worker cancels the remote session on its next event
            for fut in list(bridged):
                fut.cancel()  # drop a confirmation the thread is blocked on
            raise

    # ---- blocking part, runs in a worker thread

    def _run_blocking(self, spec, hooks, loop, cancel, bridged) -> RunResult:
        try:
            from hai_agents import Client
        except ImportError as exc:  # pragma: no cover - depends on the environment
            raise RuntimeError("hai-agents is not installed (cd back && uv add hai-agents)") from exc

        def call(coro, timeout=None):
            fut = asyncio.run_coroutine_threadsafe(coro, loop)
            bridged.append(fut)
            try:
                return fut.result(timeout)
            finally:
                if fut in bridged:
                    bridged.remove(fut)

        def request_confirmation(summary: str, fields: dict) -> str:
            """Ask the human regulator to approve the FINAL click. Call it before the final
            click with a one-sentence English summary and the values you filled in. Returns
            'approved' (go ahead and click) or 'refused' (do NOT click, stop now)."""
            shown = {str(k): str(v) for k, v in (fields or {}).items()}
            ok = call(hooks.request_confirmation(str(summary), shown))
            return "approved" if ok else "refused: do not click, stop now"

        client = Client(api_key=self._api_key)
        try:
            session = client.start_session(
                agent=spec.agent,
                messages=spec.instruction,
                tools=[request_confirmation],
                max_steps=spec.max_steps,
                max_time_s=spec.max_time_s,
            )
        except Exception as exc:  # noqa: BLE001 - classify, else let the runner count it
            why = classify_concurrency_refusal(exc)
            if why is None:
                raise
            logger.warning("%s: H refused to create a session (%s): %r", spec.action_id, why, exc)
            raise ConcurrencyLimitError(f"{why}: {exc!r}") from exc
        url = _agent_view_url(client, session)
        if url:
            call(hooks.on_live_url(url), 5)
        if spec.start_url:
            # the browser opened there itself: the agent never emits a go_to for it
            call(hooks.on_step(describe_url(spec.start_url)), 5)
        # one worker: screenshots and the actions that follow them reach the hooks in order, and a slow
        # fetch never blocks the stream
        shots = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="h-shot")
        pending: list[concurrent.futures.Future] = []

        def deliver(kind: str, source: str) -> None:
            png = fetch_screenshot(kind, source, self._api_key)
            hook = getattr(hooks, "on_screenshot", None)
            if png is None or hook is None or cancel.is_set():
                return
            try:
                call(hook(png), 5)
            except Exception as exc:  # noqa: BLE001
                logger.debug("screenshot hook failed: %r", exc)

        def submit(fn, *args) -> None:
            pending[:] = [f for f in pending if not f.done()]
            pending.append(shots.submit(fn, *args))

        def deliver_action(action: dict) -> None:
            hook = getattr(hooks, "on_agent_action", None)
            if hook is None or cancel.is_set():
                return
            try:
                call(hook(action), 5)
            except Exception as exc:  # noqa: BLE001
                logger.debug("agent action hook failed: %r", exc)

        thought_hook = getattr(hooks, "on_thought", None)
        policy_steps = 0  # index of the next policy step of this session, for action.thought
        try:
            for event in session.stream():
                if cancel.is_set() or hooks.refused:
                    session.cancel()
                    return RunResult("interrupted", error="stopped")
                if is_policy_event(event):
                    if thought_hook is not None:
                        for kind, text in agent_thoughts(event):
                            try:
                                call(thought_hook(policy_steps, kind, text), 5)
                            except Exception as exc:  # noqa: BLE001 - the story is a nicety, never fatal
                                logger.debug("thought hook failed: %r", exc)
                    policy_steps += 1
                image = observation_image(event)
                if image:
                    submit(deliver, *image)
                action = agent_action(event)
                if action:
                    # same queue as the screenshots: the action lands on the frame it belongs to
                    submit(deliver_action, action)
                late_url = live_view_url(event)
                if late_url and late_url != url:
                    url = late_url
                    call(hooks.on_live_url(url), 5)
                label = describe_event(event)
                if label:
                    call(hooks.on_step(label), 5)
            # the last screenshot is the final state of the screen: give it a moment to arrive
            concurrent.futures.wait(pending, timeout=SCREENSHOT_WAIT_S)
        finally:
            shots.shutdown(wait=False, cancel_futures=True)
        result = session.wait_for_completion()
        answer = _get(result, "answer")
        status = _get(_get(result, "final_changes"), "status") or _get(result, "status") or "failed"
        return RunResult(
            status=str(getattr(status, "value", status)),
            answer=None if answer is None else str(answer),
            error=_get(result, "error"),
        )
