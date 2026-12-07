"""T7-T10 (D65): make the benchmark skill with the public SDK's learn(), not the bench pipeline.

  python scripts\\learn_bench.py --task T7
Same as a user would: task template + params + end-state check; reset = bench setup (fixture files)
plus closing the test apps. Writes skills/<id>.v<n>.json (verified) or .candidate.json.
Close Paint / Word / Excel / Notepad first; hands off (3 cold runs + clean-up, ~5 min, ~$0.15).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import faulthandler

faulthandler.dump_traceback_later(90, repeat=True)  # a hang prints where it is stuck, every 90 s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import os  # noqa: E402

os.environ.setdefault("REFLEX_HOME", str(ROOT / "runs" / "sdk_home"))  # run dirs readable next to the repo
import reflex_replay as rr  # noqa: E402
from reflex_replay import bench  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=sorted(bench.APP_TASKS))
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--records-from", type=Path, help="a learn run dir: reuse its cold_*/record.jsonl (0 calls)")
    a = ap.parse_args()
    if bench.busy_apps():
        sys.exit(f"{', '.join(bench.busy_apps())} open. Close it yourself first.")
    task = bench.TASKS[a.task]

    def setup() -> None:
        bench.close_test_apps()
        task.setup()

    setup()
    pre = bench.skill_preset(a.task)
    r = rr.learn(pre["id"], pre["task"], params=pre["params"], check=pre["final_post"], setup=setup,
                 runs=a.runs, repeat=True, model=a.model, skills_dir=ROOT / "skills",
                 records=sorted(a.records_from.glob("cold_*/record.jsonl")) if a.records_from else None)
    ok, why = task.check()
    print(f"LEARN {a.task} verified={r.verified} steps={r.steps} clean_trials={r.clean_trials} "
          f"cost=${r.cost_usd:.3f} bench_check={ok} ({why})\n  {r.path}\n  run dir: {r.run_dir}")
    for c in r.runs:
        print("  cold", c)
    for n in r.notes:
        print("  note:", n)
    bench.close_test_apps()


if __name__ == "__main__":
    main()
