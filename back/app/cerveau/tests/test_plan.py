"""Coded plan: held tram, partial termini, templates equal to secours.json, edits."""

import copy

import pytest

from app.cerveau import plan, settings
from app.cerveau.procedures import load_secours


def _by_id(actions):
    return {a.id: a for a in actions}


def test_default_actions_equal_secours():
    """No SAEIV state: the coded builder reproduces secours.json exactly (project plan fallback)."""
    built = [a.model_dump(mode="json") for a in plan.build_actions(None)]
    assert built == load_secours()["actions"]


def test_actions_from_live_state_equal_secours(saeiv_state):
    """The demo state (1003 behind 1015) gives the same five actions as the scenario."""
    built = [a.model_dump(mode="json") for a in plan.build_actions(saeiv_state)]
    assert built == load_secours()["actions"]


def test_held_tram_skips_the_tram_at_the_signal(saeiv_state, live_hold):
    sit = plan.analyse(saeiv_state)
    # 1015 (GOD -> REP) stops at the REP signal anyway; 1003 (DAR -> GOD) is held at GOD.
    assert sit.hold["parc"] == "1003"
    assert sit.hold["stop"] == "GOD"
    assert sit.hold["ahead"] == "1015"
    assert sit.from_state


def test_held_tram_at_the_next_stop_ahead_never_one_passed(saeiv_state, live_hold):
    state = copy.deepcopy(saeiv_state)
    for r in state["rames"]:
        if r["parc"] == "1003":  # standing at DAR (no `vers`): next stop ahead is GOD
            r["position"], r["vers"] = "DAR", None
    sit = plan.analyse(state)
    assert (sit.hold["parc"], sit.hold["stop"]) == ("1003", "GOD")


def test_held_tram_follows_the_state(saeiv_state, live_hold):
    state = copy.deepcopy(saeiv_state)
    for r in state["rames"]:
        if r["parc"] == "1003":  # 1003 is now further back, running FOC -> DAR
            r["position"], r["vers"] = "FOC", "DAR"
    sit = plan.analyse(state)
    actions = _by_id(plan.build_actions(state))
    assert sit.hold["stop"] == "DAR"
    hold = actions["act_hold_1003"]
    assert hold.fields["Arrêt"] == "DAR - Darcy"
    assert "'DAR - Darcy'" in hold.instruction
    assert hold.title == "Hold tram 1003 at Darcy"


def test_other_direction_and_line_ignored(saeiv_state, live_hold):
    state = copy.deepcopy(saeiv_state)
    state["rames"] = [r for r in state["rames"] if r["parc"] in ("1022", "1011", "1024")]
    sit = plan.analyse(state)  # only trams on the other direction / line remain
    assert sit.hold["parc"] == "1003"  # project plan fallback
    assert sit.hold["stop"] == "GOD"


def _far_back_state(saeiv_state):
    """1003 far back (FOC -> DAR) and a tram 1030 at CAR: what the live clock gives with real-length calls."""
    state = copy.deepcopy(saeiv_state)
    for r in state["rames"]:
        if r["parc"] == "1003":
            r["position"], r["vers"] = "FOC", "DAR"
    return state


@pytest.mark.parametrize("value", [None, "1003@GOD", "pin"])
def test_hold_pinned_whatever_the_state(saeiv_state, monkeypatch, value):
    """HOLD_PIN default: 1003 at GOD, title, fields and id are the same whatever the tram positions."""
    if value:
        monkeypatch.setenv("HOLD_PIN", value)
    state = _far_back_state(saeiv_state)
    sit = plan.analyse(state)
    assert sit.hold == plan.DEFAULT_HOLD
    hold = _by_id(plan.build_actions(state))["act_hold_1003"]
    assert hold.title == "Hold tram 1003 at Godrans Les Halles"
    assert hold.fields["Rame"] == "1003 - T204" and hold.fields["Arrêt"] == "GOD - Godrans Les Halles"
    assert [a.model_dump(mode="json") for a in plan.build_actions(state)] == load_secours()["actions"]


@pytest.mark.parametrize("value", ["off", "live", "OFF"])
def test_hold_pin_off_keeps_the_live_choice(saeiv_state, monkeypatch, value):
    monkeypatch.setenv("HOLD_PIN", value)
    assert not settings.hold_pinned()
    state = _far_back_state(saeiv_state)
    hold = _by_id(plan.build_actions(state))["act_hold_1003"]
    assert hold.fields["Arrêt"] == "DAR - Darcy" and hold.title == "Hold tram 1003 at Darcy"


