"""Access to the shared contract in contrat/.

The repo root (back/..) goes on sys.path — never contrat/ itself, because
contrat/types.py would shadow the stdlib `types` module. Everything Senna shows
and every identifier is in English; legacy PCC fields stay in French.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contrat.types import *  # noqa: F401,F403,E402
