"""Desktop generalisation benchmark (DESIGN_PREDICTIVE §7, Roadmap 4.⑦): B0 / B1 / R on tasks D1-D3.

  python scripts\\bench_desktop.py --runs 1 --yes               (smoke: 9 runs)
  python scripts\\bench_desktop.py --runs 3 --yes               (27 runs)
  python scripts\\bench_desktop.py --resume runs\\desktop_x --yes (skip the rows already there)
  python scripts\\bench_desktop.py --report runs\\desktop_x       (write REPORT.md again)

It uses the REAL mouse, keyboard and windows: hands off while it runs. Stop: mouse to the TOP-LEFT corner, or
Ctrl+C. It refuses to start while Notepad, Excel or a File Explorer window is open (runs close them), and touches
no other app. B0 sends pictures of the whole main screen to the API: minimise private windows first. B1 and R read
only windows that their own task opened.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "benchmarks" / "web", ROOT / "scripts"):
    sys.path.insert(0, str(p))

import arms as A
from bench_web import API_RETRIES, API_RETRY_WAIT_S, api_failure, schedule

from benchmarks.desktop.tasks import TASKS, DesktopTask
from reflex_replay import bench

ARMS = ["B0", "B1", "R"]
KILL = ("notepad.exe", "EXCEL.EXE")
EXPLORER_CLASS = "CabinetWClass"
EFFORT = "low"  # every arm (§7.1 H1-A): at the default Sonnet 5.5 thinks before most plans, 5.9 s a call, not 2.6
ABORTS = ("Interrupted", "Aborted", "FailSafeException")


# ---------------- keeping the desktop clean ----------------
def explorer_windows() -> set[int]:
    from reflex_replay.drivers.desktop import _window_class, user_windows

    return {h for h in user_windows() if _window_class(h) == EXPLORER_CLASS}


def open_apps() -> list[str]:
    """What has to be closed by the user first: runs close these windows, and work in them could be lost."""
    return [p for p in KILL if bench.running(p)] + (["File Explorer windows"] if explorer_windows() else [])


def clean_up() -> None:
    """Close what a run opened. Only safe because main() refused to start while any of it was open."""
    import ctypes

    bench.graceful_close(("EXCEL.EXE",))  # a killed Excel offers to recover files on the next start (D75)
    for proc in KILL:
        subprocess.run(["taskkill", "/F", "/IM", proc], capture_output=True, check=False)
    for h in explorer_windows():
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(h), 0x0010, 0, 0)  # WM_CLOSE
    bench._empty_clipboard()


# ---------------- arms ----------------
def run_b0(t: DesktopTask, run_dir: Path, client: Any, limits: A.Limits) -> A.ArmResult:
    """The existing desktop screenshot agent (scripts/bench.py), same prompt."""
    from reflex_replay import agent
    from reflex_replay.computer import ScreenshotComputer

    res = A.ArmResult("B0")
    s = agent.run_task(t.text(), ScreenshotComputer(), client, model=A.SONNET, max_turns=limits.max_calls,
                       max_cost_usd=limits.max_cost_usd, run_dir=run_dir, max_seconds=limits.max_seconds,
                       effort=EFFORT)
    res.status, res.answer, res.elapsed_s = s.status, s.final_text, round(s.elapsed_s, 3)
    res.model_s, res.model_calls, res.cost_usd, res.actions = s.model_time_s, s.model_calls, s.cost_usd, s.actions
    res.extra = {"action_errors": s.action_errors}
    if s.status == "error":
        res.error = s.final_text
    return res


def run_arm(arm: str, t: DesktopTask, run_dir: Path, client: Any, limits: A.Limits) -> A.ArmResult:
    if arm == "B0":
        return run_b0(t, run_dir, client, limits)
    from reflex_replay.drivers.desktop import DesktopDriver

    return A.run_predict(arm, t.text(), "", run_dir, client, limits, make_driver=lambda: DesktopDriver(t.apps),
                         effort=EFFORT)


def warm_up(arm_list: list[str], client: Any) -> dict[str, float]:
    """One throw-away call per reply schema. The API compiles a new schema on its first use (8-15 s extra, then
    cached): without this it lands in whichever run comes first. Returns seconds per arm."""
    from reflex_replay.drivers.desktop import DesktopDriver
    from reflex_replay.predict.planner import Planner

    out = {}
    for arm in (a for a in arm_list if a in A.PREDICT_ARMS):
        cfg, t0 = A.PREDICT_ARMS[arm], time.perf_counter()
        Planner(client=client, model=cfg["model"], max_steps=cfg["max_steps"], expectations=cfg["expectations"],
                effort=EFFORT).plan(task="Nothing to do: reply done.", snapshot="(no window)", driver=DesktopDriver,
                                    history=[], params={}, known_vars=set())
        out[arm] = round(time.perf_counter() - t0, 1)
    return out


# ---------------- loop ----------------
def run_bench(arm_list: list[str], tasks: list[DesktopTask], runs: int, out: Path, client: Any, limits: A.Limits,
              max_total_usd: float, log: Any = print, retry_wait_s: float = API_RETRY_WAIT_S,
              pause_s: float = 1.5) -> list[dict[str, Any]]:
    out.mkdir(parents=True, exist_ok=True)
    res_file = out / "results.jsonl"
    rows = [json.loads(x) for x in res_file.read_text(encoding="utf-8").splitlines()] if res_file.exists() else []
    done = {(r["arm"], r["task"], r["run"]) for r in rows}
    spent = sum((r["cost_usd"] or 0) + sum(d["cost_usd"] or 0 for d in r["api_discarded"]) for r in rows)
    plan = schedule(arm_list, [{"id": t.id} for t in tasks], runs)
    by_id = {t.id: t for t in tasks}
    try:
        for i, (run, tid, arm) in enumerate((r, x["id"], a) for r, x, a in plan):
            if (arm, tid, run) in done:
                continue
            if spent >= max_total_usd:
                log(f"stop: spent ${spent:.2f} >= --max-total-usd {max_total_usd}")
                break
            t, rd = by_id[tid], out / arm / f"{tid}_r{run}"
            discarded: list[dict[str, Any]] = []
            for attempt in range(1 + API_RETRIES):
                clean_up()
                t.setup()
                time.sleep(pause_s)
                res = run_arm(arm, t, rd, client, limits)
                spent += res.cost_usd or 0
                if res.error.startswith(ABORTS):
                    log(f"stopped by the user during {arm} {tid} r{run} (no row written)")
                    return rows
                if not api_failure(res) or attempt == API_RETRIES:
                    break
                discarded.append({"error": res.error[:200], "cost_usd": res.cost_usd, "elapsed_s": res.elapsed_s})
                if rd.exists():
                    rd.rename(rd.with_name(f"{rd.name}_apifail{attempt}"))
                log(f"    {arm} {tid} r{run}: API error, discarded; again in {retry_wait_s:.0f}s ({res.error[:60]})")
                time.sleep(retry_wait_s)
            time.sleep(pause_s / 1.5)  # let file writes finish before judging
            ok, detail = t.check()
            row = {**asdict(res), "effort": EFFORT, "task": tid, "k": 0, "run": run, "ok": ok, "detail": detail,
                   "api_discarded": discarded, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
            with res_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows.append(row)
            log(f"[{i + 1}/{len(plan)}] {arm} {tid} r{run}: {'PASS' if ok else 'fail'} {res.status:<10} "
                f"{res.elapsed_s:6.1f}s {res.model_calls:3d} calls ${res.cost_usd or 0:.3f}  {detail[:60]} {res.error[:80]}")
    finally:
        clean_up()
    return rows


# ---------------- report ----------------
def report(d: Path) -> str:
    from report_web import f, load, mean, summary

    rows = load(d)
    s = summary(rows)
    L = [f"# Desktop benchmark — {d.name}", "",
         (f"{len(rows)} runs · means over all runs (failures included) · Sonnet 5.5 in every arm, "
          f"effort {', '.join(sorted({r.get('effort', 'default') for r in rows}))}"), "",
         "| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |",
         "|---|---|---|---|---|---|---|---|---|"]
    names = {"B0": "B0 screenshots", "B1": "B1 text tree, 1 step per call", "R": "R Reflex (multi-step + expectations)"}
    for a, x in s.items():
        L.append(f"| {names[a]} | {x['ok']}/{x['n']} | {f(x['time'])} | {f(x['model_s'])} | {f(x['calls'])} | "
                 f"{f(x['cost'], '{:.3f}')} | {f(x['actions'])} | {f(x['per_seg'])} | {f(x['esc'])} |")
    L += ["", "| task | " + " | ".join(s) + " |", "|---|" + "---|" * len(s)]
    for tid in sorted({r["task"] for r in rows}):
        cells = []
        for a in s:
            rs = [r for r in rows if r["arm"] == a and r["task"] == tid]
            cells.append(f"{sum(r['ok'] for r in rs)}/{len(rs)} · {f(mean(rs, 'elapsed_s'))} s · "
                         f"{f(mean(rs, 'model_calls'))} calls" if rs else "–")
        L.append(f"| {tid} | " + " | ".join(cells) + " |")
    if "R" in s and "B0" in s:
        r, b = s["R"], s["B0"]
        L += ["", "Pass line (§7 G5): R succeeds in at least 8 of 9 runs and is faster than B0 on average.", "",
              f"- success: R {r['ok']}/{r['n']} {'✅' if r['succ'] >= 8 / 9 else '❌'}",
              f"- time: R {r['time']:.1f} s, B0 {b['time']:.1f} s {'✅' if r['time'] < b['time'] else '❌'}"]
    bad = [r for r in rows if not r["ok"]]
    if bad:
        L += ["", "## Failed runs", "", *(f"- {r['arm']} {r['task']} r{r['run']}: {r['status']} · {r['detail']} "
                                          f"{r['error'][:150]}".rstrip() for r in bad)]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--tasks", default=",".join(TASKS))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--resume", type=Path)
    ap.add_argument("--report", type=Path, help="only write REPORT.md for this run directory")
    ap.add_argument("--max-calls", type=int, default=30)
    ap.add_argument("--max-seconds", type=float, default=300.0)
    ap.add_argument("--max-run-usd", type=float, default=1.0)
    ap.add_argument("--max-total-usd", type=float, default=8.0)
    ap.add_argument("--yes", action="store_true", help="the user knows the desktop will be used now")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.report:
        (a.report / "REPORT.md").write_text(report(a.report), encoding="utf-8")
        print(a.report / "REPORT.md")
        return
    arm_list, ids = a.arms.split(","), a.tasks.split(",")
    if bad := [x for x in arm_list if x not in ARMS] + [x for x in ids if x not in TASKS]:
        sys.exit(f"unknown: {bad} (arms {ARMS}, tasks {list(TASKS)})")
    if not a.yes:
        sys.exit("This takes over the mouse and keyboard. Add --yes once the user is ready.")
    if busy := open_apps():
        sys.exit(f"open now: {', '.join(busy)}. Close them first (runs close these windows).")

    from reflex_replay.mcp_server import load_user_env

    load_user_env()  # the key may be a Windows user variable this process did not inherit (D87)
    import os

    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        sys.exit("no ANTHROPIC_API_KEY in this process or the Windows user environment")
    import anthropic

    out = a.resume or a.out or ROOT / "runs" / time.strftime("desktop_%Y%m%d-%H%M%S")
    print(f"out: {out}\nHands off. Stop: mouse to the TOP-LEFT corner, or Ctrl+C.")
    client = anthropic.Anthropic()
    print(f"schema warm-up, s: {warm_up(arm_list, client)}")
    run_bench(arm_list, [TASKS[x] for x in ids], a.runs, out, client,
              A.Limits(a.max_calls, a.max_seconds, a.max_run_usd), a.max_total_usd)
    if (out / "results.jsonl").exists():
        (out / "REPORT.md").write_text(report(out), encoding="utf-8")
        print(f"report: {out / 'REPORT.md'}")


if __name__ == "__main__":
    main()
