"""verify.py on captured fixtures: each verifier passes on the expected effect and fails
without it (never trust the agent)."""

import copy

from app.executeur import verify
from app.executeur.fake_client import apply_effect_to_state
from conftest import CAP_FIXTURES, SIM_FIXTURES, demo_actions, load_json


def _after(target, before, fields):
    after = copy.deepcopy(before)
    apply_effect_to_state(target, after, fields)
    return after


def test_cancel_order_verified_only_when_order_is_gone():
    before = load_json(CAP_FIXTURES / "cap_4_franchissement_1015.json")
    fields = demo_actions()["act_cancel_pass_1015"]["fields"]
    assert verify.verify_saeiv(before, before, fields).ok is False  # nothing happened
    after = _after("saeiv", before, fields)
    assert [o["id"] for o in before["ordres"]] == ["o1"] and after["ordres"] == []
    assert verify.verify_saeiv(before, after, fields).ok is True


def test_cancel_order_unknown_order_is_not_verified():
    before = load_json(CAP_FIXTURES / "cap_1_reset.json")  # no order at all
    fields = demo_actions()["act_cancel_pass_1015"]["fields"]
    assert verify.verify_saeiv(before, before, fields).ok is False


def test_hold_is_diff_based_and_needs_parc_and_stop():
    before = load_json(SIM_FIXTURES / "saeiv.json")
    fields = demo_actions()["act_hold_1003"]["fields"]
    assert verify.verify_saeiv(before, before, fields).ok is False
    assert verify.verify_saeiv(before, _after("saeiv", before, fields), fields).ok is True
    # an unrelated new order must not count
    other = copy.deepcopy(before)
    other["ordres"].append({"id": "o9", "type": "retenue", "libelle": "Retenue 1011 - NAT"})
    assert verify.verify_saeiv(before, other, fields).ok is False


def test_terminus_needs_both_sides():
    before = load_json(SIM_FIXTURES / "saeiv.json")
    fields = demo_actions()["act_partial_terminus_t2"]["fields"]
    half = copy.deepcopy(before)
    half["terminus_partiels"].append({"ligne": "T2", "arret": "REP", "sens": "A"})
    v = verify.verify_saeiv(before, half, fields)
    assert v.ok is False and "NAT" in v.reason
    assert verify.verify_saeiv(before, _after("saeiv", before, fields), fields).ok is True


def test_siv_message_checks_text_supports_line_and_bornes():
    before = load_json(SIM_FIXTURES / "siv.json")
    fields = demo_actions()["act_passenger_message"]["fields"]
    assert verify.verify_siv(before, before, fields).ok is False
    after = _after("siv", before, fields)
    assert verify.verify_siv(before, after, fields).ok is True
    assert after["messages"][0]["actif"] == "Oui" and after["messages"][0]["lignes"] == ["T2"]

    wrong_text = copy.deepcopy(after)
    wrong_text["messages"][0]["message"] = "something else"
    assert verify.verify_siv(before, wrong_text, fields).ok is False
    wrong_supports = copy.deepcopy(after)
    wrong_supports["messages"][0]["supports"] = ["BIV TRAM"]
    assert verify.verify_siv(before, wrong_supports, fields).ok is False
    few_bornes = copy.deepcopy(after)
    few_bornes["messages"][0]["bornes"] = ["REP-V1"]
    assert verify.verify_siv(before, few_bornes, fields).ok is False
    inactive = copy.deepcopy(after)
    inactive["messages"][0]["actif"] = "Non"
    assert verify.verify_siv(before, inactive, fields).ok is False


def test_main_courante_event_stays_open_with_4_robot_lines():
    before = load_json(SIM_FIXTURES / "mc.json")
    fields = demo_actions()["act_main_courante_event"]["fields"]
    assert verify.verify_main_courante(before, before, fields).ok is False
    after = _after("main_courante", before, fields)
    assert verify.verify_main_courante(before, after, fields).ok is True

    closed = copy.deepcopy(after)
    closed["evenements"][0]["statut"] = "Clos"
    assert "Ouvert" in verify.verify_main_courante(before, closed, fields).reason
    partial = copy.deepcopy(after)
    partial["evenements"][0]["journal_robot"] = partial["evenements"][0]["journal_robot"][:2]
    assert "2/4" in verify.verify_main_courante(before, partial, fields).reason
    no_perte = copy.deepcopy(after)
    no_perte["evenements"][0]["actions"][0]["clos"] = False
    assert verify.verify_main_courante(before, no_perte, fields).ok is False
    wrong_parc = copy.deepcopy(after)
    wrong_parc["evenements"][0]["parc"] = "1015"
    assert verify.verify_main_courante(before, wrong_parc, fields).ok is False


def test_unknown_saeiv_action_is_not_verified():
    assert verify.verify_saeiv({}, {}, {"Foo": "bar"}).ok is False
