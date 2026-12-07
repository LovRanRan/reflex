"""Browser benchmark runner (docs/BENCH_WEB.md §2-§3, Roadmap 4.⑤).

  python scripts\\bench_web.py --arms B0,B1,M,R,RH,B2 --tasks all --runs 3
  python scripts\\bench_web.py --arms R --tasks L1 --runs 1            (smoke)
  python scripts\\bench_web.py --resume runs\\web_20261207-101500      (continue an interrupted run: arms, tasks,
                                                                     runs, k, skills and limits come from its
                                                                     config.json unless given again)
  python scripts\\bench_web.py --arms S,SM,R,B1 --k 1 --skills runs\\web_skills_x\\skills   (4.⑥ skill replay)

Order interleaves arms (rotated per run and task) so time-of-day effects on public sites do not all land on one
arm. Each row goes to <out>/results.jsonl as soon as it is judged; --resume skips rows already there.
Parameter set 0 by default (BENCH_WEB Q8: set 1 is for the skill replay in 4.⑥).
Then: python scripts\\report_web.py <out>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks" / "web"))

import arms as A  # noqa: E402
import judges  # noqa: E402
from server import SiteServer  # noqa: E402


# A run that died on the API side (not the arm's fault) is thrown away and run again after a pause, so the
# outage's retry time never lands in an arm's timing. Its cost still counts toward --max-total-usd.
API_ERRORS = ("InternalServerError", "OverloadedError", "ServiceUnavailableError", "GatewayTimeoutError",
              "RateLimitError", "APIConnectionError", "APITimeoutError", "DeadlineExceededError", "RetryableError")
API_RETRIES = 2
API_RETRY_WAIT_S = 30.0


def api_failure(res: A.ArmResult) -> bool:
    return res.status == "error" and res.error.startswith(API_ERRORS)


def schedule(arm_list: list[str], tasks: list[dict[str, Any]], runs: int) -> list[tuple[int, dict[str, Any], str]]:
    out = []
    for run in range(runs):
        for ti, t in enumerate(tasks):
            rot = (run + ti) % len(arm_list)
            out += [(run, t, arm) for arm in arm_list[rot:] + arm_list[:rot]]
    return out


def run_bench(arm_list: list[str], tasks: list[dict[str, Any]], runs: int, out: Path, client: Any,
              k: int = 0, limits: A.Limits | None = None, max_total_usd: float | None = None,
              headless: bool = True, log=print, retry_wait_s: float = API_RETRY_WAIT_S,
              skills: Path | None = None, effort: str | None = None, pause_s: float = 0.0) -> list[dict[str, Any]]:
    """pause_s: wait before a run on a public site (other people's servers; not timed).
    skills: directory with <skill arm>/<task>.json (scripts/learn_skills_web.py) for the S / SM arms."""
    for arm in (x for x in arm_list if x in A.SKILL_ARMS):  # a wrong path must not write 0 s / 0 call rows
        if skills is None or not (skills / arm).is_dir():
            raise SystemExit(f"arm {arm} needs --skills <dir> with {arm}/<task>.json in it (got {skills})")
    out.mkdir(parents=True, exist_ok=True)
    res_file = out / "results.jsonl"
    done = set()
    if res_file.exists():
        for line in res_file.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["arm"], r["task"], r["run"]))
    rows: list[dict[str, Any]] = []
    spent = 0.0
    plan = schedule(arm_list, tasks, runs)
    with SiteServer() as srv:
        for i, (run, t, arm) in enumerate(plan):
            if (arm, t["id"], run) in done:
                continue
            if max_total_usd is not None and spent >= max_total_usd:
                log(f"stop: spent ${spent:.2f} >= --max-total-usd {max_total_usd}")
                break
            if arm in A.SKILL_ARMS and not (skills / arm / f"{t['id']}.json").exists():
                log(f"[{i + 1}/{len(plan)}] {arm:<3} {t['id']} r{run}: skipped, no skill file (no row written)")
                continue
            text = judges.task_text(t, k)
            rd = out / arm / f"{t['id']}_k{k}_r{run}"
            discarded: list[dict[str, Any]] = []
            for attempt in range(1 + API_RETRIES):
                if t["start"].startswith("local:"):
                    srv.reset(t.get("seeds", [{}] * 2)[k])
                    start = srv.url(t["start"].removeprefix("local:"))
                else:
                    start = t["start"]
                    time.sleep(pause_s)
                sk = None
                if arm in A.SKILL_ARMS:
                    from reflex_replay.predict.skill import load as load_skill

                    sk = load_skill(skills / arm / f"{t['id']}.json")
                res = A.run_arm(arm, text, start, rd, client=client, limits=limits, headless=headless,
                                skill=sk, params=t["params"][k], effort=effort)
                spent += res.cost_usd or 0
                if not api_failure(res) or attempt == API_RETRIES:
                    break
                discarded.append({"error": res.error[:200], "cost_usd": res.cost_usd, "elapsed_s": res.elapsed_s})
                if rd.exists():
                    rd.rename(rd.with_name(f"{rd.name}_apifail{attempt}"))
                log(f"    {arm} {t['id']} r{run}: API error, discarded; again in {retry_wait_s:.0f}s ({res.error[:60]})")
                time.sleep(retry_wait_s)
            state = srv.snapshot_state() if t["kind"] == "state" else None
            ok, detail = judges.judge(t, k, state, res.answer)
            row = {**asdict(res), "effort": effort or "default", "task": t["id"], "k": k, "run": run, "ok": ok, "detail": detail,
                   "api_discarded": discarded, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
            with res_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows.append(row)
            log(f"[{i + 1}/{len(plan)}] {arm:<3} {t['id']} r{run}: {'PASS' if ok else 'fail'} {res.status:<10} "
                f"{res.elapsed_s:6.1f}s {res.model_calls:3d} calls ${res.cost_usd or 0:.3f}  {detail[:70]}")
    return rows


# built-in defaults for the options a resumed run takes from its config.json
DEFAULTS: dict[str, Any] = {"task_file": None, "pause": 0.0, "arms": ",".join(x for x in A.ARMS if x not in A.SKILL_ARMS), "tasks": "all", "runs": 3,
                            "k": 0, "skills": None, "effort": "low", "max_calls": 30, "max_seconds": 300.0, "max_run_usd": 1.5}


def settle_args(a: argparse.Namespace) -> argparse.Namespace:
    """Fill the options left out: from the resumed run's config.json, else the defaults. Without this a bare
    --resume of a k=1 skill run would go on with k=0, no skills and the default arms."""
    saved: dict[str, Any] = {}
    if a.resume and (a.resume / "config.json").exists():
        saved = {"effort": "default", **json.loads((a.resume / "config.json").read_text(encoding="utf-8"))}  # v1-v3
    for key, default in DEFAULTS.items():
        if getattr(a, key) is None:
            v = saved.get(key, default)
            setattr(a, key, default if v is None else v)
    if a.skills is not None and str(a.skills) != "None":
        a.skills = Path(a.skills)
    else:
        a.skills = None
    return a


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arms", help=f"comma list of {','.join(A.ARMS)} (default {DEFAULTS['arms']})")
    ap.add_argument("--tasks", help="all (default) | local | public | comma list (L1,P2)")
    ap.add_argument("--task-file", help="other task list than benchmarks/web/tasks.json (tasks_new.json: BENCH_WEB 8)")
    ap.add_argument("--pause", type=float, help="seconds to wait before each run on a public site (default 0)")
    ap.add_argument("--runs", type=int, help="default 3")
    ap.add_argument("--k", type=int, help="parameter set (default 0)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--resume", type=Path, help="continue writing into this run directory")
    ap.add_argument("--max-calls", type=int, help="default 30")
    ap.add_argument("--max-seconds", type=float, help="default 300")
    ap.add_argument("--max-run-usd", type=float, help="default 1.5")
    ap.add_argument("--max-total-usd", type=float)
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--effort", choices=["low", "medium", "high", "default"],
                    help="thinking in every arm (default low since v4; default = each model's own, as in v1-v3)")
    ap.add_argument("--skills", type=Path, help="skills for the S / SM arms (scripts/learn_skills_web.py)")
    a = settle_args(ap.parse_args())
    # Piped output (| grep) is encoded with the Windows code page (gbk here), and agent.py prints model text: a '£'
    # in it ended B0 P2 r0 of full run v2 with UnicodeEncodeError. UTF-8 for the runner's own output.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    all_tasks = judges.load_tasks(a.task_file)
    v1 = [t for t in all_tasks if "added" not in t]  # the eight tasks of v1-v5; L6 and L7 only by name
    sel = {"all": v1, "local": [t for t in v1 if t["kind"] == "state"],
           "public": [t for t in v1 if t["kind"] == "answer"]}.get(a.tasks)
    if sel is None:
        ids = a.tasks.split(",")
        sel = [t for t in all_tasks if t["id"] in ids]
        if len(sel) != len(ids):
            sys.exit(f"unknown task in {a.tasks}")
    arm_list = a.arms.split(",")
    bad = [x for x in arm_list if x not in A.ARMS]
    if bad:
        sys.exit(f"unknown arms {bad} (use {A.ARMS})")

    from reflex_replay.mcp_server import load_user_env

    load_user_env()  # the key may be a Windows user variable this process did not inherit (D87)
    import os

    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        sys.exit("no ANTHROPIC_API_KEY in this process or the Windows user environment")
    import anthropic

    out = a.resume or a.out or ROOT / "runs" / time.strftime("web_%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.json").write_text(json.dumps({**vars(a), "out": str(out), "resume": str(a.resume or "")},
                                                indent=2, default=str), encoding="utf-8")
    print(f"out: {out}")
    client, effort = anthropic.Anthropic(), None if a.effort == "default" else a.effort
    print(f"schema warm-up, s: {A.warm_up(arm_list, client, A.BrowserDriver, effort)}")
    run_bench(arm_list, sel, a.runs, out, client, k=a.k, effort=effort,
              limits=A.Limits(a.max_calls, a.max_seconds, a.max_run_usd), max_total_usd=a.max_total_usd,
              headless=not a.headed, skills=a.skills, pause_s=a.pause)
    print(f"done. report: python scripts\\report_web.py {out}")


if __name__ == "__main__":
    main()
