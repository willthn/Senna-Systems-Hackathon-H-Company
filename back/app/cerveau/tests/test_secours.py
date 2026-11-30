"""The brain's hand-written fallback (secours.json) and the procedure markdown files."""

import json
from pathlib import Path

import pytest

from contrat.types import Action, Procedure

ROOT = Path(__file__).resolve().parents[4]
SECOURS = ROOT / "back" / "app" / "cerveau" / "secours.json"
SCENARIO = ROOT / "contrat" / "scenario_demo.jsonl"
PROCEDURES = ROOT / "procedures"
PROCEDURE_FILES = ["tram_breakdown.md", "signal_pass_request.md"]

EXPECTED_IDS = [
    "act_hold_1003",
    "act_partial_terminus_t2",
    "act_passenger_message",
    "act_main_courante_event",
    "act_call_supervisor",
]
RADIO_ORDER = "Franchissement 1015 - République V1 - Reprise normale (radio)"


@pytest.fixture(scope="module")
def secours():
    return json.loads(SECOURS.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def scenario():
    events = [json.loads(line) for line in SCENARIO.read_text(encoding="utf-8").splitlines() if line.strip()]
    procedure = next(e["data"] for e in events if e["type"] == "procedure.proposed")
    actions = [e["data"] for e in events if e["type"] == "action.proposed"][:5]
    return {"procedure": procedure, "actions": actions}


def _action(secours, action_id):
    return next(a for a in secours["actions"] if a["id"] == action_id)


def test_shape(secours):
    assert set(secours) == {"procedure", "actions"}


def test_validates_against_contract(secours):
    Procedure.model_validate(secours["procedure"])
    for action in secours["actions"]:
        Action.model_validate(action)


def test_five_expected_actions(secours):
    assert [a["id"] for a in secours["actions"]] == EXPECTED_IDS
    for a in secours["actions"]:
        assert a["status"] == "proposed"
        assert a["mode"] == "agent"
        assert a["live_url"] is None
        assert a["steps"] == []
        assert a["verified"] is None


def test_passenger_message_short(secours):
    message = _action(secours, "act_passenger_message")["fields"]["Message"]
    assert 0 < len(message) < 120


def test_procedure_matches_scenario(secours, scenario):
    # facts / severity are contract v1.2 additions: secours.json carries them, the replay file may not
    # yet (and may later), so they are compared apart.
    v12 = {"facts", "severity", "confidence", "confidence_why", "alternatives"}
    strip = lambda d: {k: v for k, v in d.items() if k not in v12}  # noqa: E731
    assert strip(secours["procedure"]) == strip(scenario["procedure"])
    assert secours["procedure"]["status"] == "proposed"
    assert secours["procedure"]["severity"] == "high"
    assert 4 <= len(secours["procedure"]["facts"]) <= 5


def test_actions_match_scenario(secours, scenario):
    # contrat/scenario_demo.jsonl carries exactly the instructions the back renders (agent mode of
    # the three décors), so the fallback and the replay are equal in full.
    assert secours["actions"] == scenario["actions"]


def test_no_url_placeholders(secours):
    text = json.dumps(secours, ensure_ascii=False)
    assert "SIV_URL" not in text
    assert "MC_URL" not in text


def test_no_linkup(secours):
    assert "linkup" not in json.dumps(secours, ensure_ascii=False).lower()


def test_procedure_files_exist():
    for name in PROCEDURE_FILES:
        assert (PROCEDURES / name).is_file()


def test_tram_breakdown_contains_questions_and_steps(scenario):
    text = (PROCEDURES / "tram_breakdown.md").read_text(encoding="utf-8")
    for question in scenario["procedure"]["questions"]:
        assert question in text
    for step in scenario["procedure"]["steps"]:
        assert step in text


@pytest.mark.parametrize("name", PROCEDURE_FILES)
def test_procedure_files_have_no_stale_notes(name):
    text = (PROCEDURES / name).read_text(encoding="utf-8")
    assert "linkup" not in text.lower()
    assert "to be verified" not in text.lower()


def test_tram_breakdown_uses_verified_labels():
    text = (PROCEDURES / "tram_breakdown.md").read_text(encoding="utf-8")
    for label in [
        "Toute la ligne T2",
        "BIV TRAM",
        "BIV WEB",
        "VEH TTS",
        "Valider (sélection des bornes)",
        "Nouvel évènement",
        "Matériel/Infrastructure",
        "PANNE TRAM > DÉFAUT TRACTION",
        "Enregistrer – Perte d'exploitation",
        "DIFFUSION GROUPE",
        "Enregistrer – Diffusion groupe",
    ]:
        assert label in text, label
    assert "Nouvel événement" not in text


def test_signal_pass_request_uses_verified_labels():
    text = (PROCEDURES / "signal_pass_request.md").read_text(encoding="utf-8")
    assert RADIO_ORDER in text
    assert "INFRASTRUCTURE > FRANCHISSEMENT DE SIGNAL FERMÉ" in text
    assert "Action – Franchissement de signal fermé" in text
