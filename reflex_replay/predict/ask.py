"""Skills that ask (DESIGN_PREDICTIVE §9, 4.⑩): a browser skill that also replays with other parameter values and
after the site's data changed. It runs locally and asks the model only where last time something was picked from
the data on a page.

  prepare(skill, result, planner) -> skill    once, after compile_trace: one model call lists the texts in the steps
      that came from page data ("Compact Keyboard", "#1031", "Cart (2)") and why, and the steps that only looked
      around. Code adds what it knows itself (copied words, a parameter in another spelling) and a hash of every
      page the run had decided on.
  replay(driver, skill, params, planner) -> ReplayResult

Replay (V3-A): with the same parameters, and as long as every page so far is the one the skill was learned on (same
hash), nothing that was decided can have changed: no question, 0 calls. Otherwise the steps still run locally up to
the first one that holds a data text; there the model gets the page, the task and the old steps, and answers with
changes to them (V2-A): "picked": [{"old": "Compact Keyboard", "new": "Travel Mouse"}], "run": [{"use": 5, "to": 12}].
Steps can be left out, repeated or added, and it plans as far as it can: the old steps show the pages to come.
The first question also shows the pages the replay passed on the way that hold data for later steps ("info": the email
with the room number).

Against replays that pass and are wrong:
  - a used step that holds a data text needs a pick for it, even if it stays the same: every choice is made again
  - a check that still holds an old data text says nothing about today and is dropped
  - a run whose last step has no check left is looked at once before it counts as done
  - a parameter the steps do not follow and no data text depends on: nothing runs before the model has seen the old steps
    and the new value (until 2026-12-07 it did the whole task anew; N8 in BENCH_WEB §8.2). Unless it only decides what is
    read off the last page ("reads_only": the oldest or the youngest in the same list): the model that writes the answer
    sees that page, and is told what the steps were made for
A step that fails is put to the model the same way; after two failures in a row, or MAX_ASKS questions, the R
planner takes over the rest of the task.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..reads import VAR_PREFIX
from . import escalate
from .executor import Confirm, _answer, _history_line, _note_line, run_segment, run_task
from .plan import PlanError, parse_reply, validate
from .planner import MAX_SNAPSHOT_CHARS, _block
from .schema import STR, _obj, segment_schema
from .skill import SHORT_PARAM, ReplayResult, _clean, _groups, _origin, _strings, respelled

MAX_ASKS = 6
MAX_RUN = 40  # steps one answer may expand to
# How long a step waits for its target and its checks: WAIT_TIMES as long as last time, within these limits. Giving up
# early only costs a question, and the page settles (requests done) before the model sees it.
WAIT_TIMES, WAIT_MIN_S, WAIT_MAX_S = 5, 2.0, 5.0

MARK = """A browser task was done once and will be repeated later, with other values in the task and after the site's data has
changed. You get the task, its parameters and the steps that ran ({name} = a parameter).

List the texts in these steps that were picked from DATA on the pages: which product, row, order, email or option was
chosen, codes and numbers read off a page, counts in a label ("Cart (2)"), headings or messages that name such a thing.
Next time they may be different. Copy each text exactly as it stands in a step, as short as it can be and still identify
the thing: "#1031", never the whole row "#1031 Ann 2026-12-03 $50.99". Do not list the site's fixed texts (buttons, menus, field names, sort options,
page titles), options the task asks for in the same words every time (a shipping method, a seating area), or the {name}
placeholders.
For each text say in a few words how it was chosen, and name the parameters that decided it.

Also list the numbers of steps that only looked around in the data and may not be needed next time (next page and back).
Opening a page that always has to be opened is not looking around."""

# Asked apart from MARK: one more question in there and it marks fewer texts (DESIGN_PREDICTIVE §12, 85)
READS_ONLY = """A browser task was done once. Its steps will be repeated with other values in the task. After them somebody looks at
the page they end on and answers the task from it.

