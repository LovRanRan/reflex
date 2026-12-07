"""Mismatch fallback: hand one failed replay step to Claude, then turn its fix into skill steps.

Design: docs/DESIGN_SKILL_REPLAY.md §7 (D22-D28).
  - Single step first (D22): Claude gets the failure + goal checks; success = goal checks pass.
    Second fallback in one replay, or > STEP_TURNS turns -> takeover of the rest of the task.
  - Claude sees a numbered UIA element list + one screenshot and acts on element numbers (D23),
    so every action already carries a UIA target that can be written back into the skill.
  - Two kinds of repair (D24, D27):
      rebind(#id)  "the element the skill expects is now #id" -> every reference is swapped
      actions      click / set_value / key / type_text -> inserted after step k (post failed:
                   step k already ran) or replacing step k (find / pre / act failed)
  - Budget (D25): 5 turns per step, 20 for takeover. Takeover results are never written back.

The pure helpers (unsub, rebind_steps, steps_from_actions) have no Windows / API dependency and
are unit-tested in tests/test_fallback.py.
"""

from __future__ import annotations

import base64
import copy
import io
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import marks
from .pricing import cost_usd
from .replay import StepFailed, substitute

STEP_TURNS = 5        # D25
TAKEOVER_TURNS = 20   # D25
FALLBACK_PHASES = {"find", "pre", "act", "post"}  # D7 §7.1: params / confirm / crash stop for good
MAX_ELEMENTS = 120    # per window, keeps the prompt small (Explorer has hundreds)
INSERT_TIMEOUT_MS = 5000

SYSTEM = """You repair one step of a recorded Windows UI automation ("skill") that failed during replay.
You get: the failed step, why it failed, the checks that must pass, a numbered list of UI elements
(UI Automation) of the relevant windows, and a screenshot.

Rules:
- Only make the GOAL checks pass. Do not do later steps of the task unless told to take over.
- Act on element numbers (#id). Prefer click / set_value on elements; use key / type_text only
  for keyboard-only input. Batch several actions per turn only when the outcome is predictable.
- If the element the skill expects still exists but under a different name/label, call rebind(id)
  with the element it should be - do not click anything for that.
- Every action must declare side_effect: none (opens/focuses), reversible (typing, renaming, saving the
  file the task is about), irreversible (sends, submits, pays, publishes, deletes, or says yes to
  overwriting another existing file). The user decides about irreversible ones: never avoid the question
  by a detour.
- After your actions the checks are evaluated automatically; you will see the new state.
- If the goal is impossible or unsafe, call give_up(reason)."""

_SE = {"type": "string", "enum": ["none", "reversible", "irreversible"]}
TOOLS = [
    {"name": "click", "description": "Click an element by number.",
     "input_schema": {"type": "object", "properties": {
         "id": {"type": "integer"}, "button": {"type": "string", "enum": ["left", "right"]},
         "count": {"type": "integer", "minimum": 1, "maximum": 2}, "side_effect": _SE},
         "required": ["id", "side_effect"]}},
    {"name": "set_value", "description": "Replace the text of an editable element.",
     "input_schema": {"type": "object", "properties": {
         "id": {"type": "integer"}, "text": {"type": "string"}, "side_effect": _SE},
         "required": ["id", "text", "side_effect"]}},
    {"name": "key", "description": "Press a key or combo (e.g. 'Return', 'ctrl+s') in the front window of the app.",
     "input_schema": {"type": "object", "properties": {
         "combo": {"type": "string"}, "side_effect": _SE}, "required": ["combo", "side_effect"]}},
    {"name": "type_text", "description": "Paste text into whatever has keyboard focus in the front window.",
     "input_schema": {"type": "object", "properties": {
         "text": {"type": "string"}, "side_effect": _SE}, "required": ["text", "side_effect"]}},
    {"name": "rebind", "description": "Declare that the MISSING element the skill expects is element #id (renamed/moved).",
     "input_schema": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}},
    {"name": "done", "description": "Say you believe the goal is reached.",
     "input_schema": {"type": "object", "properties": {"note": {"type": "string"}}}},
    {"name": "give_up", "description": "Stop: the goal cannot be reached safely.",
     "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}},
]


