"""The five actions of proc_tram_breakdown: computed from the SAEIV state and rendered
from coded templates. Claude never writes an `instruction`: the exact H-agent text
uses the verified legacy labels (contrat/libelles-*.md), so only coded code touches it.

Pure functions, no I/O except reading config URLs at render time.
"""

import logging
from dataclasses import dataclass
from urllib.parse import quote

from .. import config, saeiv_agent
from ..contract import Action
from . import settings
from .procedures import load_secours

logger = logging.getLogger(__name__)

ACTION_IDS = (
    "act_hold_1003",  # id is act_hold_<parc>; 1003 is the demo tram
    "act_partial_terminus_t2",
    "act_passenger_message",
    "act_main_courante_event",
    "act_call_supervisor",
)
HOLD_PREFIX = "act_hold_"
TERMINUS_ID = "act_partial_terminus_t2"
SIV_ID = "act_passenger_message"
MC_ID = "act_main_courante_event"
CALL_ID = "act_call_supervisor"
CANCEL_ID = "act_cancel_pass_1015"  # proposed by the safety wiring (appels/flows.py), run by W3

# Passengers on board (docs/PROJECT-PLAN.md: "about 80", W4a's block text uses {"1022": 80}).
PASSENGERS = {"1022": 80}

# Partial terminus per blocked section: (line, de, a) -> (stop for Aller, stop for Retour).
# No turn-back data exists in the décors, so this is a small hand-written table.
PARTIAL_TERMINI = {("T2", "REP", "DRA"): ("REP", "NAT")}

# The demo hold (docs/PROJECT-PLAN.md: 1003 at GOD). Pinned by default (HOLD_PIN) and the fallback when the SAEIV
# state cannot tell us; `HOLD_PIN=off` picks the tram from the live state instead (`find_hold_tram`).
DEFAULT_HOLD = {"parc": "1003", "sv": "T204", "line": "T2", "stop": "GOD", "ahead": "1015", "voie": 1}
DEFAULT_SECTION = {"line": "T2", "de": "REP", "a": "DRA", "voie": 1}
DEFAULT_STOP_NAMES = {
    "REP": "République",
    "DRA": "Drapeau",
    "GOD": "Godrans Les Halles",
    "NAT": "Nation",
    "CHE": "Chenôve Centre",
    "VLM": "Dijon Valmy",
}

SUPERVISOR = {"Contact": "David MERCIER", "Talky": "68"}


# ------------------------------------------------------------------ SAEIV helpers


def _line_stops(state: dict | None, line: str) -> list[dict]:
    stops = ((state or {}).get("lignes") or {}).get(line)
    return [s for s in stops or [] if isinstance(s, dict) and "code" in s]


def _stop_name(state: dict | None, line: str, code: str) -> str:
    for stop in _line_stops(state, line):
        if stop["code"] == code:
            return stop.get("nom", code)
    return DEFAULT_STOP_NAMES.get(code, code)


def _stop_label(state: dict | None, line: str, code: str) -> str:
    """'GOD - Godrans Les Halles' (code - name), the SAEIV list format."""
    return f"{code} - {_stop_name(state, line, code)}"


def _ordered(state: dict | None, line: str, sens: str) -> list[str]:
    codes = [s["code"] for s in _line_stops(state, line)]
    return codes if sens == "A" else list(reversed(codes))


def _progress(order: list[str], rame: dict) -> float | None:
    """Position along the direction of travel: stop index, +0.5 when running to `vers`."""
    pos = rame.get("position")
    if pos not in order:
        return None
    return order.index(pos) + (0.5 if rame.get("vers") else 0.0)


def _next_stop(order: list[str], rame: dict) -> str | None:
    """The next stop ahead of the tram, never one it has already passed."""
    vers = rame.get("vers")
    if vers:
        return vers if vers in order else None
    pos = rame.get("position")
    if pos not in order:
        return None
    i = order.index(pos)
    return order[i + 1] if i + 1 < len(order) else None


@dataclass
class Situation:
    """What the SAEIV state says about the blocked section."""

    broken: str
    line: str
    sens: str
    voie: int
    de: str
    a: str
    de_name: str
    a_name: str
    service: str
    hold: dict  # parc, sv, line, stop, ahead, voie — see DEFAULT_HOLD
    termini: tuple[str, str]  # (Aller stop code, Retour stop code)
    stop_names: dict[str, str]  # code -> name for the stops used by the actions
    from_state: bool  # False when everything comes from the defaults

    def label(self, code: str) -> str:
        return f"{code} - {self.stop_names.get(code, DEFAULT_STOP_NAMES.get(code, code))}"


