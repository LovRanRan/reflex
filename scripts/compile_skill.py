"""Compile one recorded run into a skill JSON (prints a step table for manual review).

Examples (from D:\\Reflex, venv active):
  python scripts\\compile_skill.py --task T1 --record runs\\<bench>_rec\\T1_2\\record.jsonl
  python scripts\\compile_skill.py --task T1 --record ... --drop 5,6 --irreversible 30
  python scripts\\compile_skill.py --task T3 --record ... --drop ... --version 2 --probe-reads
Re-run with more --drop seqs until the table only has the steps you want (D10 manual review).

--probe-reads (D37, Windows, close Notepad first, hands off ~15 s): typed numbers that are not params
are looked up on screen by replaying up to the step that types them; a match becomes a `read` step.
The skill is then replayed once in full and written only if the task check passes.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex import bench  # noqa: E402
from reflex import reads  # noqa: E402
from reflex.compiler import CompileError, compile_record, describe  # noqa: E402


def ints(s: str) -> set[int]:
    return {int(x) for x in s.split(",") if x.strip()} if s else set()


def skill_apps(skill: dict) -> list[str]:
    apps: list[str] = []
    for s in skill["steps"]:
        app = (s.get("target") or {}).get("window_app") or s.get("window_app")
        if app and app not in apps:
            apps.append(app)
    return apps


def probe_reads(skill: dict, preset: dict, task: bench.Task, run_root: Path) -> list[dict]:
    """D37: one partial replay per candidate, then look for the number in the skill's own apps
    (not the terminal, which is printing it). 0 matches = a constant; >1 = refuse to guess."""
    from reflex.replay import Replayer, substitute

    cands = reads.candidates(skill["steps"])
    if not cands:
        print("probe: no typed numbers -> nothing to read")
        return []
    specs: list[dict] = []
    rp = Replayer()
    try:
        for n, (k, lit) in enumerate(cands, start=1):
            bench.close_test_apps()
            task.setup()
            time.sleep(1.5)
            part = {**skill, "steps": skill["steps"][:k]}
            r = rp.replay(part, preset["params"], run_root / f"probe_{n}", confirm="auto")
            if not r.ok:
                sys.exit(f"PROBE: replay up to step {k} failed at step {r.failed_step}: {r.error}")
            c = substitute(skill["steps"][k].get("target"), preset["params"])
            try:  # the window typed into echoes its own content (title bar, tab) -> never a source
                hit = rp.find(c) if c else None
            except Exception:
                hit = None
            skip_win = hit[0].window_id if hit else None

            def excluded(w, e, c=c, skip_win=skip_win):
                if skip_win is not None and w.window_id == skip_win:
                    return True
                return bool(c) and e.role == c["role"] and e.label == c["label"] \
                    and (w.app_name or "").lower() == (c.get("window_app") or "").lower()

            snaps = [(w, rp._snapshot(w)) for app in skill_apps(skill) for w in rp._app_windows(app)]
            titles = {(st.get("target") or {}).get("window_title") for st in skill["steps"]} - {None}
            ms = reads.dedupe(reads.scan(snaps, lit, excluded), titles)
            where = [f"{m['element'].role} {getattr(m['element'], m['field'])!r} in '{m['window'].title}'"
                     for m in ms]
            if not ms:
                print(f"probe: {lit!r} (step {k}) is not on screen -> kept as a constant")
                continue
            if len(ms) > 1:
                sys.exit(f"PROBE: {lit!r} is shown by {len(ms)} elements, refusing to guess: {where}")
            m = ms[0]
            by_idx = {e.element_index: e for e in m["elements"]}
            path = Replayer._path_of(m["element"], by_idx, reads.PATH_KEEP)
            var = "result" if not specs else f"result{len(specs) + 1}"
            specs.append(reads.spec(lit, var, m, path))
            print(f"probe: {lit!r} (step {k}) = {where[0]} -> {{${var}}}")
    finally:
        bench.close_test_apps()
        rp.close()
    return specs


def verify(skill: dict, preset: dict, task: bench.Task, run_dir: Path) -> tuple[bool, str]:
    from reflex.replay import Replayer

    rp = Replayer()
    try:
        bench.close_test_apps()
        task.setup()
        time.sleep(1.5)
        r = rp.replay(skill, preset["params"], run_dir, confirm="auto")
        time.sleep(1.0)  # same flush wait as the benchmark
        ok, why = task.check()
        return r.ok and ok, (why if r.ok else r.error)
    finally:
        bench.close_test_apps()
        rp.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=["T1", "T2", "T3"])
    ap.add_argument("--record", required=True, type=Path)
    ap.add_argument("--drop", default="", help="record seq numbers to drop (manual clean-up)")
    ap.add_argument("--irreversible", default="", help="record seq numbers marked irreversible (D8)")
    ap.add_argument("--version", type=int, default=1, help="output skills/<id>.v<N>.json (default 1)")
    ap.add_argument("--probe-reads", action="store_true", help="D37: find typed numbers on screen (Windows)")
    ap.add_argument("--out", type=Path, default=Path("skills"))
    a = ap.parse_args()

    p = bench.skill_preset(a.task)
    task = bench.TASKS[a.task]
    args = (a.record, p["id"], p["params"], ints(a.drop), ints(a.irreversible), p["final_post"])
    try:
        skill, notes = compile_record(*args)
        if a.probe_reads:
            if bench.running("notepad.exe"):
                sys.exit("Notepad is open. Close it yourself first (the probe closes Notepad).")
            run_root = Path("runs") / f"compile_{time.strftime('%Y%m%d-%H%M%S')}_{a.task}"
            specs = probe_reads(skill, p, task, run_root)
            if specs:
                skill, notes = compile_record(*args, reads=specs)
    except CompileError as e:
        sys.exit(f"COMPILE ERROR: {e}")
    skill["version"] = a.version
    print(describe(skill))
    for n in notes:
        print("  note:", n)
    if a.probe_reads:
        ok, why = verify(skill, p, task, run_root / "verify")
        print(f"verify replay: {'PASS' if ok else 'FAIL'} ({why})")
        if not ok:
            sys.exit("not written - a compiled skill must pass one full replay (§2)")
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out / f"{skill['skill_id']}.v{skill['version']}.json"
    out.write_text(json.dumps(skill, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(skill['steps'])} steps -> {out}")


if __name__ == "__main__":
    main()
