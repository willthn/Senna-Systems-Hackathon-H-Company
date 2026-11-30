"""End-to-end through the bus with a fake H client and fake décor states (no network)."""

import asyncio

import pytest

from app import bus
from app.executeur import fallback, runner
from app.executeur.client import PAGE_ALREADY_OPEN, RunResult, split_start_url
from app.executeur.fake_client import FakeHClient
from app.executeur.settings import FAST_MODEL, FAST_REASONING_EFFORT, fast_agent
from conftest import demo_actions

ALL = demo_actions()


def as_sent(instruction: str) -> tuple[str | None, str]:
    """(start_url, instruction) the fast profile hands the client for a plan instruction."""
    return split_start_url(instruction)


async def propose(aid: str, **overrides) -> None:
    data = {**ALL[aid], **overrides}
    await bus.publish("action.proposed", data)


async def cmd(type_: str, **data) -> dict:
    return await bus.dispatch_command({"type": type_, "data": data})


def handled(out: dict) -> list:
    """Results of the handlers that took the command: W4's call handlers also listen on
    action.approve / action.stop and answer None for everything that is not a call action."""
    return [r for r in out["results"] if r is not None]


def status_of(aid: str) -> str:
    return next(a for a in bus.get_state().actions if a.id == aid).status


async def wait_status(aid: str, *wanted: str, timeout: float = 3.0) -> str:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if status_of(aid) in wanted:
            return status_of(aid)
        await asyncio.sleep(0.005)
    raise AssertionError(f"{aid} is {status_of(aid)}, wanted {wanted}")


def auto_confirm(approved: bool = True):
    @bus.on_event("action.confirmation_requested")
    async def _confirm(envelope):
        await cmd("action.confirm_click", action_id=envelope["data"]["action_id"], approved=approved)


async def test_happy_path_saeiv_hold(world):
    auto_confirm()
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")

    action = next(a for a in bus.get_state().actions if a.id == "act_hold_1003")
    assert action.verified is True and action.mode == "agent"
    assert action.live_url == "https://example.com/agent-view/act_hold_1003"
    assert world.statuses("act_hold_1003") == [
        "approved", "running", "running", "awaiting_confirmation", "running", "done"
    ]
    steps = [e["data"] for e in world.events if e["type"] == "action.step"]
    assert [s["n"] for s in steps] == list(range(1, len(steps) + 1))
    assert steps[-1]["label"] == "Click 'Valider'"
    confirm = next(e["data"] for e in world.events if e["type"] == "action.confirmation_requested")
    assert confirm["fields"]["Rame"] == "1003 - T204"


async def test_instruction_and_budget_reach_the_client(world):
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0))
    auto_confirm()
    await propose("act_main_courante_event")
    await cmd("action.approve", action_id="act_main_courante_event")
    await wait_status("act_main_courante_event", "done")
    (spec,) = seen
    # fast profile (default): the browser opens on the instruction's first address, which the
    # instruction no longer asks the agent to open
    start_url, instruction = as_sent(ALL["act_main_courante_event"]["instruction"])
    assert start_url.startswith("https://main-courante-production.up.railway.app/evenements/nouveau?agent=1&")
    assert (spec.start_url, spec.instruction) == (start_url, instruction)
    assert spec.instruction.startswith(PAGE_ALREADY_OPEN + " It opens the")
    assert "Go to https://" not in spec.instruction
    assert (spec.max_steps, spec.max_time_s) == (30, 150)
    assert spec.agent == fast_agent("main_courante", start_url)
    assert spec.agent["model"] == FAST_MODEL and spec.agent["reasoning_effort"] == FAST_REASONING_EFFORT
    assert spec.agent["environments"][0]["start_url"] == start_url