def _default_situation(state: dict | None = None) -> Situation:
    names = dict(DEFAULT_STOP_NAMES)
    termini = PARTIAL_TERMINI[("T2", "REP", "DRA")]
    return Situation(
        broken="1022",
        line="T2",
        sens="A",
        voie=1,
        de="REP",
        a="DRA",
        de_name=names["REP"],
        a_name=names["DRA"],
        service="T209",
        hold=dict(DEFAULT_HOLD),
        termini=termini,
        stop_names=names,
        from_state=False,
    )


def find_hold_tram(state: dict, broken: dict, de: str) -> dict | None:
    """Next tram behind the broken one (same line / direction / track), held at the
    next stop ahead of it.

    A tram whose next stop is the section entrance (`de`) or beyond is skipped: the
    closed signal already stops it there, and the safety rule guards that signal. The
    hold goes to the first tram further back, whose next stop is strictly before the
    entrance, so its passengers wait at a platform instead of in the queue.
    """
    line, sens, voie = broken.get("ligne"), broken.get("sens"), broken.get("voie")
    order = _ordered(state, line, sens)
    mine = _progress(order, broken)
    if mine is None or de not in order:
        return None
    entrance = order.index(de)
    behind = []
    for rame in state.get("rames") or []:
        if rame.get("parc") == broken.get("parc"):
            continue
        if (rame.get("ligne"), rame.get("sens"), rame.get("voie")) != (line, sens, voie):
            continue
        prog = _progress(order, rame)
        if prog is not None and prog < mine:
            behind.append((prog, rame))
    behind.sort(key=lambda item: item[0], reverse=True)  # closest first
    ahead = broken.get("parc")
    for _, rame in behind:
        stop = _next_stop(order, rame)
        if stop is not None and order.index(stop) < entrance:
            return {
                "parc": str(rame["parc"]),
                "sv": str(rame.get("sv", "")),
                "line": line,
                "stop": stop,
                "ahead": str(ahead),
                "voie": voie,
            }
        ahead = rame.get("parc")  # this one is held by the signal; the next is "behind" it
    return None


def analyse(state: dict | None) -> Situation:
    """Situation from the SAEIV state; any gap falls back to the docs/PROJECT-PLAN.md defaults."""
    if not isinstance(state, dict):
        return _default_situation()
    try:
        rames = state.get("rames") or []
        broken = next((r for r in rames if r.get("etat") == "panne"), None) or next(
            (r for r in rames if str(r.get("parc")) == "1022"), None
        )
        if broken is None:
            return _default_situation()
        line = broken["ligne"]
        sections = state.get("sections_occupees") or []
        section = next((s for s in sections if s.get("ligne") == line), None) or (
            sections[0] if sections else {}
        )
        de = section.get("de") or broken.get("position")
        a = section.get("a") or broken.get("vers")
        if not de or not a:
            return _default_situation()
        if settings.hold_pinned():
            hold = dict(DEFAULT_HOLD)  # HOLD_PIN: the same hold every time, whatever the tram positions
        else:
            hold = find_hold_tram(state, broken, de) or dict(DEFAULT_HOLD)
        termini = PARTIAL_TERMINI.get((line, de, a), (de, a))
        used = {de, a, hold["stop"], *termini}
        names = {code: _stop_name(state, line, code) for code in used}
        return Situation(
            broken=str(broken["parc"]),
            line=line,
            sens=broken.get("sens", "A"),
            voie=int(section.get("voie") or broken.get("voie") or 1),
            de=de,
            a=a,
            de_name=names[de],
            a_name=names[a],
            service=str(broken.get("sv", "")),
            hold=hold,
            termini=termini,
            stop_names=names,
            from_state=True,
        )
    except Exception:
        logger.exception("SAEIV state unusable, using the default situation")
        return _default_situation()


# ------------------------------------------------------------------ rendering


def _name_of(label: str) -> str:
    """'REP - République' -> 'République'."""
    return label.split(" - ", 1)[1] if " - " in label else label


def _join_and(items: list[str]) -> str:
    quoted = [f"'{i}'" for i in items]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + f" and {quoted[-1]}"


def _clean_text(value: str) -> str:
    """Typed-by-hand text goes between double quotes in the instruction."""
    return " ".join(value.replace('"', "'").split())


