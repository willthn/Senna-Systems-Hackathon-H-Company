"""Breakdown detection: when the SAEIV step becomes "panne_1022", publish
incident.detected exactly once per incident (until the next demo.reset)."""

import json
import logging

from .. import bus, config
from ..contract import Incident

logger = logging.getLogger(__name__)

INCIDENT_ID = "inc_1022"
BREAKDOWN_ETAPE = "panne_1022"

_reported = False

_COMMONS_PATH = config.REPO_ROOT / "contrat" / "donnees-communes.json"
_STOP_NAMES: dict[tuple[str, str], str] = {}


def _load_stop_names() -> None:
    data = json.loads(_COMMONS_PATH.read_text(encoding="utf-8"))
    for line, info in data.get("lignes", {}).items():
        for stop in info.get("arrets", []):
            _STOP_NAMES[(line, stop["code"])] = stop["nom"]


_load_stop_names()


def _stop_name(line: str, code: str) -> str:
    return _STOP_NAMES.get((line, code), code)


def _build_incident(state: dict) -> Incident:
    """Incident payload built from the live decor state.

    The occupied section is the first entry of sections_occupees
    ({ligne, voie, de, a}); stop names come from contrat/donnees-communes.json.
    """
    sections = state.get("sections_occupees") or []
    section = sections[0] if sections else {}
    line = section.get("ligne", "T2")
    de = section.get("de", "?")
    a = section.get("a", "?")
    voie = section.get("voie", 1)
    de_name = _stop_name(line, de)
    a_name = _stop_name(line, a)

    rames = state.get("rames") or []
    rame = next((r for r in rames if str(r.get("parc")) == "1022"), {})
    sv = rame.get("sv", "")

    # Tram line badge: the vehicle's own line in the SAEIV state, else the occupied section's line
    vehicle_line = rame.get("ligne") or section.get("ligne") or None

    heure = state.get("heure", "")
    time_hm = heure[:5] if isinstance(heure, str) and len(heure) >= 5 else ""

    return Incident(
        incident_id=INCIDENT_ID,
        title=f"Tram 1022 immobilised between {de_name} and {a_name}",
        vehicle="1022",
        location=f"{de}-{a} V{voie} ({de_name} - {a_name}, track {voie})",
        time=time_hm,
        summary=(
            f"SAEIV alarm: tram 1022 (SV {sv}) traction fault, immobilised "
            f"between {de} and {a} on track {voie}. Urgent call from the driver pending."
        ),
        line=vehicle_line,
        # "View in SAEIV" link: the real SAEIV in MODE=reel, the fake one in MODE=simule/rejeu
        saeiv_url=config.SAEIV_URL or None,
    )


@bus.on_change("saeiv.etape")
async def _on_etape(new: str, old: str) -> None:
    global _reported
    if new != BREAKDOWN_ETAPE or _reported:
        return
    _reported = True
    state = bus.decor_state("saeiv") or {}
    incident = _build_incident(state)
    logger.info("publishing %s: %s", incident.incident_id, incident.title)
    await bus.publish("incident.detected", incident)


@bus.on_reset
async def _on_reset() -> None:
    global _reported
    _reported = False
