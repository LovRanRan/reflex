"""Perturbations during a replay (DESIGN §12, D43). Windows only; used by scripts/replay.py --perturb.

  popup   after step 1 another app (python.exe) shows a top-most message box that grabs the foreground
  move    after step 1 and halfway: every window of the skill's apps jumps by (+180, +120)
  shrink  after each launch: the skill's app windows are restored and resized to 560 x 520
          (Explorer folds command-bar buttons into '更多选项' when narrow)
  typing  a separate window (scripts/perturb_typing.py) is typed into with real keystrokes for the
          whole replay; passes only if every character arrived there and focus was never taken away

Each perturbation: before(rp) / on_step(rp, k, skill) -> False (never stops the replay) / after() -> (ok, note).
"""

from __future__ import annotations

import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x2, 0x4, 0x10
SW_SHOWNOACTIVATE = 4


class _Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _apps(skill: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for s in skill["steps"]:
        a = (s.get("target") or {}).get("window_app") or s.get("window_app")
        if a and a not in out:
            out.append(a)
    return out


class Perturb:
    KINDS = ("popup", "move", "shrink", "typing")

    def __init__(self, kind: str, run_dir: Path) -> None:
        assert kind in self.KINDS, kind
        self.kind, self.run_dir = kind, run_dir
        self.done: set[str] = set()
        self.notes: list[str] = []
        self.proc: subprocess.Popen | None = None
        self.u32 = ctypes.windll.user32 if sys.platform == "win32" else None

    # ---------------- hooks ----------------
    def before(self, rp: Any) -> None:
        if self.kind == "typing":
            self.run_dir.mkdir(parents=True, exist_ok=True)
            self.stop, self.out, self.ready = (self.run_dir / f"typing.{x}" for x in ("stop", "json", "ready"))
            for f in (self.stop, self.out, self.ready):
                f.unlink(missing_ok=True)
            self.proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "perturb_typing.py"),
                                          str(self.stop), str(self.out), str(self.ready)], cwd=ROOT)
            t0 = time.time()
            while not self.ready.exists():
                if time.time() - t0 > 15 or self.proc.poll() is not None:
                    raise RuntimeError("typing helper did not become ready (focus?)")
                time.sleep(0.1)

    def _fg_title(self) -> str:
        self.u32.GetForegroundWindow.restype = ctypes.c_void_p
        h = self.u32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        self.u32.GetWindowTextW(ctypes.c_void_p(h), buf, 256)
        return buf.value

    def on_step(self, rp: Any, k: int, skill: dict[str, Any]) -> bool:
        steps = skill["steps"]
        if self.kind == "typing":  # which step left another window in front (diagnosis)
            t = self._fg_title()
            if t != "Reflex typing target":
                self.notes.append(f"after step {k} ({steps[k]['action']}"
                                  f" {(steps[k].get('target') or {}).get('label') or steps[k].get('value', '')}): fg={t!r}")
        try:
            if self.kind == "popup" and k >= 1 and "popup" not in self.done:
                self.done.add("popup")
                code = ("import ctypes; ctypes.windll.user32.MessageBoxW(0, 'Reflex perturbation: an unrelated "
                        "app popped up', 'Reflex popup', 0x40000 | 0x10000)")
                self.proc = subprocess.Popen([sys.executable, "-c", code], creationflags=0x08000000)
                time.sleep(0.4)
                self.notes.append(f"popup after step {k}")
            elif self.kind == "move" and k in (1, len(steps) // 2) and f"move{k}" not in self.done:
                self.done.add(f"move{k}")
                n = self._each_window(rp, skill, self._move)
                self.notes.append(f"moved {n} windows after step {k}")
            elif self.kind == "shrink" and 0 <= k < len(steps) and steps[k]["action"] == "launch" \
                    and f"shrink{k}" not in self.done:
                self.done.add(f"shrink{k}")
                time.sleep(0.3)
                n = self._each_window(rp, skill, self._shrink)
                self.notes.append(f"shrank {n} windows after step {k}")
        except Exception as e:  # noqa: BLE001 - a perturbation must never crash the replay
            self.notes.append(f"{self.kind} error after step {k}: {e}")
        return False

    def after(self) -> tuple[bool, str]:
        ok = True
        if self.kind == "typing" and self.proc:
            self.stop.write_text("stop", encoding="utf-8")
            t0 = time.time()
            while not self.out.exists() and time.time() - t0 < 15:
                time.sleep(0.1)
            try:
                res = json.loads(self.out.read_text(encoding="utf-8"))
                lost = len(res["typed"]) - len(res["got"]) if res["got"] != res["typed"] else 0
                ok = res["got"] == res["typed"] and res["stolen"] == 0
                self.notes.append(f"typed {len(res['typed'])}, arrived {len(res['got'])} (missing {lost}), "
                                  f"keystrokes while focus elsewhere {res['stolen']}"
                                  + (f", foreground seen: {res['fg_titles'][:5]}" if res["fg_titles"] else ""))
            except Exception as e:  # noqa: BLE001
                ok = False
                self.notes.append(f"typing result unreadable: {e}")
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        return ok, "; ".join(self.notes)

    # ---------------- window helpers ----------------
    def _each_window(self, rp: Any, skill: dict[str, Any], fn) -> int:
        n = 0
        for app in _apps(skill):
            for w in rp._app_windows(app):
                fn(w.window_id)
                n += 1
        return n

    def _move(self, hwnd: int) -> None:
        r = _Rect()
        self.u32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(r))
        self.u32.SetWindowPos(ctypes.c_void_p(hwnd), None, r.left + 180, r.top + 120, 0, 0,
                              SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

    def _shrink(self, hwnd: int) -> None:
        self.u32.ShowWindow(ctypes.c_void_p(hwnd), SW_SHOWNOACTIVATE)  # un-maximize without activating
        self.u32.SetWindowPos(ctypes.c_void_p(hwnd), None, 0, 0, 560, 520, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE)
