"""RealHClient against a stub `hai_agents` module (the SDK is never imported for real)."""

import asyncio
import sys
import types

import pytest

from app import bus
from app.executeur import runner
from app.executeur.client import PAGE_ALREADY_OPEN, split_start_url
from app.executeur.hai_client import RealHClient, describe_event, live_view_url
from app.executeur.settings import DEFAULT_BUDGETS, FAST_REASONING_EFFORT, fast_agent
from app.saeiv_agent import agent_url, hold_retry
from conftest import demo_actions


def policy(*reqs):
    return {"type": "AgentEvent", "data": {"kind": "policy_event", "tool_reqs": list(reqs)}}


def test_budgets_follow_william_decisions():
    assert (DEFAULT_BUDGETS["saeiv"].max_steps, DEFAULT_BUDGETS["saeiv"].max_time_s) == (20, 90)
    assert (DEFAULT_BUDGETS["siv"].max_steps, DEFAULT_BUDGETS["siv"].max_time_s) == (25, 120)
    assert (
        DEFAULT_BUDGETS["main_courante"].max_steps,
        DEFAULT_BUDGETS["main_courante"].max_time_s,
    ) == (30, 150)


def test_describe_event_labels_policy_events_only():
    assert describe_event({"type": "RequestStartEvent", "data": {}}) is None
    assert describe_event({"type": "AgentEvent", "data": {"kind": "observation_event"}}) is None
    label = describe_event(policy({"tool_name": "click", "args": {"element": "Régulation"}}))
    assert label == "Click Régulation"
    # the confirmation tool is skipped: the runner publishes that step itself
    assert describe_event(policy({"tool_name": "request_confirmation", "args": {}})) is None


def test_live_view_url_event():
    assert live_view_url({"type": "LiveViewUrlEvent", "data": {"url": "https://x/y"}}) == "https://x/y"
    assert live_view_url({"type": "AgentEvent", "data": {}}) is None


class StubSession:
    id = "sess_1"

    def get(self):
        return types.SimpleNamespace(agent_view_url="https://agp.example/agent-view/sess_1")

    def __init__(self, tools, kwargs, script):
        self.tools, self.kwargs, self.script = tools, kwargs, script
        self.cancelled = False
        self.tool_answer = None

    def stream(self):
        for item in self.script:
            if item == "CALL_TOOL":
                self.tool_answer = self.tools[0](
                    "Hold tram 1003", {"Rame": "1003 - T204", "Arrêt": "GOD - Godrans Les Halles"}
                )
                continue
            yield item

    def cancel(self):
        self.cancelled = True

    def wait_for_completion(self):
        return types.SimpleNamespace(
            final_changes=types.SimpleNamespace(status="completed"), answer="ok", error=None
        )


@pytest.fixture
def stub_sdk(monkeypatch):
    created = {}

    class Client:
        def __init__(self, api_key=None):
            created["api_key"] = api_key

        def start_session(self, **kwargs):
            created["session"] = StubSession(
                kwargs["tools"], kwargs, created.get("script", [])
            )
            return created["session"]

    module = types.ModuleType("hai_agents")
    module.Client = Client
    monkeypatch.setitem(sys.modules, "hai_agents", module)
    return created