async def test_flash_profile_keeps_the_catalogue_agent_and_the_whole_instruction(world, fast_settings):
    fast_settings.h_profile = "flash"
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0))
    auto_confirm()
    await propose("act_main_courante_event")
    await cmd("action.approve", action_id="act_main_courante_event")
    await wait_status("act_main_courante_event", "done")
    (spec,) = seen
    assert spec.instruction == ALL["act_main_courante_event"]["instruction"]
    assert spec.start_url is None and spec.agent == "h/web-surfer-flash"
    assert (spec.max_steps, spec.max_time_s) == (30, 150)


def test_split_start_url_moves_only_the_leading_address():
    hold = ALL["act_hold_1003"]["instruction"]
    url, rest = split_start_url(hold)
    assert url.startswith("https://saeiv-production.up.railway.app/?agent=1&action=retenue&")
    assert rest.startswith(PAGE_ALREADY_OPEN + " It opens the")
    assert "Go to" not in rest and "request_confirmation" in rest
    # the two partial termini share one address (arret2/sens2): nothing is left to open
    url, rest = split_start_url(ALL["act_partial_terminus_t2"]["instruction"])
    assert "&arret=REP%20-%20R%C3%A9publique&" in url and "&arret2=NAT%20-%20Nation&" in url
    assert "(that is the whole address, without any final dot)" not in rest and "Go to" not in rest
    # a later address in the text stays for the agent to open itself (the hold retry's pre-filled one)
    from app.saeiv_agent import hold_retry

    url, rest = split_start_url(hold_retry(ALL["act_hold_1003"]["fields"]))
    assert url.endswith("/?agent=1") and "action=retenue" not in url
    assert rest.count("(that is the whole address, without any final dot)") == 1 and "action=retenue" in rest
    # no leading address: nothing changes
    plain = "Click 'Valider' once."
    assert split_start_url(plain) == (None, plain)
    assert split_start_url("Go to https://x/ (that is the whole address, without any final dot).") == (
        "https://x/", PAGE_ALREADY_OPEN
    )


async def test_all_four_software_actions_in_parallel_then_verified(world):
    auto_confirm()
    ids = ["act_hold_1003", "act_partial_terminus_t2", "act_passenger_message", "act_main_courante_event"]
    for aid in ids:
        await propose(aid)
    for aid in ids:
        await cmd("action.approve", action_id=aid)
    for aid in ids:
        await wait_status(aid, "done")
    assert all(a.verified is True for a in bus.get_state().actions if a.id in ids)
    # the terminus action asked for a confirmation before EACH Valider (two sides)
    confirms = [e["data"]["action_id"] for e in world.events if e["type"] == "action.confirmation_requested"]
    assert confirms.count("act_partial_terminus_t2") == 2


async def test_cap_limits_parallel_sessions(world, fast_settings):
    fast_settings.max_parallel = 2
    running = peak = 0

    class Slow(FakeHClient):
        async def run(self, spec, hooks):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            try:
                await asyncio.sleep(0.05)
                return await super().run(spec, hooks)
            finally:
                running -= 1

    runner.set_client(Slow(world.effect, step_delay_s=0))
    auto_confirm()
    ids = ["act_hold_1003", "act_partial_terminus_t2", "act_passenger_message"]
    for aid in ids:
        await propose(aid)
        await cmd("action.approve", action_id=aid)
    for aid in ids:
        await wait_status(aid, "done")
    assert peak == 2


async def test_agent_claims_success_but_decor_unchanged_is_not_verified(world, fast_settings):
    fast_settings.h_mode = "real"  # no fallback route is known in real mode

    class Liar:
        async def run(self, spec, hooks):
            await hooks.on_step("Click 'Valider'")
            return RunResult("completed", answer="Done, I held the tram.")

    runner.set_client(Liar())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    action = next(a for a in bus.get_state().actions if a.id == "act_hold_1003")
    assert action.verified is False
    # one retry: two sessions, step counter continuous across them, and each miss explained
    steps = [e["data"] for e in world.events if e["type"] == "action.step"]
    assert [s["n"] for s in steps] == [1, 2, 3, 4, 5]
    assert [s["label"] for s in steps] == [
        "Click 'Valider'",
        "Agent reported done, but the SAEIV shows no change.",
        "Click 'Valider'",
        "Agent reported done, but the SAEIV shows no change.",
        "Action failed: nothing verified in the SAEIV.",
    ]


