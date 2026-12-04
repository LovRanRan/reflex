"""End-state checks for user tasks (U2 -> D53).

bench tasks have hand-written checkers; a user task does not. After the first cold run that the agent
reports as done, Claude is asked once to pick checks from the predicates the replayer already knows.
A proposal is kept only if it passes right then (the run just did the task). The caller can always
pass `check=` instead. Without a check, learn() compiles but does not clean (cleaning needs pass/fail).
"""

from __future__ import annotations

import json
import re
from typing import Any

# predicates a check may use: they look at end state only (files, window titles), no UI targets
KINDS = {
    "file_exists": "path exists",
    "file_absent": "path does not exist",
    "file_updated": "file was written during this run (an old file must not pass)",
    "file_contains": "[path, text]: text file (or .docx/.xlsx/.pptx) at path contains text (whitespace-normalised)",
    "file_last_line": "[path, text]: the last non-empty line of a text file is exactly text - for a line added at the end",
    "file_ends_with": "[path, text]: text file ends with text",
    "file_readonly": "file has the read-only attribute",
    "image_size": "[path, width, height]: image file has exactly this size in pixels",
    "window_title_contains": "some open window's title contains this text",
}

PROMPT = """A desktop automation task was just completed on Windows. Pick checks that prove it is done,
looking only at the end state. Use these predicates (JSON objects with one key):
{kinds}

Task:
{task}

Parameters (refer to them as {{name}} inside strings so the checks work with other values):
{params}

Rules: 1-3 checks. Prefer file checks. Use file_updated or file_contains for a file the task writes
(file_exists alone also passes on an old file). For a line added to an existing file use file_last_line
together with file_contains on text that must still be there (a wiped file also "ends with" the line). Only use paths stated in the task or parameters.
Reply with a JSON array only, e.g. [{{"file_updated": "{{path}}"}}]."""


class CheckError(Exception):
    pass


def validate(checks: Any, params: dict[str, str]) -> list[dict[str, Any]]:
    if not isinstance(checks, list) or not checks:
        raise CheckError("check must be a non-empty list of predicates")
    out = []
    for c in checks:
        if not isinstance(c, dict) or len(c) != 1:
            raise CheckError(f"each check is an object with one key, got {c!r}")
        (kind, arg), = c.items()
        if kind not in KINDS:
            raise CheckError(f"unknown check {kind!r} (allowed: {', '.join(KINDS)})")
        if kind in ("file_contains", "file_ends_with", "file_last_line"):
            if not (isinstance(arg, list) and len(arg) == 2 and all(isinstance(x, str) for x in arg)):
                raise CheckError(f"{kind} takes [path, text]")
        elif kind == "image_size":
            if not (isinstance(arg, list) and len(arg) == 3 and all(isinstance(x, str) for x in arg)):
                raise CheckError("image_size takes [path, width, height] (strings)")
        elif not isinstance(arg, str) or not arg:
            raise CheckError(f"{kind} takes a string")
        for name in re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", json.dumps(arg)):
            if name not in params:
                raise CheckError(f"check refers to unknown parameter {{{name}}}")
        out.append({kind: arg})
    return out


def parse(text: str) -> list[Any]:
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        raise CheckError(f"no JSON array in reply: {text[:200]!r}")
    return json.loads(m.group(0))


def propose(client: Any, model: str, task: str, params: dict[str, str]) -> tuple[list[dict[str, Any]], float]:
    """One model call -> (validated checks, cost in USD)."""
    from .pricing import cost_usd

    msg = PROMPT.format(kinds="\n".join(f"- {k}: {v}" for k, v in KINDS.items()), task=task,
                        params=json.dumps(params, ensure_ascii=False, indent=1) if params else "(none)")
    r = client.messages.create(model=model, max_tokens=400, messages=[{"role": "user", "content": msg}])
    text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    try:
        usage = r.usage.model_dump() if hasattr(r.usage, "model_dump") else dict(r.usage)
        cost = cost_usd(model, {k: v or 0 for k, v in usage.items() if isinstance(v, (int, type(None)))})
    except Exception:
        cost = 0.0
    return validate(parse(text), params), cost


def passes(rp: Any, checks: list[dict[str, Any]], params: dict[str, str]) -> bool:
    from .replay import substitute

    return all(rp._check(c, None) for c in substitute(checks, params))
