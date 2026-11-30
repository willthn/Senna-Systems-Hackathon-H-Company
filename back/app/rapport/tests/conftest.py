import json
import sys
from pathlib import Path

import pytest

BACK = Path(__file__).resolve().parents[3]  # back/
ROOT = BACK.parent  # repo root (never contrat/ itself: it would shadow stdlib `types`)
for path in (ROOT, BACK):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

SCENARIO = ROOT / "contrat" / "scenario_demo.jsonl"


@pytest.fixture
def chronology() -> list[dict]:
    events = [json.loads(line) for line in SCENARIO.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [e for e in events if e["type"] != "state.full"]