async def test_retry_then_success_keeps_step_numbers_continuous(world):
    runner.set_client(FakeHClient(world.effect, step_delay_s=0, fail_attempts=1))
    auto_confirm()
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")
    action = next(a for a in bus.get_state().actions if a.id == "act_hold_1003")
    assert action.mode == "agent" and action.verified is True
    steps = [e["data"]["n"] for e in world.events if e["type"] == "action.step"]
    assert steps == list(range(1, len(steps) + 1)) and len(steps) > 7


async def test_retry_instruction_carries_the_no_duplicate_note(world):
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0, fail_attempts=1))
    auto_confirm()
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")
    assert [s.attempt for s in seen] == [1, 2]
    assert (seen[0].start_url, seen[0].instruction) == as_sent(ALL["act_hold_1003"]["instruction"])
    assert "Never create a duplicate" in seen[1].instruction
    # a wrong or partial result left by the first attempt is cleaned up with the software's own buttons
    assert "wrong or partial result" in seen[1].instruction
    assert "click 'Supprimer'" in seen[1].instruction
    assert "never touch any other row" in seen[1].instruction
    # SAEIV agent mode: the retry starts on the plain agent-mode page (existing-order check), then
    # opens the pre-filled 'Retenue à quai' dialog itself (nothing validated)
    from app.saeiv_agent import agent_url

    assert seen[1].start_url == agent_url()
    assert "/?agent=1&action=retenue&rame=" in seen[1].instruction


async def test_siv_second_attempt_opens_the_prefilled_address(world):
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0, fail_attempts=1))
    auto_confirm()
    await propose("act_passenger_message")
    await cmd("action.approve", action_id="act_passenger_message")
    await wait_status("act_passenger_message", "done")
    assert [s.attempt for s in seen] == [1, 2]
    assert (seen[0].start_url, seen[0].instruction) == as_sent(ALL["act_passenger_message"]["instruction"])
    # both attempts start on the pre-filled address (still computer use; the retry is rendered live,
    # so it carries the configured SIV_URL); attempt 2 checks the table first and carries the note
    from app.cerveau import plan

    assert seen[1].start_url == split_start_url(plan.render_retry_instruction("act_passenger_message", seen[1].fields))[0]
    assert "/?agent=1&ligne=T2&texte=" in seen[1].start_url and "&bornes=ligne:T2" in seen[1].start_url
    assert seen[1].instruction.startswith(PAGE_ALREADY_OPEN)
    assert "'Tableau des messages'" in seen[1].instruction
    assert "Never create a duplicate" in seen[1].instruction and "click 'Supprimer'" in seen[1].instruction


async def test_main_courante_second_attempt_opens_the_prefilled_address(world):
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0, fail_attempts=1))
    auto_confirm()
    await propose("act_main_courante_event")
    await cmd("action.approve", action_id="act_main_courante_event")
    await wait_status("act_main_courante_event", "done", timeout=8)
    assert [s.attempt for s in seen] == [1, 2]
    assert (seen[0].start_url, seen[0].instruction) == as_sent(ALL["act_main_courante_event"]["instruction"])
    # attempt 2: same pre-filled address (rendered live, configured MC_URL), finish an existing
    # partial event or create it once, then the note
    from app.cerveau import plan

    assert seen[1].start_url == split_start_url(plan.render_retry_instruction("act_main_courante_event", seen[1].fields))[0]
    assert "/evenements/nouveau?agent=1&categorie=" in seen[1].start_url
    assert "/evenements/nouveau?agent=1&categorie=" in seen[1].instruction  # the way back after the list
    assert "never create a second event" in seen[1].instruction
    assert "Never create a duplicate" in seen[1].instruction


