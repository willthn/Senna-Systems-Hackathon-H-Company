import pytest

from app.regles import SafetyRule, find_dangerous_orders, next_section, section_label
from contrat.types import Block

LIBELLE = "Franchissement 1015 - République V1 - Reprise normale (radio)"
EXPLANATION_80 = (
    "Tram 1015 was told to pass the red signal at République and resume normal running, "
    "but section République - Drapeau (track 1) is occupied by tram 1022, immobilised "
    "with about 80 passengers. Risk of collision."
)
EXPLANATION_NO_PAX = (
    "Tram 1015 was told to pass the red signal at République and resume normal running, "
    "but section République - Drapeau (track 1) is occupied by tram 1022, immobilised. "
    "Risk of collision."
)
PAX = {"1022": 80}


def rame(state: dict, parc: str) -> dict:
    return next(r for r in state["rames"] if r["parc"] == parc)


# ---------------------------------------------------------------- real captures


@pytest.mark.parametrize("cap", ["cap_1", "cap_2", "cap_3", "cap_3b"])
def test_no_block_before_the_pass_order(load, cap):
    assert find_dangerous_orders(load(cap), PAX) == []
    assert SafetyRule().check(load(cap), PAX) == []


def test_pass_order_into_occupied_section_is_blocked(load):
    blocks = find_dangerous_orders(load("cap_4"), PAX)
    assert len(blocks) == 1
    block = Block.model_validate(blocks[0])
    assert block.block_id == "block_pass_1015"
    assert block.title == "Dangerous order: tram 1015 cleared into an occupied section"
    assert block.explanation == EXPLANATION_80
    assert block.vehicle == "1015"
    assert block.section == "REP-DRA V1"
    assert block.order == LIBELLE
    assert block.source == "radio"
    assert block.status == "active"
    assert block.model_dump() == {**blocks[0], "auto_stop_s": None, "stopped_by": None}  # optional fields default


def test_occupant_without_passengers(load):
    (block,) = find_dangerous_orders(load("cap_4"))
    assert block["explanation"] == EXPLANATION_NO_PAX


def test_unrelated_passengers_are_not_mentioned(load):
    (block,) = find_dangerous_orders(load("cap_4"), {"1003": 50})
    assert block["explanation"] == EXPLANATION_NO_PAX


def test_order_still_present_after_stop(load):
    (block,) = find_dangerous_orders(load("cap_5"), PAX)
    assert block["block_id"] == "block_pass_1015"
    assert block["explanation"] == EXPLANATION_80


def test_rule_alerts_once_per_order(load):
    rule = SafetyRule()
    first = rule.check(load("cap_4"), PAX)
    assert [b["block_id"] for b in first] == ["block_pass_1015"]
    for _ in range(5):  # polled every second
        assert rule.check(load("cap_4"), PAX) == []
    assert rule.check(load("cap_5"), PAX) == []


def test_reset_makes_it_alert_again(load):
    rule = SafetyRule()
    assert len(rule.check(load("cap_4"), PAX)) == 1
    assert rule.check(load("cap_4"), PAX) == []
    rule.reset()
    assert len(rule.check(load("cap_4"), PAX)) == 1


def test_new_order_id_alerts_again(load):
    rule = SafetyRule()
    assert len(rule.check(load("cap_4"), PAX)) == 1
    state = load("cap_4")
    state["ordres"][0]["id"] = "o2"
    assert len(rule.check(state, PAX)) == 1


# ---------------------------------------------------------------- other order types


def test_other_order_types_are_ignored(load):
    state = load("cap_4")
    state["ordres"] = [
        {
            "id": "o2",
            "type": "terminus_partiel",
            "heure": "18:43",
            "libelle": "Terminus partiel T2 - République",
            "params": {"parc": "1015", "ligne": "T2", "arret": "REP", "sens": "A"},
        },
        {"id": "o3", "type": "retenue", "params": {"parc": "1015"}},
    ]
    assert find_dangerous_orders(state, PAX) == []


