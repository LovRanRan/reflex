"""Warm replay benchmark: run a compiled skill N times per task, auto-checked, saved to CSV.

Examples (from D:\\Reflex, venv active; close Notepad first):
  python scripts\\replay.py --tasks T1 --trials 1                  # first try
  python scripts\\replay.py --tasks T1,T2,T3 --trials 5            # Week 2 warm numbers
Irreversible steps auto-run here (--confirm auto, D8). Abort: Ctrl+C.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex.bench import TASKS, close_test_apps, running, skill_preset  # noqa: E402
from reflex.replay import Replayer  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="T1,T2,T3")
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--confirm", default="auto", choices=["auto", "ask"])
    ap.add_argument("--skills", type=Path, default=Path("skills"))
    ap.add_argument("--debug", action="store_true", help="dump UI state + screenshot after every step")
    a = ap.parse_args()

    if running("notepad.exe"):
        sys.exit("Notepad is open. Close it yourself first (trials close Notepad between runs).")
    ids = [t.strip() for t in a.tasks.split(",") if t.strip()]
    plan = [(i, tid) for i in range(1, a.trials + 1) for tid in ids]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = Path("runs") / f"replay_{stamp}"
    results_dir = Path("benchmarks") / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    csv_path = results_dir / f"{stamp}_replay_warm.csv"
    fields = ["task", "trial", "mode", "skill", "success", "check", "replay_ok", "failed_step",
              "error", "elapsed_s", "fg_steps", "model_calls", "cost_usd", "run_dir"]
    rp = Replayer()
    rp.debug = a.debug
    rows: list[dict] = []
    print(f"{len(plan)} replays. Hands off. Abort: Ctrl+C.")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        try:
            for n, (trial, tid) in enumerate(plan, start=1):
                pre = skill_preset(tid)
                skill = json.loads((a.skills / f"{pre['id']}.v1.json").read_text(encoding="utf-8"))
                task = TASKS[tid]
                close_test_apps()
                task.setup()
                time.sleep(1.5)
                run_dir = base / f"{tid}_{trial}"
                r = rp.replay(skill, pre["params"], run_dir, confirm=a.confirm)
                time.sleep(1.0)  # same flush wait as bench.py before checking
                ok, why = task.check()
                row = {"task": tid, "trial": trial, "mode": "warm", "skill": skill["skill_id"],
                       "success": int(ok), "check": why, "replay_ok": int(r.ok),
                       "failed_step": r.failed_step, "error": r.error[:200],
                       "elapsed_s": r.elapsed_s,
                       "fg_steps": sum(1 for t in r.step_times if t.get("fallback")), "model_calls": 0, "cost_usd": 0,
                       "run_dir": str(run_dir)}
                w.writerow(row); fh.flush()
                rows.append(row)
                print(f"[{n}/{len(plan)}] {tid} #{trial}: {'PASS' if ok else 'FAIL'} ({why}) | "
                      f"{r.elapsed_s:.2f}s | steps {r.steps_done}/{r.steps_total} | fg {row['fg_steps']}"
                      f"{' | ' + r.error[:120] if r.error else ''}")
        except KeyboardInterrupt:
            print("\nStopped by user.")
        finally:
            close_test_apps()
            rp.close()

    print("\n=== Summary (warm replay, 0 model calls) ===")
    print(f"{'task':<5}{'pass':>7}{'mean s':>9}{'median s':>10}")
    for tid in ids:
        r = [x for x in rows if x["task"] == tid]
        if r:
            el = [x["elapsed_s"] for x in r]
            print(f"{tid:<5}{sum(x['success'] for x in r):>3}/{len(r):<3}{st.mean(el):>9.2f}{st.median(el):>10.2f}")
    print(f"CSV: {csv_path}")


if __name__ == "__main__":
    main()
