"""When a step does not match its plan (docs/DESIGN_PREDICTIVE.md P5).

Policy (P5-A):
  1. a pre / post expectation not met in time -> wait once more (RETRY_WAITS, a slow page is no surprise)
  2. still not met, or the driver refused the step -> stop the segment and replan the whole rest:
     the planner gets a fresh snapshot + the failed step + expected vs. what is there now + the
     remaining steps it had planned
  3. a second failure in a row also sends a screenshot (the tree alone did not explain it)
An irreversible step without confirmation is not a mismatch: the task stops and asks (P8).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

RETRY_WAITS = 1          # extra waits (same timeout) before a pre / post counts as a mismatch
SCREENSHOT_AFTER = 2     # failures in a row before the planner also gets a screenshot


@dataclass
class Failure:
    index: int                      # step index inside the segment
    step: dict[str, Any]            # the step as run (params / vars substituted)
    phase: str                      # pre | act | post | confirm
    detail: str
    pending: list[dict[str, Any]] = field(default_factory=list)  # expectations still unmet
    remaining: list[dict[str, Any]] = field(default_factory=list)  # planned steps after this one
    waited_s: float = 0.0           # time spent waiting for the unmet expectations (first wait + retry)


def needs_screenshot(failures_in_row: int) -> bool:
    return failures_in_row >= SCREENSHOT_AFTER


def _short(step: dict[str, Any]) -> dict[str, Any]:
    """A step as the model wrote it (post -> expect, implicit pre dropped)."""
    s = {k: v for k, v in step.items() if k not in ("pre", "post", "timeout_ms") and not
         (k == "side_effect" and v == "none")}
    if step.get("post"):
        s["expect"] = step["post"]
    return s


def describe(f: Failure, *, where: str | None = None,
             planned: str = "You had planned next (not run): ") -> str:
    """The failure as text for the replanning prompt. where / planned: other words for the step and for the
    remaining steps when the plan was not the planner's own (a skill replay, predict/skill.py)."""
    what = {
        "pre": "its target never showed up" if f.pending == [{"exists": "@target"}]
               else "the state it needs was not there",
        "act": "the action was refused",
        "post": "the action ran, but the expected state did not appear",
    }.get(f.phase, f.phase)
    lines = [f"{where or f'Step {f.index + 1} of the last segment'} failed: {what}.",
             "Step: " + json.dumps(_short(f.step), ensure_ascii=False)]
    if f.pending:
        lines.append("Not met: " + json.dumps(f.pending, ensure_ascii=False))
    if f.detail:
        lines.append("Detail: " + f.detail[:400])
    if f.remaining:
        lines.append(planned + json.dumps([_short(s) for s in f.remaining], ensure_ascii=False))
    lines.append("The current UI below is the actual state. Plan again from here.")
    return "\n".join(lines)
