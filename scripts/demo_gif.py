"""README demo GIF (⑤): a skill replays in the background while a "user" keeps typing in another window.

  python scripts\\demo_gif.py                 # T3 -> docs/demo.gif
  python scripts\\demo_gif.py --task T4 --out docs\\demo_t4.gif
Hands off ~15 s. Privacy: only the typing window, Calculator and Notepad's main window are kept;
everything else (desktop icons, taskbar, other apps, the Save as dialog whose sidebar shows drives /
accounts) is painted white in every frame. Look at the GIF before publishing it.
"""

from __future__ import annotations

import argparse
import ctypes
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reflex_replay import bench  # noqa: E402
from reflex_replay import skills as store  # noqa: E402
from reflex_replay.perturb import Perturb  # noqa: E402
from reflex_replay.replay import Replayer  # noqa: E402

KEEP = [re.compile(p) for p in (r"^Reflex typing target$", r"^Calculator$", r" - Notepad$")]


class _Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


DIALOG = re.compile(r"^(Save as|另存为)$")


def windows_z() -> list[tuple[tuple[int, int, int, int], str]]:
    """Visible, un-cloaked top-level windows, TOP first: (rect, kind) with kind keep / dialog / other."""
    u32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    out: list[tuple[tuple[int, int, int, int], str]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, _):
        if not u32.IsWindowVisible(ctypes.c_void_p(h)) or u32.IsIconic(ctypes.c_void_p(h)):
            return True
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(ctypes.c_void_p(h), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:
            return True
        buf = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(ctypes.c_void_p(h), buf, 256)
        r = _Rect()  # the visible frame: GetWindowRect includes ~7 px invisible borders (other windows show through)
        if dwm.DwmGetWindowAttribute(ctypes.c_void_p(h), 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
            u32.GetWindowRect(ctypes.c_void_p(h), ctypes.byref(r))
        if r.right - r.left < 20 or r.bottom - r.top < 20:
            return True
        kind = "keep" if any(p.search(buf.value) for p in KEEP) else "dialog" if DIALOG.search(buf.value) else "other"
        out.append(((r.left, r.top, r.right, r.bottom), kind))
        return True

    u32.EnumWindows(cb, 0)
    return out


def work_area() -> tuple[int, int, int, int]:
    r = _Rect()
    ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA: no taskbar
    return r.left, r.top, r.right, r.bottom


def main() -> None:
    import mss
    from PIL import Image, ImageDraw, ImageFont

    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="T3", choices=sorted(bench.TASKS))
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "demo.gif")
    ap.add_argument("--fps", type=float, default=8)
    ap.add_argument("--width", type=int, default=960)
    a = ap.parse_args()
    if bench.running("notepad.exe"):
        sys.exit("Notepad is open. Close it yourself first.")

    pre = bench.skill_preset(a.task)
    skill, spath, _ = store.load(ROOT / "skills", pre["id"])
    run_dir = ROOT / "runs" / f"demo_{time.strftime('%Y%m%d-%H%M%S')}"
    rp = Replayer()
    frames: list[tuple[float, Image.Image, list]] = []
    stop = threading.Event()

    def capture() -> None:
        with mss.mss() as sct:
            mon = sct.monitors[1]
            while not stop.is_set():
                t = time.perf_counter()
                raw = sct.grab(mon)
                frames.append((t, Image.frombytes("RGB", raw.size, raw.rgb), windows_z()))
                time.sleep(max(0.0, 1 / a.fps - (time.perf_counter() - t)))

    pt = Perturb("typing", run_dir)
    try:
        bench.close_test_apps()
        bench.TASKS[a.task].setup()
        time.sleep(1.0)
        pt.before(rp)
        th = threading.Thread(target=capture, daemon=True)
        th.start()
        time.sleep(1.0)  # the typing starts on its own first
        t0 = time.perf_counter()
        r = rp.replay(skill, pre["params"], run_dir / "replay", confirm="auto")
        replay_s = time.perf_counter() - t0
        time.sleep(1.5)
        stop.set()
        th.join()
        pok, pnote = pt.after()
    finally:
        bench.close_test_apps()
        rp.close()
    ok, why = bench.TASKS[a.task].check()
    print(f"replay ok={r.ok} task={ok} ({why}) {replay_s:.2f}s | typing: {pnote}")

    # crop to the union of kept windows inside the work area (no taskbar); compose bottom -> top:
    # kept windows are pasted, anything on top of them is painted over (dialogs: a labelled grey box)
    boxes = [b for _, _, ws in frames for b, k in ws if k == "keep"]
    if not boxes:
        sys.exit("no kept window seen - nothing to show")
    wa = work_area()
    L, T = max(wa[0], min(b[0] for b in boxes)), max(wa[1], min(b[1] for b in boxes))
    R, B = min(wa[2], max(b[2] for b in boxes)), min(wa[3], max(b[3] for b in boxes))
    cap_h = 44
    try:
        font = ImageFont.truetype("arial.ttf", 18)
        small = ImageFont.truetype("arial.ttf", 15)
    except OSError:
        font = small = ImageFont.load_default()
    out_frames, durations = [], []
    t_first = frames[0][0]
    for i, (t, img, ws) in enumerate(frames):
        canvas = Image.new("RGB", (R - L, B - T + cap_h), "white")
        d = ImageDraw.Draw(canvas)
        for (l, tp, rr, bb), kind in reversed(ws):  # bottom first
            l, tp, rr, bb = max(l, L), max(tp, T), min(rr, R), min(bb, B)
            if rr <= l or bb <= tp:
                continue
            box = (l - L, tp - T + cap_h, rr - L, bb - T + cap_h)
            if kind == "keep":
                canvas.paste(img.crop((l, tp, rr, bb)), box[:2])
            elif kind == "dialog":
                d.rectangle(box, fill="#f4f4f4", outline="#c2c2c2")
                d.text((box[0] + 16, box[1] + 14), "Save as dialog (hidden in this demo)", fill="#666666", font=small)
            else:
                d.rectangle(box, fill="white")
        el = t - t0
        state = "waiting" if el < 0 else ("replaying" if el <= replay_s else "done")
        d.text((12, 11), f"Reflex: {a.task} skill replays in the background (0 model calls) while the user keeps typing",
               fill="#191919", font=font)
        d.text((R - L - 150, 13), f"{state}  {max(0.0, min(el, replay_s)):.1f} s", fill="#666666", font=small)
        d.line([(0, cap_h - 1), (R - L, cap_h - 1)], fill="#e7e7e7")
        scale = a.width / canvas.width
        canvas = canvas.resize((a.width, int(canvas.height * scale)), Image.LANCZOS)
        out_frames.append(canvas.convert("P", palette=Image.ADAPTIVE, colors=128))
        nxt = frames[i + 1][0] if i + 1 < len(frames) else t + 1.5
        durations.append(int((nxt - t) * 1000))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out_frames[0].save(a.out, save_all=True, append_images=out_frames[1:], duration=durations, loop=0, optimize=True)
    print(f"wrote {a.out} ({a.out.stat().st_size / 1e6:.1f} MB, {len(out_frames)} frames, first {t_first - t0:.1f}s)")


if __name__ == "__main__":
    main()
