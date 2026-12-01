"""Adaptive timeouts (DESIGN §9, D5 upgrade path, H1-H2).

Timeouts never slow a passing replay (a check returns the moment it holds); they decide how fast a
mismatch is detected and whether a slow moment is mistaken for one. So each step learns its own:

  timeout = clamp(K x longest observed wait, FLOOR, CEIL), per phase (pre / post)

  - samples: the last WINDOW clean replays (ok, no fallback, task check passed); a pre that was
    skipped (already verified by the previous post) is not a sample
  - fewer than MIN_SAMPLES -> the compiled default (3 / 5 / 10 s) stays (H2)
  - stored outside the skill, per machine: skills/.stats/<id>.v<n>.json, not in git (H1)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

K, FLOOR, CEIL = 3.0, 1.0, 15.0   # D5
WINDOW, MIN_SAMPLES = 20, 3       # H2

Stats = dict[str, Any]  # {"steps": {"<k>": {"pre": [s, ...], "post": [s, ...]}}, "runs": n}


def stats_path(skills_dir: Path, skill: dict[str, Any]) -> Path:
    return skills_dir / ".stats" / f"{skill['skill_id']}.v{skill['version']}.json"


def load(path: Path) -> Stats:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"steps": {}, "runs": 0}


def save(path: Path, stats: Stats) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(stats, indent=1), encoding="utf-8")
    tmp.replace(path)


def record(stats: Stats, step_times: list[dict[str, Any]]) -> Stats:
    """Add one clean replay's waits (ReplayResult.step_times)."""
    for rec in step_times:
        st = stats["steps"].setdefault(str(rec["step"]), {"pre": [], "post": []})
        if "pre_s" in rec and not rec.get("pre_skipped"):
            st["pre"] = (st["pre"] + [rec["pre_s"]])[-WINDOW:]
        if "post_s" in rec:
            st["post"] = (st["post"] + [rec["post_s"]])[-WINDOW:]
    stats["runs"] = stats.get("runs", 0) + 1
    return stats


def _one(samples: list[float]) -> float | None:
    if len(samples) < MIN_SAMPLES:
        return None
    return round(min(CEIL, max(FLOOR, K * max(samples))), 2)


def learned(stats: Stats) -> dict[int, tuple[float | None, float | None]]:
    """step index -> (pre timeout s, post timeout s); None = keep the compiled default."""
    out = {}
    for k, st in stats.get("steps", {}).items():
        pre, post = _one(st.get("pre", [])), _one(st.get("post", []))
        if pre is not None or post is not None:
            out[int(k)] = (pre, post)
    return out
