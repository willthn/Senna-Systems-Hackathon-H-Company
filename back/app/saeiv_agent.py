"""H-agent instructions for the SAEIV actions (hold, partial termini, cancel an order).

The SAEIV serves an agent mode (`?agent=1`, delivered by its maintainers, contrat/libelles-saeiv.md
section 6): larger controls, a plain-text 'Résumé' line above 'Valider' that STARTS with the verdict
('PRÊT À VALIDER · Rame 1003 - T204 · …' or 'NON PRÊT : <reason> · …'), a '✓ PRÊT' label next to a
green 'Valider', addresses that open a dialog already filled in and validate nothing
(`action=retenue|terminus|annuler`, two partial termini in one address with `arret2`/`sens2`), and
after 'Valider' a green banner ('✓ ORDRE CRÉÉ : …', '✓ ORDRES CRÉÉS : … + …', '✓ ORDRE ANNULÉ : …')
that replaces the dialog. Every attempt opens those pre-filled addresses (the first one too: filling
the form by hand cost a failed first attempt on 'Durée (mn)' in the real run); a retry first checks,
without validating, what the earlier attempt already created. Everything stays computer use: the
agent reads the summary and clicks 'Valider' itself after the confirmation, no API call.

In the real run of 7 November the agent clicked the old green summary block 8 times after 'Valider'
(it took it for a button) and its 'Valider' click landed on the Alerte window: the décor now keeps
the summary as plain text and the dialog above the Alerte, and these instructions say to answer as
soon as the banner shows and never to click the summary or the banner.

Neutral module (depends on `config` only): the brain (`cerveau/plan.py`) and the safety wiring
(`appels/flows.py`, the cancel action) both use it, so neither imports the other.

Order labels in the 'Ordre' list are `HH:MM - <libellé>`; the libellés the SAEIV gives its orders were
observed on the live SAEIV: 'Retenue à quai 1003 à GOD (10 mn)', 'Terminus partiel T2 à REP (A)'.
"""

from urllib.parse import quote

from . import config

_WHOLE_ADDRESS = "(that is the whole address, without any final dot)"
_CONFIRM = (
    "Before the final click, call request_confirmation with what you filled in (every field value as "
    "plain text), and click 'Valider' only once, and only if it is approved."
)
_CLOSE_WITHOUT_VALIDATING = (
    "close that dialog without clicking its 'Valider' (for example with the key Escape or its own close control)"
)


def agent_url(query: str = "") -> str:
    return config.SAEIV_URL.rstrip("/") + "/?agent=1" + query


def code_of(label: str) -> str:
    """'GOD - Godrans Les Halles' -> 'GOD'; '1003 - T204' -> '1003'."""
    return label.split(" - ", 1)[0].strip()


def _q(value: str) -> str:
    return quote(value, safe="")


def _summary(*parts: str) -> str:
    """The 'Résumé' text when everything is ready: the verdict first, then the fields."""
    return " · ".join(("PRÊT À VALIDER", *parts))


def _check(parts: tuple[str, ...], fix: str) -> str:
    return (
        f"Check that the line 'Résumé' above 'Valider' starts with 'PRÊT À VALIDER' and reads "
        f"'{_summary(*parts)}'. If it starts with 'NON PRÊT', {fix}; otherwise change nothing. "
    )


def _after(banner: str) -> str:
    return (
        f" After the click the dialog closes and a green banner '{banner}' appears in its place: that is "
        f"the result, answer right away with its text."
    )


# ------------------------------------------------------------------ hold ('Retenue à quai…')


def _hold_url(rame: str, arret: str, duree: str) -> str:
    return agent_url(f"&action=retenue&rame={_q(rame)}&arret={_q(arret)}&duree={_q(duree)}")


def _prefilled(dialog: str) -> str:
    return f"It opens the '{dialog}' dialog already filled in. "


def _hold_parts(rame: str, arret: str, duree: str) -> tuple[str, str, str]:
    return (f"Rame {rame}", f"Arrêt {code_of(arret)}", f"Durée {duree} mn")