def _siv_url() -> str:
    return config.SIV_URL.rstrip("/") + "/"


# Agent mode of the SIV (information-voyageur AGENT-MODE.md, `?agent=1`): large controls, buttons
# that SET a state instead of toggling it, a live summary line above 'Envoyer', and an address that
# pre-fills the whole form (`ligne`, `texte`, `supports`, `bornes=ligne:T2`) and sends nothing.
# Every attempt opens that address when the bornes are a whole line; otherwise the manual path stays.
SIV_DEMO_SUPPORTS = frozenset({"BIV TRAM", "BIV WEB", "VEH TTS"})
# 'Bornes' value -> (line, number of bornes the button 'Sélectionner toute la ligne X' selects).
SIV_WHOLE_LINES = {"Toute la ligne T2": ("T2", 42), "Toute la ligne T1": ("T1", 34)}


def _siv_agent_url(query: str = "") -> str:
    return config.SIV_URL.rstrip("/") + "/?agent=1" + query


_SIV_NO_DEVTOOLS = (
    "Use only the page's own controls: never open the developer tools, never view the page source "
    "and never fetch the page by its address. "
)

# After 'Envoyer' the SIV empties the form, so its summary line turns to 'NON PRÊT': an agent that
# reads it may think the send failed and send again (a duplicate). The status line keeps the proof
# (checked on the SIV: the text stays until the next action, no timer).
def _siv_after_send(supports: list[str], count: int | None) -> str:
    bornes = f"{count} bornes" if count else "<N> bornes"
    return (
        "After that click the form is emptied and the line 'Résumé avant envoi' turns green and reads "
        f"'ENVOYÉ : msg-… · {', '.join(supports)} · {bornes}' (the status line at the bottom also says "
        "'Message envoyé (msg-…).'): that is the proof, answer right away with that line and do not send "
        "the message again."
    )


def _siv_prefill_url(f: dict[str, str]) -> str | None:
    """The pre-filled 'Messagerie voyageurs' address (SIV AGENT-MODE.md), or None when the bornes are
    not a whole line (`SIV_WHOLE_LINES`) or a field is missing: the manual path is kept then."""
    whole = SIV_WHOLE_LINES.get(f.get("Bornes", "").strip())
    supports = [s.strip() for s in f.get("Supports", "").split(",") if s.strip()]
    if whole is None or not supports or not f.get("Message", "").strip() or not f.get("Ligne"):
        return None
    line, _ = whole
    return _siv_agent_url(
        f"&ligne={quote(f['Ligne'], safe='')}"
        f"&texte={quote(f['Message'], safe='')}"
        f"&supports={quote(','.join(supports), safe=',')}"
        f"&bornes={quote(f'ligne:{line}', safe=':')}"
    )


def _siv_prefilled_instruction(f: dict[str, str], url: str, *, check_first: str = "") -> str:
    """Open the pre-filled window, retype nothing, check the summary, confirm, click 'Envoyer' once.
    Measured on the live SIV (7 November): 3 steps, 24 s, against 12-13 steps, 62 s by hand."""
    line, count = SIV_WHOLE_LINES[f["Bornes"].strip()]
    supports = [s.strip() for s in f["Supports"].split(",") if s.strip()]
    message = f["Message"].strip()
    if set(supports) == SIV_DEMO_SUPPORTS:
        fix = (
            "the buttons 'Cocher les 3 supports de la démo' and "
            f"'Sélectionner toute la ligne {line}' set the supports and the bornes in one click"
        )
    else:
        fix = (
            f"tick each missing support box exactly once, and the button 'Sélectionner toute la ligne "
            f"{line}' sets the bornes in one click"
        )
    return (
        f"Go to {url} (that is the whole address, without any final dot). It opens the 'Messagerie "
        "voyageurs' window already filled in (while it shows 'Chargement…', wait a moment and look "
        f"again). {check_first}"
        f"Check that the radio button 'Ligne' is selected with '{f['Ligne']}', that 'Texte du message' "
        f"holds exactly: \"{_clean_text(f['Message'])}\", and that the line 'Résumé avant envoi' above "
        f"'Envoyer' reads 'Supports : {', '.join(supports)} · {count} bornes · texte {len(message)} "
        f"caractères · PRÊT À ENVOYER'. If something differs, fix only that field with the page's own "
        f"controls ({fix}); otherwise change nothing. "
        "Before clicking 'Envoyer', call request_confirmation with what you see "
        "(every field value as plain text, for example Supports as 'BIV TRAM, BIV WEB, VEH TTS'), "
        "and click 'Envoyer' only once, and only if it is approved. "
        f"{_siv_after_send(supports, count)}"
    )