def test_no_broken_tram_uses_defaults():
    sit = plan.analyse({"rames": [], "lignes": {}})
    assert not sit.from_state
    assert sit.hold["parc"] == "1003"


def test_garbage_state_never_raises():
    assert plan.analyse({"rames": [{"etat": "panne"}]}).hold["parc"] == "1003"
    assert plan.analyse("nope").hold["parc"] == "1003"  # type: ignore[arg-type]


def test_partial_termini_table_for_blocked_section(saeiv_state):
    sit = plan.analyse(saeiv_state)
    assert sit.termini == ("REP", "NAT")
    fields = _by_id(plan.build_actions(saeiv_state))["act_partial_terminus_t2"].fields
    assert fields["Arrêt de terminus partiel (A - Aller)"] == "REP - République"
    assert fields["Arrêt de terminus partiel (R - Retour)"] == "NAT - Nation"


def test_partial_terminus_title_reads_as_one_order(saeiv_state):
    """One order for both directions: the title says 'terminus', never the typo-looking 'termini'."""
    action = _by_id(plan.build_actions(saeiv_state))["act_partial_terminus_t2"]
    assert action.title == "Partial terminus on T2 at République and Nation"
    assert plan.render_title(action.id, action.fields, "") == action.title
    assert "termini" not in action.title.lower()


def test_unknown_section_derives_termini_from_the_section(saeiv_state):
    state = copy.deepcopy(saeiv_state)
    state["sections_occupees"] = [{"ligne": "T2", "voie": 1, "de": "JUN", "a": "NAT"}]
    for r in state["rames"]:
        if r["parc"] == "1022":
            r["position"], r["vers"] = "JUN", "NAT"
    assert plan.analyse(state).termini == ("JUN", "NAT")


def test_message_is_short_english(saeiv_state):
    message = _by_id(plan.build_actions(saeiv_state))["act_passenger_message"].fields["Message"]
    assert 0 < len(message) < 120


def test_every_instruction_asks_for_confirmation(saeiv_state):
    for action in plan.build_actions(saeiv_state):
        if action.target != "call":
            assert "request_confirmation" in action.instruction


def _siv_fields():
    return next(a for a in load_secours()["actions"] if a["id"] == "act_passenger_message")["fields"]


def test_siv_first_attempt_opens_the_prefilled_address(saeiv_state):
    """Measured on the live SIV (7 November): the manual agent-mode path took 12-13 steps and 62 s,
    the pre-filled address 3 steps and 24 s. So the first attempt opens the pre-filled address and
    the agent only checks the summary line, confirms and clicks 'Envoyer' once."""
    from urllib.parse import parse_qs, urlparse

    fields = _siv_fields()
    siv = _by_id(plan.build_actions(saeiv_state))["act_passenger_message"].instruction
    assert siv == plan.render_instruction("act_passenger_message", fields)
    url = siv.split()[2]  # "Go to <url> (that is the whole address ...)"
    assert siv.startswith(f"Go to {url} (that is the whole address, without any final dot). ")
    parsed = urlparse(url)
    assert f"{parsed.scheme}://{parsed.netloc}" == plan.config.SIV_URL.rstrip("/")
    query = parse_qs(parsed.query)
    assert query["agent"] == ["1"] and query["ligne"] == ["T2"] and query["bornes"] == ["ligne:T2"]
    assert query["texte"] == [fields["Message"]] and query["supports"] == ["BIV TRAM,BIV WEB,VEH TTS"]
    assert "Do not retype" not in siv and "'Chargement…'" in siv  # "never retype" lives in the knowledge sheet
    assert (
        "'Résumé avant envoi' above 'Envoyer' reads 'Supports : BIV TRAM, BIV WEB, VEH TTS · 42 bornes · "
        f"texte {len(fields['Message'])} caractères · PRÊT À ENVOYER'"
    ) in siv
    assert "developer tools" not in siv  # that rule lives in the knowledge sheet (executeur/knowledge)
    assert "every field value as plain text" in siv and "click 'Envoyer' only once" in siv
    # the one-click buttons stay the way to fix a field, never the manual path
    assert "'Cocher les 3 supports de la démo'" in siv and "'Sélectionner toute la ligne T2'" in siv
    assert "just under 'Commerciale'" not in siv and "Tick 'Bornes'" not in siv
    # information-voyageur PR #4: after the send the summary itself reads 'ENVOYÉ : msg-… · …'
    assert "reads 'ENVOYÉ : msg-… · BIV TRAM, BIV WEB, VEH TTS · 42 bornes'" in siv
    assert "'Message envoyé (msg-…).'" in siv and "do not send the message again" in siv
    assert "'Chargement…'" in siv
    # the first attempt has no "already sent" check: that is the retry's job
    assert "Tableau des messages" not in siv


