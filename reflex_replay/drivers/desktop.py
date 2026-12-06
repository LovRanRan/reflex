"""Desktop driver: the existing UIA Replayer behind the Driver interface (DESIGN_PREDICTIVE P9, §7).

replay.py does not change. TaskReplayer (a Replayer subclass) adds what a model-driven run needs:
  G3 scope   only windows that opened after the task started AND belong to the task's apps can be seen,
             searched, clicked or typed into; `launch` starts only those apps. The user's own windows are
             never read and never sent to the model
  G4 gaps    launch with a file / folder argument, double_click, right_click, real clicks on anything that is
             not a plain button (a background UIA click does not move the keyboard focus, D21), `within` for
             elements with the same name, `read` returns text
  I1 checks  an "exists" expectation is met by a label that contains the expected one (never a click target),
             and a wait ends early once the UI has changed and stood still: all 11 unmet expectations of the
             first full run were wrong guesses about names, not failed actions (§7.2)
DesktopDriver writes the tree for the planner and turns every refused step into a DriverError (back to the
model). Only pyautogui's fail-safe (mouse in a screen corner) gets through: the user wants to stop.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import shlex
import sys
import time
from collections.abc import Iterator
from typing import Any, ClassVar

from ..replay import _ZW, INVOKE_ROLES, SKIP_TITLES, TOGGLES, Replayer, StepFailed
from .base import Driver, DriverError

INTERACTIVE = {"Button", "Edit", "Document", "ComboBox", "CheckBox", "RadioButton", "MenuItem", "Hyperlink",
               "ListItem", "TreeItem", "TabItem", "SplitButton", "Slider", "Spinner", "DataItem", "MenuBarItem"}
TEXT_ROLES = {"Edit", "Document"}        # their text is content: shown longer, line breaks kept
LABEL_CHARS, TEXT_CHARS = 80, 2000
BACKGROUND_CLICK = INVOKE_ROLES | TOGGLES  # everything else gets a real mouse click
MENU_TITLES = SKIP_TITLES - {"", "program manager"}  # Windows 11 menus live in a window with one of these titles
MENU_CLASS = "#32768"                    # classic menus: a window without a title
_CELL = re.compile(r"[A-Z]{1,3}\d+$")


def _clean(s: str | None) -> str:
    return " ".join(_ZW.sub("", s or "").split())


def _q(s: str | None, n: int = LABEL_CHARS) -> str:
    s = _clean(s)
    return '"' + (s[: n - 1] + "…" if len(s) > n else s) + '"'


def _text(s: str) -> str:
    """A text box's content: line breaks as \\n, long text cut with its length."""
    s = _ZW.sub("", s).replace("\r\n", "\n").replace("\r", "\n")
    cut = f" … cut, {len(s)} characters in all" if len(s) > TEXT_CHARS else ""
    return json.dumps(s[:TEXT_CHARS], ensure_ascii=False) + cut


def same_label(got: str | None, want: str | None) -> bool:
    """want as the planner copied it from the tree: None = any label, spaces collapsed, '…' = cut there."""
    if want is None:
        return True
    g, w = _clean(got), _clean(want)
    return g == w or (len(w) == LABEL_CHARS and w.endswith("…") and g.startswith(w[:-1]))


def label_has(got: str | None, want: str | None) -> bool:
    """same_label, or got contains want as whole words, in any case: "File name" is in "File name:", "A1" is
    not in "A10". For "exists" expectations only."""
    if same_label(got, want):
        return True
    w = re.escape(_clean(want))
    return bool(w) and bool(re.search(rf"(?<![A-Za-z0-9]){w}(?![A-Za-z0-9])", _clean(got), re.IGNORECASE))


def app_name(name: str | None) -> str:
    n = (name or "").strip().lower()
    return n if not n or n.endswith(".exe") else n + ".exe"


def _is_empty_cell(e: Any) -> bool:
    """An Excel cell (DataItem "B4") without a value; rows of other apps' tables are DataItems too."""
    return e.role == "DataItem" and bool(_CELL.match(e.label or "")) and not str(getattr(e, "value", None) or "").strip()


