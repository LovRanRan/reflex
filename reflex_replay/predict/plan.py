"""Plan segments: the model's reply -> validated skill-format steps (docs/DESIGN_PREDICTIVE.md P1/P2/P3/P6).

The model writes one segment (P1-B: up to MAX_STEPS steps, ending where it must see a result first):
  {"steps": [{"action": "click", "target": {"role": "button", "label": "Search"},
              "expect": [{"url_contains": "q="}], "side_effect": "none"}, ...],
   "done": false, "then": "pick the cheapest result"}

Validated steps are skill steps (same keys the Replayer runs and the compiler emits), so a successful
trace compiles into a skill without translation (P10):
  expect -> post; a step with a target gets pre [{"exists": "@target"}] (wait for it to show up)
"done": true = the task is complete once these steps pass (steps may be empty: already complete).
"answer": the result a question-type task asks for (BENCH_WEB Q7), given with done.
"note": one optional sentence on what the model sees; the executor puts it into the history the next calls see.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

MAX_STEPS = 8  # P1
TARGETED = {"click", "double_click", "right_click", "ctrl_click", "set_value", "read"}
NEEDS_VALUE = {"set_value", "key", "type_text", "goto", "launch"}
SIDE_EFFECTS = {"none", "irreversible"}
_VAR = re.compile(r"^[A-Za-z_]\w*$")
_REF = re.compile(r"\{\$(\w+)\}")


class PlanError(ValueError):
    """The reply cannot be run as a plan; the message goes back to the model."""


@dataclass
class Segment:
    steps: list[dict[str, Any]]
    done: bool
    then: str = ""
    answer: str | None = None  # what the task asked to report (with done)
    note: str = ""             # the model's own sentence on what it sees (kept in the history, executor.py)
    notes: list[str] = field(default_factory=list)  # fixes applied while validating (e.g. cut to 8 steps)


def parse_reply(text: str) -> dict[str, Any]:
    """The first {...} JSON object in the reply (models sometimes wrap it in prose or ```json)."""
    start = text.find("{")
    if start < 0:
        raise PlanError(f"no JSON object in reply: {text[:200]!r}")
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as e:
        raise PlanError(f"reply is not valid JSON ({e.msg} at char {e.pos})") from e
    if not isinstance(obj, dict):
        raise PlanError("reply must be a JSON object")
    return obj


def _check_target(t: Any, where: str, extra_keys: set[str]) -> None:
    if not isinstance(t, dict) or not isinstance(t.get("role"), str) or "label" not in t:
        raise PlanError(f"{where}: target must be {{\"role\": ..., \"label\": ...}}, got {t!r}")
    if t["label"] is not None and not isinstance(t["label"], str):
        raise PlanError(f"{where}: label must be a string or null")
    bad = set(t) - {"role", "label"} - extra_keys
    if bad:
        raise PlanError(f"{where}: unknown target keys {sorted(bad)}")


def _check_pred(p: Any, where: str, predicates: dict[str, str], extra_keys: set[str]) -> None:
    if not isinstance(p, dict) or len(p) != 1:
        raise PlanError(f"{where}: an expectation is an object with one key, got {p!r}")
    (kind, arg), = p.items()
    if kind not in predicates:
        raise PlanError(f"{where}: unknown expectation {kind!r} (use: {', '.join(predicates)})")
    if kind in ("exists", "gone") and arg != "@target":
        _check_target(arg, where, extra_keys)
    if kind in ("value_equals", "value_contains", "count"):
        if not isinstance(arg, list) or len(arg) != 2:
            raise PlanError(f"{where}: {kind} takes [target, value]")
        if arg[0] != "@target":
            _check_target(arg[0], where, extra_keys)


def validate(obj: dict[str, Any], driver: Any, known_vars: set[str] | None = None,
             max_steps: int = MAX_STEPS, expectations: bool = True) -> Segment:
    """Check one reply against the driver's actions / predicates / target keys and normalise it.
    expectations=False (benchmark arms B1 / M, BENCH_WEB §2): any "expect" is dropped, steps only wait for
    their target, and "done" with steps is not trusted (nothing checks those steps) -> one more call."""
    steps_in = obj.get("steps", [])
    if not isinstance(steps_in, list):
        raise PlanError("\"steps\" must be a list")
    done = bool(obj.get("done", False))
    notes: list[str] = []
    if len(steps_in) > max_steps:
        notes.append(f"cut from {len(steps_in)} to {max_steps} steps; done reset to false")
        steps_in, done = steps_in[:max_steps], False
    if not expectations and done and steps_in:
        notes.append("done with unchecked steps -> not done yet")
        done = False
    if not steps_in and not done:
        raise PlanError("no steps and not done")
    extra = set(driver.TARGET_KEYS)
    vars_ = set(known_vars or ())
    out = []
    for i, st in enumerate(steps_in):
        where = f"step {i + 1}"
        if not isinstance(st, dict):
            raise PlanError(f"{where}: must be an object")
        a = st.get("action")
        if a not in driver.ACTIONS:
            raise PlanError(f"{where}: unknown action {a!r} (use: {', '.join(driver.ACTIONS)})")
        s: dict[str, Any] = {"action": a}
        if a in TARGETED:
            _check_target(st.get("target"), where, extra)
            s["target"] = st["target"]
        if a in NEEDS_VALUE:
            if not isinstance(st.get("value"), str) or not st["value"]:
                raise PlanError(f"{where}: {a} needs a string \"value\"")
            s["value"] = st["value"]
        for k in driver.TARGET_KEYS:  # step-level keys some drivers need (desktop keys: window_app)
            if k in st and a not in TARGETED:
                s[k] = st[k]
        for m in _REF.finditer(json.dumps(st, ensure_ascii=False)):
            if m.group(1) not in vars_:
                raise PlanError(f"{where}: {{${m.group(1)}}} is not read by an earlier step")
        if a == "read":
            if not isinstance(st.get("var"), str) or not _VAR.match(st["var"]):
                raise PlanError(f"{where}: read needs \"var\" (a name like price)")
            s["var"] = st["var"]
            vars_.add(st["var"])
        expect = st.get("expect", []) if expectations else []
        if not isinstance(expect, list):
            raise PlanError(f"{where}: \"expect\" must be a list")
        if not expect and a == "set_value" and expectations:
            expect = [{"value_equals": ["@target", s["value"]]}]
            notes.append(f"{where}: expect defaulted to value_equals")
        if not expect and a != "read" and expectations and not driver.EXPECT_OPTIONAL:
            raise PlanError(f"{where}: every step except read needs at least one expectation")
        for p in expect:
            _check_pred(p, where, driver.PREDICATES, extra)
        s["pre"] = [{"exists": "@target"}] if "target" in s else []
        s["post"] = expect
        se = st.get("side_effect", "none")
        if se not in SIDE_EFFECTS:
            raise PlanError(f"{where}: side_effect must be none or irreversible")
        s["side_effect"] = se
        if isinstance(st.get("timeout_s"), (int, float)) and 0 < st["timeout_s"] <= 30:
            s["timeout_ms"] = int(st["timeout_s"] * 1000)
        out.append(s)
    if expectations and done and out and out[-1]["action"] != "read" and not out[-1]["post"]:
        notes.append("done with an unchecked last step -> not done yet")  # only with EXPECT_OPTIONAL
        done = False
    answer = obj.get("answer")
    return Segment(steps=out, done=done, then=str(obj.get("then", "")), notes=notes,
                   answer=None if answer is None else str(answer), note=str(obj.get("note") or "").strip())