def test_siv_prefilled_with_other_supports_fixes_boxes_one_by_one():
    fields = {**_siv_fields(), "Supports": "BIV TRAM, BIV WEB"}
    siv = plan.render_instruction("act_passenger_message", fields)
    assert "&supports=BIV%20TRAM,BIV%20WEB&" in siv
    assert "'Supports : BIV TRAM, BIV WEB · 42 bornes" in siv
    assert "Cocher les 3 supports de la démo" not in siv and "tick each missing support box exactly once" in siv


def test_siv_instruction_keeps_manual_ticking_when_the_bornes_are_not_a_whole_line():
    """Other bornes than a whole line: the pre-filled address does not apply (`SIV_WHOLE_LINES`), so
    the agent fills the form itself and ticks each box exactly once (the pre-agent-mode guards stay)."""
    fields = {**_siv_fields(), "Supports": "BIV TRAM, BIV WEB", "Bornes": "Borne Republique V1"}
    siv = plan.render_instruction("act_passenger_message", fields)
    assert "/?agent=1 (that is the whole address, without any final dot)" in siv
    assert "Cocher les 3 supports de la démo" not in siv and "Sélectionner toute la ligne" not in siv
    assert "click each box exactly once" in siv and "never click a box that is already ticked" in siv
    assert "exactly once, never both" in siv
    assert "'Aucune borne'" in siv and "no longer greyed out" in siv
    assert "just under 'Commerciale'" in siv and "'Ligne (champ)' on its right is enabled" in siv
    # the demo supports with a single borne: the supports button applies, the bornes are ticked by hand
    demo = plan.render_instruction("act_passenger_message", {**_siv_fields(), "Bornes": "Borne Republique V1"})
    assert "'Cocher les 3 supports de la démo' once" in demo and "scroll down and tick 'Borne Republique V1'" in demo


def test_siv_retry_opens_the_prefilled_address():
    from urllib.parse import parse_qs, urlparse

    fields = _siv_fields()
    text = plan.render_retry_instruction("act_passenger_message", fields)
    url = text.split()[2]  # "Go to <url> (that is the whole address ...)"
    assert " (that is the whole address, without any final dot)" in text and not url.endswith(".")
    parsed = urlparse(url)
    assert f"{parsed.scheme}://{parsed.netloc}" == plan.config.SIV_URL.rstrip("/")
    query = parse_qs(parsed.query)
    assert query["agent"] == ["1"] and query["ligne"] == ["T2"] and query["bornes"] == ["ligne:T2"]
    assert query["texte"] == [fields["Message"]]  # encoded then decoded: exact text, accents included
    assert query["supports"] == ["BIV TRAM,BIV WEB,VEH TTS"]
    assert "R%C3%A9publique" in url
    assert "42 bornes" in text and "PRÊT À ENVOYER'" in text
    assert "click 'Envoyer' only once" in text
    assert "'Message envoyé (msg-…).'" in text and "do not send the message again" in text
    # same address as the first attempt, plus the check that the earlier attempt did not already send it
    assert url == plan.render_instruction("act_passenger_message", fields).split()[2]
    assert "'Tableau des messages'" in text and "send nothing and just answer" in text


def test_retry_variant_exists_only_for_the_siv_with_a_whole_line():
    fields = _siv_fields()
    assert plan.render_retry_instruction("act_hold_1003", {"Rame": "1003 - T204"}) is None
    assert plan.render_retry_instruction("act_passenger_message", {**fields, "Bornes": "Borne Republique V1"}) is None
    assert plan.render_retry_instruction("act_passenger_message", {**fields, "Message": ""}) is None


def test_main_courante_event_stays_open(saeiv_state):
    mc = _by_id(plan.build_actions(saeiv_state))["act_main_courante_event"]
    assert "do not close the event" in mc.instruction
    assert mc.fields["Mesure"] == "12" and mc.fields["Type de mesure"] == "KM PERDU"


def _mc_fields():
    return next(a for a in load_secours()["actions"] if a["id"] == "act_main_courante_event")["fields"]


