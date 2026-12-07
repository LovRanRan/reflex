"""Live check of D90-D93 on the real desktop (about 4 min, Notepad only, hands off;
windows opened meanwhile are closed):

  python scripts/check_marks_live.py
  1 save to a new file          -> done, nothing asked
  2 same path again             -> Windows asks "replace?" -> stopped, the file is unchanged (one repair call)
  3 the same after the user's OK -> replaced
  4 learn the same task         -> marked by the real model, repeated because the workdir undoes it
Works on copies: skills and files in runs/marks_live_<time>/.
"""

from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> None:
    from reflex_replay import bench, env, sdk
    from reflex_replay.mcp_server import Reflex, load_user_env

    if bench.running("Notepad.exe"):
        sys.exit("Notepad is open. Close it yourself first.")
    load_user_env(("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"))
    out = ROOT / "runs" / f"marks_live_{time.strftime('%Y%m%d-%H%M%S')}"
    work, sdir = out / "work", out / "skills"
    work.mkdir(parents=True)
    sdir.mkdir()
    os.environ["REFLEX_HOME"] = str(out / "home")
    shutil.copy(ROOT / "skills" / "notepad_save.v2.json", sdir)
    rx, desk, f = Reflex(sdir), env.Desktop(), work / "note.txt"
    bad = []

    def expect(name: str, ok: bool, r: object) -> None:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      {r}"), flush=True)
        bad.extend([name] * (not ok))

    try:
        r = rx.run_skill("notepad_save", {"text": "one", "path": str(f)})
        expect("1 new file: saved, not asked", r["ok"] and not r.get("needs_confirmation") and f.read_text() == "one", r)
        desk.tidy()
        r = rx.run_skill("notepad_save", {"text": "two", "path": str(f)})
        expect("2 file exists: stopped, unchanged", not r["ok"] and bool(r.get("needs_confirmation")) and f.read_text() == "one", r)
        print("      ", r.get("message"), f"${r.get('cost_usd', 0):.3f}")
        desk.tidy()
        r = rx.run_skill("notepad_save", {"text": "two", "path": str(f)}, allow_irreversible=True)
        expect("3 after the OK: replaced", r["ok"] and f.read_text() == "two", r)
        desk.tidy()
        f.unlink()
        r = sdk.learn("save_note", "Open Notepad, type exactly: {text}\nThen save the file as {path}",
                      {"text": "hello Reflex", "path": str(work / "learned.txt")}, workdir=work, runs=2, verify=2, skills_dir=sdir)
        expect("4 learned: repeated, nothing to ask about", r.verified and r.needs_ok == [] and len(r.runs) == 2, r)
        print(f"       {r.steps} steps, {r.clean_trials} clean-up replays, ${r.cost_usd:.3f}", r.notes)
    finally:
        desk.tidy()
    print("ALL PASS" if not bad else f"FAILED: {bad}", "|", out)


if __name__ == "__main__":
    main()
