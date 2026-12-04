"""Warm replay benchmark: run the current skill N times per task, auto-checked, saved to CSV.

Examples (from D:\\Reflex, venv active; close Notepad first):
  python scripts\\replay.py --tasks T1 --trials 1                  # first try
  python scripts\\replay.py --tasks T1,T2,T3 --trials 5            # warm numbers (pure replay)
  python scripts\\replay.py --tasks T1 --trials 3 --scenario rename # fallback test, D26
  python scripts\\replay.py --tasks T1 --trials 3 --scenario exists # fallback test, D26
  python scripts\\replay.py --tasks T3 --trials 3 --t3 1,2,3 --t3 999,1,12   # new operands, D38
  python scripts\\replay.py --tasks T1,T2,T3 --trials 3 --perturb typing     # ④ perturbations, D43
  python scripts\\replay.py --tasks T1,T2 --trials 3 --boundary              # ④ boundary params, D43

Skills: the newest candidate (skills/<id>.v<n>.candidate.json) newer than the current version
runs first; passing with no fallback promotes it, anything else rejects it (D24).
Scenarios (fallback on, fresh skill copy per trial in runs/, never touches skills/):
  rename  the skill expects 'Filename:' but the dialog says 'File name:' -> rebind (D27)
  exists  note.txt already exists -> 'replace?' dialog after Save -> inserted OPTIONAL step (D28, D44)
  Each trial = run 1 (fallback repairs, writes candidate) + run 2 (candidate, no fallback);
  exists adds run 3: the promoted version with NO existing file (the optional step must be skipped).
Irreversible steps auto-run here (--confirm auto, D8). Abort: Ctrl+C.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex_replay import bench  # noqa: E402
from reflex_replay import skills as store  # noqa: E402
from reflex_replay import timeouts as tmo  # noqa: E402
from reflex_replay.bench import TASKS, close_test_apps, running, sandbox, skill_preset  # noqa: E402
from reflex_replay.perturb import Perturb  # noqa: E402
from reflex_replay.replay import Replayer  # noqa: E402

RENAME_FROM, RENAME_TO = "File name:", "Filename:"


def _relabel(x, old: str, new: str):
    if isinstance(x, dict):
        return {k: (new if k == "label" and v == old else _relabel(v, old, new)) for k, v in x.items()}
    if isinstance(x, list):
        return [_relabel(v, old, new) for v in x]
    return x


def prepare_scenario(scenario: str, skill_id: str, src: Path, dst: Path, learn: bool = True) -> None:
    """Fresh skill folder for one trial: a copy of the newest promoted version (+ its timeout stats,
    §9), mutated for 'rename'. (Was always v1 until ③b compiled background versions.)"""
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    s, spath = store.latest(src, skill_id)
    if scenario == "rename":
        s = _relabel(s, RENAME_FROM, RENAME_TO)
    (dst / spath.name).write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    st = src / ".stats" / spath.name
    if learn and st.exists():  # same steps -> same history; the mutation is what the UI changed
        (dst / ".stats").mkdir()
        shutil.copy(st, dst / ".stats" / st.name)


def setup_scenario(scenario: str | None, tid: str) -> None:
    if scenario == "exists" and tid == "T1":
        (sandbox() / "note.txt").write_text("old content - must be replaced\n", encoding="utf-8")
        time.sleep(1.2)  # mtime clearly before the replay starts (file_updated, D28)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="T1,T2,T3")
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--confirm", default="auto", choices=["auto", "ask"])
    ap.add_argument("--skills", type=Path, default=Path("skills"))
    ap.add_argument("--fallback", action="store_true", help="hand mismatches to Claude (§7)")
    ap.add_argument("--scenario", choices=["rename", "exists"], help="fallback test (implies --fallback, T1)")
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--no-learn", action="store_true", help="compiled timeouts only; do not update stats (§9)")
    ap.add_argument("--debug", action="store_true", help="dump UI state + screenshot after every step")
    ap.add_argument("--t3", action="append", metavar="A,B,C",
                    help="T3 operands for (A+B)*C, repeatable (D36/D38); default: the recorded 123,456,7")
    ap.add_argument("--perturb", choices=Perturb.KINDS, help="④ perturbation during each replay (D43)")
    ap.add_argument("--boundary", action="store_true", help="④ boundary params for T1 / T2 / T4 (D43)")
    a = ap.parse_args()
    bench.use_boundary(a.boundary)
    t3_sets = [tuple(x.split(",")) for x in a.t3] if a.t3 else [bench.T3_DEFAULT]
    if any(len(t) != 3 or not all(v.strip().isdigit() for v in t) for t in t3_sets):
        sys.exit("--t3 takes three non-negative integers, e.g. --t3 999,1,12")

    from reflex_replay.bench import busy_apps

    if busy_apps():
        sys.exit(f"{', '.join(busy_apps())} open. Close it yourself first (trials force-close these apps).")
    ids = [t.strip() for t in a.tasks.split(",") if t.strip()]
    if a.scenario and ids != ["T1"]:
        sys.exit("--scenario only works with --tasks T1")
    use_fb = a.fallback or bool(a.scenario)
    fb = None
    if use_fb:
        import anthropic

        from reflex_replay.fallback import Fallback

        fb = Fallback(anthropic.Anthropic(), model=a.model, confirm=a.confirm)

    plan = [(i, tid, ps) for ps in t3_sets for i in range(1, a.trials + 1) for tid in ids
            if tid == "T3" or ps == t3_sets[0]]  # other tasks run once per trial
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = Path("runs") / f"replay_{stamp}"
    results_dir = Path("benchmarks") / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    mode = f"fallback-{a.scenario}" if a.scenario else ("warm+fb" if use_fb else "warm")
    mode += f"-{a.perturb}" if a.perturb else ""
    mode += "-boundary" if a.boundary else ""
    csv_path = results_dir / f"{stamp}_replay_{mode}.csv"
    fields = ["task", "params", "trial", "run", "mode", "skill", "version", "candidate", "success", "check",
              "replay_ok", "failed_step", "error", "elapsed_s", "fg_steps", "repairs", "repair_kind",
              "fb_turns", "takeover", "model_calls", "cost_usd", "skill_action", "perturb", "perturb_ok",
              "perturb_note", "skipped_optional", "focus_back", "run_dir"]
    rp = Replayer()
    rp.debug = a.debug
    rows: list[dict] = []
    runs_per_trial = 3 if a.scenario == "exists" else 2 if a.scenario else 1
    print(f"{len(plan) * runs_per_trial} replays ({mode}). Hands off. Abort: Ctrl+C.")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        try:
            for n, (trial, tid, ps) in enumerate(plan, start=1):
                bench.t3_use(*ps)
                pstr = ",".join(ps) if tid == "T3" else ("boundary" if a.boundary and tid in ("T1", "T2", "T4") else "")
                pre = skill_preset(tid)
                task = TASKS[tid]
                sdir = a.skills
                if a.scenario:
                    sdir = base / f"skills_{tid}_{trial}"
                    prepare_scenario(a.scenario, pre["id"], a.skills, sdir, learn=not a.no_learn)
                for run in range(1, runs_per_trial + 1):
                    skill, spath, is_cand = store.load(sdir, pre["id"])
                    close_test_apps()
                    task.setup()
                    if run < 3:  # run 3 (exists): the dialog must NOT come -> the optional step is skipped
                        setup_scenario(a.scenario, tid)
                    time.sleep(1.5)
                    tag = f"{tid}_{'-'.join(ps)}" if pstr and len(t3_sets) > 1 else tid  # one dir per operand set
                    run_dir = base / f"{tag}_{trial}" / f"run{run}"
                    # scenario run 2 verifies the candidate: no fallback allowed (D24)
                    this_fb = fb if (use_fb and not (a.scenario and run >= 2)) else None
                    spath_stats = tmo.stats_path(sdir, skill)
                    stats = tmo.load(spath_stats)
                    lt = None if a.no_learn else tmo.learned(stats)
                    pt = Perturb(a.perturb, run_dir) if a.perturb else None
                    pnote, pok = "", True
                    if pt:
                        pt.before(rp)
                    try:
                        r = rp.replay(skill, pre["params"], run_dir, confirm=a.confirm, fallback=this_fb,
                                      learned=lt, on_step=(lambda k, sk=skill: pt.on_step(rp, k, sk)) if pt else None)
                    finally:
                        if pt:
                            pok, pnote = pt.after()
                    time.sleep(1.0)  # same flush wait as bench.py before checking
                    ok, why = task.check()
                    if pt and not pok:  # the replay may pass while the "user" lost keystrokes (typing)
                        ok, why = False, f"perturbation: {pnote}"
                    if ok and r.ok and not r.repairs and not a.no_learn and not a.perturb and not a.boundary:
                        # §9: learn from clean, unperturbed passes only
                        tmo.save(spath_stats, tmo.record(stats, r.step_times))
                    action = ""
                    if is_cand:  # D24: promote only a clean pass
                        if ok and not r.repairs:
                            action = f"promoted {store.promote(spath).name}"
                        else:
                            action = f"rejected {store.reject(spath, run_dir).name}"
                    elif ok and r.repaired_steps:
                        rep = {"step": r.repairs[0]["step"], "kinds": [x["kind"] for x in r.repairs],
                               "run_dir": str(run_dir).replace("\\", "/")}
                        action = f"candidate {store.write_candidate(skill, r.repaired_steps, rep, sdir).name}"
                    row = {"task": tid, "params": pstr, "trial": trial, "run": run, "mode": mode,
                           "skill": skill["skill_id"], "version": skill["version"], "candidate": int(is_cand),
                           "success": int(ok), "check": why, "replay_ok": int(r.ok),
                           "failed_step": r.failed_step, "error": r.error[:200], "elapsed_s": r.elapsed_s,
                           "fg_steps": sum(1 for t in r.step_times if t.get("fallback")),
                           "repairs": len(r.repairs), "repair_kind": "|".join(x["kind"] for x in r.repairs),
                           "fb_turns": sum(x["turns"] for x in r.repairs), "takeover": int(r.takeover),
                           "model_calls": r.model_calls, "cost_usd": round(r.cost_usd, 5),
                           "skill_action": action, "perturb": a.perturb or "", "perturb_ok": int(pok),
                           "perturb_note": pnote[:300],
                           "skipped_optional": sum(1 for t in r.step_times if t.get("skipped") == "optional"),
                           "focus_back": sum(t.get("focus_back", 0) for t in r.step_times),
                           "run_dir": str(run_dir)}
                    w.writerow(row); fh.flush()
                    rows.append(row)
                    fbtxt = (f" | fb {row['repair_kind']} {row['fb_turns']}t ${row['cost_usd']:.3f}"
                             if r.repairs else "") + (f" | learned to {len(lt)}/{r.steps_total}" if lt else "")
                    print(f"[{n}/{len(plan)}] {tid}{'(' + pstr + ')' if pstr else ''} #{trial} run{run} "
                          f"v{skill['version']}{'c' if is_cand else ''}: "
                          f"{'PASS' if ok else 'FAIL'} ({why}) | {r.elapsed_s:.2f}s | "
                          f"steps {r.steps_done}/{r.steps_total}{fbtxt}"
                          f"{' | ' + action if action else ''}{' | ' + r.error[:120] if r.error else ''}"
                          f"{' | skipped optional ' + str(row['skipped_optional']) if row['skipped_optional'] else ''}"
                          f"{' | focus given back ' + str(row['focus_back']) + 'x' if row['focus_back'] else ''}"
                          f"{' | ' + pnote[:160] if pnote else ''}")
        except KeyboardInterrupt:
            print("\nStopped by user.")
        finally:
            close_test_apps()
            rp.close()

    print(f"\n=== Summary ({mode}) ===")
    print(f"{'task':<22}{'run':>4}{'pass':>7}{'mean s':>9}{'median s':>10}{'calls':>7}{'cost $':>9}")
    groups = list(dict.fromkeys((x["task"], x["params"]) for x in rows))
    for tid, pstr in groups:
        for run in range(1, runs_per_trial + 1):
            r = [x for x in rows if x["task"] == tid and x["params"] == pstr and x["run"] == run]
            if r:
                el = [x["elapsed_s"] for x in r]
                name = f"{tid}({pstr})" if pstr else tid
                print(f"{name:<22}{run:>4}{sum(x['success'] for x in r):>3}/{len(r):<3}{st.mean(el):>9.2f}"
                      f"{st.median(el):>10.2f}{sum(x['model_calls'] for x in r):>7}{sum(x['cost_usd'] for x in r):>9.3f}")
    print(f"CSV: {csv_path}")


if __name__ == "__main__":
    main()
