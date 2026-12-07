"""Learn browser skills for 4.⑥ (DESIGN_PREDICTIVE §6 S6): run the source arm (R for S, M for SM) on parameter
set 0 until a run passes (at most --tries), then compile that run into a skill (reflex_replay/predict/skill.py).
SA (4.⑩, §9) is compiled from the same run as S, plus one model call that marks what was picked from page data
(reflex_replay/predict/ask.py).

  python scripts\\learn_skills_web.py --out runs\\web_skills_20261206                 (S and SM, all tasks)
  python scripts\\learn_skills_web.py --out runs\\web_skills_20261206 --arms S --tasks L5,P3

Writes the runs to <out>/learn/try<n>/ (bench_web layout, judged as usual; running again resumes) and the skills
to <out>/skills/<skill arm>/<task>.json. Then:
  python scripts\\bench_web.py --arms S,SM,R,B1 --k 1 --skills <out>\\skills --out ...
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks" / "web"))
sys.path.insert(0, str(ROOT / "scripts"))

import arms as A  # noqa: E402
import judges  # noqa: E402
from bench_web import run_bench  # noqa: E402

from reflex_replay.predict.ask import prepare  # noqa: E402
from reflex_replay.predict.planner import Planner  # noqa: E402
from reflex_replay.predict.skill import CompileError, compile_trace, save  # noqa: E402


def _row(d: Path, arm: str, tid: str) -> dict[str, Any] | None:
    f = d / "results.jsonl"
    if not f.exists():
        return None
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    return next((r for r in rows if r["arm"] == arm and r["task"] == tid and r["run"] == 0), None)


def learn(skill_arms: list[str], tasks: list[dict[str, Any]], out: Path, client: Any, tries: int = 2,
          limits: A.Limits | None = None, headless: bool = True, log=print,
          first_try: int = 0, effort: str | None = None, pause_s: float = 0.0) -> dict[str, dict[str, Any]]:
    """first_try: start at learn/try<first_try> (learn a skill again without touching the earlier runs)."""
    made: dict[str, dict[str, Any]] = {}
    for sa in skill_arms:
        src = A.SKILL_ARMS[sa]
        for t in tasks:
            for n in range(first_try, first_try + tries):
                d = out / "learn" / f"try{n}"
                if _row(d, src, t["id"]) is None:
                    run_bench([src], [t], 1, d, client, k=0, limits=limits, headless=headless, log=log, effort=effort,
                              pause_s=pause_s)
                row = _row(d, src, t["id"])
                if not (row and row["ok"]):
                    continue
                rd = d / src / f"{t['id']}_k0_r0"
                result = json.loads((rd / "predict.json").read_text(encoding="utf-8"))
                try:
                    sk = compile_trace(result, t["task"], t["params"][0],
                                       start_url=row["extra"].get("start_url", ""), answer=t["kind"] == "answer",
                                       skill_id=f"web-{t['id']}", source=rd.relative_to(out).as_posix())
                except CompileError as e:  # judged a pass, but the run itself did not end "done" (max_calls ...)
                    log(f"skill {sa}/{t['id']} from {src} try {n}: does not compile ({e})")
                    continue
                if sa == "SA":
                    marker = Planner(client=client)
                    sk = prepare(sk, result, marker, row["extra"].get("start_url", ""))
                    log(f"marks for {t['id']} (${marker.cost_usd:.3f}): data {sk['data']}, looked around {sk['look']}, "
                        f"uncovered {sk['uncovered']}")
                save(sk, out / "skills" / sa / f"{t['id']}.json")
                made[f"{sa}/{t['id']}"] = sk
                log(f"skill {sa}/{t['id']} from {src} try {n}: {len(sk['steps'])} steps, "
                    f"fixed {sk['fixed_params']}, copied {[s['copied'] for s in sk['steps'] if s.get('copied')]}")
                break
            else:
                log(f"skill {sa}/{t['id']}: no passing {src} run in {tries} tries - none written")
    return made


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", default=",".join(A.SKILL_ARMS), help="skill arms (S, SA = from R, SM = from M)")
    ap.add_argument("--tasks", default="all", help="all | comma list")
    ap.add_argument("--task-file", help="other task list than benchmarks/web/tasks.json")
    ap.add_argument("--pause", type=float, default=0.0, help="seconds to wait before each run on a public site")
    ap.add_argument("--tries", type=int, default=2)
    ap.add_argument("--first-try", type=int, default=0, help="start at learn/try<n>: learn again, keep earlier runs")
    ap.add_argument("--effort", default="low", help="thinking in the learning runs (the marking call uses medium)")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    all_tasks = judges.load_tasks(a.task_file)
    tasks = all_tasks if a.tasks == "all" else [t for t in all_tasks if t["id"] in a.tasks.split(",")]
    from reflex_replay.mcp_server import load_user_env

    load_user_env()
    import anthropic

    made = learn(a.arms.split(","), tasks, a.out, anthropic.Anthropic(), tries=a.tries, headless=not a.headed,
                 first_try=a.first_try, effort=a.effort, pause_s=a.pause)
    print(f"{len(made)} skills in {a.out / 'skills'}")


if __name__ == "__main__":
    main()