def _hold_banner(rame: str, arret: str, duree: str) -> str:
    return f"✓ ORDRE CRÉÉ : Retenue à quai {code_of(rame)} à {code_of(arret)} ({duree} mn) (hh:mm)"


def hold_instruction(f: dict[str, str]) -> str:
    """First attempt: open the pre-filled 'Retenue à quai…' dialog, check the summary, confirm, click."""
    rame, arret, duree = f["Rame"], f["Arrêt"], f["Durée (mn)"]
    return (
        f"Go to {_hold_url(rame, arret, duree)} {_WHOLE_ADDRESS}. {_prefilled('Retenue à quai…')}"
        + _check(
            _hold_parts(rame, arret, duree),
            f"set the field it names by hand ('Rame' '{rame}', 'Arrêt' '{arret}', 'Durée (mn)' {duree})",
        )
        + _CONFIRM
        + _after(_hold_banner(rame, arret, duree))
    )


def hold_retry(f: dict[str, str]) -> str | None:
    rame, arret, duree = f.get("Rame", "").strip(), f.get("Arrêt", "").strip(), f.get("Durée (mn)", "").strip()
    if not (rame and arret and duree):
        return None
    stop = code_of(arret)
    libelle = f"Retenue à quai {code_of(rame)} à {stop} ({duree} mn)"
    url = _hold_url(rame, arret, duree)
    return (
        f"Go to {agent_url()} {_WHOLE_ADDRESS}. "
        "Before anything, open the 'Régulation' menu, click 'Annuler un ordre…' and read the list "
        f"'Ordre' without validating: if an option ends with '{libelle}', the hold already exists: "
        f"{_CLOSE_WITHOUT_VALIDATING} and just answer. Otherwise {_CLOSE_WITHOUT_VALIDATING}, then go to "
        f"this address {url} {_WHOLE_ADDRESS}: it opens 'Retenue à quai' already filled in. "
        + _check(_hold_parts(rame, arret, duree), "set the field it names by hand")
        + _CONFIRM
        + _after(_hold_banner(rame, arret, duree))
    )


# ------------------------------------------------------------------ partial termini


def _terminus_url(line: str, stop: str, sens: str) -> str:
    return agent_url(f"&action=terminus&ligne={_q(line)}&arret={_q(stop)}&sens={_q(sens)}")


def _two_termini_url(line: str, a_stop: str, r_stop: str) -> str:
    """One address, one dialog, one 'Valider' for both partial termini (`arret2`, `sens2`)."""
    return _terminus_url(line, a_stop, "A - Aller") + f"&arret2={_q(r_stop)}&sens2={_q('R - Retour')}"


def _tp_libelle(line: str, stop: str, sens: str) -> str:
    return f"Terminus partiel {line} à {code_of(stop)} ({sens[0]})"


def terminus_instruction(f: dict[str, str]) -> str:
    """First attempt: one pre-filled 'Terminus partiel…' dialog for both directions, one confirmation,
    one 'Valider' that creates the two orders (SAEIV agent mode, `arret2`/`sens2`)."""
    line = f["Ligne"]
    a_stop = f["Arrêt de terminus partiel (A - Aller)"]
    r_stop = f["Arrêt de terminus partiel (R - Retour)"]
    return (
        f"Go to {_two_termini_url(line, a_stop, r_stop)} {_WHOLE_ADDRESS}. It opens the 'Terminus partiel…' "
        "dialog already filled in with both termini (the fields '2e arrêt de terminus partiel' and "
        "'2e sens' hold the second one); one 'Valider' click creates the two orders. "
        + _check(
            (f"Ligne {line}", f"Arrêt {code_of(a_stop)}", f"Sens A - Aller + Arrêt {code_of(r_stop)} · Sens R - Retour"),
            f"set the field it names by hand ('Ligne' '{line}' first, then 'Arrêt de terminus partiel' "
            f"'{a_stop}', 'Sens' 'A - Aller', '2e arrêt de terminus partiel' '{r_stop}', '2e sens' 'R - Retour')",
        )
        + _CONFIRM
        + _after(
            f"✓ ORDRES CRÉÉS : {_tp_libelle(line, a_stop, 'A')} (hh:mm) + {_tp_libelle(line, r_stop, 'R')} (hh:mm)"
        )
        + " If instead the dialog stays open with a red message starting '1er TP créé, 2e en erreur', the "
        "first terminus exists and only the second is missing: call request_confirmation again and click "
        "'Valider' once more (it only sends the second one)."
    )


