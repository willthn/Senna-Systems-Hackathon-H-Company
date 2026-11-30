"""Verification in the décor state — never trust the agent's word.

`verify_action()` polls `bus.decor_state(...)` (kept fresh by the 1 s observers) until
the expected effect shows up or the budget's verify timeout expires. Each verifier is a
pure function `(before, after, fields) -> Verdict` so it is unit-tested on captured
fixtures without any I/O.

Shapes verified on the live décors (captures cap_*.json, siv/mc LIBELLES):
  SAEIV  ordres[] {id, type, heure, libelle, params}   (cancelled order disappears)
  SIV    messages[] {id, actif, supports, lignes, bornes, message, ...}, affichage_bornes
  MC     evenements[] {id, statut, parc, categorie_*, intitule, actions[], journal_robot[]}

ASSUMPTION (HANDOFF §5 item 6, to confirm in the planned live test): the SAEIV state
shape after 'Retenue à quai…' and after 'Terminus partiel…' has never been captured.
Those two verifiers are therefore *diff-based*: they look at what is NEW in `ordres`,
`terminus_partiels`, the tram's own `ordres` and `journal` since the pre-run snapshot,
and require the expected parc / stop code in a new entry. Tighten them once the real
shape is known (see `docs/` report: "live observations needed").
"""

import asyncio
import copy
import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from .. import bus
from .settings import settings

DECOR_OF_TARGET = {"saeiv": "saeiv", "siv": "siv", "main_courante": "mc"}


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: str


def _ok(reason: str) -> Verdict:
    return Verdict(True, reason)


def _ko(reason: str) -> Verdict:
    return Verdict(False, reason)