For each parameter listed, "same_steps" is true only if exactly these steps are right for every other value too, because
the value just decides what to read or compare on that last page: the oldest or the youngest person of a list that is
shown completely.
It is false if the value went into a step in any form (a date typed in another format, a menu, tab, filter or sort order
chosen for it), if another value could need another page, or if you are not sure."""

ASK = """You repeat a {kind} task that was done before. This time the values in the task or the data on the pages are different.
You get the steps that worked last time, what has run this time, and the current UI as an accessibility tree (role "label").

"picked": decide every text under "Picked from the data last time" again for this task, from what you see now or noted:
{{"old": "#1031", "new": "#1002"}}, also when it stays the same. It replaces the old text in all old steps you run and in
their checks. Leave out only what you cannot know yet; steps that contain it cannot run yet.

"run": what to run now, a list of items:
- {{"use": 3}} runs old step 3. {{"use": 3, "to": 7}} runs steps 3 to 7.
- {{"use": 3, "to": 4, "change": [{{"old": "#1031", "new": "#1007"}}]}} runs them with another text than in "picked", to
  repeat steps for one more thing.
- {{"step": {{...}}}} runs a new step that the old ones do not have.
Leave out old steps that are not needed.

The old steps show what the later pages look like, so plan as far as you can, to the end of the task if possible. Stop
only where you need data you have not seen yet; you are asked again there.
If the task asks to report something, end on the page that shows it with "done": true: you are asked for the answer
there, no read step is needed. If the current UI already shows it and nothing has to run, reply "run": [], "done": true
and "answer": what the task asks to report.

New steps: {{"action": ..., "target": ..., "value": ..., "expect": [...]}}
Actions:
{actions}
Targets: {{"role": ..., "label": ...}} copied from the tree (label null = any label).{target_keys}
Expectations (one key each):
{predicates}
Mark new steps that submit, pay, delete or send something with "side_effect": "irreversible".