async def test_real_client_runs_a_session_and_bridges_confirmation(world, fast_settings, stub_sdk):
    fast_settings.h_mode = "real"
    stub_sdk["script"] = [
        policy({"tool_name": "click", "args": {"element": "Régulation"}}),
        "CALL_TOOL",
        policy({"tool_name": "click", "args": {"element": "Valider"}}),
    ]
    runner.set_client(RealHClient(api_key="hk-test"))

    @bus.on_event("action.confirmation_requested")
    async def _confirm(envelope):
        await bus.dispatch_command(
            {"type": "action.confirm_click",
             "data": {"action_id": envelope["data"]["action_id"], "approved": True}}
        )

    action = demo_actions()["act_hold_1003"]
    await bus.publish("action.proposed", action)
    await bus.dispatch_command({"type": "action.approve", "data": {"action_id": action["id"]}})
    # the stub agent does not touch the décor -> the executor must NOT call it done
    for _ in range(300):
        if next(a for a in bus.get_state().actions if a.id == action["id"]).status == "failed":
            break
        await asyncio.sleep(0.01)
    final = next(a for a in bus.get_state().actions if a.id == action["id"])
    assert final.status == "failed" and final.verified is False

    session = stub_sdk["session"]
    assert stub_sdk["api_key"] == "hk-test"
    # fast profile (default): an inline agent whose browser opens on the instruction's first address
    start_url, instruction = split_start_url(hold_retry(action["fields"]) + runner.RETRY_NOTE)
    assert session.kwargs["agent"] == fast_agent("saeiv", start_url)
    assert session.kwargs["agent"]["environments"][0]["start_url"] == agent_url()  # the plain agent-mode page
    # the stub keeps the LAST session: the stub agent changed nothing, so that is the retry, which opens
    # the pre-filled address of the SAEIV agent mode (still the same computer-use instruction channel)
    assert session.kwargs["messages"] == instruction
    assert session.kwargs["messages"].startswith(PAGE_ALREADY_OPEN)
    assert (session.kwargs["max_steps"], session.kwargs["max_time_s"]) == (20, 90)
    assert session.tool_answer == "approved"
    assert final.live_url == "https://agp.example/agent-view/sess_1"
    labels = [e["data"]["label"] for e in world.events if e["type"] == "action.step"]
    # the page the browser opened on is shown as the first step of each session (the agent emits no
    # go_to for it); attempt 1 opens the replay's production address, the retry the configured SAEIV
    assert labels[0].startswith("Open ") and labels[1:4] == ["Click Régulation", "Request confirmation", "Click Valider"]
    assert "Open the SAEIV page" in labels[4:]


async def test_real_client_flash_profile_sends_the_catalogue_agent(world, fast_settings, stub_sdk):
    fast_settings.h_mode = "real"
    fast_settings.h_profile = "flash"
    fast_settings.retries = 0
    stub_sdk["script"] = [policy({"tool_name": "click", "args": {"element": "Valider"}})]
    runner.set_client(RealHClient(api_key="hk-test"))
    action = demo_actions()["act_passenger_message"]
    await bus.publish("action.proposed", action)
    await bus.dispatch_command({"type": "action.approve", "data": {"action_id": action["id"]}})
    for _ in range(300):
        if next(a for a in bus.get_state().actions if a.id == action["id"]).status in ("failed", "done"):
            break
        await asyncio.sleep(0.01)
    session = stub_sdk["session"]
    assert session.kwargs["agent"] == "h/web-surfer-flash"
    assert session.kwargs["messages"] == action["instruction"]  # the "Go to <url>" sentence stays
    assert session.kwargs["messages"].startswith("Go to https://information-voyageur-production")
    labels = [e["data"]["label"] for e in world.events if e["type"] == "action.step"]
    assert labels[0] == "Click Valider"  # no start page step: the agent opens the address itself


def test_fast_agent_is_what_the_speed_test_measured():
    """Measured live (7 November, SIV pre-filled page): 15.7-17 s / 2 steps, 3 out of 3, against
    24-25 s / 3 steps for h/web-surfer-flash. reasoning_effort "disabled" is never sent: 2 out of 3
    runs answered "Clicking Envoyer now" without clicking."""
    url = "https://information-voyageur-production.up.railway.app/?agent=1&ligne=T2"
    agent = fast_agent("siv", url)
    assert agent["model"] == "holo4-35b-a3b" and agent["reasoning_effort"] == "low"
    assert FAST_REASONING_EFFORT != "disabled"
    (browser,) = agent["environments"]
    assert browser == {
        "id": "browser", "kind": "web", "mode": {"type": "visual", "width": 1280, "height": 800},
        "settle_s": 0.5, "start_url": url,
    }
    assert agent["name"] == "senna-fast-siv" and agent["description"]
    assert "start_url" not in fast_agent("siv", None)["environments"][0]


def test_fast_agent_names_are_valid_h_names():
    """H refuses an agent name with '_' (422 on 'senna-fast-main_courante' in the real run)."""
    import re

    for target in ("saeiv", "siv", "main_courante"):
        name = fast_agent(target, None)["name"]
        assert re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", name), name


def test_h_profile_env_defaults_to_fast(monkeypatch):
    from app.executeur import settings as mod

    monkeypatch.delenv("H_PROFILE", raising=False)
    assert mod.Settings().h_profile == "fast"
    monkeypatch.setenv("H_PROFILE", "flash")
    assert mod.Settings().h_profile == "flash"
    assert mod.Settings().agent_for("siv", "https://x/") == "h/web-surfer-flash"
    monkeypatch.setenv("H_PROFILE", " FAST ")
    assert mod.Settings().h_profile == "fast"
    monkeypatch.setenv("H_PROFILE", "bogus")
    assert mod.Settings().h_profile == "fast"
    assert mod.Settings().agent_for("siv", None)["model"] == "holo4-35b-a3b"


