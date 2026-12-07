"""Browser skills from predictive runs: compile a successful run, replay it next time (DESIGN_PREDICTIVE §6, 4.⑥).

  compile_trace(result, task, params) -> skill   the run's executed steps, with parameter values as {name}
  replay(driver, skill, params, planner) -> ReplayResult
      runs the steps locally (0 model calls) and checks them like any plan segment; on a mismatch, or before a
      step it must not repeat blindly, the R planner takes over the rest of the task from the current page.

Compile (S1): the trace's steps as planned ("raw"), plus the steps whose action ran but whose expectation did not
appear (the wrong expectation is dropped). A string equal to a parameter value becomes "{name}"; values of up to
SHORT_PARAM chars only when the whole string is that value, so "Cart (2)" stays a label while a quantity "2" is a
parameter; longer values never inside a longer word or number ("Sam" in "Samsung", "100" in "#1007"). URLs on the
start page's origin become "{origin}..." (local test servers change port).

Rules against replays that pass every check and still do the wrong thing (S2-B):
  1. A parameter the steps do not follow is fixed: with another value the skill is not replayed at all, the
     planner does the task. That is a parameter the steps never use (L4 "mark the n oldest": n only shows as how
     many times a step repeats), one that a step spells another way ("555-304-9921" typed for "(555) 304-9921",
     a link "TRAVEL" for "Travel"), and one typed into a box that later got other text (the form refused it).
  2. Text typed into a box that contains words from an earlier page or an earlier read, not from the task (a
     promotion code, a room number read from an email) is "copied": at replay those words must be on a page seen
     (or in a text read) during the replay before that step, otherwise the replay stops there and the planner
     takes over.
  3. An expectation that spells a parameter another way (url_contains "travel" for "Travel"), or a url_contains with
     one word of it ("q=Buffalo" for "Buffalo Sabres"), cannot follow the parameter and is dropped. A step that lost every expectation it had (this rule, or S1's wrong expectation)
     is "unchecked"; when the last step is unchecked the planner looks at the final page once instead of the
     replay reporting done.
Answer tasks (S4): after the last step the planner gets the page once to give the answer.
The takeover planner sees the replayed steps in "Done so far" (S3) and never returns to the skill.
"""

from __future__ import annotations

import copy
import json
import re
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from ..reads import VAR_PREFIX
from ..replay import substitute
from . import escalate
from .executor import Confirm, TaskResult, _history_line, run_segment, run_task

FORMAT = 1
SHORT_PARAM = 2
TYPED = {"set_value"}
CHOICE_ROLES = {"combobox", "listbox", "checkbox", "radio", "switch", "option", "slider", "menuitemcheckbox",
                "menuitemradio"}  # picked from what the page offers: a missing option fails the step anyway
KEEP_KEYS = {"action", "role", "var", "side_effect", "seg", "timeout_ms"}
MARKS = ("seg", "copied", "unchecked")  # skill-only keys, not part of a step
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_.#/:@]*[A-Za-z0-9]|[0-9]")
PLACEHOLDER = re.compile(r"\{[^{}]+\}")
WORD = re.compile(r"[0-9a-z]+")


class CompileError(ValueError):
    pass


# ---------------- compile ----------------
def _joined(x: str, y: str) -> bool:
    """x and y side by side read as one word or one number. Letters without case (Chinese, Japanese) have no word
    boundaries to look at: they never join."""
    cased = lambda c: c.lower() != c.upper()  # noqa: E731
    return (cased(x) and cased(y)) or (x.isdigit() and y.isdigit())