"note": one or two short sentences: what you picked and why, and everything later steps need from this page (the exact
label to click after coming back, a code). Your notes are kept, the page is not shown again.
"done": true = the task is complete once these items have run."""


def has(text: str, s: str) -> bool:
    """s holds the data text. One or two characters ("2") only count as the whole string."""
    return text == s if len(text) <= SHORT_PARAM else text in s


def _swap(obj: Any, change: dict[str, str]) -> Any:
    """Replace texts everywhere in a step, in one pass (a new text is never replaced again)."""
    if isinstance(obj, str):
        if obj in change:
            return change[obj]
        long = sorted((k for k in change if len(k) > SHORT_PARAM), key=len, reverse=True)
        return re.sub("|".join(map(re.escape, long)), lambda m: change[m[0]], obj) if long else obj
    if isinstance(obj, list):
        return [_swap(x, change) for x in obj]
    if isinstance(obj, dict):
        return {k: v if k in ("action", "role", "var", "side_effect") else _swap(v, change) for k, v in obj.items()}
    return obj


def _does(step: dict[str, Any]) -> dict[str, Any]:
    """What a step does, without its checks."""
    return {k: v for k, v in step.items() if k not in ("pre", "post")}


def page_hash(snapshot: str, origin: str) -> str:
    return hashlib.sha256((snapshot.replace(origin, "{origin}") if origin else snapshot).encode()).hexdigest()[:16]


# ---------------- compile ----------------
def _listing(steps: list[dict[str, Any]], notes: dict[int, str] | None = None, look: list[int] | None = None) -> str:
    out, seg = [], None
    for i, s in enumerate(steps, 1):
        if notes and s.get("seg") != seg:
            seg = s.get("seg")
            if notes.get(seg):
                out.append(f"   (reason given then: {notes[seg]})")
        out.append(f"{i}. {json.dumps(escalate._short(_clean(s)), ensure_ascii=False)}"
                   + (" (only looked around)" if look and i in look else ""))
    return "\n".join(out)


def _mark_schema() -> dict[str, Any]:
    item = _obj({"text": STR, "why": STR, "params": {"type": "array", "items": STR}}, ["text", "why", "params"])
    return _obj({"data": {"type": "array", "items": item},
                 "looked_around": {"type": "array", "items": {"type": "integer"}}}, ["data", "looked_around"])


def _reads_only(skill: dict[str, Any], planner: Any) -> list[str]:
    """The uncovered parameters that only matter for the answer. One model call; none if it fails: then it asks first."""
    item = _obj({"param": STR, "why": STR, "same_steps": {"type": "boolean"}}, ["param", "why", "same_steps"])
    user = (f"Task: {skill['task']}\nParameters last time: {json.dumps(skill['params'], ensure_ascii=False)}\n\nSteps:\n"
            + _listing(skill["steps"]) + "\n\nParameters to decide: " + ", ".join(skill["uncovered"]))
    try:
        text = planner._call(READS_ONLY, [{"role": "user", "content": user}], {"format": {
            "type": "json_schema", "schema": _obj({"params": {"type": "array", "items": item}}, ["params"])},
            "effort": "medium"}, max_tokens=8000)
        planner.log.append({"prompt": "reads_only", "reply": text})
        yes = {d["param"].strip("{}") for d in parse_reply(text)["params"] if d["same_steps"] is True}
    except Exception:  # noqa: BLE001 - not worth losing the skill
        return []
    return [k for k in skill["uncovered"] if k in yes]


def _row_text(obj: Any, texts: list[str], page: str) -> Any:
    """{"role": "row", "label": "#1031 Ann 2026-12-03 ... Mark shipped"} -> {"role": "row", "text": "#1031"}: the rest of
    the row is data too and would have to be spelled out on every change. Of several data texts in the label the one
    that is rarest on the page is kept; if it fits two rows one day, the driver refuses the step."""
    if isinstance(obj, list):
        return [_row_text(x, texts, page) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {k: _row_text(v, texts, page) for k, v in obj.items()}
    w = out.get("within")
    if isinstance(w, dict) and isinstance(w.get("label"), str):
        hits = [t for t in texts if len(t) > SHORT_PARAM and t in w["label"] and t != w["label"]]
        if hits:
            out["within"] = {"role": w["role"], "text": min(hits, key=lambda t: (page.count(t), w["label"].index(t)))}
    return out


def prepare(skill: dict[str, Any], result: dict[str, Any], planner: Any, start_url: str = "") -> dict[str, Any]:
    """skill: compile_trace(result, ...). One model call; the skill keeps working with skill.replay."""
    sk = copy.deepcopy(skill)
    segs = result.get("segments", [])
    user = (f"Task: {sk['task']}\nParameters last time: {json.dumps(sk['params'], ensure_ascii=False)}\n\nSteps:\n"
            + _listing(sk["steps"], {i: s.get("note", "") for i, s in enumerate(segs)}))
    text = planner._call(MARK, [{"role": "user", "content": user}],
                         {"format": {"type": "json_schema", "schema": _mark_schema()}, "effort": "medium"},
                         max_tokens=8000)  # it may think first
    planner.log.append({"prompt": "mark", "reply": text})
    got = parse_reply(text)
    data: dict[str, dict[str, Any]] = {}
    for d in got["data"]:
        t = d["text"]
        if t and not re.fullmatch(r"(\{[^{}]+\}\s*)+", t) and \
                any(has(t, x) for s in sk["steps"] for x in _strings(_clean(s))):
            data[t] = {"why": d["why"], "params": [p for p in d["params"] if p in sk["params"]]}
    for s in sk["steps"]:
        for t in s.get("copied", []):
            if not any(has(k, t) for k in data):
                data[t] = {"why": "copied from a page", "params": []}
        for x in _strings(_does(_clean(s))):
            for k, v in sk["params"].items():
                if respelled(x, v) and not any(has(t, x) for t in data):
                    data[x] = {"why": f"{k} in another spelling", "params": [k]}
    page = [s["snapshot"] for s in segs]
    sk["steps"] = [{**s, **_row_text(_clean(s), list(data), page[s["seg"]])} for s in sk["steps"]]
    for t in list(data):  # a longer text around another one ("Order #1003 marked") adds nothing
        inner = [o for o in data if o != t and has(o, t)]
        for o in inner:
            data[o]["params"] += [p for p in data[t]["params"] if p not in data[o]["params"]]
        if inner or not any(has(t, x) for s in sk["steps"] for x in _strings(_clean(s))):  # or went with a row label
            del data[t]
    acts = [x for s in sk["steps"] for x in _strings(_does(_clean(s)))]
    for s in sk["steps"]:  # a number in an address is data too ("/general-elections/2"); only checks, no step goes there
        for c in s.get("pre", []) + s.get("post", []):
            u = c.get("url_contains", "")
            if re.search(r"\d", re.sub(r"\{\w+\}", "", u)) and len(u) > SHORT_PARAM and not any(u in x for x in acts):
                data.setdefault(u, {"why": "a number in an address", "params": []})
    for s, rec in zip(sk["steps"], result["trace"], strict=True):
        took = max(rec.get("pre_s", 0), 0 if rec.get("post_unmet") else rec.get("post_s", 0))  # unmet = a wrong guess
        s.setdefault("timeout_ms", int(1000 * min(WAIT_MAX_S, max(WAIT_MIN_S, WAIT_TIMES * took))))
    sk["data"] = data
    sk["look"] = sorted({n for n in got["looked_around"] if 1 <= n <= len(sk["steps"])})
    covered = {p for d in data.values() for p in d["params"]}
    sk["uncovered"] = sorted(k for k in sk["fixed_params"] if k not in covered)
    sk["reads_only"] = _reads_only(sk, planner) if sk["uncovered"] and sk.get("answer") else []
    sk["info"] = [g for g, p in enumerate(page) if any(
        len(t) > SHORT_PARAM and t in p and any(has(t, x) for x in _strings(_does(_clean(s))))
        for t in data for s in sk["steps"] if s["seg"] >= g)]
    sk["pages"] = [page_hash(p, _origin(start_url)) for p in page]
    return sk


# ---------------- the model's answer ----------------
def _ask_schema(driver: Any) -> dict[str, Any]:
    seg = segment_schema(driver)
    change = {"type": "array", "items": _obj({"old": STR, "new": STR}, ["old", "new"])}
    use = _obj({"use": {"type": "integer"}, "to": {"type": "integer"}, "change": change}, ["use"])
    new = _obj({"step": seg["properties"]["steps"]["items"]}, ["step"])
    return {**_obj({"note": STR, "picked": change, "run": {"type": "array", "items": {"anyOf": [use, new]}},
                    "done": {"type": "boolean"}, "answer": STR}, ["note", "picked", "run", "done"]),
            "$defs": seg["$defs"]}


def _fill(obj: Any, values: dict[str, str]) -> Any:
    """{name} -> today's value; {$var} stays for the executor."""
    if isinstance(obj, str):
        return re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), obj)
    if isinstance(obj, list):
        return [_fill(x, values) for x in obj]
    if isinstance(obj, dict):
        return {k: _fill(v, values) for k, v in obj.items()}
    return obj


