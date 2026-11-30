"""W3 — H executor: runs approved SAEIV / SIV / main courante actions with H agents,
verifies them in the décor state, retries once, falls back to the décor API, or fails.

Importing this package registers the command handlers on the bus (no router needed).
"""

from . import runner  # noqa: F401  (registers action.* handlers and the reset hook)
from .runner import pending_confirmations  # noqa: F401  (re-sent to a cockpit that connects)
from .runner import frame_png, frames_of, latest_screenshot  # noqa: F401  (served by GET /api/actions/{id}/frames…)
