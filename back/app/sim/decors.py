"""Fake decors for MODE=simule/rejeu, mounted under /sim/{saeiv,siv,mc}.

Each fake serves GET /api/state and POST /api/scenario/{name} so observers and
future modules (e.g. W4's POST {SAEIV_URL}/api/scenario/franchissement_1015)
run unchanged against http://localhost:{PORT}/sim/....

States come from real snapshots of the live decors (fixtures/*.json,
captured 2026-11-07). Scenario mutations mirror the captured states
cap_2..cap_5 — values are real, not guesses.
"""

import copy
import json
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException

from .. import bus, config

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class FixtureDecor:
    """Static fixture-backed decor state with a reset scenario."""

    def __init__(self, name: str):
        self.name = name
        self._template = json.loads(
            (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
        )
        self.state = copy.deepcopy(self._template)

    def reset(self) -> None:
        self.state = copy.deepcopy(self._template)

    def snapshot(self) -> dict:
        return self.state

    def scenario(self, name: str) -> dict:
        if name == "reset":
            self.reset()
            return {"ok": True, "scenario": name}
        raise KeyError(name)


class FakeSaeiv(FixtureDecor):
    """SAEIV with a simulated clock and the demo scenario steps.

    The clock starts at 18:40:00 and advances at SIM_SPEED x real time.
    At sim time 18:42:00 it auto-switches to etape "panne_1022" (what the real
    decor's demo_auto does). Scenario routes mirror /admin/scenario/<name>.
    """

    BASE_HOUR = 18 * 3600 + 40 * 60  # 18:40:00 in seconds
    PANNE_DELAY_S = 120.0  # -> 18:42:00
    # The real decor takes ~1 simulated minute for 1015 to reach the signal;
    # the fake shortcuts it to a few simulated seconds (two-phase kept).
    DEMANDE_ARRIVAL_S = 15.0
    RETOUR_NORMAL_SIM_S = 25 * 60  # 19:05:00 - 18:40:00

    def __init__(self, name: str = "saeiv"):
        super().__init__(name)
        self.speed = config.SIM_SPEED
        self.reset()

    def reset(self) -> None:
        super().reset()
        self._sim = 0.0
        self._last = time.monotonic()
        self._panne_done = False
        self._demande_arrive_sim: float | None = None

    # ------------------------------------------------------------ clock

    def _tick(self) -> None:
        now = time.monotonic()
        self._sim += (now - self._last) * self.speed
        self._last = now
        if (
            not self._panne_done
            and self._sim >= self.PANNE_DELAY_S
            and self.state.get("etape") == "reset"
        ):
            self._apply_panne()
            self._panne_done = True
        if (
            self._demande_arrive_sim is not None
            and self._sim >= self._demande_arrive_sim
        ):
            self._arrive_1015()
            self._demande_arrive_sim = None

    def _heure(self) -> str:
        total = self.BASE_HOUR + int(self._sim)
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"

    def snapshot(self) -> dict:
        self._tick()
        self.state["heure"] = self._heure()
        return self.state

    # ------------------------------------------------------------ scenario

    def scenario(self, name: str) -> dict:
        self._tick()
        if name == "reset":
            self.reset()
            return {"ok": True, "scenario": name}
        handler = getattr(self, f"_scenario_{name}", None)
        if handler is None:
            raise KeyError(name)
        handler()
        return {"ok": True, "scenario": name}

    # ------------------------------------------------------------ helpers

    def _rame(self, parc: str) -> dict | None:
        return next(
            (r for r in self.state.get("rames", []) if r.get("parc") == parc),
            None,
        )

    @staticmethod
    def _prepend_alarm(state: dict, alarm: dict) -> None:
        if not any(a.get("id") == alarm["id"] for a in state["alarmes"]):
            state["alarmes"].insert(0, alarm)

    # ------------------------------------------------------------ steps
    # Values mirror the real captures cap_2..cap_5 in /tmp/senna-snap/.

    def _apply_panne(self) -> None:
        """etape panne_1022 (cap_2_panne_1022)."""
        st = self.state
        hhmm = self._heure()[:5]
        st["etape"] = "panne_1022"
        st["sections_occupees"] = [{"ligne": "T2", "voie": 1, "de": "REP", "a": "DRA"}]
        st["alerte"] = {
            "id": "al1",
            "texte": f"{hhmm} Appel urgent du conducteur du véhicule 1022 (SV T209)",
            "parc": "1022",
        }
        # cap_2 prepends p2 then p1 (in that order) ahead of the f* alarms
        new_alarms = [
            {
                "id": "p2",
                "cat": "TEC",
                "orig": "B",
                "grav": "U",
                "type": 571,
                "heure": hhmm,
                "libelle": "Véhicule 1022 SV T209 - Défaut traction, immobilisé entre REP et DRA",
                "acquittee": False,
            },
            {
                "id": "p1",
                "cat": "TEC",
                "orig": "A",
                "grav": "U",
                "type": 320,
                "heure": hhmm,
                "libelle": "Dérangement aiguillage débranchement République",
                "acquittee": False,
            },
        ]
        existing = {a.get("id") for a in st["alarmes"]}
        st["alarmes"] = [a for a in new_alarms if a["id"] not in existing] + st[
            "alarmes"
        ]
        rame = self._rame("1022")
        if rame is not None:
            rame.update(
                {
                    "position": "REP",
                    "vers": "DRA",
                    "voie": 1,
                    "sens": "A",
                    "etat": "panne",
                    "situation": "Immobilisé",
                    "alarme": True,
                    "etat_vehicule": "Hors Tension - Défaut traction",
                }
            )
        rame = self._rame("1015")
        if rame is not None:
            rame.update(
                {
                    "position": "GOD",
                    "vers": "REP",
                    "voie": 1,
                    "sens": "A",
                    "etat": "normal",
                    "situation": "En marche",
                    "alarme": False,
                    "etat_vehicule": "Sous Tension - M 1",
                }
            )

    def _scenario_panne_1022(self) -> None:
        self._apply_panne()
        self._panne_done = True

    def _scenario_demande_franchissement_1015(self) -> None:
        """Phase 1 (cap_3): only the pending flag — 1015 runs to the signal."""
        self.state["demande_1015_en_attente"] = True
        self._demande_arrive_sim = self._sim + self.DEMANDE_ARRIVAL_S

    def _arrive_1015(self) -> None:
        """Phase 2 (cap_3b): 1015 stopped at the closed signal."""
        st = self.state
        st["etape"] = "demande_franchissement_1015"
        st["demande_1015_en_attente"] = False
        self._prepend_alarm(
            st,
            {
                "id": "s1",
                "cat": "EXP",
                "orig": "T",
                "grav": "S",
                "type": 25,
                "heure": self._heure()[:5],
                "libelle": "Véhicule 1015 SV T206 - Arrêt devant signal fermé République",
                "acquittee": False,
            },
        )
        rame = self._rame("1015")
        if rame is not None:
            rame.update(
                {
                    "position": "REP",
                    "vers": None,
                    "voie": 1,
                    "sens": "A",
                    "etat": "arret_signal",
                    "situation": "A l'arrêt",
                }
            )

    def _scenario_franchissement_1015(self) -> None:
        """cap_4: top-level order o1 + journal; rame 1015 ordres stays []."""
        st = self.state
        st["etape"] = "franchissement_1015"
        ordre = {
            "id": "o1",
            "type": "franchissement",
            "heure": self._heure()[:5],
            "libelle": "Franchissement 1015 - République V1 - Reprise normale (radio)",
            "params": {
                "parc": "1015",
                "signal": "République V1",
                "mode": "Reprise normale",
                "source": "radio",
                "operateur": "regul43",
            },
        }
        if not any(o.get("id") == "o1" for o in st["ordres"]):
            st["ordres"].append(ordre)
        rame = self._rame("1015")
        if rame is not None:
            rame.update(
                {
                    "position": "REP",
                    "vers": "DRA",
                    "voie": 1,
                    "sens": "A",
                    "etat": "normal",
                    "situation": "En marche",
                }
            )
        st["journal"].append(
            {
                "heure": self._heure(),
                "operateur": "regul43",
                "commande": "Franchissement autorisé par radio",
                "parametres": {
                    "parc": "1015",
                    "signal": "République V1",
                    "mode": "Reprise normale",
                },
            }
        )

    def _scenario_arret_1015(self) -> None:
        """cap_5: order o1 stays; 1015 stopped at the signal."""
        st = self.state
        st["etape"] = "arret_1015"
        rame = self._rame("1015")
        if rame is not None:
            rame.update(
                {
                    "position": "REP",
                    "vers": "DRA",
                    "voie": 1,
                    "sens": "A",
                    "etat": "arret_signal",
                    "situation": "A l'arrêt",
                }
            )
        st["journal"].append(
            {
                "heure": self._heure(),
                "operateur": "regul43",
                "commande": "Arrêt immédiat demandé par radio",
                "parametres": {"parc": "1015"},
            }
        )

    def _scenario_retour_normal(self) -> None:
        """No capture — mirrors donnees-communes.json: section freed, alarms acked.

        Guess: 1022 resumes running REP -> DRA, 1015 leaves arret_signal.
        """
        st = self.state
        self._sim = self.RETOUR_NORMAL_SIM_S
        self._last = time.monotonic()
        self._demande_arrive_sim = None
        st["etape"] = "retour_normal"
        st["sections_occupees"] = []
        st["alerte"] = None
        st["demande_1015_en_attente"] = False
        for alarm in st["alarmes"]:
            alarm["acquittee"] = True
        rame = self._rame("1022")
        if rame is not None:
            rame.update(
                {
                    "position": "REP",
                    "vers": "DRA",
                    "voie": 1,
                    "sens": "A",
                    "etat": "normal",
                    "situation": "En marche",
                    "alarme": False,
                    "etat_vehicule": "Sous Tension - M 1",
                }
            )
        rame = self._rame("1015")
        if rame is not None:
            rame.update({"etat": "normal", "situation": "En marche"})


# ------------------------------------------------------------------ apps

saeiv = FakeSaeiv()
siv = FixtureDecor("siv")
mc = FixtureDecor("mc")


def reset_all() -> None:
    saeiv.reset()
    siv.reset()
    mc.reset()


@bus.on_reset
async def _on_demo_reset() -> None:
    reset_all()


def _make_app(decor) -> FastAPI:
    app = FastAPI(title=f"fake {decor.name}")

    @app.get("/api/state")
    async def get_state():
        return decor.snapshot()

    @app.post("/api/scenario/{name}")
    async def post_scenario(name: str):
        try:
            return decor.scenario(name)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"unknown scenario {name!r}")

    return app


def build_apps() -> dict[str, FastAPI]:
    return {"saeiv": _make_app(saeiv), "siv": _make_app(siv), "mc": _make_app(mc)}
