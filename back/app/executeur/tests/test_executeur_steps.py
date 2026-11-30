"""Readable agent steps: the raw H tool calls of the real run become short English lines."""

import pytest

from app import config
from app.executeur.hai_client import describe_event
from app.executeur.steps import describe_url, readable_step

SAEIV = config.SAEIV_URL.rstrip("/")


@pytest.mark.parametrize(
    "name, args, expected",
    [
        ("click_web", {"x": 0.176, "y": 0.026, "element": "Régulation menu item in the top navigation bar"},
         "Click Régulation menu item in the top navigation bar"),
        ("write", {"x": 0.289, "y": 0.283, "text": "10"}, "Type 10"),
        ("write", {"text": "T2 interrupted between République and Nation."},
         'Type "T2 interrupted between République and Nation."'),
        ("go_to_web", {"url": f"{SAEIV}/?agent=1&action=retenue&rame=1003%20-%20T204&arret=GOD&duree=10"},
         "Open SAEIV (pre-filled: hold)"),
        ("go_to_web", {"url": f"{SAEIV}/?agent=1&action=terminus&ligne=T2"}, "Open SAEIV (pre-filled: partial terminus)"),
        ("go_to_web", {"url": f"{SAEIV}/?agent=1&action=annuler&ordre=18%3A43"}, "Open SAEIV (pre-filled: cancel order)"),
        ("go_to_web", {"url": f"{SAEIV}/?agent=1"}, "Open the SAEIV page"),
        ("press_keys_web", {"keys": ["ctrl", "a"]}, "Press Ctrl+A"),
        ("press_keys_web", {"keys": ["Escape"]}, "Press Escape"),
        ("select_option", {"x": 0.4, "y": 0.5, "option": "10"}, "Select 10"),
        ("select_option", {"option": "GOD - Godrans Les Halles"}, "Select GOD - Godrans Les Halles"),
        ("answer", {"content": "The task is complete. I: opened the dialog, checked the summary, clicked Valider."},
         "Agent reports the task done"),
        ("scroll_web", {"direction": "down"}, "Scroll down"),
        ("click_web", {"x": 0.5, "y": 0.5}, "Click on the page"),
    ],
)
def test_real_run_tool_calls_become_short_english_lines(name, args, expected):
    assert readable_step(name, args) == expected


def test_never_shows_the_url_or_coordinates():
    long = f"{SAEIV}/?agent=1&action=retenue&rame=1003%20-%20T204&arret=GOD%20-%20Godrans%20Les%20Halles&duree=10"
    label = readable_step("go_to_web", {"url": long})
    assert "http" not in label and "agent=1" not in label
    assert "0.176" not in readable_step("click_web", {"x": 0.176, "y": 0.026, "element": "Valider"})


def test_other_decors_and_unknown_hosts():
    assert describe_url(config.SIV_URL.rstrip("/") + "/?agent=1") == "Open the SIV page"
    assert describe_url(config.SIV_URL.rstrip("/") + "/?agent=1&ligne=T2&texte=x") == (
        "Open SIV (pre-filled: passenger message)"
    )
    assert describe_url(config.MC_URL.rstrip("/") + "/login?agent=1") == "Open the main courante login page"
    assert describe_url(config.MC_URL.rstrip("/") + "/evenements/nouveau?agent=1&parc=1022") == (
        "Open the main courante (pre-filled: new event)"
    )
    assert describe_url("https://example.com/a/b?c=d") == "Open example.com"


def test_answer_other_than_done_shows_its_first_sentence_cut():
    label = readable_step("answer", {"content": "The hold already exists in the 'Ordre' list. Nothing was validated."})
    assert label == "Agent reports: The hold already exists in the 'Ordre' list."
    long = readable_step("answer", {"content": "I could not find " + "the option " * 20 + "anywhere."})
    assert long.startswith("Agent reports: I could not find") and long.endswith("…")
    assert len(long) <= len("Agent reports: ") + 80


def test_unknown_formats_pass_through_cut():
    assert readable_step("zoom_web", {"factor": 2}) == "zoom_web(factor=2)"
    long = readable_step("mystery_tool", {"payload": "x" * 300})
    assert long.startswith("mystery_tool(payload='xxx") and long.endswith("…") and len(long) <= 100


def test_describe_event_converts_each_tool_call_and_skips_the_confirmation():
    event = {
        "type": "AgentEvent",
        "data": {"kind": "policy_event", "tool_reqs": [
            {"tool_name": "press_keys_web", "args": {"keys": ["ctrl", "a"]}},
            {"tool_name": "request_confirmation", "args": {"summary": "x"}},
            {"tool_name": "write", "args": {"x": 0.3, "y": 0.3, "text": "10"}},
        ]},
    }
    assert describe_event(event) == "Press Ctrl+A; Type 10"
