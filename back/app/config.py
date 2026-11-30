"""Environment configuration for the Senna back.

MODE: reel (poll the live decors) | simule (fake decors served by this app) |
rejeu (replay contrat/scenario_demo.jsonl through the bus).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(REPO_ROOT / "back" / ".env")
load_dotenv()

MODE = os.environ.get("MODE", "reel")
if MODE not in ("reel", "simule", "rejeu"):
    raise ValueError(f"MODE must be reel|simule|rejeu, got {MODE!r}")

PORT = int(os.environ.get("PORT", "8001"))
SIM_SPEED = float(os.environ.get("SIM_SPEED", "1"))
REPLAY_SPEED = float(os.environ.get("REPLAY_SPEED", "1"))

SAEIV_URL = os.environ.get("SAEIV_URL", "https://saeiv-production.up.railway.app")
SIV_URL = os.environ.get(
    "SIV_URL", "https://information-voyageur-production.up.railway.app"
)
MC_URL = os.environ.get(
    "MC_URL", "https://main-courante-production.up.railway.app"
)
SHEETS_URL = os.environ.get("SHEETS_URL", "")

HAI_API_KEY = os.environ.get("HAI_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GLADIA_API_KEY = os.environ.get("GLADIA_API_KEY", "")
LINKUP_API_KEY = os.environ.get("LINKUP_API_KEY", "")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")

if MODE in ("simule", "rejeu"):
    # simule: observers and future modules (W4 calls
    # POST {SAEIV_URL}/api/scenario/...) talk to the fake decors mounted under
    # /sim/*. rejeu is self-contained too: demo.reset must never write to the
    # shared live decors, so it gets the same localhost URLs.
    SAEIV_URL = f"http://localhost:{PORT}/sim/saeiv"
    SIV_URL = f"http://localhost:{PORT}/sim/siv"
    MC_URL = f"http://localhost:{PORT}/sim/mc"