async def test_two_failures_fall_back_to_the_decor_api(world):
    runner.set_client(FakeHClient(world.effect, step_delay_s=0, fail_attempts=2))
    auto_confirm()
    await propose("act_passenger_message")
    await cmd("action.approve", action_id="act_passenger_message")
    await wait_status("act_passenger_message", "done")
    action = next(a for a in bus.get_state().actions if a.id == "act_passenger_message")
    assert action.mode == "fallback" and action.live_url is None and action.verified is True
    assert world.states["siv"]["messages"][0]["actif"] == "Oui"


async def test_failure_without_fallback_route_ends_failed(world, fast_settings):
    fast_settings.h_mode = "real"
    assert fallback.get_fallback("saeiv", {"Rame": "1003 - T204"}) is None
    runner.set_client(FakeHClient(world.effect, step_delay_s=0, fail_attempts=5))
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    action = next(a for a in bus.get_state().actions if a.id == "act_hold_1003")
    assert action.verified is False and action.mode == "agent"


async def test_client_exception_counts_as_a_failed_attempt(world, fast_settings):
    fast_settings.h_mode = "real"

    class Boom:
        async def run(self, spec, hooks):
            raise RuntimeError("HAI_API_KEY is not set")

    runner.set_client(Boom())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")


async def test_watchdog_cancels_a_session_that_exceeds_the_budget(world, fast_settings):
    fast_settings.h_mode = "real"
    fast_settings.retries = 0
    fast_settings.watchdog_grace_s = 0
    from app.executeur.settings import Budget

    fast_settings.budgets["saeiv"] = Budget(15, 0.05, 0.1)

    class Hang:
        async def run(self, spec, hooks):
            await asyncio.sleep(30)

    runner.set_client(Hang())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")


async def test_refused_confirmation_stops_and_never_touches_the_decor(world):
    auto_confirm(approved=False)
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    assert [o["id"] for o in world.states["saeiv"]["ordres"]] == ["o1"]
    action = next(a for a in bus.get_state().actions if a.id == "act_hold_1003")
    assert action.verified is None


async def test_confirmation_timeout_is_treated_as_refused(world):
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")  # nobody clicks
    await wait_status("act_hold_1003", "awaiting_confirmation")
    await wait_status("act_hold_1003", "stopped", timeout=2)
    assert [o["id"] for o in world.states["saeiv"]["ordres"]] == ["o1"]


async def test_action_stop_cancels_the_session(world, fast_settings):
    fast_settings.fake_step_delay_s = 0
    runner.set_client(FakeHClient(world.effect, step_delay_s=0.05))
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "running")
    result = await cmd("action.stop", action_id="act_hold_1003")
    assert handled(result) == [{"stopping": "act_hold_1003"}]
    await wait_status("act_hold_1003", "stopped")
    assert [o["id"] for o in world.states["saeiv"]["ordres"]] == ["o1"]
    # a second stop has nothing to do
    again = await cmd("action.stop", action_id="act_hold_1003")
    assert handled(again)[0]["ignored"]


async def test_stop_while_awaiting_confirmation(world):
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "awaiting_confirmation")
    await cmd("action.stop", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    assert runner._pending == {}


async def test_reject_a_proposed_action(world):
    await propose("act_hold_1003")
    await cmd("action.reject", action_id="act_hold_1003")
    assert status_of("act_hold_1003") == "rejected"
    # approving afterwards does nothing
    out = await cmd("action.approve", action_id="act_hold_1003")
    assert "ignored" in out["results"][0] and status_of("act_hold_1003") == "rejected"


async def test_call_target_and_unknown_actions_are_left_to_w4(world):
    # a call-target action W4 does not own (W4 only claims act_call_supervisor): nobody runs it
    await propose("act_call_supervisor", id="act_call_other")
    out = await cmd("action.approve", action_id="act_call_other")
    assert "ignored" in handled(out)[0]
    assert status_of("act_call_other") == "proposed"
    out = await cmd("action.approve", action_id="nope")
    assert handled(out)[0] == {"ignored": "unknown action"}
    out = await cmd("action.confirm_click", action_id="act_hold_1003", approved=True)
    assert "ignored" in handled(out)[0]


async def test_double_approve_starts_one_session(world):
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec.attempt)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0))
    auto_confirm()
    await propose("act_hold_1003")
    await asyncio.gather(
        cmd("action.approve", action_id="act_hold_1003"),
        cmd("action.approve", action_id="act_hold_1003"),
    )
    await wait_status("act_hold_1003", "done")
    assert seen == [1]