async def test_real_client_without_api_key_raises(monkeypatch):
    monkeypatch.delenv("HAI_API_KEY", raising=False)
    client = RealHClient(api_key="")
    with pytest.raises(RuntimeError, match="HAI_API_KEY"):
        await client.run(None, None)


def test_describe_event_on_real_sdk_event_objects():
    """The installed SDK builds typed events; the mapping must work on them, not only on dicts."""
    from hai_agents import SessionEventZero_AgentEvent, SessionEventZero_LiveViewUrlEvent

    ev = SessionEventZero_AgentEvent.model_validate(
        {"type": "AgentEvent", "timestamp": "2026-11-07T10:00:00Z",
         "data": {"kind": "policy_event",
                  "tool_reqs": [{"tool_name": "click", "args": {"element": "Régulation"}}]}}
    )
    assert describe_event(ev) == "Click Régulation"
    lv = SessionEventZero_LiveViewUrlEvent.model_validate(
        {"type": "LiveViewUrlEvent", "timestamp": "2026-11-07T10:00:00Z",
         "data": {"live_view_url": "https://agp.example/live/1"}}
    )
    assert live_view_url(lv) == "https://agp.example/live/1"


def test_sdk_accepts_the_budget_kwargs_we_pass():
    import typing

    from hai_agents.client import CreateSessionParams

    hints = typing.get_type_hints(CreateSessionParams)
    assert {"agent", "messages", "max_steps", "max_time_s"} <= set(hints)


def test_sdk_accepts_the_inline_fast_agent_with_our_tool():
    """The inline agent dict validates as the SDK's `Agent` (web environment, visual mode, settle_s,
    start_url, reasoning_effort "low"), and the SDK attaches our tool to an inline agent directly."""
    from hai_agents.client import _attach_tool_definitions, as_tools
    from hai_agents.types import SessionRequest

    url = "https://information-voyageur-production.up.railway.app/?agent=1&ligne=T2"
    params = {"agent": fast_agent("siv", url), "messages": "x", "max_steps": 25, "max_time_s": 120}

    def request_confirmation(summary: str, fields: dict) -> str:
        """Ask the regulator."""
        return "approved"

    _attach_tool_definitions(params, as_tools([request_confirmation]))
    request = SessionRequest.model_validate(params)
    assert request.agent.model == "holo4-35b-a3b" and request.agent.reasoning_effort == "low"
    (browser,) = request.agent.environments
    assert browser.kind == "web" and browser.start_url == url and browser.settle_s == 0.5
    assert (browser.mode.type, browser.mode.width, browser.mode.height) == ("visual", 1280, 800)
    assert [t.name for t in request.agent.tools] == ["request_confirmation"]


async def test_real_client_start_refused_with_403_is_explained_on_the_card(world, fast_settings, monkeypatch):
    """An invalid H key: the SDK raises ForbiddenError from start_session, in the worker thread.
    The card must say so instead of ending `failed` with no step at all."""
    from hai_agents.errors import ForbiddenError

    fast_settings.h_mode = "real"
    fast_settings.retries = 0

    class Client:
        def __init__(self, api_key=None):
            pass

        def start_session(self, **kwargs):
            raise ForbiddenError(body={"detail": "Invalid API key"})

    module = types.ModuleType("hai_agents")
    module.Client = Client
    monkeypatch.setitem(sys.modules, "hai_agents", module)
    runner.set_client(RealHClient(api_key="hk-wrong"))

    action = demo_actions()["act_hold_1003"]
    await bus.publish("action.proposed", action)
    await bus.dispatch_command({"type": "action.approve", "data": {"action_id": action["id"]}})
    for _ in range(300):
        if next(a for a in bus.get_state().actions if a.id == action["id"]).status == "failed":
            break
        await asyncio.sleep(0.01)
    final = next(a for a in bus.get_state().actions if a.id == action["id"])
    assert final.status == "failed" and final.live_url is None
    assert final.steps == [
        "Agent could not start: H refused the request (403). Check the H API key.",
        "Action failed: nothing verified in the SAEIV.",
    ]
