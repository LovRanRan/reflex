"""Desktop driver: the existing UIA Replayer behind the Driver interface (DESIGN_PREDICTIVE P9, option A).

Nothing in replay.py changes. Steps are skill steps, so `act` is Replayer.act and `check` is the skill
check set; only the text snapshot for the planner is new. Desktop is the generalisation proof (4.⑦).
"""

from __future__ import annotations

import time
from typing import Any, ClassVar

from .base import Driver, DriverError

INTERACTIVE = {"Button", "Edit", "Document", "ComboBox", "CheckBox", "RadioButton", "MenuItem", "Hyperlink",
               "ListItem", "TreeItem", "TabItem", "SplitButton", "Slider", "Spinner", "DataItem", "MenuBarItem"}


def _q(s: str | None, n: int = 80) -> str:
    s = " ".join((s or "").split())
    return '"' + (s[: n - 1] + "…" if len(s) > n else s) + '"'


def format_elements(els: list[Any], max_elements: int) -> list[str]:
    """UIA elements -> indented lines `Role "label" = "value"`. Unnamed non-interactive containers are
    skipped (their children move up a level); value only when it says something."""
    by_idx = {e.element_index: e for e in els}
    depth: dict[int, int] = {}

    def d(e: Any) -> int:
        if e.element_index in depth:
            return depth[e.element_index]
        p = by_idx.get(e.parent_index) if e.parent_index is not None else None
        v = 0 if p is None else d(p) + (1 if keep(p) else 0)
        depth[e.element_index] = v
        return v

    def keep(e: Any) -> bool:
        return bool((e.label or "").strip()) or e.role in INTERACTIVE

    out = []
    for e in els:
        if not keep(e):
            continue
        if len(out) >= max_elements:
            out.append(f"  … {sum(1 for x in els if keep(x)) - max_elements} more elements cut")
            break
        line = "  " * (d(e) + 1) + f"{e.role} {_q(e.label)}"
        val = getattr(e, "value", None)
        if val and str(val).strip() and str(val).strip() != (e.label or "").strip():
            line += f" = {_q(str(val))}"
        if getattr(e, "enabled", True) is False:
            line += " (disabled)"
        out.append(line)
    return out


class DesktopDriver(Driver):
    kind = "desktop"
    ACTIONS: ClassVar[dict[str, str]] = {
        "launch": "start an app: value = exe name or path (optionally followed by an argument)",
        "click": "click the target element",
        "set_value": "replace the whole text of a box / pick a combo box option: target + value",
        "type_text": "paste text where the keyboard focus is: value + window_app",
        "key": "press a key or combo, e.g. ctrl+s, enter: value + window_app",
        "read": "read a number off the target into a variable: target + var; later steps write {$var}",
    }
    PREDICATES: ClassVar[dict[str, str]] = {
        "exists": "an element (role + label) is in some window",
        "gone": "an element (role + label) is no longer there",
        "value_equals": "[target, text]: the element's value is exactly text",
        "value_contains": "[target, text]: the element's value contains text",
        "window_title_contains": "some open window's title contains this text",
        "window_gone": "{title, app}: the window with this exact title has closed",
        "file_exists": "path exists",
        "file_absent": "path does not exist",
        "file_updated": "file was written during this task",
        "file_contains": "[path, text]: the file contains text",
        "file_last_line": "[path, text]: the last non-empty line of the file is exactly text",
    }
    TARGET_KEYS: ClassVar[dict[str, str]] = {
        "window_app": "process name of the window, e.g. Notepad.exe (as in the snapshot headers)",
    }
    DEFAULT_TIMEOUT_S = 3.0

    def __init__(self, replayer: Any = None, max_windows: int = 3, max_elements: int = 250) -> None:
        if replayer is None:
            from ..replay import Replayer

            replayer = Replayer()
            self._own = True
        else:
            self._own = False
        self.rp = replayer
        self.max_windows, self.max_elements = max_windows, max_elements
        self.rp.t_wall = time.time()  # file_updated = written after the driver started
        # windows already open now = order 0; ones that open during the task sort first (D43)
        self.rp._seen, self.rp._seq, self.rp._seeding = {}, 0, True
        self.rp._app_windows(None)
        self.rp._seeding = False

    def snapshot(self) -> str:
        parts = []
        for w in self.rp._app_windows(None)[: self.max_windows]:
            els = self.rp._safe_snapshot(w)
            if els is None:
                continue
            parts.append(f"window {_q(w.title)} app={w.app_name}")
            parts.extend(format_elements(els, self.max_elements))
        return "\n".join(parts) or "(no windows)"

    def act(self, step: dict[str, Any]) -> str | None:
        from ..replay import StepFailed

        try:
            self.rp.act(step)
        except StepFailed as e:
            raise DriverError(str(e)) from e
        return self.rp.last_read if step["action"] == "read" else None

    def check(self, pred: dict[str, Any], target: dict[str, Any] | None = None) -> bool:
        from ..replay import StepFailed

        try:
            return bool(self.rp._check(pred, target))
        except StepFailed as e:  # ambiguous target, unknown check
            raise DriverError(str(e)) from e

    def screenshot(self) -> bytes:
        import mss
        import mss.tools

        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[0])
            return mss.tools.to_png(shot.rgb, shot.size)

    def close(self) -> None:
        if self._own:
            self.rp.close()