async def test_edited_fields_are_what_gets_verified_and_executed(world):
    """action.edit re-publishes the action (W2): the executor reads the state at approval."""
    auto_confirm()
    edited = {**ALL["act_hold_1003"]["fields"], "Durée (mn)": "15"}
    await propose("act_hold_1003", fields=edited)
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")
    confirm = next(e["data"] for e in world.events if e["type"] == "action.confirmation_requested")
    assert confirm["fields"]["Durée (mn)"] == "15"


async def test_cancel_pass_order_after_block_is_verified_in_saeiv(world):
    auto_confirm()
    await propose("act_cancel_pass_1015")
    await cmd("action.approve", action_id="act_cancel_pass_1015")
    await wait_status("act_cancel_pass_1015", "done")
    assert world.states["saeiv"]["ordres"] == []


async def test_demo_reset_stops_silently(world):
    runner.set_client(FakeHClient(world.effect, step_delay_s=0.05))
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "running")
    world.events.clear()
    await bus.reset_state()
    await asyncio.sleep(0.2)
    assert runner._tasks == {}
    assert not [e for e in world.events if e["type"].startswith("action.")]


async def test_hold_and_cancel_run_together_without_clobbering_each_other(world):
    """Regression: the fake hold used to take order id o1 (the franchissement's id)."""
    auto_confirm()
    for aid in ("act_hold_1003", "act_cancel_pass_1015"):
        await propose(aid)
        await cmd("action.approve", action_id=aid)
    await wait_status("act_hold_1003", "done")
    await wait_status("act_cancel_pass_1015", "done")
    ids = [o["id"] for o in world.states["saeiv"]["ordres"]]
    assert len(ids) == 1 and ids[0].startswith("fake-h")  # o1 cancelled, the hold stays


# ------------------------------------------------------------------ why it stopped, relaunch


def steps_of(aid: str) -> list[str]:
    return next(a for a in bus.get_state().actions if a.id == aid).steps


async def test_confirmation_timeout_says_why_in_the_steps(world, fast_settings):
    fast_settings.confirm_timeout_s = 0.05
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")  # nobody clicks
    await wait_status("act_hold_1003", "stopped")
    assert steps_of("act_hold_1003")[-1] == (
        "No answer in 0.05 s: final click refused, agent stopped."
    )


def test_timeout_label_uses_minutes_for_the_real_value():
    assert runner._duration(60) == "1 min"
    assert runner._duration(120) == "2 min"
    assert runner._duration(90) == "90 s"


async def test_refused_confirmation_says_why_in_the_steps(world):
    auto_confirm(approved=False)
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    assert steps_of("act_hold_1003")[-1] == "Final click refused by the regulator."