def format_elements(els: list[Any], max_elements: int) -> list[str]:
    """UIA elements -> indented lines `Role "label" = "value"`. Unnamed non-interactive containers are
    skipped (their children move up a level); value only when it says something. The empty cells of a sheet
    (Excel lists hundreds) become one line."""
    by_idx = {e.element_index: e for e in els}
    depth: dict[int, int] = {}

    def keep(e: Any) -> bool:
        return (bool((e.label or "").strip()) or e.role in INTERACTIVE) and not _is_empty_cell(e)

    def d(e: Any) -> int:
        if e.element_index in depth:
            return depth[e.element_index]
        p = by_idx.get(e.parent_index) if e.parent_index is not None else None
        v = 0 if p is None else d(p) + (1 if keep(p) else 0)
        depth[e.element_index] = v
        return v

    kept = [e for e in els if keep(e)]
    out = []
    for e in kept[:max_elements]:
        line = "  " * (d(e) + 1) + f"{e.role} {_q(e.label)}"
        val = str(getattr(e, "value", None) or "")
        if val.strip() and val.strip() != (e.label or "").strip():
            line += f" = {_text(val) if e.role in TEXT_ROLES else _q(val)}"
        if getattr(e, "enabled", True) is False:
            line += " (disabled)"
        if getattr(e, "selected", None) is True:
            line += " (selected)"
        out.append(line)
    if len(kept) > max_elements:
        out.append(f"  … {len(kept) - max_elements} more elements cut")
    empty = [e for e in els if _is_empty_cell(e)]
    if empty:
        out.append(f"  … {len(empty)} empty cells not listed (DataItem {_q(empty[0].label)} and so on)")
    return out


# ---------------- Win32 helpers ----------------
def _u32() -> Any:
    import ctypes

    u = ctypes.windll.user32
    for f in ("GetAncestor", "WindowFromPoint", "GetForegroundWindow"):
        getattr(u, f).restype = ctypes.c_void_p
    return u


