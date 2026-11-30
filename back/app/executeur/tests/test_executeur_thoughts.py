"""action.thought: the agent's reasoning, from the H policy events to Action.thoughts."""

import json

from app import bus
from app.contract import Action
from app.executeur import runner
from app.executeur.client import RunResult, RunSpec
from app.executeur.fake_client import FakeHClient
from app.executeur.hai_client import RealHClient, agent_thoughts, is_policy_event
from app.executeur.thoughts import MAX_THOUGHT_CHARS, clean_thought, thoughts_of
from conftest import demo_actions
from test_executeur_hai_client import policy, stub_sdk  # noqa: F401  (stub SDK fixture)
from test_executeur_runner import auto_confirm, cmd, propose, wait_status

CONFIRMATION_JSON = '{"summary": "Hold tram 1003", "fields": {"Rame": "1003 - T204", "Durée (mn)": "10"}}'


def thought_events(world, action_id: str | None = None) -> list[dict]:
    return [
        e["data"] for e in world.events
        if e["type"] == "action.thought" and (action_id is None or e["data"]["action_id"] == action_id)
    ]


def thoughts_of_action(action_id: str) -> list:
    return next(a for a in bus.get_state().actions if a.id == action_id).thoughts


def policy_with(reasoning=None, content=None, *reqs):
    event = policy(*reqs)
    if reasoning is not None:
        event["data"]["reasoning_content"] = reasoning
    if content is not None:
        event["data"]["content"] = content
    return event


# ------------------------------------------------------------------ cleaning


def test_markdown_noise_is_stripped_and_whitespace_collapsed():
    raw = (
        "**The form is pre-filled.**\n\n"
        "## Summary\n"
        "- The `Résumé` line reads *PRÊT À VALIDER · Rame 1003 - T204*.\n"
        "- No changes needed.\n"
        "> Let me   confirm the details before clicking [Valider](http://x/y)."
    )
    assert clean_thought(raw) == (
        "The form is pre-filled. Summary The Résumé line reads PRÊT À VALIDER · Rame 1003 - T204. "
        "No changes needed. Let me confirm the details before clicking Valider."
    )


def test_tool_call_syntax_is_dropped():
    raw = (
        "I will click now. <tool_call>{\"name\": \"click\", \"arguments\": {\"element\": \"Valider\"}}</tool_call>"
        " click(x=12, y=30) Then I wait. ```json\n{\"a\": 1}\n``` Done."
    )
    assert clean_thought(raw) == "I will click now. Then I wait. Done."
    assert clean_thought("Waiting (pre-filled form) for the page.") == "Waiting (pre-filled form) for the page."
    assert clean_thought("snake_case_word stays") == "snake_case_word stays"
    # an unclosed tool call eats the rest, like a cut-short JSON
    assert clean_thought("Before. <tool_call>{\"name\": \"cli") == "Before."


def test_the_raw_confirmation_payload_never_goes_through():
    raw = (
        f"The form is right. request_confirmation(summary=\"Hold tram 1003\", fields={CONFIRMATION_JSON}) "
        f"{CONFIRMATION_JSON} Then I click. {{\"summary\": \"cut short"
    )
    text = clean_thought(raw)
    assert text == "The form is right. Then I click."
    assert "{" not in text and "request_confirmation" not in text and "Rame" not in text


def test_content_may_be_a_list_of_parts_and_empty_values_give_nothing():
    assert clean_thought([{"type": "text", "text": "Hello **there**"}, "again"]) == "Hello there again"
    for empty in (None, "", "   \n ", "**", "```json\n{}\n```", [], {}):
        assert clean_thought(empty) == ""


def test_long_text_is_cut_at_a_word_with_an_ellipsis_under_the_cap():
    text = clean_thought("word " * 400)
    assert len(text) <= MAX_THOUGHT_CHARS and text.endswith("…")
    assert not text[:-1].endswith(" ") and "wor…" not in text  # cut between words
    short = "Short sentence."
    assert clean_thought(short) == short
    assert clean_thought(text) == text  # idempotent


def test_thoughts_of_returns_thinking_then_saying_without_empties_or_twins():
    assert thoughts_of("Reasoning.", "Saying.") == [("thinking", "Reasoning."), ("saying", "Saying.")]
    assert thoughts_of("Reasoning.", None) == [("thinking", "Reasoning.")]
    assert thoughts_of(None, "Saying.") == [("saying", "Saying.")]
    assert thoughts_of("Same.", "**Same.**") == [("thinking", "Same.")]
    assert thoughts_of("", "```x```") == []


# ------------------------------------------------------------------ extraction from H events


