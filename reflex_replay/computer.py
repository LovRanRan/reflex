"""Screenshot + pixel-input backend for Claude's `computer_toolset_20260801`.

This is the *classic* computer-use baseline Reflex is compared against:
every step = screenshot -> model -> pixel action. Uses mss (capture) + pyautogui (input).
"""

from __future__ import annotations

import base64
import ctypes
import io
import sys
import time
from typing import Any, Protocol

# Windows: make the process DPI-aware so screenshot pixels == input pixels.
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


class Computer(Protocol):
    def execute(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        """Run one toolset member; return tool_result content blocks. Raise on failure."""
        ...


# Claude (xdotool-style) key names -> pyautogui names
_KEYMAP = {
    "return": "enter", "enter": "enter", "escape": "esc", "esc": "esc",
    "backspace": "backspace", "tab": "tab", "delete": "delete", "space": "space",
    "super": "win", "cmd": "win", "meta": "win", "win": "win",
    "page_up": "pageup", "page_down": "pagedown", "pageup": "pageup", "pagedown": "pagedown",
    "home": "home", "end": "end", "up": "up", "down": "down", "left": "left", "right": "right",
    "ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift",
}


def _keys(combo: str) -> list[str]:
    return [_KEYMAP.get(k.strip().lower(), k.strip().lower()) for k in combo.split("+") if k.strip()]


# ---- typing without the clipboard ----
def clipboard_has_files() -> bool:
    """Files were cut or copied. Pasting text would replace them and only text can be put back, so the cut was
    lost (desktop smoke 2, 2026-12-06: cut three files, name a new folder, paste -> nothing to paste)."""
    return sys.platform == "win32" and bool(ctypes.windll.user32.IsClipboardFormatAvailable(15))  # CF_HDROP


def key_events(text: str) -> list[tuple[int, int, int]]:
    """(virtual key, scan code, flags) for SendInput: each UTF-16 unit as a Unicode key (an IME does not see it),
    a line break as Enter."""
    out: list[tuple[int, int, int]] = []
    for ch in text.replace("\r\n", "\n"):
        if ch == "\n":
            out += [(0x0D, 0, 0), (0x0D, 0, 2)]
            continue
        raw = ch.encode("utf-16-le")
        units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
        out += [(0, u, 4) for u in units] + [(0, u, 6) for u in units]  # KEYEVENTF_UNICODE, | KEYEVENTF_KEYUP
    return out


class _Key(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("extra", ctypes.c_void_p)]


class _Union(ctypes.Union):
    _fields_ = [("key", _Key), ("size_of_mouse_input", ctypes.c_byte * (32 if ctypes.sizeof(ctypes.c_void_p) == 8 else 24))]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _Union)]


def type_unicode(text: str) -> None:
    ev = key_events(text)
    arr = (_Input * len(ev))(*[_Input(1, _Union(key=_Key(vk, scan, flags, 0, None))) for vk, scan, flags in ev])
    if ctypes.windll.user32.SendInput(len(ev), arr, ctypes.sizeof(_Input)) != len(ev):
        raise OSError("Windows did not accept the typed text")