def _sub_str(s: str, order: list[tuple[str, str]], used: set[str]) -> str:
    used.update(m[1:-1] for m in PLACEHOLDER.findall(s) if any(m[1:-1] == name for name, _ in order))
    for name, val in order:
        if len(val) <= SHORT_PARAM and s == val:
            used.add(name)
            return "{" + name + "}"
    out, i = [], 0
    while i < len(s):  # one left-to-right pass: a replaced span is never replaced again
        for name, val in order:
            j = i + len(val)
            if len(val) > SHORT_PARAM and s.startswith(val, i) and not (i and _joined(s[i - 1], s[i])) \
                    and not (j < len(s) and _joined(s[j - 1], s[j])):
                out.append("{" + name + "}")
                used.add(name)
                i = j
                break
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def _sub(obj: Any, order: list[tuple[str, str]], used: set[str]) -> Any:
    if isinstance(obj, str):
        return _sub_str(obj, order, used)
    if isinstance(obj, list):
        return [_sub(x, order, used) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k in KEEP_KEYS else _sub(v, order, used)) for k, v in obj.items()}
    return obj


def _strings(obj: Any) -> Iterator[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, list):
        for x in obj:
            yield from _strings(x)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k not in KEEP_KEYS:
                yield from _strings(v)


def _words(s: str) -> list[str]:
    return WORD.findall(unquote(s).casefold())


def respelled(text: str, value: str) -> bool:
    """text (placeholders aside) holds value in another spelling: other case, other separators, URL-encoded
    ("travel_2/index.html" for "Travel", "555-304-9921" for "(555) 304-9921"), plural ("Keyboards" for "Keyboard").
    Compared word by word, so "Bob" is not found in "bobsled". Values of up to SHORT_PARAM chars are never looked
    for."""
    want, have = _words(value), _words(PLACEHOLDER.sub(" ", text))
    if len(value) <= SHORT_PARAM or not want:
        return False
    n, forms = len(want), [want, [*want[:-1], want[-1] + "s"], [*want[:-1], want[-1] + "es"]]
    return any(have[i:i + n] in forms for i in range(len(have) - n + 1)) or "".join(want) in have


def word_in_url(pred: dict[str, Any], value: str) -> bool:
    """A url_contains with one word of the value (4 letters or more)."""
    want = {w for w in _words(value) if len(w) >= 4}
    return bool(want & set(_words(PLACEHOLDER.sub(" ", str(pred.get("url_contains", ""))))))


def _origin(url: str) -> str:
    u = urlsplit(url or "")
    return f"{u.scheme}://{u.netloc}" if u.scheme and u.netloc else ""


def copied_tokens(value: str, pages: list[str], task: str, label: str = "") -> list[str]:
    """Words of a typed value that come from an earlier page (or read) and not from the task (rule 2)."""
    text = PLACEHOLDER.sub(" ", value)
    page, task_l, label_l = "\n".join(pages).lower(), task.lower(), (label or "").lower()
    out = []
    for t in TOKEN.findall(text):
        tl = t.lower()
        if (len(t) >= 3 or any(c.isdigit() for c in t)) and tl in page and tl not in task_l \
                and tl not in label_l and t not in out:
            out.append(t)
    return out