# ---------------- pure helpers (tested) ----------------
def unsub(obj: Any, params: dict[str, str]) -> Any:
    """Inverse of replay.substitute: concrete param values -> {name}, longest value first.
    Values shorter than 3 chars are skipped (too likely to hit unrelated text)."""
    order = sorted(((k, v) for k, v in params.items() if v and len(v) >= 3), key=lambda kv: -len(kv[1]))
    if isinstance(obj, str):
        for k, v in order:
            obj = obj.replace(v, "{" + k + "}")
        return obj
    if isinstance(obj, list):
        return [unsub(x, params) for x in obj]
    if isinstance(obj, dict):
        return {k: unsub(v, params) for k, v in obj.items()}
    return obj


def _is_target(d: Any) -> bool:
    return isinstance(d, dict) and "role" in d and "label" in d and "window_app" in d


def rebind_steps(steps: list[dict[str, Any]], old_sub: dict[str, Any], new_raw: dict[str, Any],
                 params: dict[str, str]) -> tuple[list[dict[str, Any]], int]:
    """Replace every target dict whose substituted form equals old_sub with new_raw (D27).
    Returns (new steps, number of replacements)."""
    n = 0

    def walk(x: Any) -> Any:
        nonlocal n
        if _is_target(x) and substitute(x, params) == old_sub:
            n += 1
            return copy.deepcopy(new_raw)
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x

    return walk(copy.deepcopy(steps)), n


