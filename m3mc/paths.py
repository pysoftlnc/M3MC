"""Пути лаунчера."""
from __future__ import annotations

import os


def default_root() -> str:
    """Корень игровых данных: %APPDATA%/M3MC (или ~/.m3mc вне Windows)."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "M3MC")
    return os.path.join(os.path.expanduser("~"), ".m3mc")