async def test_approve_relaunches_a_timed_out_action_as_a_fresh_run(world, fast_settings):
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0))
    fast_settings.confirm_timeout_s = 0.05
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")  # nobody clicks: times out
    await wait_status("act_hold_1003", "stopped")
    assert steps_of("act_hold_1003")

    fast_settings.confirm_timeout_s = 0.5
    auto_confirm()
    world.events.clear()
    out = await cmd("action.approve", action_id="act_hold_1003")
    assert handled(out) == [{"relaunched": "act_hold_1003"}]
    # the card is reset first (same shape as after action.edit), then a normal run
    reset = next(e["data"] for e in world.events if e["type"] == "action.proposed")
    assert reset["id"] == "act_hold_1003"
    assert (reset["steps"], reset["live_url"], reset["verified"]) == ([], None, None)
    await wait_status("act_hold_1003", "done")
    action = next(a for a in bus.get_state().actions if a.id == "act_hold_1003")
    assert action.verified is True and action.mode == "agent"
    assert action.live_url == "https://example.com/agent-view/act_hold_1003"
    assert world.statuses("act_hold_1003")[0] == "approved"
    # steps restart at 1 and only hold the new run
    ns = [e["data"]["n"] for e in world.events if e["type"] == "action.step"]
    assert ns == list(range(1, len(ns) + 1))
    assert action.steps[-1] == "Click 'Valider'"
    assert not any("No answer" in s for s in action.steps)
    # the relaunch starts from the retry instruction (clean page, no duplicate)
    assert [s.attempt for s in seen] == [1, 2]
    assert "Never create a duplicate" in seen[1].instruction
    assert "/?agent=1&action=retenue&rame=" in seen[1].instruction


async def test_approve_relaunches_a_failed_action(world, fast_settings):
    fast_settings.h_mode = "real"  # no fallback: two failed attempts end "failed"
    runner.set_client(FakeHClient(world.effect, step_delay_s=0, fail_attempts=2))
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")

    auto_confirm()
    out = await cmd("action.approve", action_id="act_hold_1003")  # attempt 3: succeeds
    assert handled(out) == [{"relaunched": "act_hold_1003"}]
    await wait_status("act_hold_1003", "done")
    action = next(a for a in bus.get_state().actions if a.id == "act_hold_1003")
    assert action.verified is True


async def test_relaunch_goes_through_the_parallel_cap(world, fast_settings):
    fast_settings.max_parallel = 1
    auto_confirm(approved=False)
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "stopped")

    block = asyncio.Event()

    class Blocking(FakeHClient):
        async def run(self, spec, hooks):
            if spec.action_id == "act_cancel_pass_1015":
                await block.wait()
            return await super().run(spec, hooks)

    runner.set_client(Blocking(world.effect, step_delay_s=0))
    await propose("act_cancel_pass_1015")
    await cmd("action.approve", action_id="act_cancel_pass_1015")
    await wait_status("act_cancel_pass_1015", "running")
    await cmd("action.approve", action_id="act_hold_1003")
    await asyncio.sleep(0.05)
    assert status_of("act_hold_1003") == "approved"  # waiting for the only slot
    block.set()
    await wait_status("act_cancel_pass_1015", "stopped", "done")


async def test_rejected_and_done_actions_are_not_relaunched(world):
    auto_confirm()
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")
    out = await cmd("action.approve", action_id="act_hold_1003")
    assert handled(out) == [{"ignored": "action is done"}]

    await propose("act_cancel_pass_1015")
    await cmd("action.reject", action_id="act_cancel_pass_1015")
    out = await cmd("action.approve", action_id="act_cancel_pass_1015")
    assert handled(out) == [{"ignored": "action is rejected"}]


async def test_double_approve_on_a_stopped_action_relaunches_once(world):
    auto_confirm(approved=False)
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    seen = []

    class Spy(FakeHClient):
        async def run(self, spec, hooks):
            seen.append(spec.attempt)
            return await super().run(spec, hooks)

    runner.set_client(Spy(world.effect, step_delay_s=0))
    outs = await asyncio.gather(
        cmd("action.approve", action_id="act_hold_1003"),
        cmd("action.approve", action_id="act_hold_1003"),
    )
    assert sorted(next(iter(handled(o)[0])) for o in outs) == ["ignored", "relaunched"]
    await wait_status("act_hold_1003", "stopped")  # refused again
    assert seen == [2]