def _check_mc_prefill_url(url: str, fields: dict[str, str]) -> None:
    from urllib.parse import parse_qs, urlparse

    assert not url.endswith(".")
    parsed = urlparse(url)
    assert f"{parsed.scheme}://{parsed.netloc}" == plan.config.MC_URL.rstrip("/")
    assert parsed.path == "/evenements/nouveau"
    q = parse_qs(parsed.query)
    assert q["agent"] == ["1"] and q["parc"] == ["1022"] and q["mesure"] == ["12"]
    assert q["categorie"] == ["Matériel/Infrastructure"]
    assert q["detaillee"] == ["PANNE TRAM > DÉFAUT TRACTION"]
    assert q["intitule"] == [fields["Intitulé"]]  # encoded then decoded: exact text
    assert q["type_nr"] == ["Matériel"] and q["sous_type"] == ["Panne matériel"]
    assert q["type_mesure"] == ["KM PERDU"]
    assert q["diffusion"] == ["1"]  # the broadcast switch is ON once saved; nothing is sent by itself
    assert "%2F" in url and "%3E" in url and "%C3%89" in url  # '/', '>' and 'É' are encoded


def test_main_courante_first_attempt_opens_the_prefilled_address_directly(saeiv_state):
    """Measured on the live main courante (7 November): logging in then filling the form by hand took
    16 steps and 83-100 s. The first attempt now opens the pre-filled new-event address itself (the
    agent-mode login keeps it and lands on the form), checks the card summary, confirms and clicks
    only 'Enregistrer – Perte d'exploitation' (event + measure in one save), then the broadcast."""
    fields = _mc_fields()
    mc = _by_id(plan.build_actions(saeiv_state))["act_main_courante_event"].instruction
    assert mc == plan.render_instruction("act_main_courante_event", fields)
    url = mc.split()[2]
    assert mc.startswith(f"Go to {url} (that is the whole address, without any final dot). ")
    _check_mc_prefill_url(url, fields)
    assert "/login?agent=1" not in mc and "'Nouvel évènement'" not in mc  # no detour by the list
    # main-courante PR #5: the agent-mode login signs in by itself; one-line fallback only
    assert "signs in by itself" in mc and "Do not retype" not in mc
    assert (
        "'Résumé – Perte d'exploitation' reads 'Catégorie ✓ · Parc 1022 ✓ · Perte d'exploitation : "
        "Matériel / Panne matériel / 12 KM PERDU ✓ · PRÊT À ENREGISTRER'"
    ) in mc
    assert "click the card button 'Enregistrer – Perte d'exploitation' once" in mc
    assert "never click 'Enregistrer – Évènement'" in mc
    # diffusion=1: the broadcast card is first and already ON after the save; the agent reads its verdict
    assert "'Évènement enregistré – n° <id>'" in mc and "'DIFFUSION GROUPE' already ON" in mc
    assert "click 'Enregistrer – Diffusion groupe' once" in mc and "Do not scroll" in mc
    assert "'ENVOI EN COURS'" in mc and "'ENVOYÉE (CLOS) · 4 lignes ROBOT'" in mc
    assert "about 8 seconds" not in mc  # no blind wait any more
    assert "developer tools" not in mc  # in the knowledge sheet
    assert "never click a button twice" in mc and "do not enter a resume time" in mc
    assert "switch on" not in mc  # the old toggle is replaced by the idempotent button
    assert "Click in 'Parc' and type" not in mc and "Click in 'Intitulé'" not in mc


def test_main_courante_manual_path_when_a_field_is_missing():
    fields = {k: v for k, v in _mc_fields().items() if k != "Mesure"}
    fields["Mesure"] = " "
    mc = plan.render_instruction("act_main_courante_event", fields)
    assert "/login?agent=1 (that is the whole address, without any final dot)" in mc
    assert "'Nouvel évènement'" in mc and "Click in 'Parc' and type 1022" in mc
    # no diffusion=1 here: the switch is OFF, the idempotent button sets it ON first
    assert "'Activer la diffusion groupe' once (it only switches the broadcast on" in mc
    assert "'ENVOYÉE (CLOS) · 4 lignes ROBOT'" in mc and "do not enter a resume time" in mc


