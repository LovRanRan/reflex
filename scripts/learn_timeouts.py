"""One-off: seed adaptive-timeout stats (§9) from replays already on disk, then print the table.

  python scripts\\learn_timeouts.py            # all skills in skills/
  python scripts\\learn_timeouts.py --show     # only print current learned timeouts

Uses runs/replay_*/**/replay.json that passed with no fallback and match the skill's step count.
Old runs are only ever slower than today's engine, so they make timeouts larger (the safe side).
Each run's task check is not in replay.json; ok + every post check passing is used instead.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex_replay import skills as store  # noqa: E402
from reflex_replay import timeouts as tmo  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skills", type=Path, default=Path("skills"))
    ap.add_argument("--runs", type=Path, default=Path("runs"))
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    ids = sorted({p.name.split(".v")[0] for p in a.skills.glob("*.v*.json")})
    files = sorted(a.runs.glob("replay_*/**/replay.json"), key=lambda p: p.stat().st_mtime)
    for sid in ids:
        skill, _, _ = store.load(a.skills, sid)
        path = tmo.stats_path(a.skills, skill)
        stats = tmo.load(path)
        if not a.show:
            stats, n = {"steps": {}, "runs": 0}, 0
            for f in files:
                r = json.loads(f.read_text(encoding="utf-8"))
                if r["skill_id"] == sid and r["ok"] and not r.get("repairs") \
                        and r["steps_total"] == len(skill["steps"]):
                    tmo.record(stats, r["step_times"])
                    n += 1
            tmo.save(path, stats)
        lt = tmo.learned(stats)
        print(f"== {sid} v{skill['version']}: {stats.get('runs', 0)} clean runs -> {path}")
        for k, s in enumerate(skill["steps"]):
            d = s.get("timeout_ms", 3000) / 1000
            pre, post = lt.get(k, (None, None))
            print(f"  {k:>2} {s['action']:<9} compiled {d:>4.1f}s -> pre {pre or d:>4.1f}s  post {post or d:>4.1f}s")


if __name__ == "__main__":
    main()