def _siv_manual_instruction(f: dict[str, str]) -> str:
    """Fallback when the bornes are not a whole line: the agent fills the form itself."""
    supports = [s.strip() for s in f["Supports"].split(",") if s.strip()]
    whole = SIV_WHOLE_LINES.get(f["Bornes"].strip())
    if set(supports) == SIV_DEMO_SUPPORTS:
        supports_text = (
            "Click the button 'Cocher les 3 supports de la démo' once: it sets exactly 'BIV TRAM', "
            "'BIV WEB' and 'VEH TTS', so do not tick those boxes one by one. "
        )
    else:
        supports_text = (
            f"In the row 'Supports :' tick {_join_and(supports)}: click each box exactly once, then "
            "check that exactly those boxes are ticked and no other; if one is missing tick only that "
            "one, and never click a box that is already ticked. "
        )
    if whole is not None:
        line, count = whole
        other = "T1" if line == "T2" else "T2"
        bornes_text = (
            "Tick 'Bornes', then click 'Choisir les bornes'. In the window 'Sélection des bornes' click "
            f"the button 'Sélectionner toute la ligne {line}' once: it selects exactly the {count} bornes "
            f"of the line. Do not click the checkboxes 'Toute la ligne {line}' or 'Toute la ligne {other}' "
            "(stations are shared between T1 and T2, so clicking them removes bornes). The counter in "
            f"that window must read '{count} bornes sélectionnées'. Then click the 'Valider' button of "
            "that window (aria-label 'Valider (sélection des bornes)'). "
        )
    else:
        bornes_text = (
            "Tick 'Bornes', then click 'Choisir les bornes'. "
            f"In the window 'Sélection des bornes' scroll down and tick '{f['Bornes']}': click either its "
            "checkbox or its label exactly once, never both (the second click unticks it again), "
            "then click the 'Valider' button of that window (aria-label 'Valider (sélection des bornes)'). "
            "Check that the counter next to 'Choisir les bornes' now shows a number of bornes (not "
            "'Aucune borne') and that 'Envoyer' is no longer greyed out; if the counter still says "
            "'Aucune borne', open 'Choisir les bornes' again and tick the line once. "
        )
    return (
        f"Go to {_siv_agent_url()} (that is the whole address, without any final dot). This address "
        "turns on the agent mode of the page (larger controls "
        f"and a summary line above 'Envoyer'). {_SIV_NO_DEVTOOLS}"
        "In the 'Messagerie' block click the radio button 'Ligne' (the round button just "
        "under 'Commerciale', on the left of the screen: click its circle once, then check that "
        "the list 'Ligne (champ)' on its right is enabled), "
        f"then choose '{f['Ligne']}' in the list 'Ligne (champ)'. "
        "Click in the text area 'Texte du message' and type exactly: "
        f"\"{_clean_text(f['Message'])}\". "
        f"{supports_text}{bornes_text}"
        "Check that the line 'Résumé avant envoi' above 'Envoyer' ends with 'PRÊT À ENVOYER' and "
        "lists the right supports; if it says 'NON PRÊT', do what it lists. "
        "Before clicking 'Envoyer', call request_confirmation with what you filled in "
        "(every field value as plain text, for example Supports as 'BIV TRAM, BIV WEB, VEH TTS'), "
        "and click 'Envoyer' only once, and only if it is approved. "
        f"{_siv_after_send(supports, whole[1] if whole else None)}"
    )


