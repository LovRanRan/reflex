"""⑤ pipeline (DESIGN §13, D49): recorded cold runs -> a verified background skill, no manual edits.

  python scripts\\build_skill.py --task T4                       # newest *_cold-rec CSV that has T4
  python scripts\\build_skill.py --task T4 --csv benchmarks\\results\\<stamp>_..._cold-rec.csv

1. among that task's PASSED recorded runs, pick the cleanest: all declared params used (else the skill
   is not parametric - T4 runs that reused Notepad's remembered find text), then fewest compiled steps,
   then fewer recorded actions. The compiler already applies D17 / D37 / D39-D41 rules
2. run scripts/auto_clean.py on it (G1-G3: unblock, truncate, minimise, verify 3/3) with --out skills
   -> skills/<id>.v1.json ("cleaned": "auto")
Hands off while it runs (auto_clean replays the task many times). 0 model calls.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reflex_replay import bench  # noqa: E402
from reflex_replay.compiler import CompileError, compile_record  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=sorted(bench.TASKS))
    ap.add_argument("--csv", type=Path, help="a *_cold-rec.csv; default: the newest one containing the task")
    a = ap.parse_args()

    csvs = [a.csv] if a.csv else sorted((ROOT / "benchmarks" / "results").glob("*_cold-rec.csv"), reverse=True)
    rows = []
    for c in csvs:
        rows = [r for r in csv.DictReader(open(c, encoding="utf-8")) if r["task"] == a.task]
        if rows:
            print(f"runs from {c.name}")
            break
    if not rows:
        sys.exit(f"no recorded runs for {a.task}")
    p = bench.skill_preset(a.task)
    cands = []
    for r in rows:
        rec = ROOT / r["run_dir"].replace("\\", "/") / "record.jsonl"
        if r["success"] != "1" or not rec.exists():
            print(f"  skip {r['run_dir']}: success={r['success']}")
            continue
        try:
            sk, _ = compile_record(rec, p["id"], p["params"], set(), set(), p["final_post"])
        except CompileError as e:
            print(f"  skip {r['run_dir']}: {e}")
            continue
        n_rec = sum(1 for _ in rec.open(encoding="utf-8"))
        missing = sorted(set(p["params"]) - set(sk["params"]))  # a run that never typed a param is not general
        cands.append((len(missing), len(sk["steps"]), n_rec, rec))
        print(f"  {r['run_dir']}: {len(sk['steps'])} compiled steps, {n_rec} recorded actions"
              + (f", params never used: {missing}" if missing else ""))
    if not cands:
        sys.exit("no usable recorded run")
    miss, steps, n_rec, best = min(cands)
    if miss:
        sys.exit(f"every run left {miss} param(s) unused - re-record (the skill would not be parametric)")
    print(f"cleanest: {best.parent.name} ({steps} steps) -> auto_clean")
    rel = best.relative_to(ROOT)
    code = subprocess.call([sys.executable, str(ROOT / "scripts" / "auto_clean.py"), "--task", a.task,
                            "--record", str(rel), "--irreversible", "", "--out", "skills"], cwd=ROOT)
    out = ROOT / "skills" / f"{p['id']}.v1.json"
    if code == 0 and out.exists():
        s = json.loads(out.read_text(encoding="utf-8"))
        fg = sum(1 for st in s["steps"] if st["action"] == "type_text" or (st["action"] == "key" and not st.get("bg")))
        print(f"BUILT {out.name}: {len(s['steps'])} steps, foreground keyboard steps {fg}")
    sys.exit(code)


if __name__ == "__main__":
    main()
