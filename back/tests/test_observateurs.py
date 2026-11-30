"""Observers: ingest() diffs decor states and fires on_change only on real
changes; panne_1022 detection publishes incident.detected exactly once.
Fake SAEIV scenario routes mirror the real captures cap_2..cap_5."""

import pytest

from app import bus
from app.observateurs import ingest
from app.sim import decors


async def test_ingest_fires_only_on_real_changes():
    seen = {"etape": [], "ordres": [], "status": []}

    @bus.on_change("saeiv.etape")
    async def _etape(new, old):
        seen["etape"].append((new, old))

    @bus.on_change("saeiv.ordres")
    async def _ordres(new, old):
        seen["ordres"].append((new, old))

    @bus.on_change("decors.status")
    async def _status(new, old):
        seen["status"].append((new, old))

    state_v1 = {
        "etape": "reset",
        "ordres": [],
        "sections_occupees": [],
        "alarmes": [],
        "terminus_partiels": [],
        "demande_1015_en_attente": False,
        "messages": [],
        "evenements": [],
    }
    state_v2 = {**state_v1, "etape": "panne_1022", "ordres": [{"id": "o1"}]}

    # first sight: every watched key "changes" from nothing
    await ingest("saeiv", state_v1)
    assert len(seen["etape"]) == 1
    assert len(seen["ordres"]) == 1
    assert len(seen["status"]) == 1  # decor went ok=False -> ok=True

    # identical state: nothing fires
    await ingest("saeiv", state_v1)
    assert len(seen["etape"]) == 1
    assert len(seen["ordres"]) == 1
    assert len(seen["status"]) == 1  # heartbeat does not refire decors.status

    # only the changed keys fire, with (new, old)
    await ingest("saeiv", state_v2)
    assert seen["etape"][-1] == ("panne_1022", "reset")
    assert seen["ordres"][-1] == ([{"id": "o1"}], [])
    assert len(seen["etape"]) == 2
    assert len(seen["ordres"]) == 2


def _panne_state() -> dict:
    """Real panne_1022 state produced by the fake SAEIV."""
    decors.saeiv._sim = decors.FakeSaeiv.PANNE_DELAY_S + 10
    return decors.saeiv.snapshot()


async def test_panne_1022_publishes_incident_detected_once():
    state = _panne_state()
    assert state["etape"] == "panne_1022"

    await ingest("saeiv", state)
    incident = bus.get_state().incident
    assert incident is not None
    assert incident.incident_id == "inc_1022"
    assert incident.title == "Tram 1022 immobilised between République and Drapeau"
    assert incident.location == "REP-DRA V1 (République - Drapeau, track 1)"
    assert incident.time == "18:42"
    assert incident.vehicle == "1022"
    assert "T209" in incident.summary

    chron = bus.get_chronology("inc_1022")
    detected = [e for e in chron if e["type"] == "incident.detected"]
    assert len(detected) == 1

    # same state again -> no refire; etape flap -> still no refire (once per incident)
    await ingest("saeiv", state)
    await ingest("saeiv", {**state, "etape": "demande_franchissement_1015"})
    await ingest("saeiv", state)
    chron = bus.get_chronology("inc_1022")
    assert len([e for e in chron if e["type"] == "incident.detected"]) == 1

    # after demo.reset the guard clears: decor back to reset, then panne again
    await bus.reset_state()  # also resets the fake SAEIV via on_reset
    await ingest("saeiv", decors.saeiv.snapshot())  # etape back to "reset"
    await ingest("saeiv", state)  # panne again -> incident.detected refires
    chron = bus.get_chronology("inc_1022")
    assert len([e for e in chron if e["type"] == "incident.detected"]) == 1


def _rame(state: dict, parc: str) -> dict:
    return next(r for r in state["rames"] if r["parc"] == parc)


def test_fake_saeiv_reset_and_auto_panne():
    decors.saeiv.reset()
    state = decors.saeiv.snapshot()
    # real capture cap_1_reset
    assert state["etape"] == "reset"
    assert state["heure"].startswith("18:40")
    assert state["ordres"] == [] and state["sections_occupees"] == []
    assert state["alerte"] is None and state["journal"] == []
    assert _rame(state, "1022")["position"] == "GOD"
    assert _rame(state, "1015")["position"] == "DAR"

    # auto-switch to panne_1022 at 18:42 (cap_2 values)
    decors.saeiv._sim = decors.FakeSaeiv.PANNE_DELAY_S + 1
    state = decors.saeiv.snapshot()
    assert state["etape"] == "panne_1022"
    assert state["sections_occupees"] == [
        {"ligne": "T2", "voie": 1, "de": "REP", "a": "DRA"}
    ]
    assert state["alerte"]["parc"] == "1022"
    assert state["alarmes"][0]["id"] == "p2"
    assert state["alarmes"][1]["id"] == "p1"
    r1022 = _rame(state, "1022")
    assert (r1022["position"], r1022["vers"], r1022["etat"], r1022["situation"]) == (
        "REP", "DRA", "panne", "Immobilisé",
    )
    assert r1022["alarme"] is True
    r1015 = _rame(state, "1015")
    assert (r1015["position"], r1015["vers"]) == ("GOD", "REP")


def test_fake_saeiv_manual_panne_route():
    decors.saeiv.reset()
    decors.saeiv.scenario("panne_1022")
    state = decors.saeiv.snapshot()
    assert state["etape"] == "panne_1022"
    # auto-panne must not prepend the alarms a second time
    decors.saeiv._sim = decors.FakeSaeiv.PANNE_DELAY_S + 60
    state = decors.saeiv.snapshot()
    assert [a["id"] for a in state["alarmes"][:2]] == ["p2", "p1"]


