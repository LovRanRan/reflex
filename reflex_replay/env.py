"""Putting the desktop back between learn() trials (U5 -> D56).

Clean-up replays a user's task dozens of times, each with real side effects. Two resets:
  - Workdir: the folder the task works in is copied once before learning and restored before
    every trial (files only; refuses folders that are too big or look like a home / drive root).
  - Desktop: windows that appeared since learning started are closed. A process that did not exist
    then is killed (no "save changes?" prompt can block the next trial); a new window of a process
    that was already running (Explorer, ApplicationFrameHost for UWP apps) gets WM_CLOSE. The
    clipboard is emptied (T5: a cut file left there made "paste" pass on its own).
App state that lives elsewhere (settings, a browser profile) is the caller's setup() callable.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

MAX_FILES = 2000
MAX_BYTES = 200 * 1024 * 1024
NEVER_KILL = {"explorer.exe", "applicationframehost.exe", "dwm.exe", "csrss.exe", "winlogon.exe",
              "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
              "textinputhost.exe", "python.exe", "pythonw.exe", "code.exe", "windowsterminal.exe",
              "conhost.exe", "openconsole.exe", "claude.exe"}


class WorkdirError(Exception):
    pass


# ---------------- workdir ----------------
def check_workdir(workdir: Path) -> None:
    w = workdir.resolve()
    if not w.is_dir():
        raise WorkdirError(f"workdir {w} is not a folder")
    if w == Path.home().resolve() or w.parent == w:
        raise WorkdirError(f"workdir {w} is too broad (home or drive root) - use a dedicated folder")
    n = size = 0
    for p in w.rglob("*"):
        if p.is_file():
            n += 1
            size += p.stat().st_size
            if n > MAX_FILES or size > MAX_BYTES:
                raise WorkdirError(f"workdir {w} is too big to snapshot (> {MAX_FILES} files or "
                                   f"{MAX_BYTES // 2**20} MB) - use a smaller test folder")


def snapshot(workdir: Path, dest: Path) -> Path:
    check_workdir(workdir)
    if dest.exists():
        raise WorkdirError(f"snapshot {dest} already exists")
    shutil.copytree(workdir, dest, symlinks=True)
    return dest


def _force_rm(func, path, _exc):  # read-only files (T6-style tasks) block deletion on Windows
    os.chmod(path, stat.S_IWRITE)
    func(path)


def restore(workdir: Path, snap: Path) -> None:
    """Make workdir identical to snap: remove everything, copy back."""
    for p in workdir.iterdir():
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, onerror=_force_rm)
        else:
            try:
                p.unlink()
            except PermissionError:
                os.chmod(p, stat.S_IWRITE)
                p.unlink()
    shutil.copytree(snap, workdir, symlinks=True, dirs_exist_ok=True)


# ---------------- desktop ----------------
def plan_tidy(base_hwnds: set[int], base_pids: set[int],
              windows: list[tuple[int, int, str]], self_pids: set[int] = frozenset()) -> tuple[set[int], set[int]]:
    """windows: (hwnd, pid, exe) of visible top-level windows now -> (pids to kill, hwnds to close)."""
    kill, close = set(), set()
    for hwnd, pid, exe in windows:
        if hwnd in base_hwnds or pid in self_pids:
            continue
        if pid not in base_pids and exe.lower() not in NEVER_KILL:
            kill.add(pid)
        else:
            close.add(hwnd)
    return kill, close


class Desktop:
    """Baseline at creation; tidy() closes what appeared since (Windows only, no-op elsewhere)."""

    def __init__(self) -> None:
        self.on = sys.platform == "win32"
        self.base_hwnds = {h for h, _, _ in self._windows()} if self.on else set()
        self.base_pids = self._pids() if self.on else set()
        self.self_pids = {os.getpid(), os.getppid()}

    def tidy(self) -> dict[str, int]:
        if not self.on:
            return {"killed": 0, "closed": 0}
        wins = self._windows()
        kill, close = plan_tidy(self.base_hwnds, self.base_pids, wins, self.self_pids)
        import ctypes

        # D75: ask first (WM_CLOSE to every new window), force only what is still running after 2 s -
        # a killed Edge shows 'Restore pages' next time and restores the old tabs
        for h, pid, _ in wins:
            if h in close or pid in kill:
                ctypes.windll.user32.PostMessageW(ctypes.c_void_p(h), 0x0010, 0, 0)  # WM_CLOSE
        if kill:
            t0 = time.time()
            while time.time() - t0 < 2.0 and kill & self._pids():
                time.sleep(0.2)
            for pid in kill & self._pids():
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
        if kill or close:
            time.sleep(0.8)
        empty_clipboard()
        return {"killed": len(kill), "closed": len(close)}

    @staticmethod
    def _pids() -> set[int]:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             errors="replace").stdout
        pids = set()
        for line in out.splitlines():
            parts = [x.strip('"') for x in line.split('","')]
            if len(parts) > 1 and parts[1].strip('"').isdigit():
                pids.add(int(parts[1].strip('"')))
        return pids

    @staticmethod
    def _windows() -> list[tuple[int, int, str]]:
        import ctypes
        from ctypes import wintypes

        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        found: list[tuple[int, int, str]] = []

        def exe_of(pid: int) -> str:
            h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(520)
                n = wintypes.DWORD(520)
                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    return Path(buf.value).name
                return ""
            finally:
                k32.CloseHandle(h)

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def cb(h, _):
            if u32.IsWindowVisible(ctypes.c_void_p(h)) and u32.GetWindowTextLengthW(ctypes.c_void_p(h)) > 0:
                pid = wintypes.DWORD()
                u32.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid))
                found.append((int(h), int(pid.value), exe_of(int(pid.value))))
            return True

        u32.EnumWindows(cb, 0)
        return found


def empty_clipboard() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    u32 = ctypes.windll.user32
    for _ in range(10):
        if u32.OpenClipboard(None):
            try:
                u32.EmptyClipboard()
            finally:
                u32.CloseClipboard()
            return
        time.sleep(0.05)
