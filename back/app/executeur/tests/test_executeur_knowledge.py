"""Standing knowledge sheets of the fast H agent (`instructions`), switched by H_KNOWLEDGE."""

import pytest

from app.executeur import settings as mod
from app.executeur.settings import KNOWLEDGE_DIR, KNOWLEDGE_MAX_WORDS, fast_agent, knowledge_sheet

TARGETS = ("saeiv", "siv", "main_courante")

# Final button, look-alikes to never click, success texts: what the sheet must say for each tool.
KEY_LABELS = {
    "saeiv": [
        "Valider", "Résumé", "✓ PRÊT", "Annuler", "Alerte", "PRÊT À VALIDER", "NON PRÊT",
        "✓ ORDRE CRÉÉ", "✓ ORDRES CRÉÉS", "✓ ORDRE ANNULÉ", "2e arrêt de terminus partiel",
    ],
    "siv": [
        "Envoyer", "Bornes", "Toute la ligne", "Résumé avant envoi", "Cocher les 3 supports de la démo",
        "Sélectionner toute la ligne T2", "ENVOYÉ : msg-", "42 bornes", "Chargement…",
    ],
    "main_courante": [
        "Enregistrer – Perte d'exploitation", "Enregistrer – Diffusion groupe", "Enregistrer – Évènement",
        "Résumé – Perte d'exploitation", "Résumé – Diffusion groupe", "ENVOI EN COURS", "lignes ROBOT",
        "ENVOYÉE (CLOS)", "Évènement enregistré – n°", "Se connecter",
    ],
}
GENERAL_RULES = [
    "request_confirmation",
    "developer tools",
    "page source",
    "Never retype",
    "wait two seconds",
    "stop",
]


@pytest.fixture(autouse=True)
def knowledge_on(monkeypatch):
    monkeypatch.delenv("H_KNOWLEDGE", raising=False)


@pytest.mark.parametrize("target", TARGETS)
def test_sheet_loads_and_stays_short(target):
    sheet = knowledge_sheet(target)
    assert sheet and sheet == sheet.strip()
    assert (KNOWLEDGE_DIR / f"{target}.md").is_file()
    assert len(sheet.split()) <= KNOWLEDGE_MAX_WORDS


@pytest.mark.parametrize("target", TARGETS)
def test_sheet_has_the_key_labels_and_the_general_rules(target):
    sheet = knowledge_sheet(target)
    for label in KEY_LABELS[target] + GENERAL_RULES:
        assert label in sheet, f"{target}: '{label}' is missing"


def test_main_courante_sheet_forbids_the_event_only_save():
    sheet = knowledge_sheet("main_courante")
    assert "Never click 'Enregistrer – Évènement' alone" in sheet and "loses the measure" in sheet


def test_sheets_are_loaded_once():
    assert knowledge_sheet("siv") is knowledge_sheet("siv")


@pytest.mark.parametrize("target", TARGETS)
def test_fast_agent_carries_the_sheet_when_knowledge_is_on(target):
    agent = fast_agent(target, "https://x/")
    assert agent["instructions"] == knowledge_sheet(target)
    assert agent["name"] == "senna-fast-" + target.replace("_", "-")


@pytest.mark.parametrize("value", ["off", "OFF", "0", "false"])
@pytest.mark.parametrize("target", TARGETS)
def test_fast_agent_is_exactly_the_old_definition_when_knowledge_is_off(monkeypatch, target, value):
    monkeypatch.setenv("H_KNOWLEDGE", value)
    agent = fast_agent(target, "https://x/")
    assert "instructions" not in agent
    assert set(agent) == {"name", "description", "model", "reasoning_effort", "environments"}


def test_knowledge_is_on_by_default_and_with_on(monkeypatch):
    assert mod.knowledge_enabled()
    monkeypatch.setenv("H_KNOWLEDGE", "on")
    assert mod.knowledge_enabled()


def test_unknown_target_has_no_sheet_and_no_instructions():
    assert knowledge_sheet("nowhere") == ""
    assert "instructions" not in fast_agent("nowhere", None)


def test_flash_profile_is_unaffected(monkeypatch):
    monkeypatch.setenv("H_PROFILE", "flash")
    assert mod.Settings().agent_for("siv", "https://x/") == "h/web-surfer-flash"
    monkeypatch.setenv("H_KNOWLEDGE", "off")
    assert mod.Settings().agent_for("siv", "https://x/") == "h/web-surfer-flash"
