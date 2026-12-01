"""Runtime values read off the screen (DESIGN §10, D37). Pure functions, no Windows dependency.

A recorded run may type a value it saw on screen (T3: the Calculator shows 4,053, the agent types
4053 into Notepad). Replayed as a literal, the skill would type 4053 whatever it computed. So:
  - candidates(): typed values that are still plain numbers after param substitution
  - scan() / spec(): at compile time (one partial replay), find the element showing that number
  - insert(): put a `read` step before the step that types it; later steps use {$var}
  - extract(): at replay time, read the number back out of the element's label / value
Numbers only (resume version); thousands separators are accepted and removed.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Callable, Iterable

SEP = ",'   "            # thousands separators accepted between digits
NUM = re.compile(r"^-?\d+(\.\d+)?$")
PATH_KEEP = 4                       # same as the compiler
VAR_PREFIX = "$"                    # {$result}: a runtime variable, never a caller param


# ---------------- matching ----------------
def is_candidate(value: Any) -> bool:
    return isinstance(value, str) and bool(NUM.match(value)) and "{" not in value


def _pattern(literal: str) -> re.Pattern[str]:
    parts = []
    for i, ch in enumerate(literal):
        parts.append(re.escape(ch))
        if ch.isdigit() and i + 1 < len(literal) and literal[i + 1].isdigit():
            parts.append(f"[{re.escape(SEP)}]?")
    return re.compile("".join(parts))


def locate_all(literal: str, text: str | None) -> list[tuple[str, str]]:
    """Every (prefix, suffix) where literal occurs in text as a whole number
    (not part of a longer number such as 14053 or 4,053,1)."""
    if not text:
        return []
    out = []
    for m in _pattern(literal).finditer(text):
        before, after = text[: m.start()], text[m.end():]
        if re.search(rf"\d[{re.escape(SEP)}.]?$", before):
            continue  # a digit right before (maybe across one separator) -> longer number
        if re.match(rf"[{re.escape(SEP)}.]?\d", after):
            continue
        out.append((before, after))
    return out


def extract(text: str | None, prefix: str, suffix: str) -> str | None:
    """The number between prefix and suffix, separators removed; None if it is not a number."""
    if text is None or len(text) < len(prefix) + len(suffix):
        return None
    if not text.startswith(prefix) or not text.endswith(suffix):
        return None
    mid = text[len(prefix): len(text) - len(suffix)].strip()
    for c in SEP:
        mid = mid.replace(c, "")
    return mid if NUM.match(mid) else None


def glob_match(text: str | None, pattern: str) -> bool:
    """'*' = any run of characters; nothing else is special (labels may contain [ ] ?)."""
    rx = ".*".join(re.escape(p) for p in pattern.split("*"))
    return re.fullmatch(rx, text or "", re.S) is not None


# ---------------- compile time ----------------
def candidates(steps: list[dict[str, Any]]) -> list[tuple[int, str]]:
    """(step index, literal) for typed values that are plain numbers (no {param} in them)."""
    return [(k, s["value"]) for k, s in enumerate(steps)
            if s["action"] in ("set_value", "type_text") and is_candidate(s.get("value"))]


def scan(snapshots: Iterable[tuple[Any, list[Any]]], literal: str,
         excluded: Callable[[Any, Any], bool]) -> list[dict[str, Any]]:
    """snapshots: (window, elements) pairs. One match per element: label first, then value."""
    out = []
    for w, els in snapshots:
        for e in els:
            if excluded(w, e):
                continue
            for field in ("label", "value"):
                hits = locate_all(literal, getattr(e, field, None))
                if len(hits) == 1:
                    out.append({"window": w, "element": e, "elements": els, "field": field,
                                "prefix": hits[0][0], "suffix": hits[0][1]})
                    break
    return out


def dedupe(matches: list[dict[str, Any]], prefer_titles: Iterable[str] = ()) -> list[dict[str, Any]]:
    """One host process can show the same element under several windows (UWP apps all live in
    ApplicationFrameHost.exe: the Settings window '设置' also listed Calculator's display). Same app +
    role + field + text = one element; keep the copy in a window title the skill recorded."""
    prefer = set(prefer_titles)
    groups: dict[tuple, list[dict[str, Any]]] = {}
    for m in matches:
        e = m["element"]
        key = ((getattr(m["window"], "app_name", "") or "").lower(), e.role, m["field"], getattr(e, m["field"], None))
        groups.setdefault(key, []).append(m)
    return [next((m for m in g if getattr(m["window"], "title", None) in prefer), g[0]) for g in groups.values()]


def spec(literal: str, var: str, m: dict[str, Any], path: list[tuple[str, str | None]]) -> dict[str, Any]:
    """The `reads` entry stored in the skill (D37). path = (role, label) from the root side,
    ending with the element itself. A number shown in the LABEL makes the label dynamic ->
    glob it (Calculator: 'Display is 4,053' -> 'Display is *')."""
    w, e, field = m["window"], m["element"], m["field"]
    glob = field == "label"
    label = m["prefix"] + "*" + m["suffix"] if glob else e.label
    p = [{"role": r, "label": l} for r, l in path[-PATH_KEEP:]] or [{"role": e.role, "label": e.label}]
    p[-1] = {"role": e.role, "label": label}
    target = {"role": e.role, "label": label, "path": p,
              "window_app": getattr(w, "app_name", None), "window_title": getattr(w, "title", None)}
    if glob:
        target["glob"] = True
    return {"literal": literal, "var": var, "target": target, "field": field,
            "prefix": m["prefix"], "suffix": m["suffix"]}


def _replace_num(obj: Any, literal: str, repl: str) -> Any:
    rx = re.compile(rf"(?<!\d){re.escape(literal)}(?!\d)")
    if isinstance(obj, str):
        return rx.sub(repl.replace("\\", "\\\\"), obj)
    if isinstance(obj, list):
        return [_replace_num(x, literal, repl) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k == "src_seq" else _replace_num(v, literal, repl)) for k, v in obj.items()}
    return obj


def insert(steps: list[dict[str, Any]], reads: list[dict[str, Any]], notes: list[str]) -> list[dict[str, Any]]:
    """Compiler hook (before pre/post): one `read` step before the first step typing each literal;
    that step and every later one get {$var} instead of the literal. A read whose literal is no
    longer typed (the cleaner dropped the step) is skipped."""
    steps = list(steps)
    for r in reads:
        k = next((i for i, s in enumerate(steps)
                  if s["action"] in ("set_value", "type_text") and s.get("value") == r["literal"]), None)
        if k is None:
            notes.append(f"read {r['var']}: nothing types {r['literal']!r} any more -> skipped")
            continue
        rd = {"action": "read", "target": copy.deepcopy(r["target"]), "var": r["var"],
              "field": r["field"], "prefix": r["prefix"], "suffix": r["suffix"],
              "src_seq": list(steps[k]["src_seq"])}  # goes with its consumer when cleaning (§10.1)
        var = "{" + VAR_PREFIX + r["var"] + "}"
        steps = steps[:k] + [rd] + [_replace_num(s, r["literal"], var) for s in steps[k:]]
        notes.append(f"step {k}: read {var} from {r['target']['role']} {r['target']['label']!r} "
                     f"instead of typing {r['literal']!r} (D37)")
    return steps