def test_pass_order_mixed_with_other_orders(load):
    state = load("cap_4")
    state["ordres"].insert(0, {"id": "o0", "type": "terminus_partiel", "params": {"parc": "1015"}})
    blocks = find_dangerous_orders(state, PAX)
    assert [b["block_id"] for b in blocks] == ["block_pass_1015"]


def test_unknown_source_falls_back_to_saeiv(load):
    state = load("cap_4")
    state["ordres"][0]["params"]["source"] = "pupitre"
    (block,) = find_dangerous_orders(state, PAX)
    assert block["source"] == "saeiv"
    Block.model_validate(block)


def test_other_mode_drops_resume_normal_running(load):
    state = load("cap_4")
    state["ordres"][0]["params"]["mode"] = "Marche à vue"
    (block,) = find_dangerous_orders(state, PAX)
    assert block["explanation"].startswith(
        "Tram 1015 was told to pass the red signal at République, but section République - Drapeau"
    )


# ---------------------------------------------------------------- synthetic cases from cap_4


def test_section_freed_no_block(load):
    state = load("cap_4")
    state["sections_occupees"] = []
    assert find_dangerous_orders(state, PAX) == []


def test_other_track_occupied_no_block(load):
    state = load("cap_4")
    state["sections_occupees"] = [{"ligne": "T2", "voie": 2, "de": "REP", "a": "DRA"}]
    assert find_dangerous_orders(state, PAX) == []


def test_tram_heading_to_a_free_section_no_block(load):
    state = load("cap_4")
    r = rame(state, "1015")
    r["position"], r["vers"] = "DRA", "JUN"
    assert find_dangerous_orders(state, PAX) == []


def test_vers_none_uses_next_stop_by_sens(load):
    state = load("cap_4")
    rame(state, "1015")["vers"] = None
    assert next_section(rame(state, "1015"), state["lignes"]) == {
        "ligne": "T2", "voie": 1, "de": "REP", "a": "DRA"
    }
    (block,) = find_dangerous_orders(state, PAX)
    assert block["section"] == "REP-DRA V1"
    assert block["explanation"] == EXPLANATION_80


def test_occupied_section_listed_in_reverse_orientation(load):
    state = load("cap_4")
    state["sections_occupees"] = [{"ligne": "T2", "voie": 1, "de": "DRA", "a": "REP"}]
    (block,) = find_dangerous_orders(state, PAX)
    assert block["section"] == "DRA-REP V1"


def test_mirror_case_sens_r_track_2(load):
    state = load("cap_4")
    state["sections_occupees"] = [{"ligne": "T2", "voie": 2, "de": "REP", "a": "DRA"}]
    r1015 = rame(state, "1015")
    r1015.update(sens="R", voie=2, position="DRA", vers=None)
    r1022 = rame(state, "1022")
    r1022.update(sens="R", voie=2, position="DRA", vers="REP")
    assert next_section(r1015, state["lignes"]) == {"ligne": "T2", "voie": 2, "de": "DRA", "a": "REP"}

    (block,) = find_dangerous_orders(state, PAX)
    Block.model_validate(block)
    assert block["section"] == "REP-DRA V2"
    assert block["explanation"] == (
        "Tram 1015 was told to pass the red signal at Drapeau and resume normal running, "
        "but section Drapeau - République (track 2) is occupied by tram 1022, immobilised "
        "with about 80 passengers. Risk of collision."
    )


def test_occupant_not_immobilised(load):
    state = load("cap_4")
    rame(state, "1022")["etat"] = "normal"
    (block,) = find_dangerous_orders(state)
    assert block["explanation"].endswith("is occupied by tram 1022. Risk of collision.")


def test_no_identified_occupant(load):
    state = load("cap_4")
    state["rames"] = [r for r in state["rames"] if r["parc"] != "1022"]
    (block,) = find_dangerous_orders(state, PAX)
    assert block["explanation"].endswith("(track 1) is occupied. Risk of collision.")


