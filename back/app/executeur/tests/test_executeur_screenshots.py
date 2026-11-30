"""Live thumbnail: the screenshots of the H agent, from the session stream to GET /api/actions/{id}/screenshot."""

import base64
import types

import httpx
import pytest

from app import bus
from app.executeur import hai_client, runner
from app.executeur.client import RunResult, RunSpec
from app.executeur.fake_client import FakeHClient
from app.executeur.hai_client import RealHClient, fetch_screenshot, observation_image
from app.main import app
from conftest import demo_actions
from test_executeur_hai_client import policy, stub_sdk  # noqa: F401  (stub SDK fixture)

PNG = b"\x89PNG\r\n\x1a\n" + b"fake-pixels"
PNG2 = b"\x89PNG\r\n\x1a\n" + b"second"
PLATFORM_URL = "https://agp.eu.hcompany.ai/api/v1/trajectories/sess_1/step_1.png"


def obs_url(url=PLATFORM_URL):
    return {"type": "AgentEvent", "data": {"kind": "observation_event",
            "image": {"source": url, "type": "url", "media_type": "image/png"}}}


def obs_b64(raw=PNG):
    return {"type": "AgentEvent", "data": {"kind": "observation_event",
            "image": {"source": base64.b64encode(raw).decode(), "type": "base64", "media_type": "image/png"}}}


class Hooks:
    refused = False

    def __init__(self):
        self.shots, self.steps = [], []

    async def on_live_url(self, url): ...

    async def on_step(self, label):
        self.steps.append(label)

    async def on_screenshot(self, png):
        self.shots.append(png)


def mock_http(monkeypatch, handler):
    """Every httpx.Client the executor creates goes through `handler` (no network)."""
    real = httpx.Client
    seen = []

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(lambda request: (seen.append(request), handler(request))[1])
        return real(*args, **kwargs)

    monkeypatch.setattr(hai_client.httpx, "Client", factory)
    return seen


def spec(action_id="act_hold_1003"):
    return RunSpec(action_id, "saeiv", "x", {}, "h/web-surfer-flash", 10, 30)


def test_fetch_follows_the_presigned_redirect_without_the_api_key(monkeypatch):
    """H answers a screenshot URL with a 302 to a presigned S3 URL (seen on real sessions): follow it,
    but the API key must go to the hcompany.ai host only."""
    s3 = "https://some-bucket.s3.amazonaws.com/shot.png?X-Amz-Signature=abc"

    def handler(request):
        if request.url.host == "agp.eu.hcompany.ai":
            return httpx.Response(302, headers={"location": s3})
        return httpx.Response(200, content=PNG)

    seen = mock_http(monkeypatch, handler)
    assert hai_client.fetch_screenshot("url", PLATFORM_URL, "secret-key") == PNG
    first, second = seen
    assert first.headers.get("authorization") == "Bearer secret-key"
    assert second.url.host.endswith("amazonaws.com") and "authorization" not in second.headers


def test_fetch_gives_up_on_a_redirect_to_a_non_http_url(monkeypatch):
    seen = mock_http(monkeypatch, lambda request: httpx.Response(302, headers={"location": "file:///etc/passwd"}))
    assert hai_client.fetch_screenshot("url", PLATFORM_URL, "k") is None
    assert len(seen) == 1


# ------------------------------------------------------------------ reading the event


def test_observation_image_reads_url_and_base64_events():
    assert observation_image(obs_url()) == ("url", PLATFORM_URL)
    kind, source = observation_image(obs_b64())
    assert kind == "base64" and base64.b64decode(source) == PNG
    assert observation_image(policy({"tool_name": "click", "args": {}})) is None
    assert observation_image({"type": "AgentEvent", "data": {"kind": "observation_event", "text": "no image"}}) is None
    assert observation_image({"type": "RequestStartEvent", "data": {}}) is None


def test_observation_image_on_real_sdk_event_objects():
    from hai_agents import SessionEventZero_AgentEvent

    event = SessionEventZero_AgentEvent.model_validate(
        {"type": "AgentEvent", "timestamp": "2026-11-07T10:00:00Z",
         "data": {"kind": "observation_event",
                  "image": {"source": PLATFORM_URL, "type": "url", "media_type": "image/png"}}}
    )
    assert observation_image(event) == ("url", PLATFORM_URL)


# ------------------------------------------------------------------ fetching it


def test_fetch_decodes_base64_and_data_uris():
    assert fetch_screenshot("base64", base64.b64encode(PNG).decode(), "k") == PNG
    assert fetch_screenshot("base64", "data:image/png;base64," + base64.b64encode(PNG).decode(), "k") == PNG
    assert fetch_screenshot("base64", "!!! not base64 !!!", "k") is None


