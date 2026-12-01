"""Commit + push via the job runner (Haichuan asked Claude to do the git steps, 2026-12-01).

Fixed sequence, nothing else: git status -> git add -A -> git commit -F runs/commit_msg.txt -> git push.
Stops at the first failing step. The message file is written by Claude after progress.md is updated
(workflow: progress first, then commit + push).
  python scripts\\git_sync.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MSG = ROOT / "runs" / "commit_msg.txt"


def git(*args: str) -> int:
    print(f"$ git {' '.join(args)}", flush=True)
    r = subprocess.run(["git", *args], cwd=ROOT, stdin=subprocess.DEVNULL, text=True,
                       encoding="utf-8", errors="replace", capture_output=True)
    out = (r.stdout + r.stderr).strip()
    if out:
        print(out, flush=True)
    return r.returncode


def main() -> None:
    if not MSG.exists() or not MSG.read_text(encoding="utf-8").strip():
        sys.exit("runs/commit_msg.txt is missing or empty")
    git("status", "--short")
    for step in (("add", "-A"), ("commit", "-F", str(MSG)), ("push",)):
        code = git(*step)
        if code != 0:
            sys.exit(f"git {step[0]} failed (exit {code}) - stopped")
    git("log", "--oneline", "-1")


if __name__ == "__main__":
    main()
