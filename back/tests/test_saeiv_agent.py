"""SAEIV agent instructions (hold, partial termini, cancel an order) and their pre-filled retries."""

import re
from urllib.parse import parse_qs, urlparse

from app import config, saeiv_agent as s
from app.cerveau import plan

HOLD = {"Rame": "1003 - T204", "Arrêt": "GOD - Godrans Les Halles", "Durée (mn)": "10"}
TERMINUS = {
    "Ligne": "T2",
    "Arrêt de terminus partiel (A - Aller)": "REP - République",
    "Arrêt de terminus partiel (R - Retour)": "NAT - Nation",
}
OPTION = "18:43 - Franchissement 1015 - République V1 - Reprise normale (radio)"
WHOLE = "(that is the whole address, without any final dot)"


def _query(url: str) -> dict:
    """Query of a SAEIV address; checks it points at the configured SAEIV, on its root page."""
    parsed = urlparse(url)
    base = urlparse(config.SAEIV_URL)
    assert (parsed.scheme, parsed.netloc) == (base.scheme, base.netloc)
    assert parsed.path == base.path.rstrip("/") + "/"
    return parse_qs(parsed.query)


def _common(text: str) -> None:
    assert "developer tools" not in text and "page source" not in text  # in the knowledge sheet
    assert ". (that is" not in text  # no sentence dot glued to an address
    assert "request_confirmation" in text and "only if it is approved" in text
    # first attempt opens the pre-filled dialog: no menu clicking, no field filled by hand first
    assert "Open the 'Régulation' menu" not in text and "In the 'Rame' list choose" not in text


def _urls(text: str) -> list[str]:
    return re.findall(r"(\S+/\?agent=1\S*) \(that is", text)


def _banner_rules(text: str) -> None:
    """The décor's agent mode (7 November, PR #1): the summary starts with the verdict, a green banner
    replaces the dialog after 'Valider'; in the real run the agent clicked the old summary 8 times."""
    assert "starts with 'PRÊT À VALIDER'" in text and "answer right away" in text
    assert "never click them" not in text  # the look-alikes to never click are in the knowledge sheet
    assert "· PRÊT À VALIDER'" not in text  # the verdict is no longer at the end of the line


def test_hold_instruction_opens_the_prefilled_dialog_first():
    text = s.hold_instruction(HOLD)
    _common(text)
    _banner_rules(text)
    (url,) = _urls(text)
    assert text.startswith(f"Go to {url} {WHOLE}")
    q = _query(url)
    assert q["agent"] == ["1"] and q["action"] == ["retenue"]
    assert q["rame"] == ["1003 - T204"] and q["arret"] == ["GOD - Godrans Les Halles"] and q["duree"] == ["10"]
    assert "'Retenue à quai…' dialog already filled in" in text
    assert "reads 'PRÊT À VALIDER · Rame 1003 - T204 · Arrêt GOD · Durée 10 mn'" in text
    assert "starts with 'NON PRÊT', set the field it names by hand" in text and "'Durée (mn)' 10" in text
    assert "click 'Valider' only once" in text
    assert "banner '✓ ORDRE CRÉÉ : Retenue à quai 1003 à GOD (10 mn) (hh:mm)'" in text
    assert "'Annuler un ordre…'" not in text  # the existing-order check is for retries only


def test_terminus_instruction_opens_one_dialog_for_both_termini():
    """saeiv-regulation PR #1: `arret2`/`sens2` put both partial termini in one dialog; one 'Valider'
    creates the two orders, so one address and one confirmation."""
    text = s.terminus_instruction(TERMINUS)
    _common(text)
    _banner_rules(text)
    (url,) = _urls(text)
    assert text.startswith(f"Go to {url} {WHOLE}")
    q = _query(url)
    assert q["action"] == ["terminus"] and q["ligne"] == ["T2"]
    assert q["arret"] == ["REP - République"] and q["sens"] == ["A - Aller"]
    assert q["arret2"] == ["NAT - Nation"] and q["sens2"] == ["R - Retour"]
    assert "R%C3%A9publique" in url and "&arret2=NAT%20-%20Nation&sens2=R%20-%20Retour" in url
    assert "reads 'PRÊT À VALIDER · Ligne T2 · Arrêt REP · Sens A - Aller + Arrêt NAT · Sens R - Retour'" in text
    assert "'2e arrêt de terminus partiel' 'NAT - Nation', '2e sens' 'R - Retour'" in text
    assert "'Ligne' 'T2' first" in text  # without the line the dialog stays on T1
    assert text.count("request_confirmation") == 2  # one before 'Valider', one more only if the 2nd TP failed
    assert "one 'Valider' click creates the two orders" in text
    assert "banner '✓ ORDRES CRÉÉS : Terminus partiel T2 à REP (A) (hh:mm) + Terminus partiel T2 à NAT (R) (hh:mm)'" in text
    assert "'1er TP créé, 2e en erreur'" in text and "it only sends the second one" in text
    assert "Then go to" not in text


