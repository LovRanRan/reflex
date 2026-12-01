"""Automatic trace clean-up (DESIGN §8): find the --drop list by replaying, then verify 3/3.

Examples (from D:\\Reflex, venv active; close Notepad first; hands off while it runs):
  python scripts\\auto_clean.py --task T1
  python scripts\\auto_clean.py --task T2 --record runs\\<bench>_rec\\T2_1\\record.jsonl
Defaults: the record and irreversible marks of the hand-cleaned skills/<id>.v1.json, so the
result can be compared with the manual version. Output: skills/auto/<id>.v1.json + report.
0 model calls; every trial is one replay in the sandbox.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex import bench  # noqa: E402
from reflex.cleaner import clean  # noqa: E402
from reflex.compiler import compile_record  # noqa: E402
from reflex.replay import Replayer  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=["T1", "T2", "T3"])
    ap.add_argument("--record", type=Path, help="default: compiled_from of skills/<id>.v1.json")
    ap.add_argument("--irreversible", default=None, help="seqs; default: from skills/<id>.v1.json")
    ap.add_argument("--verify", type=int, default=3)
    ap.add_argument("--max-block", type=int, default=4, help="largest contiguous block tried in minimise")
    ap.add_argument("--out", type=Path, default=Path("skills") / "auto")
    a = ap.parse_args()

    if bench.running("notepad.exe"):
        sys.exit("Notepad is open. Close it yourself first.")
    pre = bench.skill_preset(a.task)
    task = bench.TASKS[a.task]
    manual_path = Path("skills") / f"{pre['id']}.v1.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8")) if manual_path.exists() else None
    record = a.record or Path(manual["compiled_from"])
    if a.irreversible is not None:
        irr = {int(x) for x in a.irreversible.split(",") if x.strip()}
    else:
        irr = {q for s in (manual or {}).get("steps", []) if s.get("side_effect") == "irreversible"
               for q in s["src_seq"]}

    cache: dict[frozenset[int], dict] = {}

    def compile_fn(drop: frozenset[int]) -> dict:
        if drop not in cache:
            cache[drop] = compile_record(record, pre["id"], pre["params"], set(drop), irr, pre["final_post"])[0]
        return cache[drop]

    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = Path("runs") / f"clean_{stamp}_{a.task}"
    rp = Replayer()
    n = 0

    def run_fn(skill: dict, probe: bool):
        nonlocal n
        n += 1
        bench.close_test_apps()
        task.setup()
        time.sleep(1.5)
        on_step = (lambda k: task.check()[0]) if probe else None
        r = rp.replay(skill, pre["params"], base / f"trial_{n:03d}", confirm="auto", on_step=on_step)
        if probe:
            ok = r.ok and r.done_at is not None
        else:
            time.sleep(1.0)  # same flush wait as the benchmark before checking
            ok = r.ok and task.check()[0]
        print(f"  trial {n:>3} {'probe' if probe else 'run  '} {len(skill['steps']):>2} steps: "
              f"{'PASS' if ok else 'FAIL'} {r.elapsed_s:.1f}s"
              f"{f' | done after step {r.done_at}' if r.done_at is not None else ''}"
              f"{f' | failed step {r.failed_step} ({r.error.split(chr(58), 1)[0]})' if r.failed_step is not None else ''}")
        phase = r.error.split(":", 1)[0].strip() if r.error else None  # StepFailed "phase: detail"
        return ok, r.done_at, r.failed_step, phase

    t0 = time.perf_counter()
    try:
        res = clean(compile_fn, run_fn, verify_n=a.verify, max_block=a.max_block)
    finally:
        bench.close_test_apps()
        rp.close()
    took = time.perf_counter() - t0

    a.out.mkdir(parents=True, exist_ok=True)
    report = {"task": a.task, "record": str(record).replace("\\", "/"), "verified": res.verified,
              "trials": res.trials, "minutes": round(took / 60, 1), "units_start": res.units_start,
              "steps_end": len(res.skill["steps"]) if res.skill else None, "drop": sorted(res.drop),
              "manual_drop": (manual or {}).get("dropped_seq"),
              "manual_steps": len(manual["steps"]) if manual else None, "log": res.log}
    (base / "clean_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if res.verified:
        out = a.out / f"{pre['id']}.v1.json"
        out.write_text(json.dumps({**res.skill, "cleaned": "auto"}, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nVERIFIED {res.skill and len(res.skill['steps'])} steps -> {out}")
    else:
        print("\nNOT verified - nothing written. See the report.")
    print(f"trials {res.trials} | {took / 60:.1f} min | units {res.units_start} -> {report['steps_end']} steps "
          f"(manual: {report['manual_steps']})")
    print(f"drop   auto  : {sorted(res.drop)}")
    print(f"drop   manual: {report['manual_drop']}")
    print(f"report: {base / 'clean_report.json'}")


if __name__ == "__main__":
    main()