# ------------------------------------------------------------------ why an action failed (card steps)


def labels_of(aid: str) -> list[str]:
    return next(a for a in bus.get_state().actions if a.id == aid).steps


class HttpError(Exception):
    """Shaped like the SDK's ApiError (status_code, body)."""

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


async def test_invalid_h_key_is_explained_on_the_card(world, fast_settings):
    fast_settings.h_mode = "real"

    class Forbidden:
        async def run(self, spec, hooks):
            raise HttpError("status_code: 403, body: {'detail': 'Invalid API key'}", 403)

    runner.set_client(Forbidden())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    assert labels_of("act_hold_1003") == [
        "Agent could not start: H refused the request (403). Check the H API key.",
        "Agent could not start: H refused the request (403). Check the H API key.",
        "Action failed: nothing verified in the SAEIV.",
    ]


async def test_unreachable_h_is_explained_on_the_card(world, fast_settings):
    import httpx

    fast_settings.h_mode = "real"
    fast_settings.retries = 0

    class Offline:
        async def run(self, spec, hooks):
            raise httpx.ConnectError("All connection attempts failed")

    runner.set_client(Offline())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    assert labels_of("act_hold_1003") == [
        "Agent could not start: H is unreachable.",
        "Action failed: nothing verified in the SAEIV.",
    ]


async def test_missing_h_key_is_explained_on_the_card(world, fast_settings):
    fast_settings.h_mode = "real"
    fast_settings.retries = 0

    class NoKey:
        async def run(self, spec, hooks):
            raise RuntimeError("HAI_API_KEY is not set (H_MODE=real needs it)")

    runner.set_client(NoKey())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    assert labels_of("act_hold_1003")[0] == "Agent could not start: the H API key is not set."


async def test_agent_that_gives_up_says_after_how_many_steps(world, fast_settings):
    fast_settings.h_mode = "real"  # no fallback route for the SAEIV
    runner.set_client(FakeHClient(world.effect, step_delay_s=0, fail_attempts=5))
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    labels = labels_of("act_hold_1003")
    # the fake agent walks 6 steps then gives up, twice; the card says so each time
    assert labels.count("Agent gave up after 6 steps.") == 2
    assert labels[-1] == "Action failed: nothing verified in the SAEIV."
    assert labels.index("Agent gave up after 6 steps.") == 6


async def test_watchdog_timeout_is_explained_on_the_card(world, fast_settings):
    fast_settings.h_mode = "real"
    fast_settings.retries = 0
    fast_settings.watchdog_grace_s = 0
    from app.executeur.settings import Budget

    fast_settings.budgets["saeiv"] = Budget(15, 0.05, 0.1)

    class Hang:
        async def run(self, spec, hooks):
            await asyncio.sleep(30)

    runner.set_client(Hang())
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    assert labels_of("act_hold_1003")[0] == "Agent ran out of its time budget (0.05 s)."


async def test_fallback_is_announced_on_the_card(world):
    runner.set_client(FakeHClient(world.effect, step_delay_s=0, fail_attempts=2))
    auto_confirm()
    await propose("act_passenger_message")
    await cmd("action.approve", action_id="act_passenger_message")
    await wait_status("act_passenger_message", "done")
    labels = labels_of("act_passenger_message")
    assert labels[-1] == "Agent failed twice: Senna applies the change through the SIV's own API."
    assert labels.count("Agent gave up after 6 steps.") == 2


async def test_successful_run_adds_no_explanation_step(world):
    auto_confirm()
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")
    assert not any(l.startswith(("Agent ", "Action failed")) for l in labels_of("act_hold_1003"))


