"""Resolve HERMES_HOME for standalone skill scripts."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from hermes_constants import get_hermes_home as get_hermes_home
except (ModuleNotFoundError, ImportError):

    def get_hermes_home() -> Path:
        val = os.environ.get("HERMES_HOME", "").strip()
        return Path(val) if val else Path.home() / ".hermes"
