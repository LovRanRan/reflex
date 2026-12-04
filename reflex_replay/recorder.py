"""Recorder: wraps the cold-start computer and logs which UIA element each action touched.

Writes <run_dir>/record.jsonl, one line per executed action:
  click-type actions -> the element under the click point (captured BEFORE the click),
                        plus its ancestor path (root -> element) and the window it lives in
  type               -> the foreground window, and (AFTER typing) elements whose value now
                        contains the typed text = the box the text actually went into
  key                -> the foreground window
Screenshots / waits / zoom are logged with no capture (the compiler drops them).

Capture uses Cua Driver (role / label / value / frame; no AutomationId, no focus - see D13).
A capture error never breaks the run: it is written into the record and the action proceeds.
Capture adds ~0.1-0.3 s per action, so recorded runs are NOT used as the timing baseline.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import sys
import time
from pathlib import Path
from typing import Any

from .computer import ScreenshotComputer

CLICKS = {"left_click", "right_click", "middle_click", "double_click", "triple_click"}
NO_CAPTURE = {"screenshot", "wait", "zoom", "cursor_position", "mouse_move"}
MAX_PATH = 12  # ancestor levels kept


def _contains(fr: Any, x: float, y: float, dx: float = 0.0, dy: float = 0.0) -> bool:
    return fr is not None and fr.x + dx <= x <= fr.x + dx + fr.w and fr.y + dy <= y <= fr.y + dy + fr.h


def _el(e: Any) -> dict[str, Any]:
    fr = e.frame
    return {
        "index": e.element_index, "role": e.role, "label": e.label, "value": e.value,
        "enabled": e.enabled, "actions": e.actions, "depth": e.depth,
        "frame": [fr.x, fr.y, fr.w, fr.h] if fr else None,
    }


class RecordingComputer(ScreenshotComputer):
    def __init__(self, **kw: Any) -> None:
        super().__init__(**kw)
        from cua_driver import CuaDriver

        self._loop = asyncio.new_event_loop()
        self._driver = CuaDriver.create()
        self._fh = None
        self._seq = 0

    # ---- lifecycle ----
    def start(self, run_dir: Path) -> None:
        """Begin a new record file (call once per run, before run_task)."""
        self.stop()
        run_dir.mkdir(parents=True, exist_ok=True)
        self._fh = (run_dir / "record.jsonl").open("w", encoding="utf-8")
        self._seq = 0

    def stop(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None

    def close(self) -> None:
        self.stop()
        try:
            self._run(self._driver.shutdown())
        finally:
            self._loop.close()

    def _run(self, coro):
        return self._loop.run_until_complete(coro)

    # ---- window helpers ----
    def _windows(self) -> list[Any]:
        from cua_driver import ListWindowsInput

        return list(self._run(self._driver.list_windows(
            ListWindowsInput(pid=None, on_screen_only=True))).windows)

    def _window_at(self, x: int, y: int) -> tuple[Any, str]:
        """Window under a screen point. Prefer Win32 WindowFromPoint -> root HWND == window_id;
        fall back to the front-most (lowest z_index) on-screen window containing the point."""
        wins = self._windows()
        if sys.platform == "win32":
            u32 = ctypes.windll.user32

            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            u32.WindowFromPoint.restype = ctypes.c_void_p
            u32.GetAncestor.restype = ctypes.c_void_p
            u32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            hwnd = u32.GetAncestor(u32.WindowFromPoint(POINT(x, y)), 2)  # GA_ROOT
            for w in wins:
                if hwnd and w.window_id == hwnd:
                    return w, "hwnd"
        hits = [w for w in wins if w.bounds.x <= x <= w.bounds.x + w.bounds.width
                and w.bounds.y <= y <= w.bounds.y + w.bounds.height]
        if not hits:
            raise RuntimeError(f"no on-screen window contains ({x},{y})")
        hits.sort(key=lambda w: w.z_index if w.z_index is not None else 1 << 30)
        return hits[0], "z_index"

    def _foreground(self) -> tuple[Any | None, str]:
        wins = self._windows()
        if sys.platform == "win32":
            u32 = ctypes.windll.user32
            u32.GetForegroundWindow.restype = ctypes.c_void_p
            hwnd = u32.GetForegroundWindow()
            for w in wins:
                if hwnd and w.window_id == hwnd:
                    return w, "hwnd"
        wins.sort(key=lambda w: w.z_index if w.z_index is not None else 1 << 30)
        return (wins[0] if wins else None), "z_index"

    def _snapshot(self, w: Any) -> Any:
        from cua_driver import GetWindowStateInput

        st = self._run(self._driver.get_window_state(GetWindowStateInput(
            pid=w.pid, window_id=w.window_id, session=None, query=None,
            include_accessibility_tree=True, include_screenshot=False,
            screenshot_out_file=None, max_elements=None, max_depth=None,
            max_dimension=None, max_image_dimension=None)))
        return st

    @staticmethod
    def _win(w: Any, how: str) -> dict[str, Any]:
        return {"pid": w.pid, "window_id": w.window_id, "app": w.app_name, "title": w.title,
                "bounds": [w.bounds.x, w.bounds.y, w.bounds.width, w.bounds.height], "match": how}

    # ---- captures ----
    def _capture_point(self, x: int, y: int) -> dict[str, Any]:
        w, how = self._window_at(x, y)
        st = self._snapshot(w)
        els = st.elements or []
        hits, space = [e for e in els if _contains(e.frame, x, y)], "screen"
        if not hits:  # frames may be window-relative
            hits = [e for e in els if _contains(e.frame, x, y, w.bounds.x, w.bounds.y)]
            space = "window"
        out: dict[str, Any] = {"window": self._win(w, how), "point": [x, y],
                               "snapshot_degraded": bool(st.degraded or st.truncated),
                               "element_count": len(els)}
        if not hits:
            out["element"] = None
            return out
        hit = min(hits, key=lambda e: e.frame.w * e.frame.h)
        by_idx = {e.element_index: e for e in els}
        path, cur = [], hit
        while cur is not None and len(path) < MAX_PATH:
            path.append({"role": cur.role, "label": cur.label})
            cur = by_idx.get(cur.parent_index) if cur.parent_index is not None else None
        out.update(coord_space=space, element=_el(hit), path=list(reversed(path)),
                   same_label_role=sum(1 for e in els if e.role == hit.role and e.label == hit.label))
        return out

    def _capture_typed(self, text: str) -> dict[str, Any]:
        w, how = self._foreground()
        if w is None:
            return {"window": None}
        st = self._snapshot(w)
        needle = next((ln.strip() for ln in reversed(text.splitlines()) if ln.strip()), "")
        into = [_el(e) for e in (st.elements or []) if needle and needle in (e.value or "")]
        return {"window": self._win(w, how), "needle": needle, "typed_into": into[:5]}

    def _capture_foreground(self) -> dict[str, Any]:
        w, how = self._foreground()
        return {"window": self._win(w, how) if w else None}

    # ---- dispatcher ----
    def execute(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        text = args.get("text", "") if name == "type" else ""
        if text.endswith("\n") and text.rstrip("\n"):
            # D63: 'path\n' in a Save as box: the Enter closes the dialog before the box can be
            # seen, so the compiler had no box and fell back to a foreground paste. Typing first,
            # capturing, then Return as its own key gives set_value on the box + a Return step.
            out = self._execute_one("type", {**args, "text": text.rstrip("\n")})
            for _ in range(len(text) - len(text.rstrip("\n"))):
                self._execute_one("key", {"text": "Return"})
            return out
        return self._execute_one(name, args)

    def _combo_value(self) -> dict[str, Any] | None:
        """D69: value of the combo box clicked by the previous action, read now (after its popup
        list closed). The popup itself is invisible to the recorder (seen as the desktop under it)."""
        pend = getattr(self, "_pending_combo", None)
        if not pend:
            return None
        wid, label, left = pend
        # read before each of the next TWO actions: the first is usually the pick in the list itself
        # (value still old), the second comes after it (value = the pick) - the compiler takes the last
        self._pending_combo = (wid, label, left - 1) if left > 1 else None
        w = next((x for x in self._windows() if x.window_id == wid), None)
        if w is None:
            return None
        for e in self._snapshot(w).elements or []:
            if e.role == "ComboBox" and e.label == label:
                return {"label": label, "value": e.value}
        return None

    def _execute_one(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        combo = None
        if name not in ("screenshot", "zoom", "wait", "cursor_position"):
            try:
                combo = self._combo_value()
            except Exception:
                combo = None
        rec: dict[str, Any] = {"seq": self._seq, "t": round(time.time(), 3), "name": name,
                               "args": args}
        self._seq += 1
        t0 = time.perf_counter()
        try:
            if name in CLICKS and args.get("coordinate"):
                rec["before"] = self._capture_point(*self._to_screen(args["coordinate"]))
            elif name == "key":
                rec["before"] = self._capture_foreground()
        except Exception as e:
            rec["capture_error"] = f"{type(e).__name__}: {e}"
        rec["capture_ms"] = round((time.perf_counter() - t0) * 1000)
        if combo:
            rec["combo_before"] = combo  # the previous click's combo box, after its list closed (D69)
        el = (rec.get("before") or {}).get("element") or {}
        path = (rec.get("before") or {}).get("path") or []
        combo_label = el.get("label") if el.get("role") == "ComboBox" else (
            path[-2].get("label") if len(path) >= 2 and path[-2].get("role") == "ComboBox" else None)
        if name in CLICKS and combo_label is not None:  # the box itself or its drop-down button (Word)
            self._pending_combo = ((rec["before"].get("window") or {}).get("window_id"), combo_label, 2)

        try:
            result = super().execute(name, args)
            rec["status"] = "ok"
        except Exception as e:
            rec["status"] = f"error: {e}"
            self._write(rec)
            raise

        if name in CLICKS and el.get("role") == "CheckBox":
            try:  # D78: the state the user left the box in (Win32 boxes answer BM_GETCHECK)
                from types import SimpleNamespace

                from .replay import Replayer

                time.sleep(0.15)
                wid = (rec["before"].get("window") or {}).get("window_id")
                st = Replayer._check_state(SimpleNamespace(window_id=wid), el.get("label")) if wid else None
                if st is not None:
                    rec["after"] = {**(rec.get("after") or {}), "checked": st}
            except Exception as e:
                rec["capture_error"] = f"checked: {type(e).__name__}: {e}"
        if name == "type":
            t1 = time.perf_counter()
            try:
                time.sleep(0.1)  # let the app apply the paste before reading values
                rec["after"] = self._capture_typed(args.get("text", ""))
            except Exception as e:
                rec["capture_error"] = f"{type(e).__name__}: {e}"
            rec["capture_ms"] += round((time.perf_counter() - t1) * 1000)
        self._write(rec)
        return result

    def _write(self, rec: dict[str, Any]) -> None:
        if self._fh:
            self._fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            self._fh.flush()