def steps_from_actions(actions: list[dict[str, Any]], final_post: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Claude's actions (raw, params already unsubstituted) -> skill steps with chained checks:
    pre = exists(own target); post(i) = exists(target of i+1); last post = the failed step's post."""
    out = []
    for i, a in enumerate(actions):
        s = {k: v for k, v in a.items() if k in ("action", "target", "value", "button", "count",
                                                  "window_app", "window_title")}
        s["pre"] = [{"exists": "@target"}] if s.get("target") else []
        nxt = actions[i + 1] if i + 1 < len(actions) else None
        s["post"] = ([{"exists": nxt["target"]}] if nxt and nxt.get("target") else []) if nxt \
            else copy.deepcopy(final_post)
        s["timeout_ms"] = INSERT_TIMEOUT_MS
        s["side_effect"] = a.get("side_effect", "none")
        s["src"] = "fallback"
        out.append(s)
    return out


def _titles(steps: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()

    def walk(x: Any) -> None:
        if isinstance(x, dict):
            if x.get("window_title"):
                out.add(x["window_title"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(steps)
    return out


def apply_repair(steps: list[dict[str, Any]], k: int, phase: str, actions: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Write action repairs into the (raw) step list. Returns (steps, index to continue from).
    post failed -> step k already ran: insert after it, k's post moves to the last new step.
    find/pre/act failed -> step k never ran: the new steps replace it.
    D44: inserted steps acting in a window the skill never knew (a 'replace?' dialog) are OPTIONAL -
    the dialog may not come next time - and step k's post accepts either outcome (any_of)."""
    steps = copy.deepcopy(steps)
    if not actions:
        return steps, k + 1
    old = steps[k]
    old_post = old.get("post", [])
    new = steps_from_actions(actions, old_post)
    if phase == "post":
        first = new[0]
        known = _titles(steps)
        for st in new:
            if st.get("target") and st["target"].get("window_title") not in known:
                st["optional"] = True
        chain = [{"exists": first["target"]}] if first.get("target") else []
        old["post"] = [{"any_of": [chain, old_post]}] if first.get("optional") and old_post else chain
        steps[k + 1:k + 1] = new
    else:
        steps[k:k + 1] = new
    return steps, k + len(new) + (1 if phase == "post" else 0)


# ---------------- result ----------------
@dataclass
class FallbackResult:
    ok: bool = False
    takeover: bool = False
    reason: str = ""
    needs_ok: str = ""  # an action that cannot be undone was not allowed (D93)
    step: int = -1
    phase: str = ""
    rebinds: list[dict[str, Any]] = field(default_factory=list)   # [{"old": sub, "new": raw}]
    actions: list[dict[str, Any]] = field(default_factory=list)   # raw step-like dicts
    transient: int = 0  # D45: actions in windows of other apps (popups): done, never written back
    turns: int = 0
    model_calls: int = 0
    cost_usd: float = 0.0
    elapsed_s: float = 0.0

    @property
    def kind(self) -> str:
        if self.takeover:
            return "takeover"
        return "+".join(k for k, v in (("rebind", self.rebinds), ("actions", self.actions),
                                         ("dismiss", self.transient)) if v) or "none"

    def summary(self) -> dict[str, Any]:
        return {"step": self.step, "phase": self.phase, "ok": self.ok, "kind": self.kind,
                "reason": self.reason, "turns": self.turns, "model_calls": self.model_calls,
                "cost_usd": round(self.cost_usd, 5), "elapsed_s": round(self.elapsed_s, 2)}


# ---------------- the agent ----------------
class Fallback:
    def __init__(self, client: Any, model: str = "claude-sonnet-5-5", confirm: Any = "auto",
                 step_turns: int = STEP_TURNS, takeover_turns: int = TAKEOVER_TURNS,
                 max_cost_usd: float | None = None) -> None:
        self.client, self.model, self.confirm = client, model, confirm
        self.step_turns, self.takeover_turns = step_turns, takeover_turns
        self.max_cost_usd, self.spent = max_cost_usd, 0.0  # D84: across all repairs of one replay

    # ---- UI state for the prompt ----
    def _state(self, rp: Any, app: str | None) -> tuple[list[dict[str, Any]], dict[int, tuple[Any, Any, dict]]]:
        """Numbered element list of the app's windows (front first, max 3) + any other front window."""
        wins = rp._app_windows(app) if app else []
        mine = {w.window_id for w in wins}
        others = [w for w in rp._app_windows(None) if w.window_id not in mine]
        if others:
            wins = wins[:3] + others[:1]
        else:
            wins = wins[:3]
        lines, ids, n = [], {}, 0
        for w in wins:
            els = rp._snapshot(w)
            by_idx = {e.element_index: e for e in els}
            lines.append(f"Window '{w.title}' ({w.app_name})")
            shown = 0
            for e in els:
                if not (e.label or e.value):
                    continue
                fr = getattr(e, "frame", None)
                if fr is not None and (fr.w <= 0 or fr.h <= 0):
                    continue
                if shown >= MAX_ELEMENTS:
                    lines.append(f"  ... {len(els) - shown} more not shown")
                    break
                n += 1
                shown += 1
                ids[n] = (w, e, by_idx)
                val = f" value={(e.value or '')[:60]!r}" if e.value else ""
                dis = " [disabled]" if getattr(e, "enabled", True) is False else ""
                lines.append(f"  #{n} {e.role} {e.label!r}{val}{dis}")
        return [{"type": "text", "text": "\n".join(lines) or "(no windows found)"}], ids

    @staticmethod
    def _shot() -> dict[str, Any] | None:
        try:
            import mss
            from PIL import Image

            with mss.mss() as sct:
                raw = sct.grab(sct.monitors[1])
            img = Image.frombytes("RGB", raw.size, raw.rgb)
            if img.width > 1280:
                img = img.resize((1280, int(img.height * 1280 / img.width)))
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                "data": base64.b64encode(buf.getvalue()).decode()}}
        except Exception:
            return None

    @staticmethod
    def _target_of(rp: Any, w: Any, e: Any, by_idx: dict) -> dict[str, Any]:
        path = rp._path_of(e, by_idx, 3)
        return {"role": e.role, "label": e.label,
                "path": [{"role": r, "label": lbl} for r, lbl in path],
                "window_app": w.app_name, "window_title": w.title}

    # ---- checks ----
    @staticmethod
    def _missing(rp: Any, checks: list[dict[str, Any]], tgt: dict | None) -> dict[str, Any] | None:
        """First target referenced by a failing exists / value check (what rebind would replace)."""
        for c in checks:
            (kind, arg), = c.items()
            t = None
            if kind == "exists":
                t = tgt if arg == "@target" else arg
            elif kind in ("value_equals", "value_contains"):
                t = tgt if arg[0] == "@target" else arg[0]
            if _is_target(t):
                try:
                    if rp.find(t) is None:
                        return t
                except StepFailed:
                    return t
        return None

    @staticmethod
    def _met(rp: Any, checks: list[dict[str, Any]], tgt: dict | None, wait_s: float) -> bool:
        try:
            rp.wait_for(checks, tgt, wait_s, "fallback")
            return True
        except StepFailed:
            return False

    # ---- main ----
    def handle(self, rp: Any, raw_steps: list[dict[str, Any]], k: int, s: dict[str, Any],
               err: StepFailed, params: dict[str, str], run_dir: Path, takeover: bool = False) -> FallbackResult:
        """Repair step k (substituted step s) after err. takeover=True: finish the whole task."""
        res = FallbackResult(step=k, phase=err.phase)
        t0 = time.perf_counter()
        log = (run_dir / f"fallback_{k:02d}.jsonl").open("a", encoding="utf-8")
        tgt = copy.deepcopy(s.get("target"))
        app = (tgt or {}).get("window_app") or s.get("window_app") or _first_app(raw_steps)
        final_checks = substitute(raw_steps[-1].get("post", []), params)
        nxt = substitute(raw_steps[k + 1], params) if k + 1 < len(raw_steps) else None

        def goal() -> tuple[list[dict[str, Any]], dict | None]:
            if res.takeover:
                return final_checks, None
            if (res.rebinds or res.transient) and err.phase in ("find", "pre"):
                return s.get("pre", []) or [{"exists": "@target"}], tgt   # step k will be retried
            if s.get("post"):
                return s["post"], tgt
            if nxt and nxt.get("pre"):
                return nxt["pre"], nxt.get("target")
            return [], tgt

        def intro() -> str:
            g, gt = goal()
            miss = self._missing(rp, g, gt) if not res.takeover else None
            later = [f"  {i}. {st['action']} {(st.get('target') or {}).get('label') or st.get('value', '')}"
                     for i, st in enumerate(substitute(raw_steps, params)) if i > k]
            txt = (f"FAILED STEP {k}: {json.dumps({kk: s.get(kk) for kk in ('action', 'target', 'value') if s.get(kk) is not None}, ensure_ascii=False)}\n"
                   f"Failure ({err.phase}): {err.detail}\n"
                   f"GOAL checks (all must pass): {json.dumps(g, ensure_ascii=False)}\n"
                   + (f"Missing element (rebind candidate): {json.dumps(miss, ensure_ascii=False)}\n" if miss else "")
                   + ("Later steps (for context only - do NOT do them):\n" + "\n".join(later) if later and not res.takeover else ""))
            if res.takeover:
                txt += ("TAKE OVER: finish the rest of the task yourself. Remaining steps as recorded:\n"
                        + "\n".join(later or ["  (none)"]) + "\nFinal checks: " + json.dumps(final_checks, ensure_ascii=False))
            return txt

        res.takeover = takeover
        skill_apps = {(st.get("target") or {}).get("window_app") or st.get("window_app") for st in raw_steps}
        res.skill_apps = {a.lower() for a in skill_apps if a}
        budget = self.takeover_turns if takeover else self.step_turns
        state, ids = self._state(rp, app)
        shot = self._shot()
        messages: list[dict[str, Any]] = [{"role": "user", "content": [{"type": "text", "text": intro()}, *state,
                                                                       *([shot] if shot else [])]}]
        try:
            while True:
                if res.turns >= budget:
                    if not res.takeover:          # D22: escalate once
                        res.takeover, budget = True, res.turns + self.takeover_turns
                        messages[-1]["content"].append({"type": "text", "text": "Step budget used up.\n" + intro()})
                    else:
                        res.reason = "turn budget exhausted"
                        return res
                if self.max_cost_usd is not None and self.spent >= self.max_cost_usd:
                    res.reason = f"cost budget exhausted (${self.spent:.3f} of ${self.max_cost_usd:.2f})"
                    return res
                res.turns += 1
                for m in messages[:-1]:  # only the latest screenshot stays (prompt size)
                    if isinstance(m["content"], list):
                        m["content"] = [b if b.get("type") != "image" else {"type": "text", "text": "[old screenshot]"}
                                        for b in m["content"]]
                tm = time.perf_counter()
                resp = self.client.messages.create(model=self.model, max_tokens=1024, system=SYSTEM,
                                                   tools=TOOLS, messages=messages)
                res.model_calls += 1
                u = {kk: int(getattr(resp.usage, kk, 0) or 0) for kk in
                     ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
                c = cost_usd(self.model, u)
                res.cost_usd += c
                self.spent += c
                content = [b if isinstance(b, dict) else b.model_dump(exclude_none=True) for b in resp.content]
                messages.append({"role": "assistant", "content": content})
                calls = [b for b in content if b.get("type") == "tool_use"]
                turn_log: dict[str, Any] = {"turn": res.turns, "model_s": round(time.perf_counter() - tm, 2),
                                            "cost": round(res.cost_usd, 5), "takeover": res.takeover, "calls": []}
                results, stop = [], False
                for b in calls:
                    out = "skipped (stopped earlier in this turn)" if stop else self._do(rp, b, ids, app, s, tgt, res, params)
                    if out.startswith("GIVE_UP"):
                        res.reason = out
                        stop = True
                    elif out.startswith("ERROR"):
                        stop = True  # later actions assumed this one worked
                    turn_log["calls"].append({"name": b["name"], "input": b.get("input"), "out": out})
                    results.append({"type": "tool_result", "tool_use_id": b["id"], "content": out})
                    if res.rebinds and res.rebinds[-1].get("_fresh"):
                        res.rebinds[-1].pop("_fresh")
                        tgt = substitute(res.rebinds[-1]["new"], params) if tgt == res.rebinds[-1]["old"] else tgt
                        s = _swap(s, res.rebinds[-1]["old"], substitute(res.rebinds[-1]["new"], params))
                g, gt = goal()
                met = bool(g) and self._met(rp, g, gt, 3.0)
                done_said = any(b["name"] == "done" for b in calls)
                if not g and done_said:
                    met = True  # nothing checkable: accept Claude's word
                turn_log["goal_met"] = met
                log.write(json.dumps(turn_log, ensure_ascii=False) + "\n")
                log.flush()
                if met:
                    res.ok = True
                    return res
                if res.reason.startswith("GIVE_UP"):
                    return res
                if not calls:
                    results = []
                state, ids = self._state(rp, app)
                shot = self._shot()
                note = "Goal checks still NOT met." + (" (You said done, but they fail.)" if done_said else "")
                user = [*results, {"type": "text", "text": note}, *state, *([shot] if shot else [])]
                messages.append({"role": "user", "content": user})
        except Exception as e:  # API / driver errors: fail this fallback, replay reports it
            res.reason = f"{type(e).__name__}: {e}"
            return res
        finally:
            res.elapsed_s = time.perf_counter() - t0
            log.close()

    def _allowed(self, step: dict[str, Any], res: FallbackResult) -> bool:
        why = "to repair the replay: " + marks.says(step)
        ok = marks.allowed(self.confirm, step, why)
        if not ok:
            res.needs_ok = why
        return ok

    def _do(self, rp: Any, b: dict[str, Any], ids: dict, app: str | None, s: dict, tgt: dict | None,
            res: FallbackResult, params: dict[str, str]) -> str:
        name, a = b["name"], b.get("input") or {}
        if name == "done":
            return "noted"
        if name == "give_up":
            return f"GIVE_UP: {a.get('reason', '')}"
        if name in ("click", "set_value", "rebind"):
            if a.get("id") not in ids:
                return f"ERROR: no element #{a.get('id')} in the current list"
            w, e, by_idx = ids[a["id"]]
            t = self._target_of(rp, w, e, by_idx)
            try:
                if rp.find(t) is None:
                    return "ERROR: element no longer found"
            except StepFailed as ex:
                return f"ERROR: element #{a['id']} is not unique ({ex.detail}); pick a more specific one"
            if name == "rebind":
                if res.phase in ("find", "pre", "act"):   # the step's own target is gone
                    old = tgt if err_target_missing(rp, tgt) else self._missing(rp, s.get("pre", []), tgt)
                else:                                       # something the post waits for is gone
                    old = self._missing(rp, s.get("post", []), tgt)
                if old is None:
                    return "ERROR: nothing is missing, rebind not applicable"
                if marks.certain({"action": "click", "target": t}) and not marks.certain({"action": "click", "target": old}) \
                        and not self._allowed({"action": "click", "target": t}, res):
                    return f"GIVE_UP: {res.needs_ok}"
                res.rebinds.append({"old": old, "new": unsub(t, params), "_fresh": True})
                return f"rebound {old.get('role')} {old.get('label')!r} -> {t['role']} {t['label']!r}"
            step = {"action": name, "target": t, "window_app": t["window_app"]}
            if name == "click":
                step.update(button=a.get("button", "left"), count=a.get("count", 1))
            else:
                step["value"] = a["text"]
        elif name in ("key", "type_text"):
            wins = rp._app_windows(app) if app else rp._app_windows(None)
            step = {"action": name, "value": a.get("combo") if name == "key" else a["text"],
                    "window_app": app or (wins[0].app_name if wins else None),
                    "window_title": wins[0].title if wins else None}
        else:
            return f"ERROR: unknown tool {name}"
        step["side_effect"] = "irreversible" if marks.certain(step) else a.get("side_effect", "none")
        if step["side_effect"] == "irreversible" and not self._allowed(step, res):
            return f"GIVE_UP: {res.needs_ok}"
        try:
            rp.act(step)
        except StepFailed as ex:
            return f"ERROR: {ex.detail}"
        app_of = ((step.get("target") or {}).get("window_app") or step.get("window_app") or "").lower()
        if app_of and app_of not in getattr(res, "skill_apps", {app_of}):
            res.transient += 1  # D45: an unrelated popup - close it, never make it part of the skill
            return "ok (window of another app: done, not written into the skill)"
        if not res.takeover:
            res.actions.append(unsub(step, params))
        return "ok"


def _first_app(steps: list[dict[str, Any]]) -> str | None:
    for st in steps:
        app = (st.get("target") or {}).get("window_app") or st.get("window_app")
        if app:
            return app
    return None


def err_target_missing(rp: Any, tgt: dict | None) -> bool:
    if not tgt:
        return False
    try:
        return rp.find(tgt) is None
    except StepFailed:
        return True


def _swap(x: Any, old: dict[str, Any], new: dict[str, Any]) -> Any:
    if x == old:
        return copy.deepcopy(new)
    if isinstance(x, dict):
        return {k: _swap(v, old, new) for k, v in x.items()}
    if isinstance(x, list):
        return [_swap(v, old, new) for v in x]
    return x