# Agent mode of the main courante (main-courante AGENT-MODE.md, `?agent=1`): the demo login is
# pre-filled, a button SETS the group broadcast on (the switch toggled), a summary line sits above
# each final button, and /evenements/nouveau?agent=1&... pre-fills the new event form (saves nothing).
# Opened before the login, that address is kept: 'Se connecter' lands on the pre-filled form. Every
# attempt opens it directly; the login page is only a fallback when a field is missing.
_MC_LOGIN_TEXT = (
    "In agent mode the login page signs in by itself with the demo account (if it stays on screen, "
    "click 'Se connecter' once; if its two fields are empty, type 'regul43' in 'Identifiant' and 'demo' "
    "in 'Mot de passe' first). "
)
_MC_NO_DEVTOOLS = (
    "Use only the page's own controls: never open the developer tools, never view the page source "
    "and never fetch the page by its address. "
)
# After the save the page shows the event sheet: the broadcast card is at the top of the right column,
# visible without scrolling, with 'DIFFUSION GROUPE' already ON (`diffusion=1` in the address). Its
# summary follows the ROBOT lines ('ENVOI EN COURS' then 'ENVOYÉE (CLOS) · 4 lignes ROBOT'): the agent
# reads that verdict instead of waiting blindly (real run: 7 of 11 steps were spent after the save).
_MC_READ_VERDICT = (
    "Do not scroll. Then read 'Résumé – Diffusion groupe': while it says 'ENVOI EN COURS', look again "
    "without clicking anything; as soon as it reads 'ENVOYÉE (CLOS) · 4 lignes ROBOT' (the 'Journal "
    "ROBOT' shows its 4 lines), answer with the event number and that verdict. "
)
_MC_AFTER_SAVE = (
    "The event sheet then opens with the line 'Évènement enregistré – n° <id>' at the top of the right "
    "column and, just under it, the card 'Action – Sup RG + RG + sous traitance et PE + sûreté' with "
    "'DIFFUSION GROUPE' already ON: click 'Enregistrer – Diffusion groupe' once (only if its line "
    "'Résumé – Diffusion groupe' says 'BLOQUÉ : activer la diffusion groupe', click 'Activer la diffusion "
    f"groupe' once first). {_MC_READ_VERDICT}"
)
# Manual path (no `diffusion=1` in the address): the switch is OFF, the idempotent button sets it ON.
_MC_AFTER_SAVE_MANUAL = (
    "The event sheet then opens with the line 'Évènement enregistré – n° <id>' at the top of the right "
    "column and, just under it, the card 'Action – Sup RG + RG + sous traitance et PE + sûreté': click "
    "the button 'Activer la diffusion groupe' once (it only switches the broadcast on, it never switches "
    f"it off), then 'Enregistrer – Diffusion groupe' once. {_MC_READ_VERDICT}"
)


def _mc_login_url() -> str:
    return config.MC_URL.rstrip("/") + "/login?agent=1"


def _mc_prefill_url(f: dict[str, str]) -> str | None:
    """The pre-filled new-event address (`diffusion=1`: the broadcast switch is ON once the event is
    saved, nothing sent), or None when a field is missing."""
    keys = (
        ("categorie", "Catégorie principale"),
        ("detaillee", "Catégorie détaillée"),
        ("intitule", "Intitulé"),
        ("parc", "Parc"),
        ("type_nr", "Type de non-réalisation"),
        ("sous_type", "Sous-type de non-réalisation"),
        ("mesure", "Mesure"),
        ("type_mesure", "Type de mesure"),
    )
    if any(not f.get(label, "").strip() for _, label in keys):
        return None
    query = "&".join(f"{param}={quote(f[label], safe='')}" for param, label in keys)
    return config.MC_URL.rstrip("/") + "/evenements/nouveau?agent=1&" + query + "&diffusion=1"


def render_title(action_id: str, fields: dict[str, str], current: str) -> str:
    if action_id.startswith(HOLD_PREFIX):
        parc = fields.get("Rame", "").split(" - ")[0]
        return f"Hold tram {parc} at {_name_of(fields.get('Arrêt', ''))}"
    if action_id == TERMINUS_ID:
        return (
            f"Partial terminus on {fields.get('Ligne', '')} at "
            f"{_name_of(fields.get('Arrêt de terminus partiel (A - Aller)', ''))} and "
            f"{_name_of(fields.get('Arrêt de terminus partiel (R - Retour)', ''))}"
        )
    return current


def render_instruction(action_id: str, fields: dict[str, str]) -> str:
    """The exact text sent to the H agent, built only from coded templates + `fields`."""
    f = fields
    if action_id.startswith(HOLD_PREFIX):
        return saeiv_agent.hold_instruction(f)
    if action_id == TERMINUS_ID:
        return saeiv_agent.terminus_instruction(f)
    if action_id == SIV_ID:
        url = _siv_prefill_url(f)
        return _siv_manual_instruction(f) if url is None else _siv_prefilled_instruction(f, url)
    if action_id == MC_ID:
        url = _mc_prefill_url(f)
        return _mc_manual_instruction(f) if url is None else _mc_prefilled_instruction(f, url)
    if action_id == CALL_ID:
        return (
            f"Senna calls {f.get('Contact', SUPERVISOR['Contact'])} (AVSR, talky "
            f"{f.get('Talky', SUPERVISOR['Talky'])}) with the call_mercier script. "
            "Not sent to an H agent."
        )
    raise KeyError(action_id)