def undecided(obj: Any, texts: Any, change: dict[str, str]) -> list[str]:
    """The data texts in obj that no change is about (a change of "4B-12" decides "It is in room 4B-12." too)."""
    strings = list(_strings(obj))
    here = [old for old in change if any(has(old, x) for x in strings)]
    return [t for t in texts if any(has(t, x) for x in strings) and not any(has(t, o) or has(o, t) for o in here)]


def without_old_data(step: dict[str, Any], texts: Any, change: dict[str, str] | None = None) -> dict[str, Any]:
    """The step without checks that name last time's data."""
    s = dict(step)
    for key in ("pre", "post"):
        if key in s:
            s[key] = [p for p in s[key] if not undecided(p, texts, change or {})]
    return s


def _part_of_old(check: Any, change: dict[str, str]) -> bool:
    """The check holds a piece of a text that is another one now: "€" after "€Euro" became "£Pound Sterling"."""
    return any(x and x in old and x not in new for x in _strings(check) for old, new in change.items())


def expand(obj: dict[str, Any], steps: list[dict[str, Any]], data: dict[str, Any], driver: Any,
           known_vars: set[str]) -> list[dict[str, Any]]:
    """The answer's items as steps to run. steps: the skill's, with today's parameter values filled in."""
    out: list[dict[str, Any]] = []
    known = set(known_vars)
    old_texts = [x for s in steps for x in _strings(_clean(s))]

    def changes(items: list[dict[str, str]], where: str) -> dict[str, str]:
        for c in items:
            if not c["old"] or not any(has(c["old"], x) for x in old_texts):
                raise PlanError(f"{where}: {c['old']!r} is not in the old steps")
        return {c["old"]: c["new"] for c in items}

    picked = changes(obj.get("picked", []), "picked")
    for n, it in enumerate(obj.get("run", []), 1):
        if "step" in it:
            seg = validate({"steps": [it["step"]], "done": False}, driver, known)
            out += [{"timeout_ms": int(1000 * WAIT_MIN_S), **s} for s in seg.steps]
            known |= {s["var"] for s in seg.steps if s["action"] == "read"}
            continue
        a, b = it["use"], it.get("to", it["use"])
        if not 1 <= a <= b <= len(steps):
            raise PlanError(f"item {n}: there are no old steps {a} to {b} (1 to {len(steps)})")
        change = {**picked, **changes(it.get("change", []), f"item {n}")}  # one for other steps does nothing here
        for i, s in enumerate(map(_clean, steps[a - 1:b]), a):
            open_ = undecided(_does(s), data, change)
            if open_:
                raise PlanError(f"item {n}: old step {i} contains {open_[0]!r}, picked from last time's data. Add it to "
                                "\"picked\" (the same text if it is still right), or leave the step out")
            s = without_old_data(s, data, change)
            here = {o: n for o, n in change.items() if any(has(o, x) for x in _strings(_does(s)))}
            for key in ("pre", "post"):
                if key in s:
                    s[key] = [c for c in s[key] if not _part_of_old(c, here) or any(has(o, x) for o in here for x in _strings(c))]
            out.append(_swap(s, change))
            if s["action"] == "read":
                known.add(s["var"])
    if len(out) > MAX_RUN:
        raise PlanError(f"{len(out)} steps are too many (at most {MAX_RUN})")
    if not out and not obj.get("done"):
        raise PlanError("nothing to run and not done")
    return out


