"""Where user skills and runs live (D54): ~/.reflex, or $REFLEX_HOME."""

from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("REFLEX_HOME") or Path.home() / ".reflex")


def skills_dir() -> Path:
    p = home() / "skills"
    p.mkdir(parents=True, exist_ok=True)
    return p


def runs_dir() -> Path:
    p = home() / "runs"
    p.mkdir(parents=True, exist_ok=True)
    return p