_MC_NEVER = (
    "Never click a button by its visible text 'Enregistrer' alone, never click a button twice, "
    "do not close the event and do not enter a resume time."
)


def _mc_prefilled_instruction(f: dict[str, str], url: str, *, check_first: str = "") -> str:
    """Open the pre-filled new-event address directly (the agent-mode login signs in by itself and keeps
    it), retype nothing, check the card summary, confirm, click only 'Enregistrer – Perte d'exploitation'
    (it saves the event and the measure together), then 'Enregistrer – Diffusion groupe' (the switch is
    already ON with `diffusion=1`) and answer on 'ENVOYÉE (CLOS) · 4 lignes ROBOT'. Replaces 16 steps,
    83-100 s, of filling the form by hand (real run with the previous text: 11 steps, 78 s)."""
    summary = (
        f"Catégorie ✓ · Parc {f['Parc']} ✓ · Perte d'exploitation : {f['Type de non-réalisation']} / "
        f"{f['Sous-type de non-réalisation']} / {f['Mesure']} {f['Type de mesure']} ✓ · PRÊT À ENREGISTRER"
    )
    return (
        f"Go to {url} (that is the whole address, without any final dot). It opens the new event form "
        "already filled in; the login page 'Connexion à la MAIN COURANTE' may show for an instant, it "
        f"signs in by itself. {check_first}"
        f"Check that the line 'Résumé – Perte d'exploitation' reads '{summary}' (if it says 'BLOQUÉ', set "
        "only the field it names by hand; otherwise change nothing). "
        "Before the final clicks, call request_confirmation with what you see (every field value as "
        "plain text), and continue only if it is approved: click the card button "
        "'Enregistrer – Perte d'exploitation' once (it saves the event and the measure together); never "
        "click 'Enregistrer – Évènement'. "
        f"{_MC_AFTER_SAVE}"
        f"{_MC_NEVER}"
    )


def _mc_manual_instruction(f: dict[str, str]) -> str:
    """Fallback when a field needed by the pre-filled address is missing: fill the form by hand."""
    return (
        f"Go to {_mc_login_url()} (that is the whole address, without any final dot). This address "
        "turns on the agent mode of the page (larger controls and a summary line above each final "
        f"button). {_MC_LOGIN_TEXT}{_MC_NO_DEVTOOLS}"
        "Click the icon 'Nouvel évènement' at the top. "
        f"In 'Catégorie principale' choose '{f['Catégorie principale']}', then in "
        f"'Catégorie détaillée' choose '{f['Catégorie détaillée']}'. "
        f"Click in 'Intitulé' and type exactly: \"{_clean_text(f['Intitulé'])}\". "
        f"Click in 'Parc' and type {f['Parc']} (Ligne, SA, SV, Direction and Matricule fill in by "
        "themselves: do not retype the matricule). In the card 'Action – Perte d'exploitation' choose "
        f"'{f['Type de non-réalisation']}' in 'Type de non-réalisation', "
        f"'{f['Sous-type de non-réalisation']}' in 'Sous-type de non-réalisation', "
        f"type {f['Mesure']} in 'Mesure' and keep '{f['Type de mesure']}' in 'Type de mesure'. "
        "Check that the line 'Résumé – Perte d'exploitation' ends with 'PRÊT À ENREGISTRER' (if it "
        "says 'BLOQUÉ', do what it lists). "
        "Before the final clicks, call request_confirmation with what you filled in (every field "
        "value as plain text), and continue only if it is approved: click the button "
        "'Enregistrer – Perte d'exploitation' (this creates the event). "
        f"{_MC_AFTER_SAVE_MANUAL}{_MC_NEVER}"
    )