def _text(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def _new_items(before: list, after: list) -> list:
    """Items of `after` that were not in `before` (by equality, order kept)."""
    remaining = list(before)
    new = []
    for item in after:
        if item in remaining:
            remaining.remove(item)
        else:
            new.append(item)
    return new


def _token(text: str, token: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(token)}(?![A-Za-z0-9])", text) is not None


def _code(value: str) -> str:
    """'GOD - Godrans Les Halles' -> 'GOD'; '1003 - T204' -> '1003'."""
    return value.split(" - ", 1)[0].strip()


# ------------------------------------------------------------------ SAEIV


def _saeiv_evidence(before: dict, after: dict, parc: str | None) -> list:
    """Everything new in the SAEIV state that an order/hold/terminus could have left."""
    new: list = []
    new += _new_items(before.get("ordres") or [], after.get("ordres") or [])
    new += _new_items(before.get("terminus_partiels") or [], after.get("terminus_partiels") or [])
    new += _new_items(before.get("journal") or [], after.get("journal") or [])
    if parc:
        b = next((r for r in before.get("rames") or [] if r.get("parc") == parc), {})
        a = next((r for r in after.get("rames") or [] if r.get("parc") == parc), {})
        new += _new_items(b.get("ordres") or [], a.get("ordres") or [])
    return new


def verify_saeiv_hold(before: dict, after: dict, fields: dict[str, str]) -> Verdict:
    """'Retenue à quai…': fields Rame '1003 - T204', Arrêt 'GOD - Godrans Les Halles'."""
    rame, stop = fields.get("Rame"), fields.get("Arrêt")
    if not rame or not stop:
        return _ko("hold action has no 'Rame' / 'Arrêt' field")
    parc, stop_code = _code(rame), _code(stop)
    for entry in _saeiv_evidence(before, after, parc):
        text = _text(entry)
        if _token(text, parc) and _token(text, stop_code):
            return _ok(f"new SAEIV entry mentions {parc} and {stop_code}")
    return _ko(f"no new SAEIV order/journal entry mentions {parc} and {stop_code}")


_TERMINUS_KEY = re.compile(r"^Arrêt de terminus partiel(?: \((\w) - \w+\))?$")


def verify_saeiv_terminus(before: dict, after: dict, fields: dict[str, str]) -> Verdict:
    """'Terminus partiel…': one new entry per 'Arrêt de terminus partiel (S - …)' field."""
    ligne = fields.get("Ligne")
    wanted: list[tuple[str, str | None]] = []  # (stop code, sens letter)
    for key, value in fields.items():
        m = _TERMINUS_KEY.match(key)
        if m and value:
            wanted.append((_code(value), m.group(1)))
    if not wanted:
        return _ko("terminus action has no 'Arrêt de terminus partiel' field")
    entries = _new_items(before.get("terminus_partiels") or [], after.get("terminus_partiels") or [])
    entries += _new_items(before.get("journal") or [], after.get("journal") or [])
    missing = []
    for code, sens in wanted:
        found = False
        for entry in entries:
            text = _text(entry)
            if not _token(text, code):
                continue
            if ligne and not _token(text, ligne):
                continue
            if isinstance(entry, dict) and sens and entry.get("sens") not in (None, sens):
                continue
            found = True
            break
        if not found:
            missing.append(code + (f" ({sens})" if sens else ""))
    if missing:
        return _ko("no new partial terminus for " + ", ".join(missing))
    return _ok("partial termini present: " + ", ".join(c for c, _ in wanted))


def verify_saeiv_cancel_order(before: dict, after: dict, fields: dict[str, str]) -> Verdict:
    """'Annuler un ordre…': field Ordre '18:44 - <libelle>' -> that order is gone from ordres."""
    wanted = fields.get("Ordre")
    if not wanted:
        return _ko("cancel action has no 'Ordre' field")
    before_orders = before.get("ordres") or []
    target = next((o for o in before_orders if o.get("libelle") and o["libelle"] in wanted), None)
    if target is None:
        return _ko(f"order {wanted!r} was not in the SAEIV state before the run")
    if any(o.get("id") == target.get("id") for o in after.get("ordres") or []):
        return _ko(f"order {target.get('id')} is still in the SAEIV state")
    return _ok(f"order {target.get('id')} no longer in the SAEIV state")


def verify_saeiv(before: dict, after: dict, fields: dict[str, str]) -> Verdict:
    if "Ordre" in fields:
        return verify_saeiv_cancel_order(before, after, fields)
    if "Rame" in fields:
        return verify_saeiv_hold(before, after, fields)
    if any(k.startswith("Arrêt de terminus partiel") for k in fields):
        return verify_saeiv_terminus(before, after, fields)
    return _ko("unknown SAEIV action (fields: " + ", ".join(fields) + ")")


# ------------------------------------------------------------------ SIV


def verify_siv(before: dict, after: dict, fields: dict[str, str]) -> Verdict:
    """A new active message with the exact text, supports, line and bornes."""
    text = fields.get("Message")
    if not text:
        return _ko("SIV action has no 'Message' field")
    supports = {s.strip() for s in (fields.get("Supports") or "").split(",") if s.strip()}
    ligne = fields.get("Ligne") or "T2"
    known = {m.get("id") for m in before.get("messages") or []}
    candidates = [m for m in after.get("messages") or [] if m.get("id") not in known]
    why = "no new message in the SIV state"
    for msg in candidates:
        if msg.get("message") != text:
            why = f"new message text differs: {msg.get('message')!r}"
            continue
        if msg.get("actif") != "Oui":
            why = f"new message is not active (actif={msg.get('actif')!r})"
            continue
        if ligne not in (msg.get("lignes") or []):
            why = f"new message lines are {msg.get('lignes')!r}, expected {ligne!r}"
            continue
        if supports and set(msg.get("supports") or []) != supports:
            why = f"new message supports are {msg.get('supports')!r}, expected {sorted(supports)}"
            continue
        if fields.get("Bornes", "").startswith("Toute la ligne"):
            line = fields["Bornes"].rsplit(" ", 1)[-1]
            expected = {b["code"] for b in after.get("bornes") or [] if line in (b.get("lignes") or [])}
            got = set(msg.get("bornes") or [])
            if not expected or not expected <= got:
                why = f"bornes missing: {sorted(expected - got)[:5]}"
                continue
        shown = (after.get("affichage_bornes") or {})
        if any(c.startswith("BIV") for c in supports) and not any(
            msg.get("id") in ids for ids in shown.values()
        ):
            why = "message not displayed on any borne (affichage_bornes)"
            continue
        return _ok(f"message {msg.get('id')} active on {ligne} ({', '.join(sorted(supports))})")
    return _ko(why)


# ------------------------------------------------------------------ main courante


def verify_main_courante(before: dict, after: dict, fields: dict[str, str]) -> Verdict:
    """A new event: parc, categories, intitulé, perte d'exploitation clos, diffusion clos
    with 4 journal_robot lines. The event must stay open (statut 'Ouvert')."""
    known = {e.get("id") for e in before.get("evenements") or []}
    new = [e for e in after.get("evenements") or [] if e.get("id") not in known]
    if not new:
        return _ko("no new event in the main courante state")
    why = "no new event matches"
    for ev in new:
        checks = {
            "parc": ("Parc", ev.get("parc")),
            "categorie_principale": ("Catégorie principale", ev.get("categorie_principale")),
            "categorie_detaillee": ("Catégorie détaillée", ev.get("categorie_detaillee")),
            "intitule": ("Intitulé", ev.get("intitule")),
        }
        bad = [k for k, (label, got) in checks.items() if fields.get(label) and got != fields[label]]
        if bad:
            why = f"event {ev.get('id')}: mismatch on {', '.join(bad)}"
            continue
        if ev.get("statut") != "Ouvert":
            why = f"event {ev.get('id')} is {ev.get('statut')!r}, must stay 'Ouvert'"
            continue
        actions = {a.get("id"): a for a in ev.get("actions") or []}
        perte = actions.get("perte_exploitation")
        if fields.get("Type de non-réalisation"):
            want = {
                "type_non_realisation": fields.get("Type de non-réalisation"),
                "sous_type_non_realisation": fields.get("Sous-type de non-réalisation"),
                "mesure": fields.get("Mesure"),
                "type_mesure": fields.get("Type de mesure"),
            }
            if not perte or perte.get("clos") is not True:
                why = f"event {ev.get('id')}: perte d'exploitation not saved (clos)"
                continue
            wrong = [k for k, v in want.items() if v and str(perte.get(k)) != str(v)]
            if wrong:
                why = f"event {ev.get('id')}: perte d'exploitation mismatch on {', '.join(wrong)}"
                continue
        if (fields.get("DIFFUSION GROUPE") or "").lower() in ("oui", "yes", "true"):
            diff = next(
                (a for a in ev.get("actions") or [] if a.get("diffusion_groupe") is True), None
            )
            if diff is None or diff.get("clos") is not True:
                why = f"event {ev.get('id')}: diffusion groupe not sent (clos)"
                continue
            if len(ev.get("journal_robot") or []) != 4:
                why = (
                    f"event {ev.get('id')}: journal ROBOT has "
                    f"{len(ev.get('journal_robot') or [])}/4 lines"
                )
                continue
        return _ok(f"event {ev.get('id')} created and saved (open)")
    return _ko(why)


VERIFIERS: dict[str, Callable[[dict, dict, dict[str, str]], Verdict]] = {
    "saeiv": verify_saeiv,
    "siv": verify_siv,
    "main_courante": verify_main_courante,
}


# ------------------------------------------------------------------ polling


def snapshot(target: str) -> dict:
    """Deep copy of the target décor's state right now ({} while no poll succeeded)."""
    state = bus.decor_state(DECOR_OF_TARGET[target])
    return copy.deepcopy(state) if isinstance(state, dict) else {}


async def verify_action(
    target: str,
    before: dict,
    fields: dict[str, str],
    *,
    timeout_s: float | None = None,
    poll_s: float | None = None,
) -> Verdict:
    """Poll the décor state until the verifier passes or `timeout_s` expires."""
    timeout = settings.budget(target).verify_timeout_s if timeout_s is None else timeout_s
    poll = settings.verify_poll_s if poll_s is None else poll_s
    verifier = VERIFIERS[target]
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    verdict = _ko("no décor state available")
    while True:
        after = bus.decor_state(DECOR_OF_TARGET[target])
        if isinstance(after, dict):
            verdict = verifier(before, after, fields)
            if verdict.ok:
                return verdict
        if loop.time() >= deadline:
            return verdict
        await asyncio.sleep(poll)