def test_agent_thoughts_reads_policy_events_only():
    event = policy_with("The form is pre-filled. **No changes needed.**", "Confirming now.",
                        {"tool_name": "click", "args": {"element": "Valider"}})
    assert is_policy_event(event)
    assert agent_thoughts(event) == [
        ("thinking", "The form is pre-filled. No changes needed."),
        ("saying", "Confirming now."),
    ]
    assert agent_thoughts({"type": "AgentEvent", "data": {"kind": "observation_event"}}) == []
    assert agent_thoughts({"type": "RequestStartEvent", "data": {"reasoning_content": "x"}}) == []
    assert agent_thoughts(policy({"tool_name": "click", "args": {}})) == []  # nothing written
    assert not is_policy_event({"type": "LiveViewUrlEvent", "data": {}})


class Hooks:
    refused = False

    def __init__(self):
        self.thoughts, self.steps = [], []

    async def on_live_url(self, url): ...

    async def on_step(self, label):
        self.steps.append(label)

    async def on_thought(self, index, kind, text):
        self.thoughts.append((index, kind, text))


def spec() -> RunSpec:
    return RunSpec("act_x", "saeiv", "do it", {}, "h/web-surfer-flash", 15, 90)


async def test_real_client_numbers_the_policy_steps_and_skips_quiet_ones(stub_sdk):
    stub_sdk["script"] = [
        policy_with("First look at the page.", None, {"tool_name": "click", "args": {"element": "A"}}),
        {"type": "AgentEvent", "data": {"kind": "observation_event"}},  # not a decision
        policy({"tool_name": "click", "args": {"element": "B"}}),  # a decision, nothing written
        policy_with("Reading the banner.", "All done.", {"tool_name": "click", "args": {"element": "C"}}),
    ]
    hooks = Hooks()
    result = await RealHClient(api_key="hk-test").run(spec(), hooks)
    assert result.status == "completed"
    assert hooks.thoughts == [
        (0, "thinking", "First look at the page."),
        (2, "thinking", "Reading the banner."),
        (2, "saying", "All done."),
    ]
    assert len(hooks.steps) == 3  # the steps are unchanged


async def test_real_client_works_with_hooks_that_do_not_know_thoughts(stub_sdk):
    class OldHooks:
        refused = False

        async def on_live_url(self, url): ...

        async def on_step(self, label): ...

    stub_sdk["script"] = [policy_with("Thinking.", "Saying.", {"tool_name": "click", "args": {"element": "A"}})]
    assert (await RealHClient(api_key="hk-test").run(spec(), OldHooks())).status == "completed"


async def test_a_crashing_thought_hook_does_not_break_the_run(stub_sdk):
    class Boom(Hooks):
        async def on_thought(self, index, kind, text):
            raise RuntimeError("boom")

    stub_sdk["script"] = [policy_with("Thinking.", None, {"tool_name": "click", "args": {"element": "A"}})]
    hooks = Boom()
    assert (await RealHClient(api_key="hk-test").run(spec(), hooks)).status == "completed"
    assert hooks.steps == ["Click A"]


# ------------------------------------------------------------------ the runner publishes and folds them


async def test_the_runner_publishes_cleaned_thoughts_in_order_and_drops_empties_and_duplicates(world, fast_settings):
    class Scripted:
        async def run(self, spec, hooks):
            await hooks.on_live_url("https://example.com/agent-view/x")
            await hooks.on_thought(0, "thinking", "**Reading** the form.")
            await hooks.on_thought(0, "saying", "")  # empty: dropped
            await hooks.on_thought(0, "saying", f"Calling {CONFIRMATION_JSON}")  # raw JSON never through
            await hooks.on_thought(1, "thinking", "Reading the form.")  # duplicate once cleaned: dropped
            await hooks.on_thought(1, "saying", "Clicking now.")
            return RunResult("failed", error="stub")

    fast_settings.h_mode = "real"  # no décor-API fallback for a hold: the run ends failed
    runner.set_client(Scripted())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    got = [(t["index"], t["kind"], t["text"]) for t in thought_events(world, "act_hold_1003")]
    # two attempts (one retry): the retry's duplicates are dropped as well, and its indexes continue
    assert got == [
        (0, "thinking", "Reading the form."),
        (0, "saying", "Calling"),
        (1, "saying", "Clicking now."),
    ]
    folded = [(t.index, t.kind, t.text) for t in thoughts_of_action("act_hold_1003")]
    assert folded == got  # state.full carries the story


async def test_indexes_continue_across_the_retry_of_a_run(world, fast_settings):
    class TwoSessions:
        def __init__(self):
            self.calls = 0

        async def run(self, spec, hooks):
            self.calls += 1
            await hooks.on_thought(0, "thinking", f"Session {self.calls}, first decision.")
            await hooks.on_thought(1, "thinking", f"Session {self.calls}, second decision.")
            return RunResult("failed", error="stub")

    fast_settings.h_mode = "real"
    client = TwoSessions()
    runner.set_client(client)
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    assert client.calls == 2
    assert [t["index"] for t in thought_events(world, "act_hold_1003")] == [0, 1, 2, 3]