def _mc_retry_instruction(f: dict[str, str]) -> str | None:
    """Same pre-filled address; first make sure the earlier attempt did not already create the event
    (the list is one click away: the logo 'MyOpsEvent'), then finish it or create it once."""
    url = _mc_prefill_url(f)
    if url is None:
        return None
    check_first = (
        "Before saving anything, check what the earlier attempt left: click the logo 'MyOpsEvent' (top "
        f"left) to open the list of events. If its first card is an open event '{f['Catégorie détaillée']}' "
        f"for parc {f['Parc']} created a moment ago, open it with its arrow and only finish what is missing "
        "on it, never create a second event: the card 'Action – Perte d'exploitation' must show the label "
        "CLOS (click 'Enregistrer – Perte d'exploitation' only if it does not) and 'Résumé – Diffusion "
        "groupe' must read 'ENVOYÉE (CLOS) · 4 lignes ROBOT' (skip the broadcast click if it already "
        "does), then answer. Otherwise go back to the "
        f"address {url} (that is the whole address, without any final dot): it opens the new event form "
        "already filled in. "
    )
    return _mc_prefilled_instruction(f, url, check_first=check_first)


def render_retry_instruction(action_id: str, fields: dict[str, str]) -> str | None:
    """Second attempt of an action, or None when the first instruction is reused.

    SIV (only for a whole line of bornes), main courante and SAEIV (hold, partial termini, cancel an
    order): the same pre-filled address as the first attempt (AGENT-MODE.md of the décor), after a
    check that the earlier attempt did not already do the job. The runner appends its cleanup note.
    Still computer use: no API call.
    """
    if action_id == MC_ID:
        return _mc_retry_instruction(fields)
    if action_id.startswith(HOLD_PREFIX):
        return saeiv_agent.hold_retry(fields)
    if action_id == TERMINUS_ID:
        return saeiv_agent.terminus_retry(fields)
    if action_id == CANCEL_ID:
        return saeiv_agent.cancel_retry(fields.get("Ordre", ""))
    if action_id != SIV_ID:
        return None
    url = _siv_prefill_url(fields)
    if url is None:
        return None
    check_first = (
        "Before anything, look at the first row of the table 'Tableau des messages' at the top: if it "
        f"already shows 'Oui' with exactly the text \"{_clean_text(fields['Message'])}\", the earlier "
        "attempt did send the message: send nothing and just answer. "
    )
    return _siv_prefilled_instruction(fields, url, check_first=check_first)


# ------------------------------------------------------------------ builders


def _action(action_id: str, target: str, title: str, reason: str, fields: dict[str, str]) -> Action:
    return Action(
        id=action_id,
        target=target,
        title=title,
        reason=reason,
        instruction=render_instruction(action_id, fields),
        fields=fields,
        status="proposed",
        mode="agent",
        live_url=None,
        steps=[],
        verified=None,
    )


def _short_end(state_name: str, first: bool) -> str:
    """'Chenôve Centre' -> 'Chenôve', 'Dijon Valmy' -> 'Valmy' (line-end short names)."""
    words = state_name.split()
    return words[0] if first else words[-1]


def default_reasons(sit: Situation, state: dict | None) -> dict[str, str]:
    """Coded reasons, used when Claude fails (equal to secours.json for the demo state)."""
    hold = sit.hold
    stops = _line_stops(state, sit.line)
    first = _short_end(stops[0]["nom"], True) if stops else "Chenôve"
    last = _short_end(stops[-1]["nom"], False) if stops else "Valmy"
    a_code, r_code = sit.termini
    return {
        f"{HOLD_PREFIX}{hold['parc']}": (
            f"Tram {hold['parc']} is next behind {hold['ahead']} on track {hold['voie']}. "
            f"Holding it at its next stop keeps it out of the {sit.de_name} - {sit.a_name} "
            f"section blocked by {sit.broken}."
        ),
        TERMINUS_ID: (
            f"{sit.line} is cut between {sit.de_name} and {sit.a_name}: trams from {first} turn back at "
            f"{sit.stop_names[a_code]}, trams from {last} turn back at {sit.stop_names[r_code]}."
        ),
        SIV_ID: (
            f"Passengers on the whole {sit.line} line need to know it is cut between "
            f"{sit.stop_names[a_code]} and {sit.stop_names[r_code]}."
        ),
        MC_ID: "Every operating incident is recorded with its time, location and actions.",
        CALL_ID: (
            f"A supervisor is needed on site to assist the driver and the "
            f"{PASSENGERS.get(sit.broken, 80)} passengers of tram {sit.broken}."
        ),
    }


