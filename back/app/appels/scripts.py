"""Load the scripted calls from audio/*/script.json as contract Call objects.

The folder name is the call key ("1022", "1015", "recall_1015", "mercier"); the
call id comes from the file itself ("call_1022"...). Extra keys of the script
(trigger, on_end) are documentation only: the wiring lives in flows.py.
"""

import json
import logging

from ..config import REPO_ROOT
from ..contract import Call, Turn

logger = logging.getLogger(__name__)

AUDIO_DIR = REPO_ROOT / "audio"


def load_call(call_id: str) -> Call | None:
    """A fresh Call (status "ringing") for a call id such as "call_1022", or None."""
    for path in sorted(AUDIO_DIR.glob("*/script.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.exception("bad call script %s", path)
            continue
        if raw.get("id") != call_id:
            continue
        return Call(
            id=raw["id"],
            direction=raw["direction"],
            caller=raw["caller"],
            role=raw["role"],
            vehicle=raw["vehicle"],
            service=raw["service"],
            stop=raw["stop"],
            status="ringing",
            turns=[
                Turn(
                    index=t["index"],
                    speaker=t["speaker"],
                    audio=t.get("audio"),
                    text=t["text"],
                    transcript=None,
                )
                for t in raw["turns"]
            ],
        )
    logger.error("no script for call %s", call_id)
    return None