def test_fetch_sends_the_key_to_h_hosts_only(monkeypatch):
    seen = mock_http(monkeypatch, lambda request: httpx.Response(200, content=PNG))
    assert fetch_screenshot("url", PLATFORM_URL, "hk-secret") == PNG
    assert seen[-1].headers["Authorization"] == "Bearer hk-secret"
    assert fetch_screenshot("url", "https://elsewhere.example/shot.png", "hk-secret") == PNG
    assert "Authorization" not in seen[-1].headers
    assert fetch_screenshot("url", "file:///etc/passwd", "hk-secret") is None
    assert len(seen) == 2


@pytest.mark.parametrize("failure", ["timeout", "refused", "404", "empty"])
def test_fetch_swallows_every_error(monkeypatch, failure):
    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("slow", request=request)
        if failure == "refused":
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(404 if failure == "404" else 200, content=b"")

    mock_http(monkeypatch, handler)
    assert fetch_screenshot("url", PLATFORM_URL, "k") is None


# ------------------------------------------------------------------ what the agent did on a screen


def test_describe_action_kinds_and_coordinates():
    from app.executeur.steps import describe_action

    assert describe_action("click_web", {"x": 0.176, "y": 0.026, "element": "Régulation menu item"}) == {
        "kind": "click", "label": "Click Régulation menu item", "x": 0.176, "y": 0.026}
    assert describe_action("write", {"x": 0.289, "y": 0.283, "text": "10"}) == {
        "kind": "type", "label": "Type 10", "x": 0.289, "y": 0.283}
    assert describe_action("select_option", {"x": 0.5, "y": 0.4, "option": "10"})["kind"] == "click"
    assert describe_action("move_mouse_web", {"x": 0.5, "y": 0.4}) | {"label": ""} == {
        "kind": "other", "label": "", "x": 0.5, "y": 0.4}
    assert describe_action("scroll", {"direction": "down"}) == {
        "kind": "scroll", "label": "Scroll down", "x": None, "y": None}
    assert describe_action("press_keys_web", {"keys": ["ctrl", "a"]})["kind"] == "key"
    assert describe_action("go_to_web", {"url": "https://x.example/"})["kind"] == "open"
    assert describe_action("wait", {"seconds": 2})["kind"] == "wait"
    assert describe_action("answer", {"content": "The task is complete."})["kind"] == "answer"
    assert describe_action("mystery", {})["kind"] == "other"
    # pixels or half a point are not normalized coordinates: no point at all
    assert describe_action("click_web", {"x": 640, "y": 0.5})["x"] is None
    assert describe_action("click_web", {"x": 0.5})["y"] is None


def test_agent_action_reads_policy_events_and_skips_the_confirmation_tool():
    from app.executeur.hai_client import agent_action

    event = policy({"tool_name": "request_confirmation", "args": {}},
                   {"tool_name": "click_web", "args": {"x": 0.3, "y": 0.4, "element": "Valider"}})
    assert agent_action(event) == {"kind": "click", "label": "Click Valider", "x": 0.3, "y": 0.4}
    assert agent_action(policy({"tool_name": "request_confirmation", "args": {}})) is None
    assert agent_action(obs_b64()) is None


# ------------------------------------------------------------------ the real client calls the hook


async def test_real_client_hands_url_and_base64_screenshots_to_the_hook(stub_sdk, monkeypatch):
    mock_http(monkeypatch, lambda request: httpx.Response(200, content=PNG2))
    stub_sdk["script"] = [
        obs_url(),
        policy({"tool_name": "click", "args": {"element": "Valider"}}),
        obs_b64(PNG),
    ]
    hooks = Hooks()
    result = await RealHClient(api_key="hk-test").run(spec(), hooks)
    assert result.status == "completed"
    assert hooks.shots == [PNG2, PNG]  # in stream order
    assert hooks.steps == ["Click Valider"]  # the screenshots are not steps