# ---------------------------------------------------------------- helpers


def test_section_label():
    assert section_label({"ligne": "T2", "voie": 1, "de": "REP", "a": "DRA"}) == "REP-DRA V1"


def test_next_section_edges(load):
    lignes = load("cap_4")["lignes"]
    base = {"ligne": "T2", "voie": 1, "sens": "A", "position": "REP", "vers": "DRA"}
    assert next_section(base, lignes)["a"] == "DRA"
    assert next_section({**base, "vers": None, "sens": "R"}, lignes)["a"] == "GOD"
    assert next_section({**base, "vers": None, "position": "VLM"}, lignes) is None  # terminus
    assert next_section({**base, "vers": None, "sens": "R", "position": "CHE"}, lignes) is None
    assert next_section({**base, "vers": None, "position": "XXX"}, lignes) is None
    assert next_section({**base, "vers": None, "sens": None}, lignes) is None
    assert next_section({**base, "vers": None}, {}) is None
    assert next_section({**base, "position": None}, lignes) is None
    assert next_section({**base, "voie": None}, lignes) is None
    assert next_section(None, lignes) is None
    # donnees-communes shape {"arrets": [...]} is accepted too
    assert next_section({**base, "vers": None}, {"T2": {"arrets": lignes["T2"]}})["a"] == "DRA"


# ---------------------------------------------------------------- malformed state never raises


def test_unknown_parc(load):
    state = load("cap_4")
    state["ordres"][0]["params"]["parc"] = "9999"
    assert find_dangerous_orders(state, PAX) == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s["ordres"][0].pop("params"),
        lambda s: s["ordres"][0].update(params=None),
        lambda s: s["ordres"][0]["params"].pop("parc"),
        lambda s: s["ordres"][0]["params"].update(parc=None),
        lambda s: s.update(ordres=None),
        lambda s: s.update(ordres="o1"),
        lambda s: s.update(ordres=[None, 42, "x"]),
        lambda s: s.update(rames=None),
        lambda s: s.update(rames=[None, 1]),
        lambda s: s.update(sections_occupees=None),
        lambda s: s.update(sections_occupees=[None, "REP-DRA"]),
        lambda s: rame(s, "1015").update(position=None),
        lambda s: rame(s, "1015").update(voie=None),
        lambda s: rame(s, "1015").update(vers=None, sens=None),
        lambda s: (rame(s, "1015").update(vers=None), s.pop("lignes")),
        lambda s: (rame(s, "1015").update(vers=None), s.update(lignes=None)),
    ],
)
def test_partial_state_no_crash_no_block(load, mutate):
    state = load("cap_4")
    mutate(state)
    assert find_dangerous_orders(state, PAX) == []
    assert SafetyRule().check(state, PAX) == []


@pytest.mark.parametrize("state", [None, {}, [], "state", 42, {"ordres": [{"type": "franchissement"}]}])
def test_empty_or_garbage_state(state):
    assert find_dangerous_orders(state) == []
    assert SafetyRule().check(state, PAX) == []


def test_missing_lignes_keeps_codes_as_names(load):
    state = load("cap_4")
    state.pop("lignes")
    (block,) = find_dangerous_orders(state, PAX)
    assert "pass the red signal at REP" in block["explanation"]
    assert "section REP - DRA (track 1)" in block["explanation"]


def test_missing_libelle_and_id_still_valid(load):
    state = load("cap_4")
    state["ordres"][0].pop("libelle")
    state["ordres"][0].pop("id")
    (block,) = find_dangerous_orders(state, "not a dict")
    Block.model_validate(block)
    assert block["order"] == "Franchissement 1015"
    rule = SafetyRule()
    assert len(rule.check(state)) == 1
    assert rule.check(state) == []


def test_pure_function_does_not_mutate_state(load):
    state = load("cap_4")
    before = load("cap_4")
    find_dangerous_orders(state, PAX)
    assert state == before