def user_windows() -> set[int]:
    """Top-level windows the user has now, minimised ones and other virtual desktops included. Hidden windows
    do not count: Windows 11 keeps a preloaded Explorer window hidden and shows it on the next launch."""
    if sys.platform != "win32":
        return set()
    import ctypes

    u, dwm = _u32(), ctypes.windll.dwmapi
    out: set[int] = set()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, _):
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(ctypes.c_void_p(h), 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
        if u.IsWindowVisible(ctypes.c_void_p(h)) and cloaked.value != 1:  # 1 = hidden by its own app
            out.add(h)
        return True

    u.EnumWindows(cb, 0)
    return out


def _window_class(hwnd: int) -> str:
    if sys.platform != "win32":
        return ""
    import ctypes

    buf = ctypes.create_unicode_buffer(64)
    _u32().GetClassNameW(ctypes.c_void_p(hwnd), buf, 64)
    return buf.value


# ---------------- the scoped replayer ----------------
class TaskReplayer(Replayer):
    def __init__(self, apps: list[str]) -> None:
        self.start_scope(apps)
        super().__init__()

    def start_scope(self, apps: list[str]) -> None:
        self.apps = [app_name(a) for a in apps]
        self.not_ours = self._user_windows()
        self.order: dict[int, int] = {}  # window id -> when it was first seen
        self.unreadable: set[int] = set()  # windows still open whose last read failed
        self.reads: dict[int, list[Any]] | None = None  # set while one poll runs: each window is read once
        self.looks: dict[int, Any] = {}  # window id -> what its last read showed

    # ---- overridden by the offline tests ----
    def _user_windows(self) -> set[int]:
        return user_windows()

    def _list(self) -> list[Any]:
        from cua_driver import ListWindowsInput

        return list(self._run(self.d.list_windows(ListWindowsInput(pid=None, on_screen_only=True))).windows)

    def _class_of(self, w: Any) -> str:
        return _window_class(w.window_id)

    def _root_at(self, x: int, y: int) -> int | None:
        import ctypes
        from ctypes import wintypes

        u = _u32()
        return u.GetAncestor(ctypes.c_void_p(u.WindowFromPoint(wintypes.POINT(x, y))), 2)  # GA_ROOT

    def _mouse(self, x: int, y: int, clicks: int, button: str, ctrl: bool = False) -> None:
        import pyautogui

        if ctrl:
            pyautogui.keyDown("ctrl")
        try:
            pyautogui.click(x, y, clicks=clicks, interval=0.05, button=button)
        finally:
            if ctrl:  # not pyautogui.keyUp: in the fail-safe corner it raises first and Ctrl would stay down
                pyautogui.platformModule._keyUp("ctrl")

    def _fail_safe(self) -> None:
        """Background clicks never touch the mouse, so pyautogui's corner check would not run for them."""
        import pyautogui

        pyautogui.failSafeCheck()

    # ---- G3: what this task may see ----
    def _scoped(self) -> list[tuple[Any, bool]]:
        """(window, is it a menu), newest first (D43); the newest menu comes before everything."""
        out = []
        for w in self._list():
            if w.window_id in self.not_ours or app_name(w.app_name) not in self.apps:
                continue
            title = (w.title or "").strip().lower()
            menu = title in MENU_TITLES or (not title and self._class_of(w) == MENU_CLASS)
            if title in SKIP_TITLES and not menu:
                continue
            self.order.setdefault(w.window_id, len(self.order) + 1)
            out.append((w, menu))
        return sorted(out, key=lambda x: (not x[1], -self.order[x[0].window_id]))

    def _app_windows(self, app: str | None) -> list[Any]:
        """Task windows only, without menus: what checks, launches and the keyboard work with."""
        return [w for w, menu in self._scoped() if not menu and (not app or app_name(w.app_name) == app_name(app))]

    def task_windows(self, app: str | None = None) -> list[Any]:
        return [w for w, _ in self._scoped() if not app or app_name(w.app_name) == app_name(app)]

    def _safe_snapshot(self, w: Any) -> list[Any] | None:
        """None for any window that cannot be read right now (closing, a menu host): the checks poll again, and
        one such window must not break every lookup."""
        if self.reads is not None and w.window_id in self.reads:
            return self.reads[w.window_id]
        try:
            els = self._snapshot(w)
        except Exception as e:  # noqa: BLE001 - Cua driver errors have no common type
            if not any(x in str(e).lower() for x in ("no window", "closed", "stale")):
                self.unreadable.add(w.window_id)
            return None
        if self.reads is not None:
            self.reads[w.window_id] = els
        self.looks[w.window_id] = (w.title, [(e.role, e.label, e.value, getattr(e, "enabled", None),
                                              getattr(e, "selected", None)) for e in els])
        return els

    def last_look(self) -> dict[int, Any]:
        """The windows open now, each as it was last read (None = not read yet). Reads nothing itself."""
        return {w.window_id: self.looks.get(w.window_id) for w in self.task_windows()}

    def look(self) -> dict[int, Any]:
        for w in self.task_windows():
            self._safe_snapshot(w)
        return self.last_look()

    # ---- targets ----
    def _hits(self, target: dict[str, Any], same: Any) -> Iterator[tuple[Any, list[Any]]]:
        for w in self.task_windows(target.get("window_app")):
            els = self._safe_snapshot(w) or []
            hits = [e for e in els if e.role == target["role"] and same(e.label, target.get("label"))]
            yield w, self._inside(hits, els, target["within"]) if target.get("within") else hits

    def _find(self, target: dict[str, Any]) -> tuple[Any, Any] | None:
        for w, hits in self._hits(target, same_label):
            if len(hits) == 1:
                return w, hits[0]
            if hits:
                raise StepFailed("find", f"{len(hits)} matches for {target['role']} {target.get('label')!r} in "
                                         f"'{w.title}'; " + ("make \"within\" more specific" if target.get("within")
                                                             else "add \"within\" to say which one"))
        return None

    def _check(self, chk: dict[str, Any], step_target: dict[str, Any] | None) -> bool:
        (kind, arg), = chk.items()
        self.unreadable.clear()
        if kind == "window_title_contains":  # any case: the dialog is "Save as" in Notepad, "Save As" in Word
            return any(_clean(arg).lower() in _clean(w.title).lower() for w in self._app_windows(None))
        if kind == "exists" and arg != "@target":  # "@target" and "gone" stay exact: a click must be sure of its
            return any(hits for _, hits in self._hits(arg, label_has))  # element, and "Old logs 2" is not "Old logs"
        try:
            ok = super()._check(chk, step_target)
            # "gone" is not proven while a window (menus aside) is open but cannot be read
            return ok and not (kind == "gone" and self.unreadable & {w.window_id for w in self._app_windows(None)})
        except StepFailed as e:
            if e.phase == "find" and kind in ("exists", "gone"):  # several matches: it is there
                return kind == "exists"
            raise

    @staticmethod
    def _inside(hits: list[Any], els: list[Any], within: dict[str, Any]) -> list[Any]:
        """The hits with a container of that role (+ label / text somewhere in it) above them."""
        by_idx = {e.element_index: e for e in els}

        def parents(e: Any) -> list[Any]:
            out = []
            while e.parent_index is not None and e.parent_index in by_idx:
                e = by_idx[e.parent_index]
                out.append(e)
            return out

        boxes = {e.element_index for e in els
                 if e.role == within["role"] and same_label(e.label, within.get("label"))}
        if within.get("text"):
            want = _clean(within["text"])
            with_text = {i for e in els if want in _clean(e.label) or want in _clean(str(e.value or ""))
                         for i in (e.element_index, *(p.element_index for p in parents(e)))}
            boxes &= with_text
        return [e for e in hits if any(p.element_index in boxes for p in parents(e))]

    # ---- actions ----
    def parse_launch(self, value: str) -> tuple[str, list[str]]:
        """'notepad.exe D:\\my notes\\a.txt' -> (notepad.exe, [that path]). Without quotes everything after the
        app is one argument: a path with spaces is the usual case."""
        v = value.strip()
        if v.startswith('"') and '"' in v[1:]:
            exe, rest = v[1:].split('"', 1)
        else:
            low = v.lower()
            names = [n for a in self.apps for n in (a, a.removesuffix(".exe"))]
            exe = next((v[: len(n)] for n in names if low == n or low.startswith(n + " ")), v)
            rest = v[len(exe):]
        app = app_name(os.path.basename(exe.replace("\\", "/")))
        if app not in self.apps:
            raise StepFailed("act", f"launch {value!r} is not allowed; apps of this task: {', '.join(self.apps)} "
                                    "(app name first, then optionally a file or folder)")
        rest = rest.strip()
        try:
            args = [a.strip('"') for a in shlex.split(rest, posix=False)] if '"' in rest else [rest] if rest else []
        except ValueError as e:
            raise StepFailed("act", f"launch {value!r}: {e}") from e
        if app == "explorer.exe" and args and not (len(args) == 1 and os.path.isdir(args[0])):
            raise StepFailed("act", f"explorer.exe opens an existing folder only, got {rest!r}")  # it RUNS files
        return app, args

    def _window_target(self, app: str | None) -> tuple[Any, Any]:
        """Keys go to the task window in front, else to the newest one (all of them are in scope, so a step
        without window_app is fine here, unlike D60)."""
        wins = self._app_windows(app)
        if not wins:
            raise StepFailed("act", f"no window of {app or 'this task'} is open")
        fg = self._fg()
        return None, next((w for w in wins if w.window_id == fg), wins[0])

    def _real_click(self, w: Any, e: Any, clicks: int = 1, button: str = "left", ctrl: bool = False) -> None:
        if e.frame is None or e.frame.w <= 0 or e.frame.h <= 0:
            raise StepFailed("act", f"{e.role} {e.label!r} is not visible on screen (scroll to it first)")
        x, y = self._screen_center(w, e)
        self._bring_front(w)
        if self._root_at(x, y) not in {t.window_id for t in self.task_windows()}:
            raise StepFailed("act", f"{e.role} {e.label!r} is scrolled out of view or covered by another window")
        self.fallbacks += 1
        self._mouse(x, y, clicks, button, ctrl)

    def _foreground_paste(self, w: Any, text: str) -> None:
        from ..computer import clipboard_has_files, type_unicode

        if not clipboard_has_files():
            return super()._foreground_paste(w, text)
        self._bring_front(w)
        type_unicode(text)
        time.sleep(0.05)

    def _click_paste(self, w: Any, e: Any, text: str) -> None:
        import pyautogui

        self._real_click(w, e)
        pyautogui.hotkey("ctrl", "a")
        self._foreground_paste(w, text)

    def act(self, step: dict[str, Any]) -> None:
        self._fail_safe()
        a = step["action"]
        if a == "launch":
            exe, args = self.parse_launch(step["value"])
            # settle (D72): text pasted 0.3 s after Notepad's window appeared was lost (smoke 2026-12-06, R D2)
            return super().act({**step, "value": exe, "args": args, "settle": True})
        if a == "read":
            hit = self.find(step["target"])
            if not hit:
                raise StepFailed("act", f"read: {step['target'].get('label')!r} not found")
            self.last_read = _ZW.sub("", str(hit[1].value or "").strip() or hit[1].label or "")
            return None
        if a in ("double_click", "right_click", "ctrl_click") or (a == "click" and step["target"]["role"] not in BACKGROUND_CLICK):
            hit = self._wait_enabled(step)
            return self._real_click(*hit, clicks=2 if a == "double_click" else 1,
                                    button="right" if a == "right_click" else "left", ctrl=a == "ctrl_click")
        return super().act(step)

    # ---- escalation picture ----
    def window_png(self) -> bytes:
        """The newest task window alone (never the screen: the user's windows may be on it)."""
        from cua_driver import GetWindowStateInput

        wins = self.task_windows()
        if not wins:
            return b""
        # inline, not screenshot_out_file: no file came back on the real desktop (2026-12-06)
        st = self._run(self.d.get_window_state(GetWindowStateInput(
            pid=wins[0].pid, window_id=wins[0].window_id, session=None, query=None,
            include_accessibility_tree=False, include_screenshot=True, screenshot_out_file=None,
            max_elements=None, max_depth=None, max_dimension=None, max_image_dimension=1280)))
        return to_png(base64.b64decode(st.images[0].data_base64)) if st.images else b""


def to_png(data: bytes) -> bytes:
    """The planner sends PNG; the driver may hand over a JPEG."""
    if data.startswith(b"\x89PNG"):
        return data
    from PIL import Image

    out = io.BytesIO()
    Image.open(io.BytesIO(data)).save(out, "PNG")
    return out.getvalue()


class DesktopDriver(Driver):
    kind = "Windows desktop"
    ACTIONS: ClassVar[dict[str, str]] = {
        "launch": "start one of the task's apps: value = app name, optionally followed by a file or folder to open, "
                  "e.g. notepad.exe C:\\notes\\a.txt",
        "click": "click the target element",
        "double_click": "double-click the target element (open a file or folder in a list)",
        "right_click": "right-click the target element (its context menu)",
        "ctrl_click": "Ctrl+click the target element: add it to the selection in a list",
        "set_value": "replace the whole text of a box / pick a combo box option: target + value",
        "type_text": "enter text where the keyboard focus is: value + window_app",
        "key": "press a key or combo, e.g. ctrl+s, enter: value + window_app",
        "read": "read the target's text (its value, else its label) into a variable: target + var; "
                "later steps write {$var}",
    }
    PREDICATES: ClassVar[dict[str, str]] = {
        "exists": "an element (role + label) is in some window; part of its label is enough (whole words)",
        "gone": "an element (role + label) is no longer there",
        "value_equals": "[target, text]: the element's value is exactly text",
        "value_contains": "[target, text]: the element's value contains text",
        "window_title_contains": "some open window's title contains this text (any case)",
        "window_gone": "{title, app}: the window with this exact title has closed",
        "file_exists": "path exists",
        "file_absent": "path does not exist",
        "file_updated": "file was written during this task",
        "file_contains": "[path, text]: the file contains text",
        "file_last_line": "[path, text]: the last non-empty line of the file is exactly text",
    }
    TARGET_KEYS: ClassVar[dict[str, str]] = {
        "window_app": "process name of the window, e.g. Notepad.exe (as in the snapshot headers)",
        "within": "a container to look inside when the same role + label appears more than once: "
                  "{\"role\": ..., \"label\": ...} or {\"role\": ..., \"text\": \"text somewhere in it\"}",
    }
    EXPECT_RULE = (
        "- Expect only what must be true if the step worked: a window title, a file, a box's value, an element whose\n"
        "  name you know from the tree or from the step itself (the folder you just named). Do not guess what something\n"
        "  you have not seen yet is called (a dialog's boxes, a rename box, a status text): expect the window title\n"
        "  instead, or write \"expect\": [] when nothing is certain. A wrong guess stops the segment and costs a call.\n"
        "- The last step of a segment with \"done\": true needs an expectation.")
    EXPECT_OPTIONAL = True
    DEFAULT_TIMEOUT_S = 3.0
    STILL_S = 1.0  # expectations: the UI changed after the action and then stood still this long -> stop waiting
    # The first look after an action waits this long, then until two reads in a row are the same (max SETTLE_S):
    # the browser arms acted on half-loaded pages before they had the same rule (BENCH_WEB §7.2)
    FIRST_LOOK_S, QUIET_S, SETTLE_S = 0.3, 0.2, 3.0

    def __init__(self, apps: list[str], replayer: Any = None, max_windows: int = 4, max_elements: int = 500) -> None:
        """apps: process names the task may start and use, e.g. ["notepad.exe"]."""
        self._own = replayer is None
        self.rp = TaskReplayer(apps) if replayer is None else replayer
        self.apps = [app_name(a) for a in apps]
        self.max_windows, self.max_elements = max_windows, max_elements
        self.rp.t_wall = time.time()  # file_updated = written after the driver started
        self._acted = 0.0
        self._before: dict[int, Any] = {}  # the windows as they were last read before the latest action
        self._unchecked = False            # a step without expectations ran and nothing has looked at the UI since

    def _guard(self, fn: Any, *args: Any) -> Any:
        try:
            return fn(*args)
        except StepFailed as e:
            raise DriverError(str(e)) from e
        except Exception as e:
            if "FailSafe" in type(e).__name__:
                raise
            raise DriverError(f"{type(e).__name__}: {e}") from e

    def _tree(self) -> str:
        parts = []
        for w in self.rp.task_windows()[: self.max_windows]:
            els = self.rp._safe_snapshot(w)
            parts.append(f"window {_q(w.title)} app={w.app_name}" + (" (cannot be read now)" if els is None else ""))
            parts.extend(format_elements(els or [], self.max_elements))
        return "\n".join(parts) or "(no window of this task is open yet)"

    def snapshot(self) -> str:
        self.sleep(max(0.0, self._acted + self.FIRST_LOOK_S - time.perf_counter()))
        t0, last, now = time.perf_counter(), None, self._tree()
        while now != last and time.perf_counter() - t0 < self.SETTLE_S:
            self.sleep(self.QUIET_S)
            last, now = now, self._tree()
        self.rp._cache.clear()  # these reads replaced the element tokens of the windows
        self._unchecked = False
        return f"apps you can launch: {', '.join(self.apps)}\n{now}"

    def wait(self, preds: list[dict[str, Any]], target: dict[str, Any] | None,
             timeout_s: float) -> list[dict[str, Any]]:
        """Expectations end early (STILL_S). Not early: waiting for a step's own target (the only wait B1 has),
        files (they change without the UI), and a step that asked for more time."""
        if preds == [{"exists": "@target"}] or timeout_s > self.DEFAULT_TIMEOUT_S:
            return super().wait(preds, target, timeout_s)
        t0 = still = time.perf_counter()
        last, changed = None, False
        while True:
            self.rp.reads = {}
            try:
                pending = [p for p in preds if not self.check(p, target)]
                if not pending:
                    return []
                now = self._guard(self.rp.look)
            finally:
                self.rp.reads = None
            t = time.perf_counter()
            if now != last:
                last, still = now, t
                changed = changed or now.keys() != self._before.keys() or any(
                    v is not None and v != now[k] for k, v in self._before.items())
            files = any(k.startswith("file_") for p in pending for k in p)
            if t - t0 >= timeout_s or (changed and not files and t - still >= self.STILL_S):
                return pending
            self.sleep(self.POLL_S)

    def act(self, step: dict[str, Any]) -> str | None:
        if self._unchecked:  # nothing waited for the last step's result (a rename box opening): do it now
            self.snapshot()
        self._before = self._guard(self.rp.last_look)
        try:
            self._guard(self.rp.act, step)
        finally:
            self._acted = time.perf_counter()
        self._unchecked = not step.get("post") and step["action"] != "read"
        return self.rp.last_read if step["action"] == "read" else None

    def check(self, pred: dict[str, Any], target: dict[str, Any] | None = None) -> bool:
        (kind, arg), = pred.items()
        if target is None and (arg == "@target" or (isinstance(arg, list) and arg[:1] == ["@target"])):
            raise DriverError(f"{kind}: this step has no target, so \"@target\" means nothing here")
        return bool(self._guard(self.rp._check, pred, target))

    def screenshot(self) -> bytes:
        """b"" when the window cannot be captured: the planner then goes on with the tree alone."""
        try:
            return self._guard(self.rp.window_png)
        except DriverError:
            return b""

    def close(self) -> None:
        if self._own:
            self.rp.close()
