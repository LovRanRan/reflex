"""Skill files on disk: versions, repair candidates, promotion (docs/DESIGN_SKILL_REPLAY.md §7.4, D24).

  skills/<id>.v<n>.json            promoted versions (highest n = current)
  skills/<id>.v<n>.candidate.json  a fallback repair, not yet verified

A candidate newer than the current version is what the next replay runs. If that replay passes
the task check with no fallback, it is promoted (renamed to .v<n>.json); otherwise it is rejected
(moved out of skills/ into the run folder) and the old version stays current.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from . import marks

_NAME = re.compile(r"^(?P<id>.+)\.v(?P<v>\d+)(?P<cand>\.candidate)?\.json$")


def _versions(skills_dir: Path, skill_id: str) -> list[tuple[int, bool, Path]]:
    out = []
    for p in skills_dir.glob(f"{skill_id}.v*.json"):
        m = _NAME.match(p.name)
        if m and m["id"] == skill_id:
            out.append((int(m["v"]), bool(m["cand"]), p))
    return sorted(out)


def load(skills_dir: Path, skill_id: str) -> tuple[dict[str, Any], Path, bool]:
    """Return (skill, path, is_candidate) for the skill the next replay should run."""
    vs = _versions(skills_dir, skill_id)
    if not vs:
        raise FileNotFoundError(f"no skill {skill_id!r} in {skills_dir}")
    promoted = [v for v in vs if not v[1]]
    best = promoted[-1] if promoted else None
    cands = [v for v in vs if v[1] and (best is None or v[0] > best[0])]
    pick = cands[-1] if cands else best
    return json.loads(pick[2].read_text(encoding="utf-8")), pick[2], pick[1]


def latest(skills_dir: Path, skill_id: str) -> tuple[dict[str, Any], Path]:
    """The newest promoted version (candidates ignored)."""
    vs = [v for v in _versions(skills_dir, skill_id) if not v[1]]
    if not vs:
        raise FileNotFoundError(f"no promoted skill {skill_id!r} in {skills_dir}")
    return json.loads(vs[-1][2].read_text(encoding="utf-8")), vs[-1][2]


def write_candidate(skill: dict[str, Any], steps: list[dict[str, Any]], repaired: dict[str, Any],
                    skills_dir: Path) -> Path:
    """Write the repaired steps as version n+1 candidate (n = highest version on disk)."""
    n = max([v for v, _, _ in _versions(skills_dir, skill["skill_id"])] + [skill["version"]])
    for s in steps:
        if marks.certain(s):  # a repair may have moved a step onto "Delete"
            s["side_effect"] = "irreversible"
    new = {**skill, "version": n + 1, "candidate": True, "steps": steps,
           "repaired_from": {"version": skill["version"], **repaired},
           "stats": {"runs": 0, "success": 0, "last_verified": None}}
    p = skills_dir / f"{skill['skill_id']}.v{n + 1}.candidate.json"
    p.write_text(json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def promote(path: Path) -> Path:
    s = json.loads(path.read_text(encoding="utf-8"))
    s.pop("candidate", None)
    out = path.with_name(path.name.replace(".candidate.json", ".json"))
    out.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    path.unlink()
    return out


def reject(path: Path, run_dir: Path) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    out = run_dir / f"rejected_{path.name}"
    shutil.move(str(path), str(out))
    return out