class ScreenshotComputer:
    def __init__(self, max_width: int = 1280, settle_s: float = 0.5) -> None:
        # Wait before each screenshot so the UI can finish reacting to the previous action.
        # Without it the model sees a stale screen ("Enter didn't register") and retries.
        self.settle_s = settle_s
        import mss
        import pyautogui

        pyautogui.FAILSAFE = True  # slam mouse into top-left corner to abort
        pyautogui.PAUSE = 0.0
        self._pg = pyautogui
        self._sct = mss.mss()
        mon = self._sct.monitors[1]
        self.screen_w, self.screen_h = mon["width"], mon["height"]
        self.scale = min(1.0, max_width / self.screen_w)  # model px = screen px * scale
        self.model_w = int(self.screen_w * self.scale)
        self.model_h = int(self.screen_h * self.scale)

    # ---- helpers ----
    def _to_screen(self, xy: list[int] | None) -> tuple[int, int] | None:
        if not xy:
            return None
        return int(xy[0] / self.scale), int(xy[1] / self.scale)

    def _grab(self):
        from PIL import Image

        raw = self._sct.grab(self._sct.monitors[1])
        return Image.frombytes("RGB", raw.size, raw.rgb)

    @staticmethod
    def _png_block(img) -> dict[str, Any]:
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        data = base64.b64encode(buf.getvalue()).decode()
        return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}

    def screenshot_block(self) -> dict[str, Any]:
        img = self._grab()
        if self.scale < 1.0:
            img = img.resize((self.model_w, self.model_h))
        return self._png_block(img)

    def _click(self, args: dict[str, Any], clicks: int = 1, button: str = "left") -> None:
        pos = self._to_screen(args.get("coordinate"))
        mods = _keys(args["text"]) if args.get("text") else []
        for m in mods:
            self._pg.keyDown(m)
        try:
            if pos:
                self._pg.click(*pos, clicks=clicks, button=button)
            else:
                self._pg.click(clicks=clicks, button=button)
        finally:
            for m in reversed(mods):
                self._pg.keyUp(m)

    def _paste(self, text: str) -> None:
        """Type via clipboard + Ctrl+V: bypasses the IME (e.g. Chinese input) and supports Unicode.
        The user's previous clipboard text is restored afterwards."""
        import pyperclip

        if clipboard_has_files():
            type_unicode(text)
            return
        try:
            previous = pyperclip.paste()
        except Exception:
            previous = None
        # Claude's `type` follows xdotool semantics: "\n" means pressing Enter. Pasting it raw put a
        # newline CHARACTER into single-line fields ("notepad\n" in Run -> "cannot find", invalid
        # file names, rename errors) and slowed the baseline (bug found 2026-11-30, baseline v3).
        parts = text.replace("\r\n", "\n").split("\n")
        for i, part in enumerate(parts):
            if part:
                pyperclip.copy(part)
                self._pg.hotkey("ctrl", "v")
                time.sleep(0.05)  # let the target app read the clipboard before the next change
            if i < len(parts) - 1:
                self._pg.press("enter")
        if previous is not None:
            pyperclip.copy(previous)

    # ---- dispatcher ----
    def execute(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        pg = self._pg
        ok = [{"type": "text", "text": "OK"}]
        if name == "screenshot":
            time.sleep(self.settle_s)
            return [self.screenshot_block()]
        if name == "zoom":
            x0, y0, x1, y1 = (int(v / self.scale) for v in args["region"])
            return [self._png_block(self._grab().crop((x0, y0, x1, y1)))]
        if name == "left_click":
            self._click(args); return ok
        if name == "right_click":
            self._click(args, button="right"); return ok
        if name == "middle_click":
            self._click(args, button="middle"); return ok
        if name == "double_click":
            self._click(args, clicks=2); return ok
        if name == "triple_click":
            self._click(args, clicks=3); return ok
        if name == "mouse_move":
            pg.moveTo(*self._to_screen(args["coordinate"])); return ok
        if name == "left_click_drag":
            pg.moveTo(*self._to_screen(args["start_coordinate"]))
            pg.dragTo(*self._to_screen(args["coordinate"]), duration=0.3, button="left"); return ok
        if name == "left_mouse_down":
            pg.mouseDown(); return ok
        if name == "left_mouse_up":
            pg.mouseUp(); return ok
        if name == "cursor_position":
            x, y = pg.position()
            return [{"type": "text", "text": f"X={int(x * self.scale)}, Y={int(y * self.scale)}"}]
        if name == "scroll":
            if args.get("coordinate"):
                pg.moveTo(*self._to_screen(args["coordinate"]))
            amt = int(args.get("scroll_amount", 3))
            d = args["scroll_direction"]
            if d in ("up", "down"):
                pg.scroll(120 * amt * (1 if d == "up" else -1))
            else:
                pg.hscroll(120 * amt * (1 if d == "right" else -1))
            return ok
        if name == "type":
            self._paste(args["text"]); return ok
        if name == "key":
            for _ in range(int(args.get("repeat", 1))):
                pg.hotkey(*_keys(args["text"]))
            return ok
        if name == "hold_key":
            keys = _keys(args["text"])
            for k in keys:
                pg.keyDown(k)
            time.sleep(float(args["duration"]))
            for k in reversed(keys):
                pg.keyUp(k)
            return ok
        if name == "wait":
            time.sleep(float(args["duration"])); return ok
        raise ValueError(f"Unknown computer tool: {name}")
