"""Run one cold-start computer-use task and record timing/cost.

Examples (PowerShell, from D:\\Reflex):
  .\\.venv\\Scripts\\python.exe scripts\\run_task.py "Open Notepad and type: hello reflex" --model claude-haiku-5-5
  .\\.venv\\Scripts\\python.exe scripts\\run_task.py "Open Calculator and compute 6*7" --model claude-sonnet-5-5

Safety: hands off mouse/keyboard while it runs. To abort: slam the mouse into the
TOP-LEFT corner of the screen (failsafe) or press Ctrl+C in this window.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import anthropic  # noqa: E402

from reflex_replay.agent import run_task  # noqa: E402
from reflex_replay.computer import ScreenshotComputer  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("--model", default="claude-haiku-5-5",
                    help="claude-haiku-5-5 (plumbing, cheapest) | claude-sonnet-5-5 (benchmarks)")
    ap.add_argument("--max-turns", type=int, default=25)
    ap.add_argument("--max-cost", type=float, default=0.50, help="USD cap per run")
    ap.add_argument("--width", type=int, default=1280, help="screenshot width sent to the model")
    ap.add_argument("--yes", action="store_true", help="skip the start confirmation")
    a = ap.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set (open a new PowerShell after setting it).")

    print(f"Task : {a.task}\nModel: {a.model} | max {a.max_turns} turns | max ${a.max_cost:.2f}")
    print("Abort: move mouse to TOP-LEFT corner, or Ctrl+C.")
    if not a.yes and input("Start? [y/N] ").strip().lower() != "y":
        return
    for i in (3, 2, 1):
        print(f"  starting in {i}...", end="\r"); time.sleep(1)

    slug = re.sub(r"[^a-z0-9]+", "-", a.task.lower())[:40].strip("-")
    run_dir = Path("runs") / f"{time.strftime('%Y%m%d-%H%M%S')}_{slug}"
    s = run_task(a.task, ScreenshotComputer(max_width=a.width), anthropic.Anthropic(),
                 model=a.model, max_turns=a.max_turns, max_cost_usd=a.max_cost, run_dir=run_dir)

    print("\n=== Result ===")
    print(f"status      : {s.status}")
    print(f"elapsed     : {s.elapsed_s:.1f}s  (model {s.model_time_s:.1f}s, actions {s.action_time_s:.1f}s)")
    print(f"model calls : {s.model_calls} | actions {s.actions} (errors {s.action_errors})")
    print(f"tokens      : {s.usage}")
    print(f"cost        : ${s.cost_usd:.4f}")
    print(f"final       : {s.final_text[:200]}")
    print(f"trace       : {run_dir}")


if __name__ == "__main__":
    main()
