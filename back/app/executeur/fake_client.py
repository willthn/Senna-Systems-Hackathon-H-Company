"""H_MODE=fake — a simulated H agent for MODE=simule / rejeu / tests (no network).

It replays plausible steps (labels follow contrat/scenario_demo.jsonl), asks for the
confirmation round-trip before each final click, then applies the action's effect to the
*fake décor state* so that the verification in `verify.py` really reads something.

ASSUMPTION: the SAEIV shapes written here for a hold ('retenue') and a partial terminus
are guesses (never captured on the live SAEIV). The SIV message, the main courante event
and the cancelled order mirror verified shapes.
"""

import asyncio
import copy
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .client import RunHooks, RunResult, RunSpec
from .settings import settings
from .verify import _code

_TERMINUS_PREFIX = "Arrêt de terminus partiel"


@dataclass
class Phase:
    steps: list[str]
    confirm: tuple[str, dict[str, str]] | None = None  # (summary, fields shown)
    effect_fields: dict[str, str] = field(default_factory=dict)  # applied after approval


def _plan_saeiv(fields: dict[str, str]) -> list[Phase]:
    if "Ordre" in fields:
        return [
            Phase(
                [
                    "Open SAEIV",
                    "Click 'Régulation' menu",
                    "Click 'Annuler un ordre…'",
                    f"Select '{fields['Ordre']}' in 'Ordre'",
                    "Verify the selected order",
                ],
                (f"Cancel the order '{fields['Ordre']}' in SAEIV.", {"Ordre": fields["Ordre"]}),
                fields,
            ),
            Phase(["Click 'Valider'"]),
        ]
    if "Rame" in fields:
        shown = {k: fields[k] for k in ("Rame", "Arrêt", "Durée (mn)") if k in fields}
        return [
            Phase(
                [
                    "Open SAEIV",
                    "Click 'Régulation' menu",
                    "Click 'Retenue à quai…'",
                    f"Select '{fields['Rame']}' in 'Rame'",
                    f"Select '{fields.get('Arrêt', '')}' in 'Arrêt'",
                    f"Type {fields.get('Durée (mn)', '10')} in 'Durée (mn)'",
                ],
                (
                    f"Hold tram {fields['Rame']} at {fields.get('Arrêt', '?')} "
                    f"for {fields.get('Durée (mn)', '10')} minutes.",
                    shown,
                ),
                fields,
            ),
            Phase(["Click 'Valider'"]),
        ]
    phases: list[Phase] = []
    for key, value in fields.items():
        if not key.startswith(_TERMINUS_PREFIX):
            continue
        sens = key[len(_TERMINUS_PREFIX) :].strip(" ()")
        shown = {"Ligne": fields.get("Ligne", ""), key: value}
        phases.append(
            Phase(
                [
                    *(
                        ["Click 'Régulation' menu", "Click 'Terminus partiel…'"]
                        if not phases
                        else ["Click 'Terminus partiel…' again"]
                    ),
                    f"Select '{fields.get('Ligne', '')}' in 'Ligne'",
                    f"Select '{value}' in 'Arrêt de terminus partiel'",
                    f"Select '{sens}' in 'Sens'" if sens else "Select the direction in 'Sens'",
                ],
                (f"Set partial terminus on {fields.get('Ligne', '')} at {value} ({sens}).", shown),
                shown,
            )
        )
        phases.append(Phase(["Click 'Valider'"]))
    return phases


def _plan_siv(fields: dict[str, str]) -> list[Phase]:
    return [
        Phase(
            [
                "Open SIV",
                "Click 'Ligne' and select 'T2' in 'Ligne (champ)'",
                "Type the passenger message in 'Texte du message'",
                f"Tick supports {fields.get('Supports', '')}",
                f"Tick 'Bornes', click 'Choisir les bornes', tick '{fields.get('Bornes', '')}'",
                "Click 'Valider (sélection des bornes)'",
            ],
            (
                f"Send the passenger message to {fields.get('Bornes', '?')} on "
                f"{fields.get('Supports', '?')}.",
                dict(fields),
            ),
            fields,
        ),
        Phase(["Click 'Envoyer'"]),
    ]


def _plan_mc(fields: dict[str, str]) -> list[Phase]:
    return [
        Phase(
            [
                "Log in to the main courante as 'regul43'",
                "Click 'Nouvel évènement'",
                "Select 'Matériel/Infrastructure' and 'PANNE TRAM > DÉFAUT TRACTION'",
                "Type the 'Intitulé' and 1022 in 'Parc'",
                "Fill in 'Perte d'exploitation'",
                "Check the auto-filled vehicle and driver fields",
            ],
            (
                "Create the main courante event with perte d'exploitation, then send the "
                "diffusion groupe.",
                dict(fields),
            ),
            fields,
        ),
        Phase(["Click 'Enregistrer – Perte d'exploitation', then 'Enregistrer – Diffusion groupe'"]),
    ]