async def test_actions_land_on_the_frame_they_follow(stub_sdk, monkeypatch):
    """obs0, policy0, obs1, policy1, obs2 (a slow fetch must not reorder them)."""
    import time

    def handler(request):
        if request.url.path.endswith("step_1.png"):
            time.sleep(0.2)  # the slow one
        return httpx.Response(200, content=PNG if request.url.path.endswith("step_1.png") else PNG2)

    mock_http(monkeypatch, handler)
    stub_sdk["script"] = [
        obs_url(PLATFORM_URL),
        policy({"tool_name": "click_web", "args": {"x": 0.1, "y": 0.2, "element": "A"}}),
        obs_b64(PNG2),
        policy({"tool_name": "write", "args": {"x": 0.3, "y": 0.4, "text": "10"}}),
        obs_b64(PNG),
    ]

    class Recorder(Hooks):
        def __init__(self):
            super().__init__()
            self.log = []

        async def on_screenshot(self, png):
            self.log.append(("shot", png))

        async def on_agent_action(self, action):
            self.log.append(("action", action["kind"]))

    hooks = Recorder()
    result = await RealHClient(api_key="hk-test").run(spec(), hooks)
    assert result.status == "completed"
    assert hooks.log == [("shot", PNG), ("action", "click"), ("shot", PNG2), ("action", "type"), ("shot", PNG)]