def test_fake_saeiv_demande_two_phase():
    decors.saeiv.reset()
    decors.saeiv.scenario("panne_1022")

    # phase 1: only the pending flag, etape unchanged (cap_3)
    decors.saeiv.scenario("demande_franchissement_1015")
    state = decors.saeiv.snapshot()
    assert state["etape"] == "panne_1022"
    assert state["demande_1015_en_attente"] is True

    # phase 2 after a few simulated seconds (cap_3b)
    decors.saeiv._sim += decors.FakeSaeiv.DEMANDE_ARRIVAL_S + 1
    state = decors.saeiv.snapshot()
    assert state["etape"] == "demande_franchissement_1015"
    assert state["demande_1015_en_attente"] is False
    assert state["alarmes"][0]["id"] == "s1"
    r1015 = _rame(state, "1015")
    assert (r1015["position"], r1015["etat"], r1015["situation"]) == (
        "REP", "arret_signal", "A l'arrêt",
    )


def test_fake_saeiv_franchissement_and_arret():
    decors.saeiv.reset()
    decors.saeiv.scenario("panne_1022")
    decors.saeiv.scenario("demande_franchissement_1015")
    decors.saeiv._sim += decors.FakeSaeiv.DEMANDE_ARRIVAL_S + 1
    decors.saeiv.snapshot()

    # franchissement_1015 (cap_4): top-level ordre o1, journal, rame ordres []
    decors.saeiv.scenario("franchissement_1015")
    state = decors.saeiv.snapshot()
    assert state["etape"] == "franchissement_1015"
    assert len(state["ordres"]) == 1
    ordre = state["ordres"][0]
    assert ordre["id"] == "o1" and ordre["type"] == "franchissement"
    assert ordre["libelle"] == (
        "Franchissement 1015 - République V1 - Reprise normale (radio)"
    )
    assert ordre["params"] == {
        "parc": "1015",
        "signal": "République V1",
        "mode": "Reprise normale",
        "source": "radio",
        "operateur": "regul43",
    }
    assert _rame(state, "1015")["ordres"] == []
    assert state["journal"][-1]["commande"] == "Franchissement autorisé par radio"
    assert ( _rame(state, "1015")["position"], _rame(state, "1015")["vers"]) == ("REP", "DRA")

    # arret_1015 (cap_5): order kept, 1015 arret_signal, journal entry
    decors.saeiv.scenario("arret_1015")
    state = decors.saeiv.snapshot()
    assert state["etape"] == "arret_1015"
    assert state["ordres"], "order o1 must stay after arret_1015"
    r1015 = _rame(state, "1015")
    assert (r1015["etat"], r1015["situation"]) == ("arret_signal", "A l'arrêt")
    assert state["journal"][-1]["commande"] == "Arrêt immédiat demandé par radio"


def test_fake_saeiv_retour_normal_and_reset():
    decors.saeiv.reset()
    decors.saeiv.scenario("panne_1022")
    decors.saeiv.scenario("retour_normal")
    state = decors.saeiv.snapshot()
    assert state["etape"] == "retour_normal"
    assert state["sections_occupees"] == [] and state["alerte"] is None
    assert all(a["acquittee"] for a in state["alarmes"])
    assert state["heure"].startswith("19:05")

    decors.saeiv.scenario("reset")
    state = decors.saeiv.snapshot()
    assert state["etape"] == "reset"
    assert state["heure"].startswith("18:40")
    assert state["ordres"] == [] and _rame(state, "1022")["position"] == "GOD"


def test_fake_saeiv_unknown_scenario_404():
    decors.saeiv.reset()
    with pytest.raises(KeyError):
        decors.saeiv.scenario("vitesse")


# ------------------------------------------------------------------ polling log


async def test_unreachable_decor_is_logged_once_down_and_once_back(caplog):
    """An unreachable décor must not flood the log: one warning when it goes down, one info
    line when it comes back; decors.status keeps reporting every transition as before."""
    import logging

    import httpx

    from app import observateurs

    up = {"ok": True}
    seen_status = []

    @bus.on_change("decors.status")
    async def _status(new, old):
        seen_status.append(new["saeiv"]["ok"])

    def handler(request):
        if not up["ok"]:
            raise httpx.ConnectError("All connection attempts failed")
        return httpx.Response(200, json={"etape": "reset", "ordres": []})

    observateurs._down.clear()
    caplog.set_level(logging.DEBUG, logger="app.observateurs")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        up["ok"] = False
        for _ in range(5):
            assert await observateurs.poll_once("saeiv", "http://decor", client) is False
        up["ok"] = True
        assert await observateurs.poll_once("saeiv", "http://decor", client) is True
        assert await observateurs.poll_once("saeiv", "http://decor", client) is True
        up["ok"] = False
        assert await observateurs.poll_once("saeiv", "http://decor", client) is False
        assert await observateurs.poll_once("saeiv", "http://decor", client) is False

    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    infos = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert warnings == [
        "decor saeiv is down: All connection attempts failed",
        "decor saeiv is down: All connection attempts failed",
    ]
    assert infos == ["decor saeiv is back"]
    # decors.status is unchanged: it fires on each (ok, error) transition, never on each poll.
    # The fixture starts the decor as ok=False with no error, so the first failure is one too.
    assert seen_status == [False, True, False]
    assert bus.decor_status()["saeiv"]["ok"] is False
    observateurs._down.clear()