def test_main_courante_retry_opens_the_prefilled_address():
    import re

    fields = _mc_fields()
    text = plan.render_retry_instruction("act_main_courante_event", fields)
    urls = re.findall(r"(\S+) \(that is the whole address", text)
    assert len(urls) == 2 and urls[0] == urls[1]  # opened first, and again after the list check
    _check_mc_prefill_url(urls[0], fields)
    assert text.startswith(f"Go to {urls[0]} ")
    assert urls[0] == plan.render_instruction("act_main_courante_event", fields).split()[2]
    # a partial event left by the first attempt is finished, never duplicated
    assert "click the logo 'MyOpsEvent'" in text and "never create a second event" in text
    assert "must show the label CLOS" in text and "skip the broadcast click if it already does" in text
    assert "'ENVOYÉE (CLOS) · 4 lignes ROBOT'" in text and "'Journal ROBOT' shows its 4 lines" in text
    assert "never click 'Enregistrer – Évènement'" in text


def test_main_courante_retry_needs_every_field():
    fields = _mc_fields()
    assert plan.render_retry_instruction("act_main_courante_event", {**fields, "Parc": ""}) is None
    missing = {k: v for k, v in fields.items() if k != "Mesure"}
    assert plan.render_retry_instruction("act_main_courante_event", missing) is None


def test_reasons_override_coded_ones(saeiv_state):
    actions = plan.build_actions(saeiv_state, {"act_hold_1003": "Claude wrote this reason."})
    assert _by_id(actions)["act_hold_1003"].reason == "Claude wrote this reason."
    assert _by_id(actions)["act_call_supervisor"].reason == load_secours()["actions"][4]["reason"]
    # reasons for unknown ids are ignored
    assert plan.build_actions(saeiv_state, {"act_unknown": "x"})[0].reason.startswith("Tram 1003")


# ---------------------------------------------------------------- action.edit


def test_edit_rerenders_instruction_and_title(saeiv_state):
    hold = _by_id(plan.build_actions(saeiv_state))["act_hold_1003"]
    edited = plan.apply_edit(hold, {"Durée (mn)": "15"})
    assert edited.fields["Durée (mn)"] == "15"
    assert "&duree=15 " in edited.instruction and "'PRÊT À VALIDER · Rame 1003 - T204 · Arrêt GOD · Durée 15 mn'" in edited.instruction
    assert edited.id == hold.id and edited.status == "proposed"
    assert hold.fields["Durée (mn)"] == "10"  # the original is untouched


def test_edit_hold_stop_updates_title(saeiv_state):
    hold = _by_id(plan.build_actions(saeiv_state))["act_hold_1003"]
    edited = plan.apply_edit(hold, {"Arrêt": "DAR - Darcy"})
    assert edited.title == "Hold tram 1003 at Darcy"
    assert "&arret=DAR%20-%20Darcy&" in edited.instruction and "Arrêt DAR · Durée" in edited.instruction


def test_edit_passenger_message(saeiv_state):
    siv = _by_id(plan.build_actions(saeiv_state))["act_passenger_message"]
    edited = plan.apply_edit(siv, {"Message": 'T2 "cut" at République.  Use buses. '})
    assert edited.fields["Message"] == "T2 \"cut\" at République. Use buses."
    # double quotes would end the quoted text early: the instruction keeps single quotes; the
    # pre-filled address carries the exact edited text, encoded
    assert "holds exactly: \"T2 'cut' at République. Use buses.\"," in edited.instruction
    assert "&texte=T2%20%22cut%22%20at%20R%C3%A9publique.%20Use%20buses.&" in edited.instruction
    assert f"texte {len(edited.fields['Message'])} caractères" in edited.instruction


@pytest.mark.parametrize(
    "fields",
    [
        {"Nope": "x"},
        {"Durée (mn)": ""},
        {"Durée (mn)": "ten"},
        {"Durée (mn)": "0"},
    ],
)
def test_edit_rejects_invalid(saeiv_state, fields):
    hold = _by_id(plan.build_actions(saeiv_state))["act_hold_1003"]
    with pytest.raises(plan.EditError):
        plan.apply_edit(hold, fields)


def test_edit_rejects_overlong_message(saeiv_state, monkeypatch):
    siv = _by_id(plan.build_actions(saeiv_state))["act_passenger_message"]
    monkeypatch.setenv("PASSENGER_MESSAGE_MAX", "50")
    assert settings.passenger_message_max() == 50
    with pytest.raises(plan.EditError):
        plan.apply_edit(siv, {"Message": "x" * 51})


def test_supervisor_call_cannot_be_edited(saeiv_state):
    call = _by_id(plan.build_actions(saeiv_state))["act_call_supervisor"]
    with pytest.raises(plan.EditError):
        plan.apply_edit(call, {"Talky": "70"})