async def test_a_failed_fetch_does_not_break_the_run(stub_sdk, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(200, content=PNG)

    mock_http(monkeypatch, handler)
    stub_sdk["script"] = [obs_url(), policy({"tool_name": "click", "args": {"element": "A"}}), obs_url()]
    hooks = Hooks()
    result = await RealHClient(api_key="hk-test").run(spec(), hooks)
    assert result.status == "completed"
    assert hooks.shots == [PNG] and hooks.steps == ["Click A"]


async def test_a_crashing_hook_does_not_break_the_run(stub_sdk):
    class Broken(Hooks):
        async def on_screenshot(self, png):
            raise RuntimeError("boom")

    stub_sdk["script"] = [obs_b64(), policy({"tool_name": "click", "args": {"element": "A"}})]
    hooks = Broken()
    result = await RealHClient(api_key="hk-test").run(spec(), hooks)
    assert result.status == "completed" and hooks.steps == ["Click A"]


async def test_hooks_without_on_screenshot_still_work(stub_sdk):
    class Old:
        refused = False

        async def on_live_url(self, url): ...

        async def on_step(self, label): ...

    stub_sdk["script"] = [obs_b64()]
    assert (await RealHClient(api_key="hk-test").run(spec(), Old())).status == "completed"


# ------------------------------------------------------------------ the store and the route


@pytest.fixture
def http():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def click(x=0.25, y=0.5, element="Valider"):
    return {"kind": "click", "label": f"Click {element}", "x": x, "y": y}


async def test_frames_keep_their_order_and_get_their_next_action():
    run = runner.ActionRun("act_a", "saeiv")
    await run.on_screenshot(PNG)
    await run.on_agent_action(click())
    await run.on_agent_action(click(0.9, 0.9))  # no new screenshot: ignored, never moved to a wrong frame
    await run.on_screenshot(PNG2)
    entry = runner.frames_of("act_a")
    assert entry["run"] == 1
    assert [f["index"] for f in entry["frames"]] == [0, 1]
    assert [f["png"] for f in entry["frames"]] == [PNG, PNG2]
    assert entry["frames"][0]["next_action"] == click(0.25, 0.5)
    assert entry["frames"][1]["next_action"] is None
    assert runner.latest_screenshot("act_a") == PNG2 and runner.latest_screenshot("nope") is None
    assert runner.frame_png("act_a", 0) == PNG and runner.frame_png("act_a", 0, run=2) is None
    assert runner.frame_png("act_a", 7) is None


async def test_only_the_last_12_frames_are_kept():
    run = runner.ActionRun("act_a", "saeiv")
    for n in range(15):
        await run.on_screenshot(PNG + bytes([n]))
    indexes = [f["index"] for f in runner.frames_of("act_a")["frames"]]
    assert indexes == list(range(3, 15))
    assert runner.frame_png("act_a", 2) is None and runner.frame_png("act_a", 14) == PNG + bytes([14])


async def test_oversize_and_empty_screenshots_are_dropped():
    run = runner.ActionRun("act_a", "saeiv")
    await run.on_screenshot(PNG)
    await run.on_screenshot(b"x" * (runner.MAX_FRAME_BYTES + 1))
    await run.on_screenshot(b"")
    assert len(runner.frames_of("act_a")["frames"]) == 1  # the previous one stays the latest
    await run.on_screenshot(b"x" * runner.MAX_FRAME_BYTES)  # exactly the limit is fine
    assert len(runner.frames_of("act_a")["frames"]) == 2


async def test_silent_run_after_reset_stores_nothing():
    run = runner.ActionRun("act_a", "saeiv")
    run.silent = True
    await run.on_screenshot(PNG)
    await run.on_agent_action(click())
    assert runner.frames == {}


async def test_a_new_run_replaces_the_frames_at_its_first_screenshot():
    first = runner.ActionRun("act_a", "saeiv")
    await first.on_screenshot(PNG)
    await first.on_screenshot(PNG)
    second = runner.ActionRun("act_a", "saeiv", relaunch=True)
    await second.on_agent_action(click())  # before its first frame: nothing to attach to
    assert runner.frames_of("act_a")["run"] == 1 and len(runner.frames_of("act_a")["frames"]) == 2
    await second.on_screenshot(PNG2)
    entry = runner.frames_of("act_a")
    assert entry["run"] == 2 and [f["index"] for f in entry["frames"]] == [0]
    assert entry["frames"][0]["next_action"] is None
    await first.on_agent_action(click())  # a stale run never writes into the new one
    assert entry["frames"][0]["next_action"] is None


async def test_demo_reset_clears_the_frames(http):
    await runner.ActionRun("act_a", "saeiv").on_screenshot(PNG)
    assert (await http.get("/api/actions/act_a/frames")).status_code == 200
    await bus.reset_state()
    assert runner.frames == {}
    for path in ("frames", "frames/0.png", "screenshot"):
        assert (await http.get(f"/api/actions/act_a/{path}")).status_code == 404


async def test_routes_serve_the_frames_the_screenshot_alias_and_404(http):
    for path in ("frames", "frames/0.png", "screenshot"):
        assert (await http.get(f"/api/actions/act_a/{path}")).status_code == 404
    run = runner.ActionRun("act_a", "saeiv")
    await run.on_screenshot(PNG)
    await run.on_agent_action(click(0.1, 0.2, "Régulation"))
    await run.on_screenshot(PNG2)

    body = (await http.get("/api/actions/act_a/frames")).json()
    assert body["action_id"] == "act_a" and body["run"] == 1
    first, last = body["frames"]
    assert first["url"] == "/api/actions/act_a/frames/0.png?run=1" and last["index"] == 1
    assert first["next_action"] == {"kind": "click", "label": "Click Régulation", "x": 0.1, "y": 0.2}
    assert last["next_action"] is None
    assert len(first["ts"]) == 8 and first["ts"][2] == ":"

    image = await http.get(first["url"])
    assert image.status_code == 200 and image.content == PNG
    assert image.headers["content-type"] == "image/png"
    assert image.headers["cache-control"] == "public, max-age=3600, immutable"
    assert (await http.get("/api/actions/act_a/frames/1.png")).content == PNG2  # run is optional
    assert (await http.get("/api/actions/act_a/frames/1.png?run=2")).status_code == 404
    assert (await http.get("/api/actions/act_a/frames/9.png?run=1")).status_code == 404
    assert (await http.get("/api/actions/act_b/frames/0.png")).status_code == 404

    alias = await http.get("/api/actions/act_a/screenshot?v=3")
    assert alias.status_code == 200 and alias.content == PNG2
    assert alias.headers["cache-control"] == "no-store"


class ShotClient(FakeHClient):
    """The fake client, plus one screenshot at the start of every session."""

    def __init__(self, *args, png=PNG, **kwargs):
        super().__init__(*args, **kwargs)
        self.png = png

    async def run(self, spec, hooks):
        await hooks.on_screenshot(self.png)
        return await super().run(spec, hooks)


async def test_the_screenshot_stays_after_the_action_ends_and_a_relaunch_replaces_it(world, http):
    from test_executeur_runner import auto_confirm, cmd, propose, wait_status

    auto_confirm()
    aid = "act_hold_1003"
    runner.set_client(ShotClient(world.effect, step_delay_s=0, fail_attempts=0))
    await propose(aid)
    await cmd("action.approve", action_id=aid)
    await wait_status(aid, "done")
    assert (await http.get(f"/api/actions/{aid}/screenshot")).content == PNG  # final state stays visible

    # a stopped / failed action relaunched: the old image stays until the first new one
    await runner.ActionRun(aid, "saeiv").updated("failed", verified=False)
    runner.set_client(ShotClient(world.effect, step_delay_s=0, fail_attempts=0, png=PNG2))
    await cmd("action.approve", action_id=aid)
    await wait_status(aid, "done")
    entry = runner.frames_of(aid)
    assert entry["run"] == 2 and [f["png"] for f in entry["frames"]] == [PNG2]


async def test_fake_client_sends_no_screenshot(world, http):
    from test_executeur_runner import auto_confirm, cmd, propose, wait_status

    auto_confirm()
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")
    assert (await http.get("/api/actions/act_hold_1003/screenshot")).status_code == 404
