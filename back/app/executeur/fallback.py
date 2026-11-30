"""Fallback: execute an action ourselves through the décor's own API when the H agent
failed twice (mode "fallback", live_url null, no agent steps).

UNKNOWN (HANDOFF §5 item 6): the live décors are only known to expose
`POST /api/scenario/<step>` (demo controls) — no action API route for 'Retenue à quai…',
'Terminus partiel…', 'Annuler un ordre…', a SIV message or a main courante event has been
confirmed. So `REAL_ROUTES` is deliberately EMPTY: a failed action ends `failed`
rather than guessing a route and writing to a live décor.

When a route is discovered (live test, announced first), register it here with
`register_fallback(target, matcher, factory)`; nothing else changes.

In H_MODE=fake the "décor API" is the fake décor itself, so the retry -> fallback path
can be rehearsed end to end.
"""

import logging
from collections.abc import Awaitable, Callable

from . import fake_client
from .settings import settings

logger = logging.getLogger(__name__)

FallbackFn = Callable[[], Awaitable[None]]
Matcher = Callable[[dict[str, str]], bool]

# (target, matcher on the action fields, factory(fields) -> awaitable fn)
REAL_ROUTES: list[tuple[str, Matcher, Callable[[dict[str, str]], FallbackFn]]] = []

# fake mode: how the fake "décor API" applies the effect (tests may replace it)
fake_effect: Callable[[str, dict[str, str]], None] = fake_client.sim_effect


def register_fallback(
    target: str, matcher: Matcher, factory: Callable[[dict[str, str]], FallbackFn]
) -> None:
    REAL_ROUTES.append((target, matcher, factory))


def get_fallback(target: str, fields: dict[str, str]) -> FallbackFn | None:
    if settings.h_mode == "fake":

        async def _fake() -> None:
            fake_effect(target, dict(fields))

        return _fake
    for route_target, matcher, factory in REAL_ROUTES:
        if route_target == target and matcher(fields):
            return factory(dict(fields))
    return None
