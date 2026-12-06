"""Browser benchmark report (docs/BENCH_WEB.md §3): <run dir>/results.jsonl -> <run dir>/REPORT.md.

  python scripts\\report_web.py runs\\web_20261207-101500

Means are over ALL runs of an arm (failed runs included: their time and calls were spent too).
Pass line (DESIGN_PREDICTIVE §4 / BENCH_WEB Q6), R against B1: calls <= 1/2, time <= 0.6x, success >= B1 - 5 pp.
"""

from __future__ import annotations

import json
import math
import statistics as st
import sys
from pathlib import Path
from typing import Any

ORDER = ["B0", "B1", "M", "R", "RH", "B2"]
NAMES = {"B0": "B0 screenshots, 1 turn at a time", "B1": "B1 text tree, 1 step per call", "M": "M multi-step, no expectations",
         "R": "R Reflex (multi-step + expectations)", "RH": "R-Haiku", "B2": "B2 browser-use"}


def load(d: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (d / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def mean(rs: list[dict[str, Any]], key: str) -> float:
    vals = [r[key] for r in rs if r.get(key) is not None]
    return st.mean(vals) if vals else float("nan")


def summary(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    out = {}
    for arm in [a for a in ORDER if any(r["arm"] == a for r in rows)]:
        rs = [r for r in rows if r["arm"] == arm]
        segs = sum(r.get("segments") or 0 for r in rs)
        out[arm] = {"n": len(rs), "ok": sum(r["ok"] for r in rs), "succ": sum(r["ok"] for r in rs) / len(rs),
                    "time": mean(rs, "elapsed_s"), "model_s": mean(rs, "model_s"), "calls": mean(rs, "model_calls"),
                    "cost": mean(rs, "cost_usd"), "actions": mean(rs, "actions"),
                    "per_seg": (sum(r.get("actions") or 0 for r in rs) / segs) if segs else float("nan"),
                    "esc": mean(rs, "escalations") if segs else float("nan")}
    return out


def f(x: float, fmt: str = "{:.1f}") -> str:
    return "–" if math.isnan(x) else fmt.format(x)


def verdict(s: dict[str, dict[str, float]], a: str = "R", b: str = "B1") -> list[str]:
    if a not in s or b not in s:
        return [f"(needs both {a} and {b})"]
    calls, time_ = s[a]["calls"] / s[b]["calls"], s[a]["time"] / s[b]["time"]
    dsucc = (s[a]["succ"] - s[b]["succ"]) * 100
    ok = lambda c: "✅" if c else "❌"  # noqa: E731
    return [f"| calls {a}/{b} | {calls:.2f} | ≤ 0.50 | {ok(calls <= 0.5)} |",
            f"| time {a}/{b} | {time_:.2f} | ≤ 0.60 | {ok(time_ <= 0.6)} |",
            f"| success {a} − {b} | {dsucc:+.0f} pp | ≥ −5 pp | {ok(dsucc >= -5)} |"]


def report(d: Path) -> str:
    rows = load(d)
    s = summary(rows)
    tasks = sorted({r["task"] for r in rows}, key=lambda t: (t[0] != "L", t))
    arms = list(s)
    L = [f"# Browser benchmark — {d.name}", "",
         f"{len(rows)} runs · tasks {', '.join(tasks)} · parameter set {sorted({r['k'] for r in rows})} · "
         f"means over all runs (failures included)", "",
         "## By arm", "",
         "| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |",
         "|---|---|---|---|---|---|---|---|---|"]
    for a in arms:
        x = s[a]
        L.append(f"| {NAMES.get(a, a)} | {x['ok']}/{x['n']} ({x['succ']:.0%}) | {f(x['time'])} | {f(x['model_s'])} | "
                 f"{f(x['calls'])} | {f(x['cost'], '{:.3f}')} | {f(x['actions'])} | {f(x['per_seg'])} | {f(x['esc'])} |")
    L += ["", "## Pass line (R vs B1)", "", "| metric | value | line | |", "|---|---|---|---|", *verdict(s), ""]
    if all(a in s for a in ("B1", "M", "R")):
        L += ["## Where the gain comes from", "",
              "| step | calls | time | success |", "|---|---|---|---|"]
        for a, b, what in (("B1", "M", "multi-step plans"), ("M", "R", "expected states")):
            L.append(f"| {a} → {b} ({what}) | {s[b]['calls'] / s[a]['calls']:.2f}× | {s[b]['time'] / s[a]['time']:.2f}× | "
                     f"{(s[b]['succ'] - s[a]['succ']) * 100:+.0f} pp |")
        L.append("")
    L += ["## Success by task", "", "| task | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for t in tasks:
        cells = []
        for a in arms:
            rs = [r for r in rows if r["task"] == t and r["arm"] == a]
            cells.append(f"{sum(r['ok'] for r in rs)}/{len(rs)}" if rs else "–")
        L.append(f"| {t} | " + " | ".join(cells) + " |")
    L += ["", "## Time s / model calls by task", "", "| task | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for t in tasks:
        cells = []
        for a in arms:
            rs = [r for r in rows if r["task"] == t and r["arm"] == a]
            cells.append(f"{f(mean(rs, 'elapsed_s'))} / {f(mean(rs, 'model_calls'))}" if rs else "–")
        L.append(f"| {t} | " + " | ".join(cells) + " |")
    fails = [r for r in rows if not r["ok"]]
    if fails:
        L += ["", "## Failed runs", "", "| arm | task | run | status | detail |", "|---|---|---|---|---|"]
        for r in fails:
            L.append(f"| {r['arm']} | {r['task']} | {r['run']} | {r['status']} | "
                     f"{(r.get('error') or r['detail'])[:90].replace('|', '/')} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    d = Path(sys.argv[1])
    text = report(d)
    (d / "REPORT.md").write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a GBK console cannot print the check marks
    print(text)