def compile_trace(result: dict[str, Any], task: str, params: dict[str, str], *, start_url: str = "",
                  answer: bool | None = None, skill_id: str = "", source: str = "") -> dict[str, Any]:
    """result: run_task's TaskResult as a dict (predict.json). task: the task with {name} placeholders;
    params: the values that run used. answer: the task asks for a report (default: the run gave one)."""
    if not result.get("ok"):
        raise CompileError("only a successful run compiles into a skill")
    if any("seg" not in rec for rec in result["trace"]) or \
            any("snapshot" not in seg for seg in result.get("segments", [])):
        raise CompileError("the run has no segment index / snapshots (recorded before 4.⑥): run the task again")
    vals = list(params.values())
    dup = sorted({v for v in vals if vals.count(v) > 1})
    if dup:
        raise CompileError(f"parameters share a value {dup}: which one a step uses is ambiguous")
    order = sorted(params.items(), key=lambda kv: -len(kv[1]))
    origin = _origin(start_url)
    if origin:
        order.append(("origin", origin))
    used: set[str] = set()
    other: set[str] = set()  # parameters a step spells another way, or replaces with other text (rule 1)
    steps: list[dict[str, Any]] = []
    for rec in result["trace"]:
        s = copy.deepcopy(rec["raw"])
        for k in MARKS:
            s.pop(k, None)
        had_post = bool(s.get("post"))
        if rec.get("post_unmet"):  # action ran, expectation was wrong: keep the step, drop that expectation
            ran = rec["step"].get("post", [])
            s["post"] = [p for p, q in zip(s.get("post", []), ran) if q not in rec["post_unmet"]]
        s = _sub(s, order, used)
        for key in ("pre", "post"):  # rule 3
            if key in s:
                s[key] = [p for p in s[key]
                          if not any(respelled(x, v) for x in _strings(p) for v in params.values())
                          and not any(word_in_url(p, v) for v in params.values())]
        if had_post and not s.get("post"):
            s["unchecked"] = True
        for x in _strings({k: v for k, v in s.items() if k not in ("pre", "post")}):
            other |= {k for k, v in params.items() if respelled(x, v)}
        s["seg"] = rec["seg"]
        steps.append(s)
    pages = [seg["snapshot"] for seg in result.get("segments", [])]
    reads = [(rec["seg"], str(rec["read"])) for rec in result["trace"] if "read" in rec]
    task_text = task.format(**params)
    typed: dict[str, set[str]] = {}  # box -> parameters typed into it so far
    for s in steps:
        tgt = s.get("target") or {}
        if s["action"] not in TYPED or tgt.get("role") in CHOICE_ROLES or not isinstance(s.get("value"), str):
            continue
        # what the planner had seen when it wrote this step: its segment's page and the earlier ones, and what
        # earlier segments read (a read gives the whole text, the snapshot cuts long ones)
        seen = pages[:s["seg"] + 1] + [v for g, v in reads if g < s["seg"]]
        toks = copied_tokens(s["value"], seen, task_text, tgt.get("label") or "")
        if toks:
            s["copied"] = toks
        box = json.dumps(tgt, sort_keys=True, ensure_ascii=False)
        here = {m[1:-1] for m in PLACEHOLDER.findall(s["value"])} & set(params)
        if PLACEHOLDER.sub("", s["value"]).strip():  # other text went into a box that had the parameter
            other |= typed.get(box, set()) - here
        typed.setdefault(box, set()).update(here)
    return {"format": FORMAT, "id": skill_id, "driver": "browser", "task": task, "params": dict(params),
            "fixed_params": {k: v for k, v in params.items() if k not in used or k in other},
            "answer": result.get("answer") is not None if answer is None else answer,
            "steps": steps, "segments": len(pages), "source": source}


# ---------------- replay ----------------
@dataclass
class ReplayResult(TaskResult):
    mode: str = ""               # replayed | takeover | planned (the skill was not used)
    replayed: int = 0            # skill steps that ran and passed their checks
    total: int = 0
    takeover: str = ""           # why the planner was called
    waited_s: float = 0.0        # time the failed step's checks waited before the planner took over