def terminus_retry(f: dict[str, str]) -> str | None:
    """Check 'Annuler un ordre…' for the orders an earlier attempt created, then create what is missing:
    both with the two-termini address, or the one missing terminus with its one-terminus address."""
    line = f.get("Ligne", "").strip()
    a_stop = f.get("Arrêt de terminus partiel (A - Aller)", "").strip()
    r_stop = f.get("Arrêt de terminus partiel (R - Retour)", "").strip()
    if not (line and a_stop and r_stop):
        return None
    a_code, r_code = code_of(a_stop), code_of(r_stop)
    lib_a, lib_r = _tp_libelle(line, a_stop, "A"), _tp_libelle(line, r_stop, "R")
    url_both = _two_termini_url(line, a_stop, r_stop)
    url_a = _terminus_url(line, a_stop, "A - Aller")
    url_r = _terminus_url(line, r_stop, "R - Retour")
    confirm = _CONFIRM[0].lower() + _CONFIRM[1:]
    return (
        f"Go to {agent_url()} {_WHOLE_ADDRESS}. "
        "Before anything, open the 'Régulation' menu, click 'Annuler un ordre…' and read the list "
        f"'Ordre' without validating, to see which of these two orders already exist: '{lib_a}' and "
        f"'{lib_r}'; then {_CLOSE_WITHOUT_VALIDATING}. "
        f"If both are missing, go to {url_both} {_WHOLE_ADDRESS}: it opens 'Terminus partiel' already "
        "filled in with both termini; check that the line "
        f"'Résumé' starts with 'PRÊT À VALIDER' and reads '{_summary(f'Ligne {line}', f'Arrêt {a_code}', f'Sens A - Aller + Arrêt {r_code} · Sens R - Retour')}', "
        f"then {confirm} That single click creates the two orders. "
        f"If only '{lib_a}' is missing, go to {url_a} {_WHOLE_ADDRESS}: the line 'Résumé' must read "
        f"'{_summary(f'Ligne {line}', f'Arrêt {a_code}', 'Sens A - Aller')}', then {confirm} "
        f"If only '{lib_r}' is missing, go to {url_r} {_WHOLE_ADDRESS}: the line 'Résumé' must read "
        f"'{_summary(f'Ligne {line}', f'Arrêt {r_code}', 'Sens R - Retour')}', then {confirm} "
        "If both orders already exist, validate nothing and just answer. After a click the dialog closes "
        "and a green banner '✓ ORDRES CRÉÉS : … + …' (or '✓ ORDRE CRÉÉ : …' for a single terminus) appears "
        "in its place: that is the result, answer right away with its text."
    )


# ------------------------------------------------------------------ cancel an order


def cancel_instruction(option: str) -> str:
    """First attempt: open 'Annuler un ordre…' with the order already chosen, confirm, click."""
    url = agent_url(f"&action=annuler&ordre={_q(option)}")
    libelle = option.split(" - ", 1)[1] if " - " in option else option
    return (
        f"Go to {url} {_WHOLE_ADDRESS}. It opens the 'Annuler un ordre…' dialog with the order "
        f"already chosen. "
        f"Check that the line 'Résumé' above 'Valider' starts with 'PRÊT À VALIDER' and reads "
        f"'{_summary(f'Ordre {option}')}'. If it starts with 'NON PRÊT' because the order is not found, or "
        "the list says 'Aucun ordre en cours', the order is already cancelled: validate nothing and just "
        "answer. "
        f"{_CONFIRM}"
        + _after(f"✓ ORDRE ANNULÉ : {libelle} (hh:mm)")
    )


def cancel_retry(option: str) -> str | None:
    """Same pre-filled address: an order already cancelled shows 'NON PRÊT', so nothing is repeated."""
    option = (option or "").strip()
    if not option:
        return None
    return cancel_instruction(option)