_PLANNERS = {"saeiv": _plan_saeiv, "siv": _plan_siv, "main_courante": _plan_mc}


def plan_for(target: str, fields: dict[str, str]) -> list[Phase]:
    return _PLANNERS[target](fields)


# ------------------------------------------------------------------ what the fake agent thinks (action.thought)

_FINAL_BUTTON = {"saeiv": "Valider", "siv": "Envoyer", "main_courante": "Enregistrer"}


def _banner(target: str, fields: dict[str, str]) -> str:
    """The success line the legacy software shows after the final click (legacy wording kept)."""
    if target == "saeiv":
        if "Ordre" in fields:
            return f"✓ ORDRE ANNULÉ : {fields['Ordre']}"
        if "Rame" in fields:
            return f"✓ ORDRE CRÉÉ : Retenue à quai {fields['Rame']} - {fields.get('Arrêt', '')}"
        return f"✓ ORDRES CRÉÉS : Terminus partiel {fields.get('Ligne', '')}"
    if target == "siv":
        return f"ENVOYÉ : msg-1 · {fields.get('Supports', '')} · 42 bornes"
    return "ENVOYÉE (CLOS) · 4 lignes ROBOT"


def thinking_before_confirmation(target: str, summary: str) -> str:
    button = _FINAL_BUTTON.get(target, "Valider")
    return (
        f"The form is pre-filled. The summary line reads: {summary} "
        f"No changes needed. Let me confirm the details before clicking {button}."
    )


def saying_before_confirmation(target: str) -> str:
    button = _FINAL_BUTTON.get(target, "Valider")
    return f"Asking the regulator to confirm before the final click on {button}."


def thinking_after_click(target: str, fields: dict[str, str]) -> str:
    return f"The page shows the green banner {_banner(target, fields)}. The task is done, I answer now."


# ------------------------------------------------------------------ effects on a décor state


def _hhmm(state: dict) -> str:
    return str(state.get("heure") or "18:45:00")[:5]


def apply_saeiv(state: dict, fields: dict[str, str]) -> None:
    if "Ordre" in fields:
        state["ordres"] = [
            o for o in state.get("ordres", []) if not (o.get("libelle") and o["libelle"] in fields["Ordre"])
        ]
    elif "Rame" in fields:
        parc = _code(fields["Rame"])
        n = len(state.get("ordres", [])) + 1
        state.setdefault("ordres", []).append(
            {
                "id": f"fake-h{n}",  # never collides with the SAEIV's own o1, o2…
                "type": "retenue",
                "heure": _hhmm(state),
                "libelle": f"Retenue à quai {fields['Rame']} - {fields.get('Arrêt', '')}",
                "params": {"parc": parc, "arret": _code(fields.get("Arrêt", "")), "duree": fields.get("Durée (mn)")},
            }
        )
    else:
        for key, value in fields.items():
            if key.startswith(_TERMINUS_PREFIX):
                sens = key[len(_TERMINUS_PREFIX) :].strip(" ()")[:1]
                state.setdefault("terminus_partiels", []).append(
                    {"ligne": fields.get("Ligne"), "arret": _code(value), "sens": sens}
                )


def apply_siv(state: dict, fields: dict[str, str]) -> None:
    supports = [s.strip() for s in fields.get("Supports", "").split(",") if s.strip()]
    ligne = fields.get("Ligne", "T2")
    bornes = [b["code"] for b in state.get("bornes", []) if ligne in (b.get("lignes") or [])]
    mid = f"msg-{int(time.time())}-1"
    msg = {
        "id": mid,
        "actif": "Oui",
        "statut": "actif",
        "type": "Ligne",
        "priorite": "Haute",
        "media": ", ".join(supports),
        "message": fields.get("Message", ""),
        "supports": supports,
        "bornes": bornes,
        "lignes": [ligne],
        "destinataire": ", ".join(bornes),
        "ligne_veh": ligne,
        "fond": False,
    }
    state.setdefault("messages", []).insert(0, msg)
    state.setdefault("messages_actifs", []).insert(0, msg)
    shown = state.setdefault("affichage_bornes", {})
    if any(s.startswith("BIV") for s in supports):
        for code in bornes:
            shown.setdefault(code, []).append(mid)
    if "BIV WEB" in supports:
        state.setdefault("affichage_web", []).append(mid)


