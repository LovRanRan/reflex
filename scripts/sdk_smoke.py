"""User-version ① smoke test: the public SDK end to end on Notepad (D52-D56).

  python scripts\\sdk_smoke.py            # learn (3 cold runs + clean-up) then run twice with new params
  python scripts\\sdk_smoke.py --run-only # skip learn
Uses REFLEX_HOME=<repo>/runs/sdk_home so it does not touch ~/.reflex. Workdir: sandbox/sdk_smoke.
Close Notepad first; hands off mouse and keyboard while it runs (~10 min, about $0.15).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("REFLEX_HOME", str(ROOT / "runs" / "sdk_home"))

import reflex_replay as rr  # noqa: E402
from reflex_replay.bench import running  # noqa: E402
from reflex_replay.env import Desktop  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-only", action="store_true")
    ap.add_argument("--model", default="claude-sonnet-5-5")
    a = ap.parse_args()
    if running("notepad.exe"):
        sys.exit("Notepad is open. Close it first.")
    desk = Desktop()  # close what the runs open, at the end
    wd = ROOT / "sandbox" / "sdk_smoke"
    wd.mkdir(parents=True, exist_ok=True)
    if not a.run_only:
        r = rr.learn("smoke_save_note",
                     "Open Notepad, type exactly: {text}\nThen save the file as {path} .",
                     params={"text": "hello from reflex sdk", "path": str(wd / "note.txt")},
                     workdir=wd, model=a.model)
        print("LEARN", r.verified, r.steps, "steps", f"${r.cost_usd:.3f}", r.path)
        for n in r.notes:
            print("  note:", n)
    for i, text in enumerate(["second text 123", "第三段 中文"], start=1):
        out = rr.run("smoke_save_note", params={"text": text, "path": str(wd / f"note_{i}.txt")},
                     confirm="auto", model=a.model)
        print(f"RUN {i}", "PASS" if out.ok else "FAIL", f"{out.elapsed_s:.2f}s",
              f"{out.steps_done}/{out.steps_total}", f"calls={out.model_calls}", out.skill_action, out.error[:150])
    print(rr.list_skills())
    desk.tidy()


if __name__ == "__main__":
    main()
