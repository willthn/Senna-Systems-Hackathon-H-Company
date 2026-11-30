"""Coded safety rule (never the LLM): catch a pass order into an occupied section.

Input is the raw SAEIV ``GET /api/state`` (French fields kept verbatim: ``ordres``,
``rames``, ``sections_occupees``, ``lignes``...). Output is a list of ``contrat.types.Block``
dicts, ready for ``block.alert``.

Everything here is pure and defensive: a malformed or partial state never raises, the
offending order or tram is simply skipped.
"""

from __future__ import annotations

from typing import Any, Iterator

PASS_ORDER_TYPE = "franchissement"
ORDER_SOURCES = ("radio", "saeiv")
NORMAL_RUNNING_MODE = "Reprise normale"


def _stops(lignes: Any, ligne: Any) -> list[dict]:
    """Ordered stops of a line. Accepts the SAEIV shape (list) and the
    donnees-communes shape ({"arrets": [...]})."""
    if not isinstance(lignes, dict):
        return []
    stops = lignes.get(ligne)
    if isinstance(stops, dict):
        stops = stops.get("arrets")
    if not isinstance(stops, list):
        return []
    return [s for s in stops if isinstance(s, dict) and s.get("code")]


def _stop_name(lignes: Any, ligne: Any, code: Any) -> str:
    for stop in _stops(lignes, ligne):
        if stop.get("code") == code and isinstance(stop.get("nom"), str):
            return stop["nom"]
    return str(code)


def next_section(rame: dict, lignes: dict) -> dict | None:
    """Section the tram is about to enter: {ligne, voie, de, a}.

    ``de`` is the tram position, ``a`` is its ``vers`` or, when ``vers`` is null, the next
    stop on the line by ``sens`` ("A" = next code in the list, "R" = previous one).
    """
    if not isinstance(rame, dict):
        return None
    ligne, voie, position = rame.get("ligne"), rame.get("voie"), rame.get("position")
    if not ligne or voie is None or not position:
        return None
    vers = rame.get("vers")
    if not vers:
        codes = [s["code"] for s in _stops(lignes, ligne)]
        if position not in codes:
            return None
        i = codes.index(position)
        sens = rame.get("sens")
        if sens == "A" and i + 1 < len(codes):
            vers = codes[i + 1]
        elif sens == "R" and i > 0:
            vers = codes[i - 1]
        else:
            return None
    if vers == position:
        return None
    return {"ligne": ligne, "voie": voie, "de": position, "a": vers}


def section_label(section: dict) -> str:
    """"REP-DRA V1" from {ligne, voie, de, a}."""
    return f"{section.get('de')}-{section.get('a')} V{section.get('voie')}"


def _same_section(s1: dict, s2: dict) -> bool:
    if not isinstance(s1, dict) or not isinstance(s2, dict):
        return False
    if s1.get("ligne") != s2.get("ligne") or str(s1.get("voie")) != str(s2.get("voie")):
        return False
    return {s1.get("de"), s1.get("a")} == {s2.get("de"), s2.get("a")}


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _occupant(rames: list, section: dict, exclude_parc: str) -> dict | None:
    """Another tram inside the section (its own position/vers, no guessing);
    an immobilised one ("panne") wins."""
    found = [
        r
        for r in rames
        if isinstance(r, dict)
        and r.get("parc") is not None
        and str(r.get("parc")) != exclude_parc
        and r.get("vers")
        and _same_section(
            {"ligne": r.get("ligne"), "voie": r.get("voie"), "de": r.get("position"), "a": r.get("vers")},
            section,
        )
    ]
    found.sort(key=lambda r: r.get("etat") != "panne")
    return found[0] if found else None


def _explanation(
    parc: str,
    params: dict,
    tram_section: dict,
    occupant: dict | None,
    lignes: Any,
    passengers: dict[str, int] | None,
) -> str:
    ligne = tram_section["ligne"]
    from_name = _stop_name(lignes, ligne, tram_section["de"])
    to_name = _stop_name(lignes, ligne, tram_section["a"])
    mode_part = " and resume normal running" if params.get("mode") == NORMAL_RUNNING_MODE else ""
    occupant_part = ""
    if occupant is not None:
        occ = str(occupant.get("parc"))
        occupant_part = f" by tram {occ}"
        if occupant.get("etat") == "panne":
            occupant_part += ", immobilised"
        if passengers and occ in passengers:
            occupant_part += f" with about {passengers[occ]} passengers"
    return (
        f"Tram {parc} was told to pass the red signal at {from_name}{mode_part}, "
        f"but section {from_name} - {to_name} (track {tram_section['voie']}) "
        f"is occupied{occupant_part}. Risk of collision."
    )


def _scan(saeiv_state: Any, passengers: dict[str, int] | None) -> Iterator[tuple[str, dict]]:
    """Yield (order key, Block dict) for every dangerous pass order."""
    if not isinstance(saeiv_state, dict):
        return
    lignes = saeiv_state.get("lignes")
    rames = _list(saeiv_state.get("rames"))
    occupied = [s for s in _list(saeiv_state.get("sections_occupees")) if isinstance(s, dict)]
    if not occupied:
        return
    if not isinstance(passengers, dict):
        passengers = None

    for ordre in _list(saeiv_state.get("ordres")):
        try:
            if not isinstance(ordre, dict) or ordre.get("type") != PASS_ORDER_TYPE:
                continue
            params = ordre.get("params")
            if not isinstance(params, dict) or params.get("parc") is None:
                continue
            parc = str(params["parc"])
            rame = next((r for r in rames if isinstance(r, dict) and str(r.get("parc")) == parc), None)
            if rame is None:
                continue
            section = next_section(rame, lignes)
            if section is None:
                continue
            hit = next((s for s in occupied if _same_section(s, section)), None)
            if hit is None:
                continue

            source = params.get("source")
            libelle = ordre.get("libelle")
            block = {
                "block_id": f"block_pass_{parc}",
                "title": f"Dangerous order: tram {parc} cleared into an occupied section",
                "explanation": _explanation(
                    parc, params, section, _occupant(rames, section, parc), lignes, passengers
                ),
                "vehicle": parc,
                "section": section_label(hit),
                "order": libelle if isinstance(libelle, str) and libelle else f"Franchissement {parc}",
                "source": source if source in ORDER_SOURCES else "saeiv",
                "status": "active",
            }
            key = str(ordre["id"]) if ordre.get("id") is not None else block["block_id"]
            yield key, block
        except Exception:  # never let a weird order break the observer loop
            continue


def find_dangerous_orders(saeiv_state: dict, passengers: dict[str, int] | None = None) -> list[dict]:
    """Pure: every pass order (``ordres`` type "franchissement") whose tram's next section is
    in ``sections_occupees``, as Block dicts (``contrat.types.Block``)."""
    return [block for _, block in _scan(saeiv_state, passengers)]


class SafetyRule:
    """Stateful wrapper for the 1 s polling loop: one alert per order id."""

    def __init__(self) -> None:
        self.alerted: set[str] = set()

    def check(self, saeiv_state: dict, passengers: dict[str, int] | None = None) -> list[dict]:
        """Return only the blocks for orders not alerted yet."""
        new = []
        for key, block in _scan(saeiv_state, passengers):
            if key not in self.alerted:
                self.alerted.add(key)
                new.append(block)
        return new

    def reset(self) -> None:
        self.alerted.clear()
