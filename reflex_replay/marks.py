"""Steps that cannot be undone: found once when a skill is learned, asked about before they run
(docs/DESIGN_SKILL_REPLAY.md §17, D90-D93).

  find()     one model call on the finished steps, plus a short word list (certain()); both count.
             Also says whether learning may do the task many times if only the workdir is put back.
             A failed call -> ok=False: the skill stays unmarked and is asked about as a whole.
  put()      writes the marks into a compiled skill: side_effect "irreversible", "marked": true
  allowed()  the one place that turns confirm= into yes / no, for skill steps and for Claude's repairs

What counts (D90): sending, submitting, paying, publishing, deleting, overwriting another existing file.
Saving the file the task is about does not.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

Confirm = str | Callable[[dict[str, Any]], bool]  # "ask" (console) | "auto" (yes) | "no" | a function
TEXT_ACTIONS = {"set_value", "type_text", "read", "keypad"}

# Only labels that mean one thing. "Replace" or "OK" is Claude's call ("Replace all" edits text).
_GONE = re.compile(r"(send(?! to\b)|submit|pay|buy|purchase|place (your |the )?order|publish|post|uninstall|"
                   r"empty recycle bin)\b|发送(?!到)|提交|付款|支付|购买|发布|发表|卸载|清空回收站", re.IGNORECASE)
_DELETE = re.compile(r"(permanently )?delete\b|(永久)?删除(?!线)", re.IGNORECASE)
# The question Windows asks before it overwrites or deletes: anything but a way out goes ahead
_WARNING = re.compile(r"confirm save as|replace or skip files|delete (file|folder|multiple items)|"
                      r"确认另存为|替换或跳过文件|删除文件夹?|删除多个项目", re.IGNORECASE)
_WAY_OUT = re.compile(r"(no|cancel|close|skip|compare|more details|fewer details)\b|否|取消|关闭|跳过|比较|详细信息|简略信息", re.IGNORECASE)

PROMPT = """A Windows task was done once and recorded as steps. The steps will be replayed later, with other values
and without anyone watching. Find the steps that need the user's OK first because they cannot be undone.

These need an OK:
- sending or posting something to other people (email, chat, comment), including a key that sends it
- submitting a form, ordering, paying, booking, publishing
- deleting something, also into the Recycle Bin, emptying the Recycle Bin, uninstalling
- answering yes to overwrite or replace another existing file
- throwing away work the user had before the task
Mark the step that makes it happen. If a question has to be answered first ("Delete?" - "Yes"), mark the answer.

These do not need one:
- opening, searching, selecting, typing, copying, renaming, moving, undoable edits inside a document
- saving the file the task is about, or saving to a new file. If a file is in the way, Windows asks, and that is a step
  of its own
- keeping a draft

Then decide about "repeat". To clean up the recording, the whole task would be done dozens of times with the same values.
Before each time, {reset}. Nothing else is put back. repeat_ok is false if doing it dozens of times would reach other
people, cost money, change an account or a website, or lose something that is not put back. Opening apps and reading pages
is fine.