def test_explain_client_error_covers_the_demo_failures():
    from hai_agents.errors import ForbiddenError

    from app.executeur.client import explain_client_error as explain

    assert explain(ForbiddenError(body={"detail": "Invalid API key"})) == (
        "Agent could not start: H refused the request (403). Check the H API key."
    )
    assert explain(HttpError("unauthorized", 401)).endswith("(401). Check the H API key.")
    assert explain(HttpError("bad gateway", 502)) == "Agent could not start: H answered with an error (502)."
    assert explain(HttpError("no such agent", 404)) == "Agent could not start: H rejected the request (404)."
    assert explain(ConnectionRefusedError(111, "Connection refused")) == "Agent could not start: H is unreachable."
    assert explain(OSError("[Errno 8] nodename nor servname provided")) == "Agent could not start: H is unreachable."
    assert explain(RuntimeError("hai-agents is not installed (cd back && uv add hai-agents)")) == (
        "Agent could not start: the H SDK is not installed."
    )
    weird = explain(ValueError("something odd https://agp.eu.hcompany.ai/x"))
    assert weird == "Agent failed: H client error (ValueError)." and "http" not in weird


# ---- AUTO_CONFIRM_TARGETS: low-risk tools (siv, main_courante) answer 'confirmed' by themselves

AUTO_STEP = "Senna checked the form and sent it"


async def test_siv_and_main_courante_are_auto_confirmed_without_a_card(world):
    # nobody clicks: the default AUTO_CONFIRM_TARGETS (siv,main_courante) validates for them
    for aid in ("act_passenger_message", "act_main_courante_event"):
        await propose(aid)
        await cmd("action.approve", action_id=aid)
    for aid in ("act_passenger_message", "act_main_courante_event"):
        await wait_status(aid, "done")
        assert AUTO_STEP in steps_of(aid)
        assert "Request confirmation" not in steps_of(aid)
        assert "awaiting_confirmation" not in world.statuses(aid)
        assert world.statuses(aid)[-2:] == ["running", "done"]
        action = next(a for a in bus.get_state().actions if a.id == aid)
        assert action.verified is True
    assert not [e for e in world.events if e["type"] == "action.confirmation_requested"]
    assert runner._pending == {}


async def test_saeiv_still_asks_when_siv_and_main_courante_are_auto_confirmed(world):
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "awaiting_confirmation")
    assert [e for e in world.events if e["type"] == "action.confirmation_requested"]
    assert AUTO_STEP not in steps_of("act_hold_1003")
    await cmd("action.confirm_click", action_id="act_hold_1003", approved=True)
    await wait_status("act_hold_1003", "done")


async def test_empty_auto_confirm_targets_asks_for_everything(world, fast_settings):
    fast_settings.auto_confirm_targets = frozenset()
    await propose("act_passenger_message")
    await cmd("action.approve", action_id="act_passenger_message")
    await wait_status("act_passenger_message", "awaiting_confirmation")
    assert [e for e in world.events if e["type"] == "action.confirmation_requested"]
    await cmd("action.confirm_click", action_id="act_passenger_message", approved=True)
    await wait_status("act_passenger_message", "done")
    assert AUTO_STEP not in steps_of("act_passenger_message")


async def test_auto_confirm_targets_are_configurable(world, fast_settings):
    fast_settings.auto_confirm_targets = frozenset({"saeiv"})
    await propose("act_hold_1003")
    await cmd("action.approve", action_id="act_hold_1003")
    await wait_status("act_hold_1003", "done")
    assert AUTO_STEP in steps_of("act_hold_1003")


def test_auto_confirm_targets_env_parsing(monkeypatch):
    from app.executeur.settings import Settings

    monkeypatch.delenv("AUTO_CONFIRM_TARGETS", raising=False)
    assert Settings().auto_confirm_targets == {"siv", "main_courante"}
    monkeypatch.setenv("AUTO_CONFIRM_TARGETS", "")
    assert Settings().auto_confirm_targets == frozenset()
    monkeypatch.setenv("AUTO_CONFIRM_TARGETS", " siv , saeiv ")
    assert Settings().auto_confirm_targets == {"siv", "saeiv"}
