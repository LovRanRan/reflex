"""Run the baseline benchmark: tasks x trials, interleaved, auto-checked, saved to CSV.

Examples (from D:\\Reflex, venv active):
  python scripts\\bench.py --model claude-haiku-5-5 --trials 1          # smoke test, ~1 cent
  python scripts\\bench.py --model claude-sonnet-5-5 --trials 3         # cold-start baseline
  python scripts\\bench.py --model claude-sonnet-5-5 --trials 3 --record  # + UIA record.jsonl (not a timing baseline)

Before running: close Notepad yourself (the runner will refuse otherwise), stay on this
virtual desktop, and keep hands off. Abort: mouse to TOP-LEFT corner, or Ctrl+C.
"""

from __future__ import annotations

import argparse
import csv
import os
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import anthropic  # noqa: E402

from reflex_replay.agent import run_task  # noqa: E402
from reflex_replay.bench import TASKS, close_test_apps, running, sandbox  # noqa: E402
from reflex_replay.computer import ScreenshotComputer  # noqa: E402
from reflex_replay.recorder import RecordingComputer  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--tasks", default="T1,T2,T3")
    ap.add_argument("--max-turns", type=int, default=30)
    ap.add_argument("--max-cost", type=float, default=0.50, help="USD cap per run")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--record", action="store_true",
                    help="capture UIA targets into record.jsonl (adds overhead; not a timing baseline)")
    a = ap.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set.")
    if running("notepad.exe"):
        sys.exit("Notepad is open. Close it yourself first (the runner closes Notepad between "
                 "trials and must not touch your own files). Tip: Notepad Settings -> "
                 "'When Notepad starts' -> 'Open a new window' avoids restoring old tabs.")

    ids = [t.strip() for t in a.tasks.split(",") if t.strip()]
    plan = [(i, tid) for i in range(1, a.trials + 1) for tid in ids]  # interleaved: T1,T2,T3,T1,...
    print(f"Model {a.model} | {len(plan)} runs | sandbox {sandbox()}")
    print("Hands off. Abort: mouse to TOP-LEFT corner, or Ctrl+C.")
    if not a.yes and input("Start? [y/N] ").strip().lower() != "y":
        return

    stamp = time.strftime("%Y%m%d-%H%M%S")
    mode = "cold-rec" if a.record else "cold"
    base = Path("runs") / f"bench_{stamp}_{a.model}{'_rec' if a.record else ''}"
    results_dir = Path("benchmarks") / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    csv_path = results_dir / f"{stamp}_{a.model}_{mode}.csv"
    fields = ["task", "trial", "mode", "model", "success", "check", "agent_status", "elapsed_s",
              "model_calls", "actions", "action_errors", "cost_usd", "run_dir"]
    computer = RecordingComputer() if a.record else ScreenshotComputer()
    client = anthropic.Anthropic()
    rows: list[dict] = []

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        try:
            for n, (trial, tid) in enumerate(plan, start=1):
                task = TASKS[tid]
                close_test_apps()
                task.setup()
                time.sleep(1.5)
                print(f"\n[{n}/{len(plan)}] {tid} trial {trial}")
                run_dir = base / f"{tid}_{trial}"
                if a.record:
                    computer.start(run_dir)
                s = run_task(task.prompt(), computer, client, model=a.model,
                             max_turns=a.max_turns, max_cost_usd=a.max_cost, run_dir=run_dir)
                time.sleep(1.0)  # let file writes flush before checking
                ok, why = task.check()
                row = {"task": tid, "trial": trial, "mode": mode, "model": a.model,
                       "success": int(ok), "check": why, "agent_status": s.status,
                       "elapsed_s": round(s.elapsed_s, 2), "model_calls": s.model_calls,
                       "actions": s.actions, "action_errors": s.action_errors,
                       "cost_usd": round(s.cost_usd, 5), "run_dir": str(run_dir)}
                w.writerow(row); fh.flush()
                rows.append(row)
                print(f"  -> {'PASS' if ok else 'FAIL'} ({why}) | {s.elapsed_s:.1f}s | "
                      f"{s.model_calls} calls | ${s.cost_usd:.4f}")
                if s.status == "error" and "Interrupted" in s.final_text:
                    break
        except KeyboardInterrupt:
            print("\nStopped by user.")
        finally:
            close_test_apps()
            if a.record:
                computer.close()

    print(f"\n=== Summary ({mode}) ===")
    print(f"{'task':<5}{'pass':>7}{'mean s':>9}{'median s':>10}{'calls':>7}{'mean $':>9}")
    for tid in ids:
        r = [x for x in rows if x["task"] == tid]
        if not r:
            continue
        el = [x["elapsed_s"] for x in r]
        print(f"{tid:<5}{sum(x['success'] for x in r):>3}/{len(r):<3}{st.mean(el):>9.1f}"
              f"{st.median(el):>10.1f}{st.mean(x['model_calls'] for x in r):>7.1f}"
              f"{st.mean(x['cost_usd'] for x in r):>9.4f}")
    print(f"total cost ${sum(x['cost_usd'] for x in rows):.4f} | CSV: {csv_path}")


if __name__ == "__main__":
    main()
