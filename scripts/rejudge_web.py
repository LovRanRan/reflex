"""Judge the answer-type runs of a browser benchmark run again with the current judges (benchmarks/web/judges.py).

  python scripts\\rejudge_web.py runs\\web_full_20261206

Answer tasks are judged from the stored answer alone, so a judge fix applies to old runs without running them
again (state tasks need the site's end state, which is gone: they are left as they are). The first rejudge
copies results.jsonl to results_v0.jsonl; each changed row keeps its first verdict in ok_v0 / detail_v0.
Then run report_web.py for the new REPORT.md.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks" / "web"))

import judges  # noqa: E402


def rejudge(d: Path) -> list[dict[str, Any]]:
    """Rewrite d/results.jsonl; returns the rows whose verdict changed."""
    tasks = {t["id"]: t for t in judges.load_tasks()}
    path = d / "results.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    if not (d / "results_v0.jsonl").exists():
        shutil.copyfile(path, d / "results_v0.jsonl")
    changed = []
    for r in rows:
        t = tasks.get(r["task"])
        if not t or t["kind"] != "answer" or r.get("status") != "done":
            continue
        ok, detail = judges.judge(t, int(r.get("k", 0)), None, r.get("answer"))
        if ok != r["ok"]:
            r.setdefault("ok_v0", r["ok"])
            r.setdefault("detail_v0", r["detail"])
            r["ok"], r["detail"] = ok, detail
            changed.append(r)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return changed


if __name__ == "__main__":
    out = rejudge(Path(sys.argv[1]))
    for r in out:
        print(f"{r['arm']:3} {r['task']} r{r['run']}: {'PASS' if r['ok_v0'] else 'fail'} -> {'PASS' if r['ok'] else 'fail'}")
    print(f"{len(out)} verdicts changed")