Task: {task}
Values this time: {params}
Steps:
{steps}"""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["needs_ok", "repeat_why", "repeat_ok"],
    "properties": {
        "needs_ok": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["why", "step"],
            "properties": {"why": {"type": "string"}, "step": {"type": "integer"}}}},
        "repeat_why": {"type": "string"}, "repeat_ok": {"type": "boolean"}}}


@dataclass
class Marks:
    ok: bool = False                                     # the model was asked and answered
    steps: dict[int, str] = field(default_factory=dict)  # index (from 0) -> why
    repeat_ok: bool = False
    repeat_why: str = ""
    cost_usd: float = 0.0


def _where(step: dict[str, Any]) -> tuple[str, str, str]:
    t = step.get("target") or {}
    return (t.get("label") or "", t.get("window_title") or step.get("window_title") or "",
            (t.get("window_app") or step.get("window_app") or "").lower())


def certain(step: dict[str, Any]) -> str | None:
    """Why this step surely cannot be undone, from its words alone; None = not sure."""
    label, title, app = _where(step)
    if step["action"] == "click":
        if _WARNING.match(title) and not _WAY_OUT.match(label):
            return f"goes ahead in {title!r}"
        if _GONE.match(label) or _DELETE.match(label):
            return label
    if step["action"] == "key":
        k = str(step.get("value", "")).lower()
        if _WARNING.match(title) and k in ("return", "enter", "space", "y", "alt+y"):
            return f"goes ahead in {title!r}"
        if app == "explorer.exe" and k in ("delete", "shift+delete", "ctrl+d"):
            return "deletes the selected files"
        if app in ("outlook.exe", "olk.exe") and k in ("ctrl+return", "ctrl+enter", "alt+s"):
            return "sends the email"
    return None


def _gone_for_good(step: dict[str, Any]) -> bool:
    """A certain() step that putting the workdir back does not undo (a deleted file may be in the workdir)."""
    label, _, app = _where(step)
    return bool(step["action"] == "click" and _GONE.match(label)
                or step["action"] == "key" and app in ("outlook.exe", "olk.exe") and certain(step))


def describe(steps: list[dict[str, Any]]) -> str:
    out = []
    for i, s in enumerate(steps, 1):
        t = s.get("target") or {}
        label, title, app = _where(s)
        line = f"{i}. {s['action']}" + (f" {t.get('role', '')} {label!r}" if t else "")
        if s.get("value") not in (None, ""):
            line += f" value {s['value']!r}"
        if s.get("args"):
            line += f" {s['args']!r}"
        if s["action"] == "click" and (s.get("button", "left") != "left" or s.get("count", 1) > 1):
            line += f" ({s.get('button', 'left')} x{s.get('count', 1)})"
        out.append(line + (f"   [window {title!r}, {app}]" if title or app else ""))
    return "\n".join(out) or "(the steps could not be read: judge the task)"


def find(client: Any, model: str, task: str, params: dict[str, str], steps: list[dict[str, Any]],
         workdir: Any = None, setup: bool = False) -> Marks:
    """One model call. Never raises: a failed call gives ok=False, repeat_ok=False and the certain() steps."""
    from .pricing import cost_usd

    m = Marks(steps={i: why for i, s in enumerate(steps) if (why := certain(s))})
    reset = " and ".join([f"the files in the folder {workdir} are put back"] * bool(workdir)
                         + ["a script of the user puts back what it knows on this PC"] * bool(setup)) or "nothing is put back"
    msg = PROMPT.format(reset=reset, task=task, params=json.dumps(params, ensure_ascii=False), steps=describe(steps))
    try:
        r = client.messages.create(model=model, max_tokens=8000, messages=[{"role": "user", "content": msg}],
                                   output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}})
        usage = r.usage.model_dump() if hasattr(r.usage, "model_dump") else dict(r.usage)
        m.cost_usd = cost_usd(model, {k: v or 0 for k, v in usage.items() if isinstance(v, (int, type(None)))})
        got = json.loads("".join(b.text for b in r.content if getattr(b, "type", "") == "text"))
        for x in got["needs_ok"]:
            if not 1 <= x["step"] <= max(len(steps), 1):
                raise ValueError(f"no step {x['step']}")
            if steps:
                m.steps[x["step"] - 1] = x["why"]
        m.repeat_ok, m.repeat_why = bool(got["repeat_ok"]), str(got["repeat_why"])
    except Exception as e:  # noqa: BLE001 - whatever went wrong, the skill stays unmarked (D91)
        m.repeat_ok, m.repeat_why = False, f"could not be checked ({type(e).__name__}: {str(e)[:200]})"
        return m
    m.ok = True
    if any(_gone_for_good(s) for s in steps):
        m.repeat_ok, m.repeat_why = False, m.repeat_why if not m.repeat_ok else "it has a step that cannot be undone"
    return m


def put(skill: dict[str, Any], source: list[dict[str, Any]], m: Marks) -> dict[str, Any]:
    """Write the marks found on `source` (the uncleaned steps) into skill, matched by recorded action (src_seq)."""
    want = {(q, source[i]["action"]) for i in m.steps for q in source[i]["src_seq"]}
    hit: set[int] = set()
    for s in skill["steps"]:
        mine = {q for q in s["src_seq"] if (q, s["action"]) in want}
        if mine or certain(s):
            s["side_effect"] = "irreversible"
            hit |= mine
    for s in skill["steps"]:  # compiled into another kind of step after a drop: mark all of that action
        if {q for q, _ in want} - hit & set(s["src_seq"]):
            s["side_effect"] = "irreversible"
    if m.ok:
        skill["marked"] = True
    return skill


def allowed(confirm: Confirm, step: dict[str, Any], why: str) -> bool:
    """May this step run? A function gets the step with its reason ("why")."""
    if confirm == "auto":
        return True
    if callable(confirm):
        return bool(confirm({**step, "why": why}))
    if confirm == "ask":
        try:
            return input(f"  {why}. Run? [y/N] ").strip().lower() == "y"
        except EOFError:  # no console
            return False
    if confirm == "no":
        return False
    raise ValueError(f"confirm must be 'ask', 'auto', 'no' or a function, not {confirm!r}")


def says(step: dict[str, Any]) -> str:
    """One step in words, for a question or a refusal."""
    label, title, _ = _where(step)
    what = f"{step['action']} {label or step.get('value') or ''!s}".strip()
    return f"{what!r}" + (f" in {title!r}" if title else "") + " cannot be undone"
