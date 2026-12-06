"""Browser benchmark report (docs/BENCH_WEB.md §3): <run dir>/results.jsonl -> <run dir>/REPORT.md.

  python scripts\\report_web.py runs\\web_20261207-101500

Means are over ALL runs of an arm (failed runs included: their time and calls were spent too).
Pass line (DESIGN_PREDICTIVE §4 / BENCH_WEB Q6), R against B1: calls <= 1/2, time <= 0.6x, success >= B1 - 5 pp.
Skill arms (S / SM, 4.⑥): "steps / segment" and "escalations" count the planner's own segments only, so they are
left out; how far each replay got is in "Skill replay", and "Skill vs cold start" compares with R on the same
tasks. A silent failure is a replay that never called the planner, passed every check and failed the judge.
"""

from __future__ import annotations

import json
import math
import statistics as st
import sys
from pathlib import Path
from typing import Any

ORDER = ["B0", "B1", "M", "R", "RH", "B2", "S", "SM", "SA"]
NAMES = {"B0": "B0 screenshots, 1 turn at a time", "B1": "B1 text tree, 1 step per call", "M": "M multi-step, no expectations",
         "R": "R Reflex (multi-step + expectations)", "RH": "R-Haiku", "B2": "B2 browser-use",
         "S": "S skill from R, R takes over", "SM": "SM skill from M (no expectations), R takes over",
         "SA": "SA skill that asks (4.⑩), R takes over"}


def load(d: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (d / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def mean(rs: list[dict[str, Any]], key: str) -> float:
    vals = [r[key] for r in rs if r.get(key) is not None]
    return st.mean(vals) if vals else float("nan")


def summary(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    out = {}
    for arm in [a for a in ORDER if any(r["arm"] == a for r in rows)]:
        rs = [r for r in rows if r["arm"] == arm]
        skill = any((r.get("extra") or {}).get("mode") for r in rs)  # replayed steps have no planner segment
        segs = 0 if skill else sum(r.get("segments") or 0 for r in rs)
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
         f"effort {', '.join(sorted({r.get('effort', 'default') for r in rows}))} · means over all runs (failures included)", "",
         "## By arm", "",
         "| arm | success | time s | waiting for model s | model calls | cost $ | actions | steps / segment | escalations |",
         "|---|---|---|---|---|---|---|---|---|"]
    for a in arms:
        x = s[a]
        L.append(f"| {NAMES.get(a, a)} | {x['ok']}/{x['n']} ({x['succ']:.0%}) | {f(x['time'])} | {f(x['model_s'])} | "
                 f"{f(x['calls'])} | {f(x['cost'], '{:.3f}')} | {f(x['actions'])} | {f(x['per_seg'])} | {f(x['esc'])} |")
    L.append("")
    if "R" in s and "B1" in s:
        L += ["## Pass line (R vs B1)", "", "| metric | value | line | |", "|---|---|---|---|", *verdict(s), ""]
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
    skill_rows = [r for r in rows if (r.get("extra") or {}).get("mode")]
    if skill_rows and "R" in s:  # same tasks, same parameter set: what the skill saves over planning from scratch
        L += ["", "## Skill vs cold start (R)", "", "| arm | tasks | success | calls | time | cost |",
              "|---|---|---|---|---|---|"]
        for a in [x for x in arms if any(r["arm"] == x for r in skill_rows)]:
            mine = {r["task"] for r in skill_rows if r["arm"] == a}
            groups = [("all", mine)] + [(m, {t for t in mine if all(
                r["extra"]["mode"] == m for r in skill_rows if r["arm"] == a and r["task"] == t)})
                for m in ("replayed", "asked", "takeover", "planned")]
            for name, ts in groups:
                x = [r for r in skill_rows if r["arm"] == a and r["task"] in ts]
                y = [r for r in rows if r["arm"] == "R" and r["task"] in ts]
                if not x or not y:
                    continue
                ratio = lambda k: f"{mean(x, k) / mean(y, k):.2f}×" if mean(y, k) else "–"  # noqa: E731
                L.append(f"| {a} | {name} ({', '.join(sorted(ts, key=tasks.index))}) | "
                         f"{sum(r['ok'] for r in x)}/{len(x)} vs {sum(r['ok'] for r in y)}/{len(y)} | "
                         f"{mean(x, 'model_calls'):.1f} vs {mean(y, 'model_calls'):.1f} ({ratio('model_calls')}) | "
                         f"{mean(x, 'elapsed_s'):.1f} vs {mean(y, 'elapsed_s'):.1f} s ({ratio('elapsed_s')}) | "
                         f"{ratio('cost_usd')} |")
        L += ["", "Rows after \"all\": the tasks where every run of the arm ended in that mode "
                  "(replayed = no planner, or one call for the answer / end check; planned = skill not used)."]
    if skill_rows:  # 4.⑥: how far each replay got; "silent" = planner never called, every check passed, judge failed
        L += ["", "## Skill replay", "",
              "| arm | task | runs | replayed / steps | modes | planner called because | waited before that s | "
              "silent failures |",
              "|---|---|---|---|---|---|---|---|"]
        for a in [x for x in arms if any(r["arm"] == x for r in skill_rows)]:
            for t in tasks:
                rs = [r for r in skill_rows if r["arm"] == a and r["task"] == t]
                if not rs:
                    continue
                ex = [r["extra"] for r in rs]
                modes = ", ".join(f"{m} {sum(e['mode'] == m for e in ex)}" for m in ("replayed", "asked", "takeover", "planned")
                                  if any(e["mode"] == m for e in ex))
                why = "; ".join(sorted({e["takeover"][:50] for e in ex if e.get("takeover")}))
                silent = sum(1 for r in rs if not r["ok"] and r["extra"]["mode"] == "replayed"
                             and not r["extra"].get("takeover"))
                waited = [e["waited_s"] for e in ex if e.get("waited_s")]
                L.append(f"| {a} | {t} | {len(rs)} | {st.mean(e['replayed'] for e in ex):.1f} / {ex[0]['total']} | "
                         f"{modes} | {why.replace('|', '/') or '–'} | {f(st.mean(waited) if waited else math.nan)} | "
                         f"{silent} |")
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