def apply_mc(state: dict, fields: dict[str, str]) -> None:
    ids = [e.get("id", 0) for e in state.get("evenements", [])]
    event = {
        "id": max([505799, *ids]) + 1,
        "statut": "Ouvert",
        "categorie_principale": fields.get("Catégorie principale"),
        "categorie_detaillee": fields.get("Catégorie détaillée"),
        "intitule": fields.get("Intitulé"),
        "parc": fields.get("Parc"),
        "actions": [
            {
                "id": "perte_exploitation",
                "clos": True,
                "mesure_consequence": True,
                "type_non_realisation": fields.get("Type de non-réalisation"),
                "sous_type_non_realisation": fields.get("Sous-type de non-réalisation"),
                "mesure": fields.get("Mesure"),
                "type_mesure": fields.get("Type de mesure"),
            },
            {"id": "diffusion_groupe", "obligatoire": True, "clos": True, "diffusion_groupe": True},
        ],
        "journal_robot": [
            f"ROBOT 2026-11-07 18:4{i}:00 - Email envoyé à : {g}"
            for i, g in enumerate(
                ["Superviseurs RG", "Responsables de Groupe", "Sûreté", "Sous traitance et Perte Exploitation"]
            )
        ],
        "clos_at": None,
    }
    state.setdefault("evenements", []).insert(0, event)


_APPLY = {"saeiv": apply_saeiv, "siv": apply_siv, "main_courante": apply_mc}


def apply_effect_to_state(target: str, state: dict, fields: dict[str, str]) -> None:
    _APPLY[target](state, fields)


def sim_effect(target: str, fields: dict[str, str]) -> None:
    """Default applier: mutate the fake décor that the observers poll (MODE=simule)."""
    from ..sim import decors as sim

    decor = {"saeiv": sim.saeiv, "siv": sim.siv, "main_courante": sim.mc}[target]
    apply_effect_to_state(target, decor.state, fields)


# ------------------------------------------------------------------ the client


class FakeHClient:
    """Implements HClient. `fail_attempts` makes the first N attempts of every action end
    as failed *without* touching the décor (rehearse retry + fallback)."""

    def __init__(
        self,
        effect: Callable[[str, dict[str, str]], None] | None = None,
        *,
        step_delay_s: float | None = None,
        fail_attempts: int | None = None,
    ):
        self._effect = effect or sim_effect
        self._delay = step_delay_s
        self._fail = (
            fail_attempts
            if fail_attempts is not None
            else int(os.environ.get("H_FAKE_FAIL_ATTEMPTS", "0"))
        )

    async def _sleep(self) -> None:
        delay = settings.fake_step_delay_s if self._delay is None else self._delay
        await asyncio.sleep(delay)

    async def _think(self, hooks: RunHooks, index: int, kind: str, text: str) -> None:
        hook = getattr(hooks, "on_thought", None)  # a test's own hooks may not have it
        if hook is not None:
            await hook(index, kind, text)

    async def run(self, spec: RunSpec, hooks: RunHooks) -> RunResult:
        await hooks.on_live_url(settings.fake_live_url.format(action_id=spec.action_id))
        phases = plan_for(spec.target, spec.fields)
        confirms = [i for i, p in enumerate(phases) if p.confirm is not None]
        asked = 0  # policy steps so far: one per confirmation, then the final reading of the page
        steps = 0
        last_fields: dict[str, str] = {}
        for pos, phase in enumerate(phases):
            for label in phase.steps:
                await self._sleep()
                await hooks.on_step(label)
                steps += 1
                if steps >= spec.max_steps:
                    return RunResult("failed", error="max_steps reached")
            if spec.attempt <= self._fail:
                return RunResult("failed", error="simulated agent failure")
            if phase.confirm is not None:
                summary, shown = phase.confirm
                # 2 thoughts around the confirmations (the first reads the summary, the last asks), 1 after the click
                if pos == confirms[0]:
                    await self._think(hooks, asked, "thinking", thinking_before_confirmation(spec.target, summary))
                if pos == confirms[-1]:
                    await self._think(hooks, asked, "saying", saying_before_confirmation(spec.target))
                asked += 1
                if not await hooks.request_confirmation(summary, shown):
                    return RunResult("interrupted", error="final click refused")
                await self._effect_now(spec, phase.effect_fields)
                last_fields = {**last_fields, **phase.effect_fields}
        if confirms:
            await self._sleep()
            await self._think(hooks, asked, "thinking", thinking_after_click(spec.target, last_fields or spec.fields))
        return RunResult("completed", answer="done (simulated)")

    async def _effect_now(self, spec: RunSpec, fields: dict[str, str]) -> None:
        # The effect lands "at the click", i.e. right after the approval.
        self._effect(spec.target, copy.deepcopy(fields))
