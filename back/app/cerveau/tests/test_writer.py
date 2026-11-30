"""What Claude writes: ok / timeout / invalid JSON / no key — the brain never trusts the model."""

import asyncio

import pytest

from app.cerveau import llm, plan, settings, writer
from conftest import tool_use

SUMMARY = "Tram 1022 lost traction between République and Drapeau with about 80 passengers, no injuries."


async def test_no_api_key_means_no_call():
    with pytest.raises(llm.LLMError):
        await llm.call_tool(
            system="s", user="u", tool_name="t", description="d", schema={}, timeout_s=1
        )
    assert await writer.write_summary(None, "", None) is None
    assert await writer.write_reasons(plan.build_actions(None), "") == {}


async def test_summary_ok(fake_claude):
    client = fake_claude(lambda kw: tool_use("submit_summary", {"summary": SUMMARY}))
    assert await writer.write_summary({"title": "x"}, "Driver: hi", {"heure": "18:42:01"}) == SUMMARY
    call = client.calls[0]
    assert call["tool_choice"] == {"type": "tool", "name": "submit_summary"}
    assert call["model"] == settings.DEFAULT_MODEL
    assert "Driver: hi" in call["messages"][0]["content"]


async def test_model_is_configurable(fake_claude, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-test-model")
    client = fake_claude(lambda kw: tool_use("submit_summary", {"summary": SUMMARY}))
    await writer.write_summary(None, "", None)
    assert client.calls[0]["model"] == "claude-test-model"


@pytest.mark.parametrize(
    "response",
    [
        {"summary": ""},
        {"summary": "too short"},
        {"summary": "x" * 700},
        {"summary": 42},
        {"nothing": "here"},
    ],
)
async def test_summary_invalid_output_is_dropped(fake_claude, response):
    fake_claude(lambda kw: tool_use("submit_summary", response))
    assert await writer.write_summary(None, "", None) is None


async def test_summary_no_tool_call(fake_claude):
    from types import SimpleNamespace

    fake_claude(lambda kw: SimpleNamespace(content=[SimpleNamespace(type="text", text="{}")]))
    assert await writer.write_summary(None, "", None) is None


async def test_summary_wrong_tool_name(fake_claude):
    fake_claude(lambda kw: tool_use("other_tool", {"summary": SUMMARY}))
    assert await writer.write_summary(None, "", None) is None


async def test_api_error_is_swallowed(fake_claude):
    def boom(kw):
        raise RuntimeError("529 overloaded")

    fake_claude(boom)
    assert await writer.write_summary(None, "", None) is None
    assert await writer.write_reasons(plan.build_actions(None), "") == {}


async def test_timeout(fake_claude, monkeypatch):
    monkeypatch.setenv("BRAIN_TIMEOUT_S", "0.05")

    async def slow(kw):
        await asyncio.sleep(5)

    fake_claude(slow)
    assert await writer.write_summary(None, "", None) is None


async def test_reasons_keeps_only_valid_ones(fake_claude):
    actions = plan.build_actions(None)
    good = "Tram 1003 would queue behind the breakdown, hold it at a platform."
    fake_claude(
        lambda kw: tool_use(
            "submit_reasons",
            {
                "reasons": {
                    "act_hold_1003": good,
                    "act_partial_terminus_t2": "",  # too short
                    "act_passenger_message": 7,  # not a string
                    "act_unknown": "A reason for an action that does not exist at all.",
                }
            },
        )
    )
    assert await writer.write_reasons(actions, "ctx") == {"act_hold_1003": good}


async def test_reasons_not_a_dict(fake_claude):
    fake_claude(lambda kw: tool_use("submit_reasons", {"reasons": "oops"}))
    assert await writer.write_reasons(plan.build_actions(None), "") == {}


# ---------------------------------------------------------------- questions


async def test_question_ok(fake_claude):
    client = fake_claude(
        lambda kw: tool_use(
            "submit_answer",
            {"answer": "Keep the doors closed and send the field supervisor.", "procedure_id": "proc_tram_breakdown"},
        )
    )
    out = await writer.answer_question("What if a passenger feels unwell?", None)
    assert out.fallback is False
    assert out.procedure_id == "proc_tram_breakdown"
    assert "field supervisor" in out.answer
    # the procedures are in the system prompt, the question stays in the user turn
    assert "proc_signal_pass_request" in client.calls[0]["system"]
    assert "unwell" in client.calls[0]["messages"][0]["content"]


async def test_question_unknown_procedure_id_becomes_none(fake_claude):
    fake_claude(
        lambda kw: tool_use("submit_answer", {"answer": "Ask the supervisor.", "procedure_id": "proc_made_up"})
    )
    out = await writer.answer_question("Anything?", None)
    assert (out.fallback, out.procedure_id) == (False, None)


@pytest.mark.parametrize("response", [{"answer": ""}, {"answer": "x" * 2000, "procedure_id": None}, {}])
async def test_question_invalid_output_gives_fixed_answer(fake_claude, response):
    fake_claude(lambda kw: tool_use("submit_answer", response))
    out = await writer.answer_question("Anything?", "proc_tram_breakdown")
    assert out.fallback is True and out.procedure_id == "proc_tram_breakdown"
    assert out.answer == writer.FIXED_ANSWER


async def test_question_timeout_gives_fixed_answer(fake_claude, monkeypatch):
    monkeypatch.setenv("QUESTION_TIMEOUT_S", "0.05")

    async def slow(kw):
        await asyncio.sleep(5)

    fake_claude(slow)
    assert (await writer.answer_question("Anything?", None)).fallback is True


async def test_question_no_key_and_empty_question():
    assert (await writer.answer_question("What now?", None)).fallback is True
    assert (await writer.answer_question("   ", None)).fallback is True