def build_actions(state: dict | None, reasons: dict[str, str] | None = None) -> list[Action]:
    """The five `action.proposed` payloads, in the scenario order.

    `reasons` (action id -> text, already validated) overrides the coded reasons.
    """
    sit = analyse(state)
    base = default_reasons(sit, state)
    base.update({k: v for k, v in (reasons or {}).items() if k in base})
    hold = sit.hold
    hold_id = f"{HOLD_PREFIX}{hold['parc']}"
    a_code, r_code = sit.termini
    a_label, r_label = sit.label(a_code), sit.label(r_code)
    passengers = PASSENGERS.get(sit.broken, 80)
    message = (
        f"{sit.line} disrupted between {sit.stop_names[a_code]} and {sit.stop_names[r_code]} "
        f"(tram breakdown). Trams turn back at {sit.stop_names[a_code]} and {sit.stop_names[r_code]}."
    )
    hold_fields = {
        "Rame": f"{hold['parc']} - {hold['sv']}",
        "Arrêt": sit.label(hold["stop"]),
        "Durée (mn)": settings.hold_minutes(),
    }
    hold_title = f"Hold tram {hold['parc']} at {sit.stop_names[hold['stop']]}"
    terminus_fields = {
        "Ligne": sit.line,
        "Arrêt de terminus partiel (A - Aller)": a_label,
        "Arrêt de terminus partiel (R - Retour)": r_label,
    }
    mc_fields = {
        "Catégorie principale": "Matériel/Infrastructure",
        "Catégorie détaillée": "PANNE TRAM > DÉFAUT TRACTION",
        "Intitulé": (
            f"Tram {sit.broken} (SV {sit.service}) traction fault between {sit.de_name} and "
            f"{sit.a_name}, track {sit.voie}, about {passengers} passengers on board, no injuries. "
            "Field supervisor sent."
        ),
        "Parc": sit.broken,
        "Type de non-réalisation": "Matériel",
        "Sous-type de non-réalisation": "Panne matériel",
        "Mesure": "12",
        "Type de mesure": "KM PERDU",
        "DIFFUSION GROUPE": "Oui",
    }
    return [
        _action(hold_id, "saeiv", hold_title, base[hold_id], hold_fields),
        _action(
            TERMINUS_ID,
            "saeiv",
            f"Partial terminus on {sit.line} at {sit.stop_names[a_code]} and {sit.stop_names[r_code]}",
            base[TERMINUS_ID],
            terminus_fields,
        ),
        _action(
            SIV_ID,
            "siv",
            f"Passenger message on {sit.line} stops",
            base[SIV_ID],
            {
                "Ligne": sit.line,
                "Supports": "BIV TRAM, BIV WEB, VEH TTS",
                "Bornes": f"Toute la ligne {sit.line}",
                "Message": message,
            },
        ),
        _action(
            MC_ID,
            "main_courante",
            "Log the incident in the main courante",
            base[MC_ID],
            mc_fields,
        ),
        _action(
            CALL_ID,
            "call",
            f"Call field supervisor {SUPERVISOR['Contact']}",
            base[CALL_ID],
            dict(SUPERVISOR),
        ),
    ]


def fallback_actions() -> list[Action]:
    """secours.json verbatim: the last resort if the coded builder itself fails."""
    return [Action.model_validate(a) for a in load_secours()["actions"]]


# ------------------------------------------------------------------ action.edit


class EditError(ValueError):
    """The regulator's edit is rejected (unknown field, empty or invalid value)."""


def apply_edit(action: Action, new_fields: dict[str, str]) -> Action:
    """Return `action` with edited fields, a re-rendered title and instruction.

    Only fields the action already has can change; values are trimmed and must be
    non-empty. Raises EditError otherwise (nothing is applied).
    """
    unknown = [k for k in new_fields if k not in action.fields]
    if unknown:
        raise EditError(f"unknown field(s): {', '.join(unknown)}")
    merged = dict(action.fields)
    for key, value in new_fields.items():
        value = " ".join(str(value).split())
        if not value:
            raise EditError(f"empty value for {key!r}")
        merged[key] = value
    for key in ("Durée (mn)", "Mesure"):
        if key in new_fields and not (merged[key].isdigit() and int(merged[key]) > 0):
            raise EditError(f"{key!r} must be a positive whole number")
    if "Message" in new_fields and len(merged["Message"]) > settings.passenger_message_max():
        raise EditError(f"'Message' is longer than {settings.passenger_message_max()} characters")
    if action.id == CALL_ID:
        raise EditError("the supervisor call has no editable instruction")
    return action.model_copy(
        update={
            "fields": merged,
            "title": render_title(action.id, merged, action.title),
            "instruction": render_instruction(action.id, merged),
        }
    )