def ask(planner: Any, driver: Any, skill: dict[str, Any], steps: list[dict[str, Any]], task: str, snapshot: str,
        history: list[str], known_vars: set[str], failure: str | None,
        passed: list[str] | None = None) -> tuple[list[dict[str, Any]], bool, str, str | None]:
    """passed: pages seen this time before the current one. -> (steps to run, done, note, answer). An answer only counts
    when nothing is left to run: otherwise the model has not seen the page it is about."""
    tk = "".join(f"\nOptional target key \"{k}\": {v}" for k, v in driver.TARGET_KEYS.items())
    system = ASK.format(kind=driver.kind or "computer", actions=_block(driver.ACTIONS), target_keys=tk,
                        predicates=_block(driver.PREDICATES)) + getattr(planner, "extra", "")
    acts = [x for s in steps for x in _strings(_does(_clean(s)))]  # a text only checks hold needs no decision
    parts = [f"Task: {task}",
             "Picked from the data last time:\n" + ("\n".join(
                 f"- {t!r}: {d['why']}" for t, d in skill["data"].items() if any(has(t, x) for x in acts))
                 or "(nothing)"),
             "Steps that worked last time:\n" + _listing(steps, look=skill.get("look")),
             "Done this time:\n" + ("\n".join(f"- {h}" for h in history) or "(nothing)")]
    if failure:
        parts.append(failure)
    parts += ["A page passed this time, not shown any more:\n" + p[:MAX_SNAPSHOT_CHARS]
              for p in passed or [] if p != snapshot]
    parts.append("Current UI:\n" + snapshot[:MAX_SNAPSHOT_CHARS])
    messages = [{"role": "user", "content": "\n\n".join(parts)}]
    fmt: dict[str, Any] = {"format": {"type": "json_schema", "schema": _ask_schema(driver)}}
    if planner.effort:
        fmt["effort"] = planner.effort
    for attempt in (0, 1):
        text = planner._call(system, messages, fmt)
        entry = {"prompt": "ask", "prompt_chars": len(messages[0]["content"]), "failure": failure, "reply": text}
        planner.log.append(entry)
        try:
            obj = parse_reply(text)
            todo, done = expand(obj, steps, skill["data"], driver, known_vars), bool(obj.get("done"))
            return todo, done, str(obj.get("note", "")), (obj.get("answer") or None) if done and not todo else None
        except PlanError as e:
            entry["error"] = str(e)
            if attempt:
                raise
            messages = messages + [{"role": "assistant", "content": text},
                                   {"role": "user", "content": f"That answer is invalid: {e}. "
                                                               "Reply with the corrected JSON object only."}]
    raise AssertionError("unreachable")


