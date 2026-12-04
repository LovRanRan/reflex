"""Compile + clean a skill from earlier recorded runs with the CURRENT compiler (learn(records=), 0 model calls).
  python scripts\\learn_from_records.py <learn run dir> --id ID --task "..." --params '{"k": "v"}' \\
      --check '[...]' --workdir DIR [--skills-dir skills]
"""
import argparse
import json
import os
import sys
from pathlib import Path
import faulthandler

faulthandler.dump_traceback_later(90, repeat=True)  # a hang prints where it is stuck, every 90 s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("REFLEX_HOME", str(ROOT / "runs" / "sdk_home"))
import reflex_replay as rr  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("run_dir", type=Path)
ap.add_argument("--id", required=True)
ap.add_argument("--task", required=True)
ap.add_argument("--params", required=True)
ap.add_argument("--check", required=True)
ap.add_argument("--workdir")
ap.add_argument("--skills-dir", default=str(ROOT / "skills"))
a = ap.parse_args()
r = rr.learn(a.id, a.task, json.loads(a.params), check=json.loads(a.check), workdir=a.workdir,
             records=sorted(a.run_dir.glob("cold_*/record.jsonl")), skills_dir=a.skills_dir)
print("LEARN", r.verified, r.steps, "steps,", r.clean_trials, "trials", r.path)
for n in r.notes:
    print("  note:", n)
