"""The brain (chantier W2): procedures, action proposals, free questions, recap.

Importing this package registers its bus handlers (see brain.py).
"""

from . import brain  # noqa: F401  (registers on_event / on_command / on_reset)
from .router import make_router

__all__ = ["make_router"]
