"""Replay engine: run a compiled skill with step-by-step checks and zero model calls.

Per step (docs/DESIGN_SKILL_REPLAY.md §3):
  substitute {params} -> wait for pre -> (confirm if irreversible) -> act -> wait for post
Failure = a check not met within the step's timeout, or a target not found exactly once (D2).
On failure: stop where we are (no undo, no retry - D7) and write report.json + fail.png;
with a Fallback attached, find/pre/act/post failures go to Claude first (§7, reflex_replay/fallback.py).

Target lookup (D2 as revised by D13): windows of the target's app, front-most first; the first
window that contains a match decides: level 1 role + label, level 2 role + label + parent path.
Exactly one match is required, otherwise the step fails ("绝不盲点").
A target with "glob": true matches labels by '*' (a label that shows a changing number, D37).

`read` steps (D37, §10): read a number off an element into {$var}; later steps use it.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import sys

from . import marks, reads

if sys.platform == "win32":  # element frames are physical pixels; match them for real clicks
    try:
        import ctypes as _ct
        _ct.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

POLL_S = 0.1
_PG_KEYS = {"return": "enter", "escape": "esc", "win": "win", "ctrl": "ctrl", "alt": "alt", "shift": "shift"}          # D5: poll every 100 ms (a snapshot itself takes ~0.1-0.4 s)
SKIP_TITLES = {"", "program manager", "主机弹出窗口", "host popup window"}  # D81: menu host windows come and go
LAUNCH_IGNORE = {"textinputhost.exe", "searchhost.exe", "shellexperiencehost.exe",
                 "startmenuexperiencehost.exe", "lockapp.exe"}  # D61
INVOKE_ROLES = {"Button", "MenuItem", "Hyperlink", "SplitButton"}  # D71: invoked, never a focus click
TOGGLES = {"CheckBox"}  # D64: clicks whose effect is verified (Win32 BM_GETCHECK); a radio may already be on
# Explorer's command-bar names carry invisible zero-width spaces ('重命名\u200b\u200b', ③b T2 verify)
_ZW = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")


def label_eq(got: str | None, want: str | None) -> bool:
    return _ZW.sub("", got or "") == _ZW.sub("", want or "")


class StepFailed(Exception):
    def __init__(self, phase: str, detail: str, extra: dict[str, Any] | None = None):
        super().__init__(f"{phase}: {detail}")
        self.phase, self.detail, self.extra = phase, detail, extra or {}


@dataclass
class ReplayResult:
    skill_id: str
    ok: bool = False
    elapsed_s: float = 0.0
    steps_done: int = 0
    steps_total: int = 0
    failed_step: int | None = None
    error: str = ""
    step_times: list[dict[str, Any]] = field(default_factory=list)
    repairs: list[dict[str, Any]] = field(default_factory=list)   # fallback summaries (§7)
    takeover: bool = False
    model_calls: int = 0
    cost_usd: float = 0.0
    repaired_steps: list[dict[str, Any]] | None = None  # raw steps to write as candidate (D24)
    needs_ok: str = ""  # stopped here: this cannot be undone and was not allowed (§17)
    done_at: int | None = None  # probe mode: first step after which on_step said "task done"


def resolve_exe(name: str) -> str:
    """D74: 'msedge.exe' is not on PATH; Windows finds it through App Paths (as Win+R does)."""
    import shutil

    if os.path.isabs(name) or shutil.which(name):
        return name
    if sys.platform == "win32":
        import winreg

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{name}") as k:
                    path = winreg.QueryValue(k, None).strip('"')
                    if path and os.path.exists(path):
                        return path
            except OSError:
                continue
    return name


def _read_text(path: str) -> str:
    """Notepad may save UTF-8 (with or without BOM), UTF-16 or the ANSI code page."""
    data = open(path, "rb").read()
    if data[:2] == b"PK" and path.lower().endswith((".docx", ".xlsx", ".pptx")):
        # D65: Office files are zips of XML - their text, tags stripped (T10 checks a typed row)
        import io
        import zipfile

        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = " ".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".xml"))
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("mbcs" if sys.platform == "win32" else "latin-1", errors="replace")


def _norm(v: str | None) -> str:
    return (v or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def substitute(obj: Any, params: dict[str, str]) -> Any:
    """Replace {name} for declared params (and {$var} read at runtime, D37) everywhere in a step."""
    if isinstance(obj, str):
        def one(m: re.Match) -> str:
            name, part = m.group(1), m.group(2)
            if name not in params:
                return m.group(0)
            v = params[name]
            if part:  # D79: {path:dir} / {path:name}
                parts = re.split(r"[\\/]", v.rstrip("\\/"))
                return parts[-1] if part == "name" else v.rstrip("\\/")[: -len(parts[-1]) - 1]
            return v
        return re.sub(r"\{(\$?\w+)(?::(dir|name))?\}", one, obj)
    if isinstance(obj, list):
        return [substitute(x, params) for x in obj]
    if isinstance(obj, dict):
        return {k: substitute(v, params) for k, v in obj.items()}
    return obj


class Replayer:
    def __init__(self) -> None:
        from cua_driver import CuaDriver

        self._loop = asyncio.new_event_loop()
        self.d = CuaDriver.create()
        self.fallbacks = 0
        self.debug = False
        self.t_wall = time.time()  # wall-clock start of the current replay (file_updated)
        self._cache: dict[str, tuple[float, Any]] = {}  # target json -> (time, (window, element))
        self.CACHE_S = 0.5  # a hit this fresh is reused instead of re-reading the window  # dump UI state + screenshot after every step (diagnosis only)

    def close(self) -> None:
        try:
            self._run(self.d.shutdown())
        finally:
            self._loop.close()

    def _run(self, coro):
        return self._loop.run_until_complete(coro)

    # ---------------- windows / snapshots ----------------
    def _app_windows(self, app: str | None) -> list[Any]:
        from cua_driver import ListWindowsInput

        wins = self._run(self.d.list_windows(ListWindowsInput(pid=None, on_screen_only=True))).windows
        wins = [w for w in wins if (w.title or "").strip().lower() not in SKIP_TITLES
                and (app is None or (w.app_name or "").lower() == app.lower())]
        # ④ (D43): the NEWEST window first - a window opened during this replay is the one being worked
        # in, even when it opened BEHIND others (background launch: nothing is pulled to the front).
        # Windows already there when the replay started tie (order 0) -> foreground first, then z-order
        # (Cua's z_index was wrong once: inbox listed before the archive window actually in front).
        seen = getattr(self, "_seen", None)
        if seen is not None:
            for w in wins:
                if w.window_id not in seen:
                    self._seq += 1
                    seen[w.window_id] = 0 if self._seeding else self._seq
        fg = None
        if sys.platform == "win32":
            import ctypes

            u32 = ctypes.windll.user32
            u32.GetForegroundWindow.restype = ctypes.c_void_p
            fg = u32.GetForegroundWindow()
        return sorted(wins, key=lambda w: (-(seen or {}).get(w.window_id, 0), 0 if w.window_id == fg else 1,
                                           w.z_index if w.z_index is not None else 1 << 30))

    def _snapshot(self, w: Any) -> list[Any]:
        from cua_driver import GetWindowStateInput

        st = self._run(self.d.get_window_state(GetWindowStateInput(
            pid=w.pid, window_id=w.window_id, session=None, query=None,
            include_accessibility_tree=True, include_screenshot=False, screenshot_out_file=None,
            max_elements=None, max_depth=None, max_dimension=None, max_image_dimension=None)))
        return list(st.elements or [])

    # ---------------- D2 lookup ----------------
    @staticmethod
    def _path_of(e: Any, by_idx: dict[int, Any], n: int) -> list[tuple[str, str | None]]:
        out, cur = [], e
        while cur is not None and len(out) < n:
            out.append((cur.role, cur.label))
            cur = by_idx.get(cur.parent_index) if cur.parent_index is not None else None
        return list(reversed(out))

    def find(self, target: dict[str, Any], reuse: bool = False) -> tuple[Any, Any] | None:
        """Return (window, element) for a unique match, None if absent; raise if ambiguous.
        reuse=True: accept a match found < CACHE_S ago (it was just verified) - saves a snapshot."""
        key = json.dumps(target, sort_keys=True, ensure_ascii=False)
        if reuse and key in self._cache and time.perf_counter() - self._cache[key][0] < self.CACHE_S:
            return self._cache[key][1]
        hit = self._find(target)
        if hit:
            self._cache[key] = (time.perf_counter(), hit)
        return hit

    def _safe_snapshot(self, w: Any) -> list[Any] | None:
        """None if the window closed between listing and reading it (seen: the Save as dialog closing
        while an optional step was checked, ④ run 3) - that window just has no match."""
        try:
            return self._snapshot(w)
        except StepFailed:
            raise
        except Exception as e:  # noqa: BLE001 - DriverError: 'No window with window_id ...'
            if "no window" in str(e).lower() or "closed" in str(e).lower() or "stale" in str(e).lower():
                return None
            raise

    def _find(self, target: dict[str, Any]) -> tuple[Any, Any] | None:
        for w in self._app_windows(target.get("window_app")):
            els = self._safe_snapshot(w)
            if els is None:
                continue
            same = (lambda got, want: reads.glob_match(_ZW.sub("", got or ""), want)) if target.get("glob") else label_eq
            # label None = any label (used for boxes whose name changes, e.g. Explorer rename box)
            hits = [e for e in els if e.role == target["role"]
                    and (target["label"] is None or same(e.label, target["label"]))]
            if not hits:
                continue
            if len(hits) == 1:
                return w, hits[0]
            want = [(p["role"], p["label"]) for p in target.get("path") or []]
            by_idx = {e.element_index: e for e in els}
            def path_ok(e):
                got = self._path_of(e, by_idx, len(want))
                return len(got) == len(want) and all(
                    gr == wr and (wl is None or same(gl, wl)) for (gr, gl), (wr, wl) in zip(got, want))
            narrowed = [e for e in hits if path_ok(e)] if want else []
            if len(narrowed) == 1:
                return w, narrowed[0]
            if want and not narrowed:
                continue  # several of that role + label, none under the wanted parents: not here (yet)
            raise StepFailed("find", f"{len(hits)} matches for {target['role']} {target['label']!r} "
                                     f"in '{w.title}' ({len(narrowed)} after path)",
                             {"matches": len(hits), "after_path": len(narrowed)})
        return None

    # ---------------- checks ----------------
    def _check(self, chk: dict[str, Any], step_target: dict[str, Any] | None) -> bool:
        (kind, arg), = chk.items()
        resolve = lambda t: step_target if t == "@target" else t  # noqa: E731
        if kind == "exists":
            return self.find(resolve(arg)) is not None
        if kind == "gone":
            return self.find(resolve(arg)) is None
        if kind in ("value_equals", "value_contains"):
            t, want = resolve(arg[0]), _norm(arg[1])
            hit = self.find(t)
            if not hit:
                return False
            got = _norm(hit[1].value)
            return got == want if kind == "value_equals" else want in got
        if kind == "file_exists":
            return os.path.exists(arg)
        if kind == "file_absent":
            return not os.path.exists(arg)
        if kind == "file_contains":  # D53: user-task end-state check [path, text]
            return os.path.exists(arg[0]) and _norm(arg[1]) in _norm(_read_text(arg[0]))
        if kind == "file_last_line":  # D89: the last non-empty line is exactly this (a line glued on fails)
            if not os.path.exists(arg[0]):
                return False
            lines = [ln.strip() for ln in _norm(_read_text(arg[0])).split("\n") if ln.strip()]
            return bool(lines) and lines[-1] == _norm(arg[1])
        if kind == "file_ends_with":  # D88: text added at the END of a file (pair with a check on the rest: a wiped file "ends with" it too)
            return os.path.exists(arg[0]) and _norm(_read_text(arg[0])).endswith(_norm(arg[1]))
        if kind == "image_size":  # D65: [path, width, height] (T7 resize)
            if not os.path.exists(arg[0]):
                return False
            try:
                from PIL import Image

                ext = os.path.splitext(arg[0])[1].lower().lstrip(".")
                want_fmt = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "bmp": "BMP", "gif": "GIF"}.get(ext)
                with Image.open(arg[0]) as im:  # the format must match the name (T7 saved AVIF as .png)
                    return im.size == (int(arg[1]), int(arg[2])) and (want_fmt is None or im.format == want_fmt)
            except Exception:  # half-written file
                return False
        if kind == "file_readonly":  # ⑤ T6
            import stat as _stat
            return os.path.exists(arg) and not (os.stat(arg).st_mode & _stat.S_IWRITE)
        if kind == "file_updated":  # D28: written during THIS replay (an old file must not pass)
            return os.path.exists(arg) and os.path.getmtime(arg) >= self.t_wall - 1.0
        if kind == "window_gone":   # D28: the dialog this step worked in has closed
            return not any((w.title or "").strip().lower() == arg["title"].strip().lower()
                           for w in self._app_windows(arg.get("app")))
        if kind == "folder_open":  # D17: an Explorer window titled after the folder is in front
            name = re.split(r"[\\/]", arg.rstrip("\\/"))[-1].lower()
            # D81: any Explorer window named after the folder (not only the front one: a transient menu
            # host window was 'in front' and failed T2 2 of 5)
            return any((w.title or "").lower().startswith(name) for w in self._app_windows("explorer.exe"))
        if kind == "any_of":  # D44: either outcome passes (a dialog that only sometimes appears)
            return any(all(self._check(c, step_target) for c in group) for group in arg)
        if kind == "window_title_contains":
            return any(arg in (w.title or "") for w in self._app_windows(None))
        raise StepFailed("check", f"unknown check {kind!r}")

    def wait_for(self, checks: list[dict[str, Any]], target: dict[str, Any] | None,
                 timeout_s: float, phase: str) -> float:
        t0 = time.perf_counter()
        while True:
            pending = [c for c in checks if not self._check(c, target)]
            if not pending:
                return time.perf_counter() - t0
            if time.perf_counter() - t0 > timeout_s:
                raise StepFailed(phase, f"not met within {timeout_s:.0f}s: {json.dumps(pending, ensure_ascii=False)[:300]}")
            time.sleep(POLL_S)

    # ---------------- actions ----------------
    def _window_target(self, app: str | None):
        from cua_driver import ActionTarget

        if not app:  # D60: never send keys / paste to whatever window happens to be in front
            raise StepFailed("act", "keyboard step has no recorded app - refusing to type into an unknown window")
        wins = self._app_windows(app)
        if not wins:
            raise StepFailed("act", f"no window for app {app!r}")
        return ActionTarget.WINDOW(pid=wins[0].pid, window_id=wins[0].window_id), wins[0]

    # ---------------- D16 foreground fallback ----------------
    @staticmethod
    def _bring_front(w: Any) -> None:
        """Put the window in front WITHOUT synthetic key presses when possible.
        (The old ALT-tap trick cancelled Explorer's rename box - T2 replay 3.)"""
        import ctypes

        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        u32.GetForegroundWindow.restype = ctypes.c_void_p
        hwnd = ctypes.c_void_p(w.window_id)
        if u32.GetForegroundWindow() == w.window_id:
            return  # already in front: touch nothing
        fg = u32.GetForegroundWindow()
        fg_tid = u32.GetWindowThreadProcessId(ctypes.c_void_p(fg), None) if fg else 0
        me = k32.GetCurrentThreadId()
        attached = bool(fg_tid) and fg_tid != me and u32.AttachThreadInput(me, fg_tid, True)
        try:
            u32.BringWindowToTop(hwnd)
            u32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                u32.AttachThreadInput(me, fg_tid, False)
        t0 = time.perf_counter()
        while u32.GetForegroundWindow() != w.window_id:
            if time.perf_counter() - t0 > 1.0:
                raise StepFailed("act", f"could not bring '{w.title}' to the front for foreground input")
            time.sleep(0.02)

    # ---------------- D47 focus guard ----------------
    @staticmethod
    def _fg() -> int | None:
        if sys.platform != "win32":
            return None
        import ctypes

        u32 = ctypes.windll.user32
        u32.GetForegroundWindow.restype = ctypes.c_void_p
        return u32.GetForegroundWindow()

    def _give_back(self, prev: int | None, apps: set[str], rec: dict[str, Any]) -> None:
        """D47: a background step must not keep the user's focus. If one of the skill's windows took
        the foreground from another window during this step (T2: the '全部选择' menu item activates
        Explorer), hand it straight back - the user only loses keystrokes for the step itself."""
        now = self._fg()
        if prev is None or not now or now == prev:
            return
        mine = {w.window_id for a in apps for w in self._app_windows(a)}
        if now not in mine or prev in mine:
            return
        from types import SimpleNamespace

        try:
            self._bring_front(SimpleNamespace(window_id=prev, title="previous foreground"))
            rec["focus_back"] = rec.get("focus_back", 0) + 1
        except StepFailed:
            rec["focus_back_failed"] = True

    def _front_after_launch(self, rest: list[dict[str, Any]], rec: dict[str, Any]) -> None:
        """A newly launched window may open BEHIND the terminal (explorer.exe hands off to the
        running shell, which may not take focus). Bring it to the front right away, so a later
        foreground fallback never has to switch focus mid-task - that switch ended Explorer's
        rename box in T2 replays 3-4."""
        app = next((st.get("target", {}).get("window_app") or st.get("window_app")
                    for st in rest if (st.get("target") or st.get("window_app"))
                    and st["action"] != "read"), None)  # a read looks at ANOTHER app (T3: Calculator)
        wins = self._app_windows(app) if app else []
        if wins:
            try:
                self._bring_front(wins[0])
                rec["front"] = True
            except StepFailed:
                rec["front"] = False

    def _foreground_keys(self, w: Any, keys: list[str]) -> None:
        import pyautogui

        self._bring_front(w)
        pyautogui.hotkey(*[_PG_KEYS.get(k, k) for k in keys])

    @staticmethod
    def _screen_center(w: Any, e: Any) -> tuple[int, int]:
        fr = e.frame
        return int(fr.x + fr.w / 2), int(fr.y + fr.h / 2)

    SETTLE_MAX_S = 2.0

    def _settle(self, w: Any) -> None:
        """D70 / D72: wait until the window reads the same twice in a row (every element's role, label,
        value), max 2 s. Paint applies a resize AFTER its dialog closed; a keyboard step right after
        (nothing to wait for) saved the old image. Its status bar ('200 × 150px') is in the signature."""
        t0, last = time.perf_counter(), None
        while time.perf_counter() - t0 < self.SETTLE_MAX_S:
            els = self._safe_snapshot(w) or []
            now = tuple((e.role, e.label, e.value) for e in els)
            if now == last:
                break
            last = now
            time.sleep(0.2)
        self._cache.clear()  # the snapshots replaced the element tokens of this window

    def _click_paste(self, w: Any, e: Any, text: str) -> None:
        import pyautogui

        cx, cy = self._screen_center(w, e)
        self._bring_front(w)
        self.fallbacks += 1
        pyautogui.click(cx, cy)
        pyautogui.hotkey("ctrl", "a")
        self._foreground_paste(w, text)

    def _foreground_paste(self, w: Any, text: str) -> None:
        import pyautogui
        import pyperclip

        self._bring_front(w)
        prev = None
        try:
            prev = pyperclip.paste()
        except Exception:
            pass
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.05)
        if prev is not None:
            pyperclip.copy(prev)

    @staticmethod
    def _ok(res: Any, what: str) -> None:
        if getattr(res, "is_error", False):
            raise StepFailed("act", f"{what} refused: {getattr(res, 'error_code', '')} {getattr(res, 'text', '')[:200]}")

    def _read(self, step: dict[str, Any]) -> None:
        """D37: a fresh snapshot (never the cached hit) - the number may have just changed."""
        hit = self.find(step["target"])
        if not hit:
            raise StepFailed("act", f"read: {step['target']['label']!r} not found")
        text = getattr(hit[1], step.get("field", "label"), None)
        v = reads.extract(text, step.get("prefix", ""), step.get("suffix", ""))
        if v is None:
            raise StepFailed("act", f"read: {text!r} is not a number")
        self.last_read = v

    # ---------------- driver calls (overridden by the offline tests) ----------------
    LAUNCH_NEW_S = 10.0

    def _launch(self, step: dict[str, Any]) -> None:
        """D61: wait until a window that was not there before appears. Otherwise, with the app already
        open, the next check ("editor exists") passes on the OLD window and the step writes into it
        (SDK smoke run 2: the text went into the previous run's note_1.txt). An app that only
        re-activates its single window (Calculator) shows nothing new: go on after LAUNCH_NEW_S."""
        before = {w.window_id for w in self._app_windows(None)}
        exe, args = resolve_exe(step["value"]), step.get("args", [])
        try:
            subprocess.Popen([exe, *args])
        except FileNotFoundError:
            if sys.platform != "win32":
                raise
            os.startfile(step["value"], arguments=subprocess.list2cmdline(args))  # ShellExecute resolves aliases
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < self.LAUNCH_NEW_S:
            # system windows that come and go on their own do not count (the IME's 'Windows 输入体验'
            # appeared first and let Paint's next step run before Paint existed - T7)
            if any(w.window_id not in before and (w.app_name or "").lower() not in LAUNCH_IGNORE
                   for w in self._app_windows(None)):
                self._cache.clear()
                return
            time.sleep(POLL_S)

    TOGGLE_WAIT_S = 1.0

    def _toggle_click(self, w: Any, e: Any, step: dict[str, Any]) -> None:
        """D64: the first click into a freshly opened Win32 dialog can be swallowed (T6 since 12-03:
        Properties' read-only box needed two clicks, either Cua API). A check box's state is not in
        Cua's snapshot, but a Win32 one answers BM_GETCHECK: read it, click, confirm it changed, click
        once more if not. Unreadable (non-Win32) boxes: one click as before."""
        before = self._check_state(w, e.label)
        want = step.get("want_checked")  # D78: the state recorded after the user's click
        if before is not None and want is not None and before == want:
            return  # already as wanted (Word remembers 'Open file after publishing')
        self._bg_click(w, e, step)
        if before is None:
            return
        for attempt in range(2):
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < self.TOGGLE_WAIT_S:
                now = self._check_state(w, e.label)
                if now is not None and now != before and (want is None or now == want):
                    return
                time.sleep(POLL_S)
            if attempt == 0:
                self._cache.clear()
                hit = self.find({"role": e.role, "label": e.label, "path": [],
                                 "window_app": w.app_name, "window_title": w.title})
                self._bg_click(w, hit[1] if hit else e, step)
        raise StepFailed("act", f"{e.role} {e.label!r} did not change state after 2 clicks")

    @staticmethod
    def _check_state(w: Any, label: str | None) -> int | None:
        """BM_GETCHECK of the Win32 button child of window w whose text (minus '&') is label."""
        if sys.platform != "win32" or not label:
            return None
        import ctypes

        u32 = ctypes.windll.user32
        want = _ZW.sub("", label).replace("&", "").strip()
        found: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def cb(h, _):
            buf = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(ctypes.c_void_p(h), buf, 256)
            cls = ctypes.create_unicode_buffer(64)
            u32.GetClassNameW(ctypes.c_void_p(h), cls, 64)
            if cls.value.lower() == "button" and buf.value.replace("&", "").strip() == want:
                found.append(h)
            return True

        u32.EnumChildWindows(ctypes.c_void_p(w.window_id), cb, 0)
        if len(found) != 1:
            return None
        u32.SendMessageW.restype = ctypes.c_ssize_t
        return int(u32.SendMessageW(ctypes.c_void_p(found[0]), 0x00F0, 0, 0))  # BM_GETCHECK

    def _bg_click(self, w: Any, e: Any, step: dict[str, Any]) -> None:
        from cua_driver import ActionTarget, ClickButton, ClickInput, ClickPosition, InputDeliveryMode

        self._ok(self._run(self.d.click(ClickInput(
            target=ActionTarget.WINDOW(pid=w.pid, window_id=w.window_id),
            position=ClickPosition.ELEMENT(element_token=e.element_token),
            delivery_mode=InputDeliveryMode.BACKGROUND, session=None,
            button=ClickButton.RIGHT if step.get("button") == "right" else ClickButton.LEFT,
            count=step.get("count", 1)))), "click")

    def _set_value(self, w: Any, e: Any, value: str) -> None:
        self._ok(self._run(self.d.call_tool("set_value", json.dumps(
            {"pid": w.pid, "window_id": w.window_id, "element_token": e.element_token, "value": value}))),
            "set_value")

    def _bg_key(self, w: Any, key: str) -> None:
        """D39: one key, no modifiers, posted to this window (PostMessage) - the window is not
        activated; the key goes to whatever the app itself focused (dialog file name, rename box)."""
        self._ok(self._run(self.d.call_tool("press_key", json.dumps(
            {"pid": w.pid, "window_id": w.window_id, "key": key, "delivery_mode": "background"}))), "press_key")

    @staticmethod
    def _stale(x: Any) -> bool:
        return "stale" in str(x).lower()

    @staticmethod
    def _disabled(x: Any) -> bool:
        return "isenabled=false" in str(x).lower().replace(" ", "")

    def _wait_enabled(self, step: dict[str, Any]) -> tuple[Any, Any]:
        """⑤ T4: right after Notepad opened a file its 'Edit' menu reported IsEnabled=false and the
        driver refused the click. Exists is not enough to act: wait (within the step timeout) until
        the target is enabled."""
        t0, limit = time.perf_counter(), step.get("timeout_ms", 3000) / 1000
        while True:
            hit = self.find(step["target"])
            if hit and getattr(hit[1], "enabled", True) is not False:
                return hit
            if time.perf_counter() - t0 > limit:
                raise StepFailed("act", "target stays disabled" if hit else "target vanished between pre-check and action")
            time.sleep(POLL_S)

    def _key_window(self, step: dict[str, Any]) -> Any:
        """The recorded window of the app (e.g. 'Save as'), else its front-most window."""
        wins = self._app_windows(step.get("window_app"))
        title = (step.get("window_title") or "").strip().lower()
        pick = next((w for w in wins if (w.title or "").strip().lower() == title), None) if title else None
        if pick is None and not wins:
            raise StepFailed("act", f"no window for app {step.get('window_app')!r}")
        return pick or wins[0]

    def _keypad(self, step: dict[str, Any]) -> None:
        """D40: type by clicking one button per character (Calculator ignores background keys).
        One snapshot, then the clicks: element tokens stay valid until the next snapshot."""
        labels = []
        for ch in step["value"]:
            if ch not in step["keys"]:
                raise StepFailed("act", f"keypad: no button for {ch!r}")
            labels.append(step["keys"][ch])
        title = step.get("window_title")
        wins = self._app_windows(step.get("window_app"))
        wins = [w for w in wins if not title or (w.title or "") == title] or wins
        for w in wins:
            by: dict[str, list[Any]] = {}
            for e in self._safe_snapshot(w) or []:
                if e.role == "Button" and e.label:
                    by.setdefault(_ZW.sub("", e.label), []).append(e)
            if all(len(by.get(lb, [])) == 1 for lb in set(labels)):
                self._cache.clear()  # this snapshot made older tokens of the app stale
                for lb in labels:
                    self._bg_click(w, by[lb][0], {"count": 1})
                return
        raise StepFailed("act", f"keypad: buttons {sorted(set(labels))} not found exactly once")

    def act(self, step: dict[str, Any]) -> None:
        a = step["action"]
        if a == "read":
            return self._read(step)
        if a == "launch":
            self._launch(step)
            if step.get("settle"):  # D72: keys come next - let the new window finish loading first
                wins = self._app_windows(None)
                if wins:
                    self._settle(wins[0])
            return
        if a == "keypad":
            self._keypad(step)
            return
        if a in ("click", "set_value"):
            for attempt in (0, 1, 2):
                hit = self.find(step["target"], reuse=attempt == 0)
                if not hit:
                    raise StepFailed("act", "target vanished between pre-check and action")
                if getattr(hit[1], "enabled", True) is False:
                    hit = self._wait_enabled(step)
                w, e = hit
                if a == "click" and step.get("focus"):
                    # D21 corollary: a click that hands over to FOREGROUND keyboard steps must move
                    # keyboard focus; a background UIA click only selects (Explorer kept focus in the
                    # folder tree, so F2 never opened the file's rename box) -> real click at the
                    # element's CURRENT centre (read just now, never a recorded coordinate - D11)
                    import pyautogui

                    cx, cy = self._screen_center(w, e)
                    self._bring_front(w)
                    self.fallbacks += 1
                    pyautogui.click(cx, cy,
                                    clicks=step.get("count", 1),
                                    button="right" if step.get("button") == "right" else "left")
                    if step.get("settle"):
                        self._settle(w)
                    return
                try:
                    if a == "click" and e.role in TOGGLES and step.get("count", 1) == 1 \
                            and step.get("button", "left") == "left":
                        self._toggle_click(w, e, step)
                    elif a == "click":
                        self._bg_click(w, e, step)
                        if step.get("settle"):
                            self._settle(w)
                    else:
                        try:
                            self._set_value(w, e, step["value"])
                            if step.get("settle"):
                                self._settle(w)
                        except StepFailed as sf:
                            if step.get("combo") or ("option_not_found" not in str(sf)
                                                     and "combo" not in str(sf).lower()):
                                raise
                            # D15 fallback, wired for D68: an edit inside a combo box (Open dialog's
                            # file name) refuses set_value as "no such option" -> real click on the box's
                            # CURRENT centre, select all, paste
                            self._click_paste(w, e, step["value"])
                    return
                except Exception as ex:  # a token is bound to the app's latest snapshot -> re-find once
                    if attempt < 2 and (self._stale(ex) or self._disabled(ex)):
                        self._cache.clear()
                        if self._disabled(ex):  # enabled in our snapshot, refused by the driver: let it settle
                            time.sleep(0.2)
                        continue
                    raise
        if a == "type_text":
            # D21 (was D20): window-level typing goes to "whatever has focus", which only the foreground
            # knows reliably (background text landed in Explorer's file list, not the rename box)
            _, w = self._window_target(step.get("window_app"))
            self.fallbacks += 1
            self._foreground_paste(w, step["value"])
            return
        if a == "key":
            keys = [{"enter": "return", "super": "win", "control": "ctrl", "esc": "escape"}
                    .get(k.strip().lower(), k.strip().lower()) for k in step["value"].split("+")]
            if step.get("bg") and len(keys) == 1:
                self._bg_key(self._key_window(step), keys[0])  # D39
                return
            # D21: keyboard input depends on focus, which Cua can neither see nor set (D13) ->
            # keys without a background route go foreground. Background keys failed 4 ways in T2
            # (ignored Return, dropped Ctrl, misplaced text, flaky F2) before §11 mapped them.
            _, w = self._window_target(step.get("window_app"))
            self.fallbacks += 1
            self._foreground_keys(w, keys)
            return
        raise StepFailed("act", f"unsupported action {a!r}")

    # ---------------- main loop ----------------
    def replay(self, skill: dict[str, Any], params: dict[str, str], run_dir: Path,
               confirm: Any = "ask", fallback: Any = None, on_step: Any = None,
               learned: dict[int, tuple[float | None, float | None]] | None = None) -> ReplayResult:
        """confirm: "ask" | "auto" | "no" | a function, for steps that cannot be undone (marks.allowed).
        fallback: a reflex_replay.fallback.Fallback, or None for pure replay (stop at first mismatch).
        on_step(k) -> bool: called after each finished step; True stops here as done (cleaner probe, §8).
        learned: step -> (pre s, post s) adaptive timeouts (reflex.timeouts, §9); None = compiled."""
        import copy

        steps = copy.deepcopy(skill["steps"])  # raw working copy; repairs edit it (§7.4)
        params = dict(params)  # + {$var} values read during this replay (D37)
        missing = [k for k in skill["params"] if k not in params]
        r = ReplayResult(skill_id=skill["skill_id"], steps_total=len(steps))
        run_dir.mkdir(parents=True, exist_ok=True)
        t_start, self.t_wall = time.perf_counter(), time.time()
        k = 0
        last_post: set[str] = set()
        changed = False
        self._cache.clear()
        self._seen, self._seq, self._seeding = {}, 0, True  # windows already open = order 0
        self._app_windows(None)
        self._seeding = False
        apps = {a for st in steps for a in [(st.get("target") or {}).get("window_app") or st.get("window_app")] if a}
        key = lambda c, tgt: json.dumps({kk: (tgt if v == "@target" else v) for kk, v in c.items()},  # noqa: E731
                                        sort_keys=True, ensure_ascii=False)
        try:
            if missing:
                raise StepFailed("params", f"missing params {missing}")
            while k < len(steps):
                s = substitute(steps[k], params)
                if s.get("optional"):  # D44: only if its window is there right now (the post before waited)
                    try:
                        here = all(self._check(c, s.get("target")) for c in s.get("pre", []))
                    except StepFailed:
                        here = False
                    if not here:
                        r.step_times.append({"step": k, "action": s["action"], "skipped": "optional"})
                        k += 1
                        r.steps_done = k
                        last_post = set()
                        continue
                nxt = steps[k + 1] if k + 1 < len(steps) else None
                if s["action"] == "click" and nxt and nxt["action"] in ("key", "type_text") and not nxt.get("bg") \
                        and (s.get("target") or {}).get("role") not in INVOKE_ROLES:
                    s["focus"] = True
                tgt, to = s.get("target"), s.get("timeout_ms", 3000) / 1000
                rec: dict[str, Any] = {"step": k, "action": s["action"]}
                lp, lq = (learned or {}).get(k, (None, None))
                to_pre, to_post = lp or to, lq or to
                if s["action"] == "launch":
                    # D80: never learn a launch's wait down - start-up time varies far more than any
                    # other step's (Word after Edge: splash first, 'Open' list > 1 s learned timeout)
                    to_post = max(to_post, to)
                if learned:
                    rec["to"] = [to_pre, to_post]
                phase = "pre"
                prev_fg = self._fg()
                try:
                    # skip pre when the previous step's post verified the very same thing just now
                    pre = [c for c in s.get("pre", []) if key(c, tgt) not in last_post]
                    if len(pre) < len(s.get("pre", [])):
                        rec["pre_skipped"] = True
                    rec["pre_s"] = round(self.wait_for(pre, tgt, to_pre, "pre"), 3)
                    if s.get("side_effect") == "irreversible" and not marks.allowed(confirm, s, marks.says(s)):
                        r.needs_ok = marks.says(s)
                        raise StepFailed("confirm", f"not allowed: {r.needs_ok}")
                    if s.get("delay_s"):  # probe / manual tuning only
                        time.sleep(float(s["delay_s"]))
                    phase = "act"
                    ta, self.fallbacks = time.perf_counter(), 0
                    self.act(s)
                    rec["act_s"] = round(time.perf_counter() - ta, 3)
                    if s["action"] == "read":
                        params[reads.VAR_PREFIX + s["var"]] = rec["read"] = self.last_read
                    if self.fallbacks:
                        rec["fallback"] = "foreground"  # D21: keyboard steps run foreground
                    else:
                        self._give_back(prev_fg, apps, rec)  # D47
                    phase = "post"
                    rec["post_s"] = round(self.wait_for(s.get("post", []), tgt, to_post, "post"), 3)
                    if not self.fallbacks:
                        self._give_back(prev_fg, apps, rec)  # a late activation (menu closing, window opening)
                except StepFailed as e:
                    # probe (§8): the action ran and only the post failed - post(i) is the next
                    # step's pre, so junk after success fails here although the task is done
                    if on_step is not None and phase == "post" and e.phase == "post" and on_step(k):
                        r.step_times.append({**rec, "post_failed_task_done": True})
                        r.done_at, r.steps_done = k, k + 1
                        break
                    if e.phase == "act" and phase == "act" and "vanished" not in e.detail and "refused" not in e.detail:
                        raise
                    if fallback is None or e.phase not in ("find", "pre", "act", "post"):
                        raise
                    # §7: hand this step to Claude (second time in one replay -> takeover, D22)
                    real = [x for x in r.repairs if x["kind"] != "dismiss"]  # a closed popup is no mismatch
                    fx = fallback.handle(self, steps, k, s, e, params, run_dir, takeover=bool(real))
                    r.repairs.append(fx.summary())
                    r.model_calls += fx.model_calls
                    r.cost_usd += fx.cost_usd
                    if not fx.ok:
                        r.needs_ok = fx.needs_ok
                        raise StepFailed("fallback", f"{e} | fallback: {fx.reason or 'not repaired'}") from e
                    if fx.takeover:
                        r.takeover, r.ok = True, True
                        r.steps_done = len(steps)
                        break
                    from .fallback import apply_repair, rebind_steps

                    for rb in fx.rebinds:
                        steps, _ = rebind_steps(steps, rb["old"], rb["new"], params)
                    last_post = set()
                    self._cache.clear()
                    learned = None  # step indices may shift after a repair -> compiled timeouts
                    changed = changed or bool(fx.rebinds or fx.actions)
                    if (fx.rebinds or fx.transient) and not fx.actions and e.phase in ("find", "pre"):
                        r.step_times.append({**rec, "repair": fx.kind, "retry": True})
                        continue  # target fixed, the step itself never ran -> run it now
                    steps, k = apply_repair(steps, k, e.phase, fx.actions)
                    r.step_times.append({**rec, "repair": fx.kind})
                    r.steps_total = len(steps)
                    r.steps_done = k
                    continue
                last_post = {key(c, tgt) for c in s.get("post", [])}
                rest = steps[k + 1:]
                if s["action"] == "launch" and any(st["action"] == "type_text" or (
                        st["action"] == "key" and not st.get("bg")) for st in rest):
                    self._front_after_launch(rest, rec)  # only foreground keyboard steps need the front
                r.step_times.append(rec)
                if self.debug:
                    self._dump(run_dir, k, s)
                k += 1
                r.steps_done = k
                if on_step is not None and on_step(k - 1):
                    r.done_at = k - 1
                    break
            r.ok = True
            if r.repairs and not r.takeover and changed:  # a dismissed popup alone changes nothing (D45)
                r.repaired_steps = steps
        except StepFailed as e:
            r.failed_step, r.error = k, str(e)
            self._report(run_dir, {**skill, "steps": steps}, k, e)
            if self.debug and 0 <= k < len(steps):
                try:
                    self._dump(run_dir, k, substitute(steps[k], params))
                except Exception:
                    pass
        except Exception as e:  # driver errors etc. - still stop and report
            r.failed_step, r.error = k, f"{type(e).__name__}: {e}"
            self._report(run_dir, {**skill, "steps": steps}, k, StepFailed("crash", r.error))
        finally:
            r.elapsed_s = round(time.perf_counter() - t_start, 3)
            (run_dir / "replay.json").write_text(json.dumps(asdict(r), indent=2, ensure_ascii=False),
                                                 encoding="utf-8")
        return r

    def _dump(self, run_dir: Path, k: int, s: dict[str, Any]) -> None:
        """Debug: foreground window + every Edit / focused-looking element of the step's app."""
        import ctypes

        app = (s.get("target") or {}).get("window_app") or s.get("window_app") or "explorer.exe"
        out: dict[str, Any] = {"step": k, "action": s["action"], "value": s.get("value")}
        try:
            u32 = ctypes.windll.user32
            u32.GetForegroundWindow.restype = ctypes.c_void_p
            fg = u32.GetForegroundWindow()
            buf = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(ctypes.c_void_p(fg), buf, 256)
            out["foreground"] = buf.value
        except Exception as e:
            out["foreground"] = f"? {e}"
        wins = self._app_windows(app)
        if wins:
            w = wins[0]
            els = self._snapshot(w)
            out["front_window"] = w.title
            out["edits"] = [{"label": e.label, "value": e.value, "enabled": e.enabled}
                            for e in els if e.role == "Edit"]
            out["selected"] = [e.label for e in els if e.selected]
        with (run_dir / "debug.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(out, ensure_ascii=False) + "\n")
        try:
            import mss
            import mss.tools

            with mss.mss() as sct:
                shot = sct.grab(sct.monitors[1])
                mss.tools.to_png(shot.rgb, shot.size, output=str(run_dir / f"step_{k:02d}.png"))
        except Exception:
            pass

    def _report(self, run_dir: Path, skill: dict[str, Any], k: int, e: StepFailed) -> None:
        rep = {"skill_id": skill["skill_id"], "step": k,
               "step_def": skill["steps"][k] if 0 <= k < len(skill["steps"]) else None,
               "phase": e.phase, "detail": e.detail, **e.extra}
        try:
            rep["windows"] = [{"app": w.app_name, "title": w.title} for w in self._app_windows(None)][:15]
        except Exception:
            pass
        (run_dir / "report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
        try:
            import mss
            import mss.tools

            with mss.mss() as sct:
                shot = sct.grab(sct.monitors[1])
                mss.tools.to_png(shot.rgb, shot.size, output=str(run_dir / "fail.png"))
        except Exception:
            pass