async def test_a_relaunch_resets_the_story_like_the_steps(world):
    auto_confirm(approved=False)  # the regulator refuses the final click: stopped
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    first = thoughts_of_action("act_hold_1003")
    assert first and first[0].index == 0
    assert action_steps("act_hold_1003")

    seen_empty = []

    @bus.on_event("action.proposed")
    async def _relaunch_card(envelope):  # the clean card the cockpit receives on Retry
        if envelope["data"]["id"] == "act_hold_1003":
            seen_empty.append((envelope["data"]["steps"], envelope["data"]["thoughts"]))

    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    assert seen_empty == [([], [])]  # steps and thoughts reset together
    second = thoughts_of_action("act_hold_1003")
    assert second[0].index == 0  # a relaunch starts again at 0 ...
    assert [t.text for t in second] == [t.text for t in first]  # ... and is not polluted by the first run


def action_steps(action_id: str) -> list[str]:
    return next(a for a in bus.get_state().actions if a.id == action_id).steps


async def test_silent_run_after_a_reset_publishes_no_thought(world):
    run = runner.ActionRun("act_hold_1003", "saeiv")
    run.silent = True
    await run.on_thought(0, "thinking", "Nobody listens.")
    assert thought_events(world) == []


# ------------------------------------------------------------------ the reducer


async def test_reducer_appends_and_keeps_the_last_30():
    await bus.publish("action.proposed", demo_actions()["act_hold_1003"])
    for i in range(35):
        await bus.publish(
            "action.thought",
            {"action_id": "act_hold_1003", "index": i, "kind": "thinking" if i % 2 == 0 else "saying", "text": f"t{i}"},
        )
    thoughts = thoughts_of_action("act_hold_1003")
    assert len(thoughts) == 30
    assert [t.index for t in thoughts] == list(range(5, 35))  # the oldest five are gone
    assert thoughts[0].kind == "saying" and thoughts[-1].text == "t34"


async def test_reducer_ignores_an_unknown_action_and_state_full_carries_the_thoughts():
    await bus.publish("action.thought", {"action_id": "ghost", "index": 0, "kind": "saying", "text": "hi"})
    assert bus.get_state().actions == []
    await bus.publish("action.proposed", demo_actions()["act_hold_1003"])
    await bus.publish("action.thought", {"action_id": "act_hold_1003", "index": 0, "kind": "thinking", "text": "hi"})
    dumped = bus.get_state().model_dump(mode="json")
    assert dumped["actions"][0]["thoughts"] == [{"index": 0, "kind": "thinking", "text": "hi"}]
    json.dumps(dumped)  # what a cockpit that reloads gets in state.full
    assert Action.model_validate(demo_actions()["act_hold_1003"]).thoughts == []  # optional: old payloads stay valid


async def test_action_proposed_replaces_the_thoughts():
    await bus.publish("action.proposed", demo_actions()["act_hold_1003"])
    await bus.publish("action.thought", {"action_id": "act_hold_1003", "index": 0, "kind": "saying", "text": "hi"})
    await bus.publish("action.proposed", demo_actions()["act_hold_1003"])
    assert thoughts_of_action("act_hold_1003") == []


async def test_contract_rejects_a_bad_kind():
    import pytest
    from pydantic import ValidationError

    await bus.publish("action.proposed", demo_actions()["act_hold_1003"])
    with pytest.raises(ValidationError):
        await bus.publish("action.thought", {"action_id": "act_hold_1003", "index": 0, "kind": "shouting", "text": "x"})


# ------------------------------------------------------------------ the fake H client


async def test_fake_client_sends_two_to_three_plausible_thoughts_per_run(world):
    auto_confirm()
    for aid in ("act_hold_1003", "act_partial_terminus_t2", "act_passenger_message", "act_main_courante_event"):
        await propose(aid)
        await cmd("action.approve", action_id=aid)
    for aid in ("act_hold_1003", "act_partial_terminus_t2", "act_passenger_message", "act_main_courante_event"):
        await wait_status(aid, "done")
        got = thought_events(world, aid)
        assert 2 <= len(got) <= 3, (aid, got)
        assert {t["kind"] for t in got} == {"thinking", "saying"}
        assert got[0]["kind"] == "thinking" and "pre-filled" in got[0]["text"]
        assert got[-1]["kind"] == "thinking" and "done" in got[-1]["text"]  # reads the success banner
        assert [t["index"] for t in got] == sorted(t["index"] for t in got)
        for t in got:
            assert t["text"] == clean_thought(t["text"]) and len(t["text"]) <= MAX_THOUGHT_CHARS
    hold = thought_events(world, "act_hold_1003")
    assert "1003 - T204" in hold[0]["text"] and "Valider" in hold[0]["text"]
    assert "ORDRE CRÉÉ" in hold[-1]["text"]
    # thoughts arrive between the steps, before the confirmation and after the click
    kinds = [e["type"] for e in world.events if e.get("data", {}).get("action_id") == "act_hold_1003"]
    assert kinds.index("action.thought") < kinds.index("action.confirmation_requested")
    assert kinds[-3:].count("action.thought") >= 1