def test_cancel_instruction_opens_the_dialog_with_the_order_chosen():
    text = s.cancel_instruction(OPTION)
    _common(text)
    _banner_rules(text)
    (url,) = _urls(text)
    q = _query(url)
    assert q["action"] == ["annuler"] and q["ordre"] == [OPTION]  # the ':' of 'HH:MM' survives the encoding
    assert "18%3A43%20-%20Franchissement" in url and "R%C3%A9publique" in url
    assert "'Annuler un ordre…' dialog with the order already chosen" in text
    assert f"reads 'PRÊT À VALIDER · Ordre {OPTION}'" in text
    assert "'Aucun ordre en cours'" in text and "already cancelled" in text
    assert "banner '✓ ORDRE ANNULÉ : Franchissement 1015 - République V1 - Reprise normale (radio) (hh:mm)'" in text


def test_hold_retry_opens_the_prefilled_dialog_after_checking_for_an_existing_order():
    text = s.hold_retry(HOLD)
    _banner_rules(text)
    first = re.match(r"Go to (\S+) \(that is", text).group(1)
    url = re.search(r"this address (\S+) \(that is", text).group(1)
    assert first.endswith("/?agent=1") and not url.endswith(".")
    q = _query(url)
    assert q["agent"] == ["1"] and q["action"] == ["retenue"]
    assert q["rame"] == ["1003 - T204"] and q["arret"] == ["GOD - Godrans Les Halles"] and q["duree"] == ["10"]
    assert "%20" in url and "&arret=GOD%20-%20Godrans%20Les%20Halles" in url
    # an order left by the first attempt is spotted in 'Annuler un ordre…' and not duplicated
    assert "'Annuler un ordre…'" in text and "'Retenue à quai 1003 à GOD (10 mn)'" in text
    assert "without clicking its 'Valider'" in text
    assert "reads 'PRÊT À VALIDER · Rame 1003 - T204 · Arrêt GOD · Durée 10 mn'" in text


def test_terminus_retry_creates_only_what_is_missing():
    text = s.terminus_retry(TERMINUS)
    assert text.startswith(f"Go to {s.agent_url()} {WHOLE}")
    assert "'Terminus partiel T2 à REP (A)'" in text and "'Terminus partiel T2 à NAT (R)'" in text
    urls = re.findall(r"(\S+action=terminus\S+) \(that is", text)
    assert len(urls) == 3 and not any(u.endswith(".") for u in urls)
    both, a, r = (_query(u) for u in urls)
    # both missing: the two-termini address; one missing: that terminus alone, as before
    assert both["arret"] == ["REP - République"] and both["arret2"] == ["NAT - Nation"] and both["sens2"] == ["R - Retour"]
    assert a["ligne"] == ["T2"] and a["arret"] == ["REP - République"] and a["sens"] == ["A - Aller"] and "arret2" not in a
    assert r["ligne"] == ["T2"] and r["arret"] == ["NAT - Nation"] and r["sens"] == ["R - Retour"] and "arret2" not in r
    assert "R%C3%A9publique" in urls[0]
    assert "If both are missing" in text and "If only 'Terminus partiel T2 à REP (A)' is missing" in text
    assert "If both orders already exist, validate nothing" in text
    assert "'PRÊT À VALIDER · Ligne T2 · Arrêt REP · Sens A - Aller + Arrêt NAT · Sens R - Retour'" in text
    assert "'PRÊT À VALIDER · Ligne T2 · Arrêt REP · Sens A - Aller'" in text
    assert "'PRÊT À VALIDER · Ligne T2 · Arrêt NAT · Sens R - Retour'" in text
    assert text.count("request_confirmation") == 3  # one per possible 'Valider'
    assert "'✓ ORDRES CRÉÉS : … + …'" in text
    assert "· PRÊT À VALIDER'" not in text


def test_cancel_retry_reuses_the_prefilled_address():
    # an order already cancelled shows 'NON PRÊT' there, so the same text is safe to repeat
    assert s.cancel_retry(OPTION) == s.cancel_instruction(OPTION)
    assert s.cancel_retry(f"  {OPTION} ") == s.cancel_instruction(OPTION)


def test_retries_need_every_field():
    assert s.hold_retry({**HOLD, "Durée (mn)": ""}) is None
    assert s.hold_retry({"Rame": "1003 - T204"}) is None
    assert s.terminus_retry({**TERMINUS, "Ligne": ""}) is None
    assert s.terminus_retry({"Ligne": "T2"}) is None
    assert s.cancel_retry("") is None and s.cancel_retry("   ") is None


def test_first_attempt_and_retry_open_the_same_prefilled_addresses():
    assert _urls(s.hold_retry(HOLD))[-1] == _urls(s.hold_instruction(HOLD))[0]
    assert _urls(s.terminus_retry(TERMINUS))[1] == _urls(s.terminus_instruction(TERMINUS))[0]


def test_plan_dispatches_the_saeiv_actions():
    assert plan.render_instruction("act_hold_1003", HOLD) == s.hold_instruction(HOLD)
    assert plan.render_instruction("act_partial_terminus_t2", TERMINUS) == s.terminus_instruction(TERMINUS)
    assert plan.render_retry_instruction("act_hold_1003", HOLD) == s.hold_retry(HOLD)
    assert plan.render_retry_instruction("act_partial_terminus_t2", TERMINUS) == s.terminus_retry(TERMINUS)
    assert plan.render_retry_instruction("act_cancel_pass_1015", {"Ordre": OPTION}) == s.cancel_retry(OPTION)
    assert plan.render_retry_instruction("act_call_supervisor", {}) is None
