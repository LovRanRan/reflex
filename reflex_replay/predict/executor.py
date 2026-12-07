"""Run plan segments locally and go back to the model only on surprises (docs/DESIGN_PREDICTIVE.md §2).

  run_segment: per step  pre (wait) -> confirm if irreversible -> act -> post (wait)   - no model calls
  run_task:    snapshot -> planner -> run_segment -> next segment / replan on failure -> ... -> done

The trace keeps every executed step twice: as planned ("raw", with {param} / {$var}) and as run ("step"),
so a successful task can be compiled into a skill (P10, Roadmap 4.⑥, predict/skill.py). It also keeps a step
whose action ran but whose expected state did not appear ("post_unmet": the unmet expectations), since the
page did change; each record has "seg", the index of its segment, and each segment keeps the snapshot it was
planned on (DESIGN_PREDICTIVE §6 S1).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..drivers.base import Driver, DriverError
from ..marks import certain
from ..reads import VAR_PREFIX
from ..replay import substitute
from . import escalate
from .escalate import Failure
from .plan import _REF, PlanError

Confirm = Callable[[dict[str, Any]], bool]


@dataclass
class SegmentResult:
    ok: bool
    executed: list[dict[str, Any]] = field(default_factory=list)
    failure: Failure | None = None
    values: dict[str, str] = field(default_factory=dict)  # params + {$var} read so far
    acted: dict[str, Any] | None = None  # the failed step's record when its action ran (post failed)


def _wait(driver: Driver, preds: list[dict[str, Any]], target: Any, timeout_s: float,
          rec: dict[str, Any], phase: str) -> list[dict[str, Any]]:
    t0 = time.perf_counter()
    pending = driver.wait(preds, target, timeout_s) if preds else []
    rec[f"{phase}_s"] = round(time.perf_counter() - t0, 3)
    return pending


def run_segment(driver: Driver, steps: list[dict[str, Any]], values: dict[str, str],
                confirm: Confirm | None = None) -> SegmentResult:
    """Run validated steps in order; stop at the first mismatch. confirm(step) -> bool decides
    irreversible steps; None = never run them (they stop the task, P8). Irreversible = marked by the planner, or
    surely so from its words (marks.certain: a click on "Pay now")."""
    vals = dict(values)
    executed: list[dict[str, Any]] = []

    def fail(i: int, s: dict[str, Any], phase: str, detail: str, pending: list[dict[str, Any]] | None = None,
             acted: dict[str, Any] | None = None, waited: float = 0.0) -> SegmentResult:
        return SegmentResult(False, executed, Failure(i, s, phase, detail, pending or [], steps[i + 1:], waited),
                             vals, acted)

    for i, raw in enumerate(steps):
        s = substitute(raw, vals)
        tgt = s.get("target")
        to = s.get("timeout_ms", driver.DEFAULT_TIMEOUT_S * 1000) / 1000
        rec: dict[str, Any] = {"raw": raw, "step": s}
        phase = "pre"
        try:
            pending = _wait(driver, s.get("pre", []), tgt, to, rec, "pre")
            if pending:
                return fail(i, s, "pre", "", pending, waited=rec.get("pre_s", 0.0))
            if (s.get("side_effect") == "irreversible" or certain(s)) and not (confirm and confirm(s)):
                return fail(i, s, "confirm", "irreversible step not confirmed")
            phase = "act"
            ta = time.perf_counter()
            got = driver.act(s)
            rec["act_s"] = round(time.perf_counter() - ta, 3)
            if s["action"] == "read":
                vals[VAR_PREFIX + s["var"]] = rec["read"] = got if got is not None else ""
            phase = "post"
            pending = _wait(driver, s.get("post", []), tgt, to, rec, "post")
            if pending:
                return fail(i, s, "post", "", pending, rec, rec.get("post_s", 0.0))
        except DriverError as e:
            if phase == "post":  # the action ran; an expectation the driver cannot evaluate counts as unmet
                return fail(i, s, phase, str(e), s.get("post", []), rec)
            return fail(i, s, phase, str(e))
        executed.append(rec)
    return SegmentResult(True, executed, None, vals)


# A segment's note goes into the history before its steps (full run v2, BENCH_WEB §7.2: with the note only logged,
# models wrote what they had read into it instead of a read step, forgot it on the next call and went back to look).
NOTE_MAX_CHARS = 300


def _note_line(note: str) -> str:
    return "note: " + (note if len(note) <= NOTE_MAX_CHARS else note[:NOTE_MAX_CHARS] + "…")


def _answer(text: str | None, values: dict[str, str]) -> str | None:
    """{$var} in the answer = what a read step stored (Haiku answered "{$result}" in smoke run 5)."""
    return text and _REF.sub(lambda m: values.get(VAR_PREFIX + m[1], m[0]), text)


def _history_line(rec: dict[str, Any]) -> str:
    s = rec["step"]
    t = s.get("target")
    what = f"{t['role']} {t['label']!r}" if t else ""
    val = f" {s['value']!r}" if "value" in s else ""
    line = f"{s['action']} {what}{val}".replace("  ", " ").strip()
    if s["action"] == "read":
        line += f" -> {{${s['var']}}} = {rec.get('read', '')!r}"
    return line + " (ok)"


@dataclass
class TaskResult:
    ok: bool = False
    reason: str = ""            # done | max_calls | budget | timeout | needs_confirmation | planner_error
    model_calls: int = 0
    cost_usd: float = 0.0
    elapsed_s: float = 0.0
    model_s: float = 0.0        # time spent waiting for the planner (the rest is local execution)
    segments: list[dict[str, Any]] = field(default_factory=list)
    escalations: int = 0
    trace: list[dict[str, Any]] = field(default_factory=list)
    values: dict[str, str] = field(default_factory=dict)
    pending_confirm: dict[str, Any] | None = None
    answer: str | None = None   # the planner's "answer" with done (question-type tasks)
    error: str = ""


def run_task(driver: Driver, task: str, planner: Any, *, params: dict[str, str] | None = None,
             confirm: Confirm | None = None, max_calls: int = 20, budget_usd: float | None = None,
             max_seconds: float | None = None, run_dir: Path | None = None, history: list[str] | None = None,
             failure: str | None = None, values: dict[str, str] | None = None) -> TaskResult:
    """The predictive loop. planner.plan(...) -> Segment and keeps .calls / .cost_usd (planner.Planner).
    history / failure / values: where a skill replay left off when it hands the task over (skill.replay)."""
    r = TaskResult()
    t0 = time.perf_counter()
    values = {**(params or {}), **(values or {})}
    history = list(history or [])
    failure_text: str | None = failure
    fails_in_row = 0
    calls0, cost0 = planner.calls, planner.cost_usd
    try:
        while True:
            r.model_calls, r.cost_usd = planner.calls - calls0, planner.cost_usd - cost0
            if r.model_calls >= max_calls:
                r.reason = "max_calls"
                break
            if budget_usd is not None and r.cost_usd >= budget_usd:
                r.reason = "budget"
                break
            if max_seconds is not None and time.perf_counter() - t0 >= max_seconds:
                r.reason = "timeout"
                break
            snap = driver.snapshot()
            shot = driver.screenshot() if escalate.needs_screenshot(fails_in_row) else None
            tm = time.perf_counter()
            try:
                seg = planner.plan(task=task, snapshot=snap, driver=driver, history=history,
                                   params=params or {}, known_vars={k[len(VAR_PREFIX):] for k in values
                                                                    if k.startswith(VAR_PREFIX)},
                                   failure=failure_text, screenshot=shot)
            except PlanError as e:
                r.reason, r.error = "planner_error", str(e)
                break
            finally:
                r.model_s += time.perf_counter() - tm
            if not seg.steps:  # done with nothing left to do
                r.ok, r.reason, r.answer = True, "done", _answer(seg.answer, values)
                r.segments.append({"planned": 0, "executed": 0, "done": True, "note": seg.note, "snapshot": snap})
                break
            res = run_segment(driver, seg.steps, values, confirm)
            values = res.values
            si = len(r.segments)
            r.trace.extend({**x, "seg": si} for x in res.executed)
            if res.acted is not None:  # the action ran and changed the page: a skill must repeat it
                r.trace.append({**res.acted, "seg": si, "post_unmet": res.failure.pending})
            if seg.note:
                history.append(_note_line(seg.note))
            history.extend(_history_line(x) for x in res.executed)
            r.segments.append({"planned": len(seg.steps), "executed": len(res.executed), "done": seg.done,
                               "note": seg.note, "then": seg.then, "notes": seg.notes, "snapshot": snap,
                               "failed": None if res.ok else {"phase": res.failure.phase,
                                                              "step": res.failure.index,
                                                              "waited_s": res.failure.waited_s}})
            if res.ok:
                failure_text, fails_in_row = None, 0
                if seg.done:
                    r.ok, r.reason, r.answer = True, "done", _answer(seg.answer, values)
                    break
                continue
            f = res.failure
            if f.phase == "confirm":
                r.reason, r.pending_confirm = "needs_confirmation", f.step
                break
            r.escalations += 1
            fails_in_row += 1
            failure_text = escalate.describe(f)
    finally:
        r.model_calls, r.cost_usd = planner.calls - calls0, planner.cost_usd - cost0
        r.values = values
        r.elapsed_s = round(time.perf_counter() - t0, 3)
        r.model_s = round(r.model_s, 3)
        if run_dir is not None:
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "predict.json").write_text(json.dumps(asdict(r), indent=2, ensure_ascii=False),
                                                  encoding="utf-8")
            log = getattr(planner, "log", None)
            if log:
                (run_dir / "planner.json").write_text(json.dumps(log, indent=2, ensure_ascii=False),
                                                      encoding="utf-8")
    return r
