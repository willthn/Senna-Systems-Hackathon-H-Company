import copy
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
BACK = TESTS.parents[2]
ROOT = BACK.parent

# Repo root for `contrat.types` (never contrat/ itself: it would shadow stdlib `types`),
# back/ for `app.regles`.
for path in (ROOT, BACK):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

FIXTURES = TESTS / "fixtures"


@pytest.fixture
def load():
    """load("cap_4") -> a fresh deep copy of the captured SAEIV state."""

    def _load(prefix: str) -> dict:
        (path,) = FIXTURES.glob(f"{prefix}_*.json")
        return copy.deepcopy(json.loads(path.read_text(encoding="utf-8")))

    return _load
