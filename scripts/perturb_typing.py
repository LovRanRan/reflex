"""Typing perturbation helper (DESIGN §12, D43): a window that a "user" keeps typing into during a replay.

  python scripts\\perturb_typing.py <stop file> <result json> <ready file>
Opens a small Tk window, takes the foreground once, then types a fixed ASCII sentence with real
keystrokes (SendInput, Unicode packets: not touched by an IME) every 50 ms until <stop file> exists.
Each keystroke is only sent while this window is in the foreground; when it is not, that character
counts as 'stolen' (the replay took the focus) and is still sent, like a real user would keep typing.
Result: {"typed", "got", "stolen", "fg_titles"} - got must equal typed and stolen must be 0.
"""

from __future__ import annotations

import ctypes
import json
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

TEXT = "the quick brown fox jumps over the lazy dog 0123456789. "
u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
u32.GetForegroundWindow.restype = ctypes.c_void_p
KEYEVENTF_UNICODE, KEYEVENTF_KEYUP = 0x4, 0x2


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def send_char(ch: str) -> None:
    down = INPUT(type=1, ki=KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE, 0, 0))
    up = INPUT(type=1, ki=KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0))
    arr = (INPUT * 2)(down, up)
    u32.SendInput(2, arr, ctypes.sizeof(INPUT))


def title(h) -> str:
    buf = ctypes.create_unicode_buffer(256)
    u32.GetWindowTextW(ctypes.c_void_p(h), buf, 256)
    return buf.value


def bring_front(hwnd: int) -> bool:
    fg = u32.GetForegroundWindow()
    fg_tid = u32.GetWindowThreadProcessId(ctypes.c_void_p(fg), None) if fg else 0
    me = k32.GetCurrentThreadId()
    att = bool(fg_tid) and fg_tid != me and u32.AttachThreadInput(me, fg_tid, True)
    try:
        u32.BringWindowToTop(ctypes.c_void_p(hwnd))
        u32.SetForegroundWindow(ctypes.c_void_p(hwnd))
    finally:
        if att:
            u32.AttachThreadInput(me, fg_tid, False)
    time.sleep(0.2)
    return u32.GetForegroundWindow() == hwnd


def main() -> None:
    stop, out, ready = (Path(a) for a in sys.argv[1:4])
    root = tk.Tk()
    root.title("Reflex typing target")
    root.geometry("520x260+40+40")
    txt = tk.Text(root, width=60, height=12)
    txt.pack(fill="both", expand=True)
    state = {"typed": [], "stolen": 0, "fg": []}

    root.update()
    hwnd = int(root.wm_frame(), 16)  # read in the Tk thread

    def typer() -> None:
        time.sleep(0.5)
        root.after(0, lambda: (root.focus_force(), txt.focus_set()))
        for _ in range(20):
            if bring_front(hwnd):
                break
        ready.write_text("ready", encoding="utf-8")
        i = 0
        while not stop.exists():
            fg = u32.GetForegroundWindow()
            if fg != hwnd:
                state["stolen"] += 1
                t = title(fg)
                if t not in state["fg"]:
                    state["fg"].append(t)
            ch = TEXT[i % len(TEXT)]
            send_char(ch)
            state["typed"].append(ch)
            i += 1
            time.sleep(0.05)
        time.sleep(0.6)  # let the last keystrokes land
        root.after(0, finish)

    def finish() -> None:
        out.write_text(json.dumps({"typed": "".join(state["typed"]), "got": txt.get("1.0", "end-1c"),
                                   "stolen": state["stolen"], "fg_titles": state["fg"]}, ensure_ascii=False),
                       encoding="utf-8")
        root.destroy()

    threading.Thread(target=typer, daemon=True).start()
    root.mainloop()


if __name__ == "__main__":
    main()
