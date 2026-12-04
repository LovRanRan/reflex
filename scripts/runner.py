"""Job runner: lets Claude run this repo's test scripts on Windows without copy-paste.

Start once in the VS Code terminal (D:\\Reflex, venv active) and leave it running:
  python scripts\\runner.py
Claude drops job files into runs/queue/<id>.json; the runner executes them one at a time and writes
runs/queue/<id>.out (live output) and runs/queue/<id>.done (exit code). Stop: Ctrl+C.

Allowed (anything else is refused and reported):
  {"args": ["scripts/<name>.py", ...]}   a script that exists in this repo's scripts/ folder
  {"args": ["-m", "pytest", ...]}        the test suite
No shell, no other programs; runs with this venv's Python, cwd = repo root, stdin closed.
While a job runs, keep hands off mouse and keyboard (replays drive real apps).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "runs" / "queue"


def allowed(args: list[str]) -> str | None:
    """None if allowed, else the reason."""
    if not args or not all(isinstance(a, str) for a in args):
        return "args must be a non-empty list of strings"
    if args[:2] == ["-m", "pytest"]:
        return None
    script = (ROOT / args[0]).resolve()
    if script.parent != (ROOT / "scripts").resolve() or script.suffix != ".py" or not script.exists():
        return f"only scripts/<name>.py in this repo or -m pytest (got {args[0]!r})"
    if script.name == "runner.py":
        return "the runner does not start itself"
    return None


def run(job: Path) -> None:
    jid = job.stem
    out, done = QUEUE / f"{jid}.out", QUEUE / f"{jid}.done"
    try:
        spec = json.loads(job.read_text(encoding="utf-8"))
        args = spec.get("args")
    except Exception as e:  # noqa: BLE001
        args, spec = None, {}
        why = f"bad job file: {e}"
    else:
        why = allowed(args)
    os.replace(job, job.with_suffix(".taken"))  # replace: a re-submitted id must not crash the runner
    if why:
        out.write_text(f"REFUSED: {why}\n", encoding="utf-8")
        done.write_text("refused", encoding="utf-8")
        print(f"[{time.strftime('%H:%M:%S')}] {jid}: REFUSED ({why})")
        return
    print(f"[{time.strftime('%H:%M:%S')}] {jid}: python {' '.join(args)}")
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    t0 = time.perf_counter()
    with out.open("w", encoding="utf-8") as fh:
        p = subprocess.Popen([sys.executable, *args], cwd=ROOT, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                             text=True, encoding="utf-8", errors="replace")
        for line in p.stdout:
            fh.write(line)
            fh.flush()
            print("   " + line, end="")
        code = p.wait()
    done.write_text(str(code), encoding="utf-8")
    print(f"[{time.strftime('%H:%M:%S')}] {jid}: exit {code} ({time.perf_counter() - t0:.0f} s)")


def main() -> None:
    QUEUE.mkdir(parents=True, exist_ok=True)
    print(f"Runner ready - watching {QUEUE} (Ctrl+C to stop). Keep hands off while a job runs.")
    try:
        while True:
            jobs = sorted(QUEUE.glob("*.json"))
            if jobs:
                time.sleep(0.3)  # a job file still being written (copied over the network share) reads empty
                try:
                    run(jobs[0])
                except Exception as e:  # noqa: BLE001 - one bad job must not stop the runner
                    print(f"[{time.strftime('%H:%M:%S')}] {jobs[0].stem}: runner error {type(e).__name__}: {e}")
                    try:
                        os.replace(jobs[0], jobs[0].with_suffix(".bad"))
                    except OSError:
                        pass
            else:
                time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nRunner stopped.")


if __name__ == "__main__":
    main()