# ---------------- replay ----------------
def replay(driver: Any, skill: dict[str, Any], params: dict[str, str], planner: Any, *,
           confirm: Confirm | None = None, max_calls: int = 20, budget_usd: float | None = None,
           max_seconds: float | None = None, run_dir: Path | None = None) -> ReplayResult:
    """skill: from prepare(). mode: replayed (0 questions) | asked | takeover | planned; takeover says why."""
    t0 = time.perf_counter()
    r = ReplayResult(total=len(skill["steps"]))
    task = skill["task"].format(**params)
    origin = _origin(getattr(getattr(driver, "page", None), "url", None) or getattr(driver, "url", "") or "")
    values = {**params, "origin": origin}
    steps = [_fill(s, values) for s in skill["steps"]]
    texts = list(skill["data"])
    history: list[str] = []
    failure: str | None = None
    passed: list[str] = []
    asks = fails = 0
    last: dict[str, Any] | None = None  # the last step that ran
    calls0, cost0 = getattr(planner, "calls", 0), getattr(planner, "cost_usd", 0.0)

    def run(todo: list[dict[str, Any]], tag: str) -> Any:
        """Run steps; on a mismatch set failure. Returns the segment result."""
        nonlocal values, failure, last
        res = run_segment(driver, todo, values, confirm)
        values = res.values
        r.trace.extend(res.executed)
        history.extend(tag + _history_line(x) for x in res.executed)
        if res.executed:
            last = res.executed[-1]["step"]
        if not res.ok and res.failure.phase == "confirm":
            r.reason, r.pending_confirm = "needs_confirmation", res.failure.step
        elif not res.ok:
            if res.acted is not None:
                r.trace.append({**res.acted, "post_unmet": res.failure.pending})
            r.waited_s += res.failure.waited_s
            failure = escalate.describe(res.failure, where="A step", planned="Planned after it (not run): ")
        return res

    try:
        changed = [k for k in skill.get("uncovered", []) if params.get(k) != skill["params"].get(k)]
        now = ", ".join(f"{k} ({skill['params'].get(k)!r} last time, {params.get(k)!r} now)" for k in changed)
        r.mode, done = "replayed", False
        if changed and not (skill.get("answer") and set(changed) <= set(skill.get("reads_only", [])) and
                            not any(s.get("side_effect") == "irreversible" for s in skill["steps"])):
            r.takeover = f"parameter {changed}: the steps do not follow it"
            failure = (f"Nothing has run yet. No old step depends on {now}: use only the old steps that are right for the "
                       "new value.")
        else:
            choice = [i + 1 in skill.get("look", []) or
                      any(has(t, x) for t in texts for x in _strings(_does(_clean(s))))
                      for i, s in enumerate(skill["steps"])]
            last_choice = max((i for i, c in enumerate(choice) if c), default=-1)
            same, at, stop = params == skill["params"], 0, False
            for group in _groups(skill["steps"]):
                seg = group[0]["seg"]
                if at <= last_choice and (same or seg in skill["info"]):
                    snap = driver.snapshot()
                    same = same and page_hash(snap, origin) == skill["pages"][seg]
                    if seg in skill["info"]:
                        passed.append(snap)
                cut = next((j for j in range(len(group)) if choice[at + j]), None) if not same else None
                todo = [_clean(s) for s in steps[at:at + len(group)]][:cut]
                if not same:
                    todo = [without_old_data(s, texts) for s in todo]
                res = run(todo, "(as last time) ")
                r.replayed += len(res.executed)
                at += len(group)
                if not res.ok or cut is not None:
                    r.takeover = f"step {r.replayed + 1}: " + (f"{res.failure.phase} failed" if not res.ok else "choice")
                    fails, stop = int(not res.ok), True
                    break
            done = not stop
        while not done and not r.reason and asks < MAX_ASKS and fails < 2:
            if (max_seconds is not None and time.perf_counter() - t0 >= max_seconds) or \
                    planner.calls - calls0 >= max_calls or \
                    (budget_usd is not None and planner.cost_usd - cost0 >= budget_usd):
                break  # run_task below stops with the right reason
            asks, r.mode = asks + 1, "asked"
            snap, tm = driver.snapshot(), time.perf_counter()
            try:
                todo, fin, note, answer = ask(planner, driver, skill, steps, task, snap, history,
                                      {k[len(VAR_PREFIX):] for k in values if k.startswith(VAR_PREFIX)}, failure,
                                      passed)
            except PlanError as e:
                failure = f"The old steps could not be adapted: {e}"
                break
            finally:
                r.model_s += time.perf_counter() - tm
            failure, passed = None, []
            if note:
                history.append(_note_line(note))
            res = run(todo, "")
            fails = 0 if res.ok else fails + 1
            r.escalations += int(not res.ok)
            done = res.ok and fin
            if done and not todo:
                last = {"post": ["seen by the model"]}  # it looked at the page and called the task complete
                if answer and skill.get("answer"):
                    r.ok, r.reason, r.answer = True, "done", _answer(answer, values)
        if done and not r.reason:
            if skill.get("answer"):
                failure = ("The steps in 'Done so far' ran and every check passed. If the current UI completes the "
                           "task, reply done with the answer.")
                if changed:
                    failure += (f" The steps do not depend on {now}: if this page is not enough for the new value, go on.")
            elif last is not None and not last.get("post"):
                failure = ("The steps in 'Done so far' ran, but nothing checked the last one. If the current UI "
                           "shows the task is complete, reply done; otherwise plan the rest of the task.")
                r.takeover = (r.takeover + "; " if r.takeover else "") + "end check"
            else:
                r.ok, r.reason = True, "done"
        elif not r.reason:
            r.mode = "takeover"
        if not r.reason:
            left = None if max_seconds is None else max(0.0, max_seconds - (time.perf_counter() - t0))
            sub = run_task(driver, task, planner, confirm=confirm,
                           max_calls=max(0, max_calls - (getattr(planner, "calls", 0) - calls0)),
                           budget_usd=None if budget_usd is None else budget_usd - (planner.cost_usd - cost0),
                           max_seconds=left, history=history, failure=failure,
                           values={k: v for k, v in values.items() if k.startswith(VAR_PREFIX)})
            r.ok, r.reason, r.answer, r.error = sub.ok, sub.reason, sub.answer, sub.error
            r.model_s += sub.model_s
            r.escalations += sub.escalations
            r.segments, r.pending_confirm = sub.segments, sub.pending_confirm
            r.trace += sub.trace
            values.update(sub.values)
    finally:  # also when a call crashed (API error): what ran and was spent stays on record
        r.model_calls = getattr(planner, "calls", 0) - calls0
        r.cost_usd = getattr(planner, "cost_usd", 0.0) - cost0
        r.values, r.model_s, r.elapsed_s = values, round(r.model_s, 3), round(time.perf_counter() - t0, 3)
        if run_dir is not None:
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "replay.json").write_text(json.dumps(asdict(r), indent=2, ensure_ascii=False), encoding="utf-8")
            if getattr(planner, "log", None):
                (run_dir / "planner.json").write_text(json.dumps(planner.log, indent=2, ensure_ascii=False),
                                                      encoding="utf-8")
    return r