def _groups(steps: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    out: list[list[dict[str, Any]]] = []
    for s in steps:
        if out and out[-1][0]["seg"] == s["seg"]:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def _clean(s: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in s.items() if k not in MARKS}


def replay(driver: Any, skill: dict[str, Any], params: dict[str, str], planner: Any, *,
           confirm: Confirm | None = None, max_calls: int = 20, budget_usd: float | None = None,
           max_seconds: float | None = None, run_dir: Path | None = None) -> ReplayResult:
    t0 = time.perf_counter()
    r = ReplayResult(total=len(skill["steps"]))
    task = skill["task"].format(**params)
    page = getattr(driver, "page", None)
    values = {**params, "origin": _origin(getattr(page, "url", None) or getattr(driver, "url", "") or "")}
    history: list[str] = []
    failure: str | None = None
    calls0, cost0 = getattr(planner, "calls", 0), getattr(planner, "cost_usd", 0.0)
    try:
        changed = [k for k, v in skill.get("fixed_params", {}).items() if params.get(k) != v]
        if changed:
            r.mode, r.takeover = "planned", f"parameter {changed} is fixed in this skill: its steps do not follow it"
        else:
            watch = any(s.get("copied") for s in skill["steps"])
            seen: list[str] = []
            for group in _groups(skill["steps"]):
                if watch:
                    seen.append(driver.snapshot().lower())
                cut = next((j for j, s in enumerate(group)
                            if any(t.lower() not in "\n".join(seen) for t in s.get("copied", []))), None)
                res = run_segment(driver, [_clean(s) for s in group[:cut]], values, confirm)
                values = res.values
                r.trace.extend(res.executed)
                history += ["(skill) " + _history_line(x) for x in res.executed]
                r.replayed += len(res.executed)
                if watch:
                    seen += [str(x["read"]).lower() for x in res.executed if "read" in x]
                if not res.ok:
                    f = res.failure
                    if f.phase == "confirm":
                        r.mode, r.reason, r.pending_confirm = "replayed", "needs_confirmation", f.step
                        break
                    if res.acted is not None:
                        r.trace.append({**res.acted, "post_unmet": f.pending})
                    f.remaining = substitute(f.remaining, values)  # the skill's {name}s mean nothing to the planner
                    failure = "While replaying a learned skill for this task:\n" + escalate.describe(
                        f, where=f"Step {r.replayed + 1} of the skill", planned="The skill's next steps (not run): ")
                    r.mode, r.takeover, r.waited_s = "takeover", f"step {r.replayed + 1}: {f.phase} failed", f.waited_s
                    break
                if cut is not None:
                    miss = [t for t in group[cut]["copied"] if t.lower() not in "\n".join(seen)]
                    failure = (f"A learned skill for this task did the steps in 'Done so far'. Its next step typed "
                               f"{miss} copied from a page last time, and that is not on the pages seen now. "
                               "Plan the rest of the task from the current UI.")
                    r.mode, r.takeover = "takeover", f"step {r.replayed + 1}: copied {miss} not on the page"
                    break
            else:
                r.mode = "replayed"
                if skill.get("answer"):
                    failure = ("A learned skill for this task did the steps in 'Done so far' and every check "
                               "passed. If the current UI completes the task, reply done with the answer.")
                    r.takeover = "answer"
                elif skill["steps"] and skill["steps"][-1].get("unchecked"):
                    failure = ("A learned skill for this task did the steps in 'Done so far'. Nothing checked its "
                               "last step. If the current UI shows the task is complete, reply done; otherwise "
                               "plan the rest of the task.")
                    r.takeover = "end check"
                else:
                    r.ok, r.reason = True, "done"
        if not r.reason:
            left = None if max_seconds is None else max(0.0, max_seconds - (time.perf_counter() - t0))
            sub = run_task(driver, task, planner, confirm=confirm, max_calls=max_calls, budget_usd=budget_usd,
                           max_seconds=left, history=history, failure=failure,
                           values={k: v for k, v in values.items() if k.startswith(VAR_PREFIX)})
            r.ok, r.reason, r.answer, r.error = sub.ok, sub.reason, sub.answer, sub.error
            r.model_s, r.escalations = sub.model_s, sub.escalations
            r.segments, r.pending_confirm = sub.segments, sub.pending_confirm
            r.trace += sub.trace
            values.update(sub.values)
    finally:  # also when the takeover crashed (API error): what was replayed and spent stays on record
        r.model_calls = getattr(planner, "calls", 0) - calls0
        r.cost_usd = getattr(planner, "cost_usd", 0.0) - cost0
        r.values = values
        r.elapsed_s = round(time.perf_counter() - t0, 3)
        if run_dir is not None:
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "replay.json").write_text(json.dumps(asdict(r), indent=2, ensure_ascii=False),
                                                 encoding="utf-8")
            log = getattr(planner, "log", None)
            if log:
                (run_dir / "planner.json").write_text(json.dumps(log, indent=2, ensure_ascii=False),
                                                      encoding="utf-8")
    return r


def save(skill: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(skill, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load(path: Path) -> dict[str, Any]:
    skill = json.loads(Path(path).read_text(encoding="utf-8"))
    if skill.get("format") != FORMAT or skill.get("driver") != "browser":
        raise CompileError(f"{path}: not a browser skill (format {FORMAT})")
    return skill
