"""③b feasibility probe: which BACKGROUND routes could replace today's foreground keyboard steps
(D16 / D18 / D21: Ctrl+S, Return, F2, Ctrl+A/X/V, calculator typing)?

Run (from D:\\Reflex, venv active, Notepad closed, hands off ~2 min):
  python scripts\\probe_bg.py                  # all groups
  python scripts\\probe_bg.py --only explorer  # one group: notepad / explorer / calc
0 model calls; files only in the sandbox. Output: a table + runs/probe_bg_<stamp>.json (always written).

Each row = one route on a fresh app:
  worked   the effect is visible from fresh UI / disk state (not just "the driver said ok")
  front    did the target app come to the front? act = right after the action call, end = only after
           the effect, no = stayed behind, ? = could not put the terminal in front first
  ms       action + wait for the effect
  detail   the driver's message when the route did not work, plus labels seen (diagnosis)
Run 1 (2026-12-01): Ctrl+S / Ctrl+A via press_key are dropped (PostMessage carries no modifier state),
so v2 no longer repeats them. Element tokens are bound to the latest snapshot of that pid -> every
action re-finds its element right before acting.
"""

from __future__ import annotations

import ctypes
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex_replay import bench  # noqa: E402
from reflex_replay.replay import Replayer, StepFailed  # noqa: E402

NOTE, CALC, EXPL = "Notepad.exe", "ApplicationFrameHost.exe", "explorer.exe"
# Win11 command-bar names may carry the shortcut ("重命名 (F2)") -> match by prefix
RENAME, CUT, PASTE = ("重命名", "Rename"), ("剪切", "Cut"), ("粘贴", "Paste")
MORE, SELALL = ("更多选项", "查看更多", "See more", "More options"), ("全部选择", "全选", "Select all")  # run 2-3: '更多选项' -> Button '全部选择'
FILES = ["p1.txt", "p2.txt", "p3.txt"]
Hit = Any
Get = Callable[[], Hit]


class Probe:
    def __init__(self) -> None:
        self.rp = Replayer()
        self.rows: list[dict[str, Any]] = []
        self.u32, self.k32 = ctypes.windll.user32, ctypes.windll.kernel32
        self.u32.GetForegroundWindow.restype = ctypes.c_void_p
        self.k32.GetConsoleWindow.restype = ctypes.c_void_p
        self.u32.FindWindowW.restype = ctypes.c_void_p
        self.u32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        self.inbox, self.archive = bench.sandbox() / "probe_inbox", bench.sandbox() / "probe_archive"
        self.home = self.u32.GetForegroundWindow()  # the terminal the probe was started from
        self.neutral: int | None = None

    # ---------------- lookup (always a fresh snapshot) ----------------
    def find(self, role: str, label: str, app: str, glob: bool = False) -> Hit:
        t = {"role": role, "label": label, "path": [], "window_app": app, "window_title": None}
        if glob:
            t["glob"] = True
        try:
            return self.rp.find(t)
        except StepFailed:
            return None  # ambiguous counts as not found here

    def window(self, app: str, title_prefix: str) -> Any:
        return next((w for w in self.rp._app_windows(app)
                     if (w.title or "").lower().startswith(title_prefix.lower())), None)

    def find_in(self, w: Any, roles: tuple[str, ...], prefixes: tuple[str, ...], exact: bool = False) -> Hit:
        if w is None:
            return None
        ok = (lambda l: l in prefixes) if exact else (lambda l: l.startswith(prefixes))  # noqa: E731
        hits = [e for e in self.rp._snapshot(w) if e.role in roles and ok((e.label or "").strip())]
        return (w, hits[0]) if len(hits) == 1 else None

    def labels(self, w: Any, roles=("Button", "SplitButton", "MenuItem", "AppBarButton")) -> str:
        if w is None:
            return "(window not found)"
        return ", ".join(sorted({f"{e.role}:{e.label}" for e in self.rp._snapshot(w)
                                 if e.role in roles and e.label}))[:900]

    def win_in(self) -> Any:
        return self.window(EXPL, self.inbox.name)

    @staticmethod
    def wait(pred: Callable[[], Any], timeout: float = 3.0) -> Any:
        t0 = time.perf_counter()
        while True:
            try:
                v = pred()
            except StepFailed:
                v = None
            if v:
                return v
            if time.perf_counter() - t0 > timeout:
                return None
            time.sleep(0.1)

    # ---------------- driver calls ----------------
    @staticmethod
    def _res(res: Any) -> tuple[bool, str]:
        return (not getattr(res, "is_error", False),
                f"{getattr(res, 'error_code', '') or ''} {getattr(res, 'text', '') or ''}".strip())

    def _call(self, coro) -> tuple[bool, str]:
        try:
            return self._res(self.rp._run(coro))
        except Exception as ex:  # noqa: BLE001 - DriverError etc. are results here
            return False, f"{type(ex).__name__}: {ex}"

    def tool(self, name: str, **args) -> tuple[bool, str]:
        return self._call(self.rp.d.call_tool(name, json.dumps(args)))

    def click(self, get: Get, expand: bool = False) -> tuple[bool, str]:
        hit = get()
        if not hit:
            return False, "element not found"
        if expand:
            return self.tool("click", element_token=hit[1].element_token, action="expand",
                             delivery_mode="background")
        from cua_driver import ActionTarget, ClickButton, ClickInput, ClickPosition, InputDeliveryMode

        w, e = hit
        return self._call(self.rp.d.click(ClickInput(
            target=ActionTarget.WINDOW(pid=w.pid, window_id=w.window_id),
            position=ClickPosition.ELEMENT(element_token=e.element_token),
            delivery_mode=InputDeliveryMode.BACKGROUND, session=None, button=ClickButton.LEFT, count=1)))

    def key_el(self, get: Get, key: str) -> tuple[bool, str]:
        """press_key with element_token: UIA focus on the element, then the key."""
        hit = get()
        if not hit:
            return False, "element not found"
        return self.tool("press_key", element_token=hit[1].element_token, key=key, delivery_mode="background")

    def key_win(self, w: Any, key: str) -> tuple[bool, str]:
        """press_key to one window, no element: PostMessage, documented as no focus steal (Win32)."""
        if w is None:
            return False, "window not found"
        return self.tool("press_key", pid=w.pid, window_id=w.window_id, key=key, delivery_mode="background")

    def menu(self, w: Any, path: list[str]) -> tuple[bool, str]:
        from cua_driver import InputDeliveryMode, InvokeMenuInput

        return self._call(self.rp.d.invoke_menu(InvokeMenuInput(
            pid=w.pid, window_id=w.window_id, path=path, delivery_mode=InputDeliveryMode.BACKGROUND, session=None)))

    def set_value(self, get: Get, value: str) -> bool:
        hit = get()
        if not hit:
            return False
        w, e = hit
        return self.tool("set_value", pid=w.pid, window_id=w.window_id, element_token=e.element_token, value=value)[0]

    # ---------------- foreground measurement ----------------
    def terminal_front(self) -> bool:
        cands = [self.neutral] if self.neutral else [
            self.home, self.u32.FindWindowW("CASCADIA_HOSTING_WINDOW_CLASS", None),
            self.k32.GetConsoleWindow(), self.u32.FindWindowW("ConsoleWindowClass", None)]
        for h in cands:
            if h:
                try:
                    self.rp._bring_front(NS(window_id=h, title="terminal"))
                    self.neutral = h
                    return True
                except StepFailed:
                    pass
        self.neutral = None
        return False

    def run(self, name: str, action: Callable[[], tuple[bool, str]], effect: Callable[[], Any], app: str,
            timeout: float = 3.0, note: str = "", diag: Callable[[], str] | None = None) -> bool:
        neutral = self.terminal_front()
        wins = {w.window_id for w in self.rp._app_windows(app)}
        t0 = time.perf_counter()
        try:
            ok, text = action()
        except Exception as ex:  # noqa: BLE001 - a probe never aborts the run
            ok, text = False, f"{type(ex).__name__}: {ex}"
        fg_act = self.u32.GetForegroundWindow()
        seen = bool(self.wait(effect, timeout if ok else 0.6))
        ms = round((time.perf_counter() - t0) * 1000)
        fg_end = self.u32.GetForegroundWindow()
        wins |= {w.window_id for w in self.rp._app_windows(app)}
        front = "?" if not neutral else "act" if fg_act in wins else "end" if fg_end in wins else "no"
        if not seen and diag:
            try:
                text += f" || seen: {diag()}"
            except Exception as ex:  # noqa: BLE001
                text += f" || diag failed: {ex}"
        self.rows.append({"probe": name, "worked": seen, "driver_ok": ok, "front": front, "ms": ms,
                          "detail": text[:1500], "note": note})
        print(f"  {'OK  ' if seen else 'FAIL'} {name:<44} front={front:<4}{ms:>6} ms"
              + ("" if seen else f"\n        {text[:700]}"))
        return seen

    def skip(self, name: str, why: str) -> None:
        self.rows.append({"probe": name, "worked": None, "detail": why})
        print(f"  SKIP {name} ({why})")

    # ---------------- app setup ----------------
    def settle(self) -> None:
        time.sleep(1.0)  # a just-launched app may still grab the foreground on its own

    def notepad(self) -> None:
        bench.close_test_apps()
        time.sleep(0.8)
        subprocess.Popen(["notepad.exe"])
        if not self.wait(lambda: self.find("Document", "Text editor", NOTE), 10):
            raise RuntimeError("Notepad did not open")
        self.set_value(lambda: self.find("Document", "Text editor", NOTE), "reflex probe")
        self.settle()

    def note_win(self) -> Any:
        return next((w for w in self.rp._app_windows(NOTE) if (w.title or "").endswith("Notepad")), None)

    def save_dialog(self) -> bool:
        """Open 'Save as' with today's foreground Ctrl+S (only the Save as steps are probed)."""
        self.notepad()
        self.rp.act({"action": "key", "value": "ctrl+s", "window_app": NOTE})
        ok = bool(self.wait(lambda: self.find("Edit", "File name:", NOTE), 5))
        self.settle()
        return ok

    def explorer(self) -> None:
        bench.close_test_apps()
        for d in (self.inbox, self.archive):
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
        for f in FILES:
            (self.inbox / f).write_text(f"probe {f}\n", encoding="utf-8")
        time.sleep(0.8)
        subprocess.Popen(["explorer.exe", str(self.inbox)])
        if not self.wait(lambda: self.find_in(self.win_in(), ("ListItem",), (FILES[0],), exact=True), 10):
            raise RuntimeError("Explorer did not show the probe folder")
        self.settle()

    def item(self, name: str = FILES[0]) -> Hit:
        return self.find_in(self.win_in(), ("ListItem",), (name,), exact=True)

    def box(self, *names: str) -> Hit:
        return self.find_in(self.win_in(), ("Edit",), names or (FILES[0],), exact=True)

    def selected(self, names: list[str]) -> bool:
        w = self.win_in()
        sel = {e.label for e in (self.rp._snapshot(w) if w else []) if e.role == "ListItem" and e.selected}
        return set(names) <= sel

    def open_box(self) -> tuple[bool, str]:
        """Rename box on p1.txt: background routes first, else today's foreground click + F2."""
        self.click(self.item)
        self.key_el(self.item, "f2")
        if self.wait(self.box, 1.5):
            return True, "box opened by press_key f2 (element)"
        self.click(lambda: self.find_in(self.win_in(), ("Button", "AppBarButton"), RENAME))
        if self.wait(self.box, 1.5):
            return True, "box opened by command-bar Rename"
        self.rp.act({"action": "click", "focus": True, "target": {
            "role": "ListItem", "label": FILES[0], "path": [], "window_app": EXPL, "window_title": None}})
        self.rp.act({"action": "key", "value": "F2", "window_app": EXPL})
        return bool(self.wait(self.box, 3)), "box opened in the FOREGROUND (no background route)"

    def calc(self) -> None:
        bench.close_test_apps()
        time.sleep(0.8)
        subprocess.Popen(["calc.exe"])
        if not self.wait(lambda: self.find("Button", "Clear", CALC), 10):
            raise RuntimeError("Calculator did not open")
        self.click(lambda: self.find("Button", "Clear", CALC))
        self.settle()

    def display(self, want: str) -> bool:
        hit = self.find("Text", "Display is *", CALC, glob=True)
        return bool(hit) and hit[1].label == f"Display is {want}"

    # ---------------- probes ----------------
    def notepad_probes(self) -> None:
        print("Notepad (T1 / T3: Ctrl+S, Return in Save as)")
        dlg = lambda: self.find("Edit", "File name:", NOTE)  # noqa: E731
        menu_diag = lambda: self.labels(self.note_win(), ("MenuItem", "MenuBar", "Button", "SplitButton"))  # noqa: E731

        self.notepad()
        self.run("N1 invoke_menu File > Save as", lambda: self.menu(self.note_win(), ["File", "Save as"]),
                 dlg, NOTE, 4, diag=menu_diag)

        self.notepad()

        def via_menu_elements():
            ok, txt = self.click(lambda: self.find_in(self.note_win(), ("MenuItem",), ("File",), exact=True))
            if not ok:
                return ok, txt
            item = self.wait(lambda: self.find_in(self.note_win(), ("MenuItem",), ("Save as",)), 2)
            if not item:
                return False, "File opened? 'Save as' item not found"
            return self.click(lambda: self.find_in(self.note_win(), ("MenuItem",), ("Save as",)))

        self.run("N2 click MenuItem File, then Save as", via_menu_elements, dlg, NOTE, 4, diag=menu_diag)

        cases = [("N3 click Save button", "click"), ("N4 press_key return (element)", "el"),
                 ("N5 press_key return (window, no element)", "win")]
        for name, how in cases:
            if not self.save_dialog():
                self.skip(name, "could not open Save as")
                continue
            path = bench.sandbox() / f"probe_{how}.txt"
            path.unlink(missing_ok=True)
            self.set_value(dlg, str(path))
            act = {"click": lambda: self.click(lambda: self.find("Button", "Save", NOTE)),
                   "el": lambda: self.key_el(dlg, "return"),
                   "win": lambda: self.key_win(next((w for w in self.rp._app_windows(NOTE)
                                                     if (w.title or "") == "Save as"), None), "return")}[how]
            self.run(name, act, lambda p=path: p.exists() and not self.find("Edit", "File name:", NOTE), NOTE)

    def explorer_probes(self) -> None:
        print("Explorer (T2: F2, Return in rename box, Ctrl+A / X / V)")
        bar = lambda: self.labels(self.win_in())  # noqa: E731

        self.explorer()
        self.run("E1 click ListItem (selects?)", lambda: self.click(self.item),
                 lambda: self.selected([FILES[0]]), EXPL)
        self.run("E2 press_key f2 (element ListItem)", lambda: self.key_el(self.item, "f2"), self.box, EXPL)

        self.explorer()
        self.click(self.item)
        self.run("E3 click command-bar Rename",
                 lambda: self.click(lambda: self.find_in(self.win_in(), ("Button", "AppBarButton"), RENAME)),
                 self.box, EXPL, diag=bar)

        for name, how in (("E4 rename: set_value + return (element)", "el"),
                          ("E5 rename: set_value + return (window)", "win")):
            self.explorer()
            opened, why = self.open_box()
            if not opened:
                self.skip(name, "rename box never opened")
                continue
            self.set_value(self.box, "q1.txt")
            box_now = lambda: self.box("q1.txt", FILES[0])  # noqa: E731 - its name follows its text
            act = (lambda: self.key_el(box_now, "return")) if how == "el" else (lambda: self.key_win(self.win_in(), "return"))
            self.run(name, act, lambda: (self.inbox / "q1.txt").exists(), EXPL, note=why)

        self.explorer()

        def select_all():
            ok, txt = self.click(lambda: self.find_in(self.win_in(), ("Button", "AppBarButton", "SplitButton"), MORE))
            if not ok:
                return ok, txt
            def hits():
                w = self.win_in()
                els = self.rp._snapshot(w) if w else []
                by = {e.element_index: e for e in els}
                hs = [e for e in els if e.role in ("Button", "MenuItem") and (e.label or "").strip().startswith(SELALL)]
                return (w, hs, by) if hs else None

            got = self.wait(hits, 2)
            if not got:
                return False, "'See more' clicked, no 'Select all' item: " + self.labels(self.win_in(), ("MenuItem",))
            w, hs, by = got
            desc = []
            for e in hs:
                fr, par = e.frame, by.get(e.parent_index)
                desc.append(f"{e.label} frame={None if fr is None else (round(fr.x), round(fr.y), round(fr.w), round(fr.h))} "
                            f"enabled={e.enabled} parent={getattr(par, 'role', None)}:{getattr(par, 'label', None)}")
            print(f"        E6 candidates ({len(hs)}): " + " | ".join(desc))
            vis = [e for e in hs if e.frame is not None and e.frame.w > 0 and e.frame.h > 0 and e.enabled is not False]
            # run 4: the same button is listed twice (same frame): a parentless popup copy + the one
            # under AppBar 'FileExplorerCommandBar' -> the parent path picks one (D2 level 2)
            bar = [e for e in vis if getattr(by.get(e.parent_index), "role", None) == "AppBar"]
            vis = bar if len(bar) == 1 else vis
            if len(vis) != 1:
                return False, f"{len(vis)} visible 'Select all' candidates: " + " | ".join(desc)
            return self.click(lambda: (w, vis[0]))

        all_sel = self.run("E6 command bar See more > Select all", select_all, lambda: self.selected(FILES),
                           EXPL, diag=bar)
        if not all_sel:
            self.click(self.item)  # one file, to still test cut / paste
        moved = FILES if all_sel else [FILES[0]]
        cut: dict[str, bool] = {}

        def do_cut():
            r = self.click(lambda: self.find_in(self.win_in(), ("Button", "AppBarButton"), CUT))
            cut["ok"] = r[0]
            return r

        self.run("E7 click command-bar Cut", do_cut, lambda: cut.get("ok"), EXPL, timeout=0.3,
                 note="driver ack only - the effect is checked by E8", diag=bar)
        subprocess.Popen(["explorer.exe", str(self.archive)])
        self.wait(lambda: self.window(EXPL, self.archive.name), 10)
        self.settle()
        aw = lambda: self.window(EXPL, self.archive.name)  # noqa: E731
        self.run("E8 click command-bar Paste (archive)",
                 lambda: self.click(lambda: self.find_in(aw(), ("Button", "AppBarButton"), PASTE)),
                 lambda: all((self.archive / f).exists() for f in moved), EXPL, 4,
                 note=f"moving {moved}", diag=lambda: self.labels(aw()))

    def select_probes(self) -> None:
        """Run 5 (T2 compile verify): a background element click on a ListItem is a UIA *Invoke* =
        open the file (scan_001.pdf opened in Chrome). Which background route only SELECTS it?"""
        print("Explorer select without opening (T2: click ListItem before 重命名)")

        def try_route(name: str, action: Callable[[], tuple[bool, str]], diag=None) -> None:
            self.explorer()
            seen = self.run(name, action, lambda: self.selected([FILES[0]]), EXPL, diag=diag)
            time.sleep(1.5)
            opened = bench.running("notepad.exe")  # .txt opens in Notepad
            row = self.rows[-1]
            row["worked"] = seen and not opened
            row["note"] = (row.get("note", "") + f" opened_file={opened}").strip()
            print(f"        -> selected={seen} opened_file={opened} => {'OK' if row['worked'] else 'NO'}")

        def children():
            hit = self.item()
            if not hit:
                return []
            w, it = hit
            return [e for e in self.rp._snapshot(w) if e.parent_index == it.element_index]

        def child_click():
            kids = children()
            desc = ", ".join(f"{e.role}:{e.label}" for e in kids)
            print(f"        S2 children of {FILES[0]}: {desc}")
            k = next((e for e in kids if e.role in ("Edit", "Text") and e.element_token), None)
            if not k:
                return False, f"no Edit/Text child ({desc})"
            w = self.win_in()
            return self.click(lambda: (w, k))

        def right_then_escape():
            hit = self.item()
            if not hit:
                return False, "element not found"
            ok, txt = self.tool("click", element_token=hit[1].element_token, button="right", delivery_mode="background")
            time.sleep(0.5)
            self.key_win(self.win_in(), "escape")
            return ok, txt

        def type_ahead():
            w = self.win_in()
            return self.tool("type_text", pid=w.pid, window_id=w.window_id, text="p1", delivery_mode="background")

        try_route("S0 element click (today = Invoke?)", lambda: self.click(self.item))
        try_route("S1 click action=select", lambda: self.tool("click", element_token=self.item()[1].element_token,
                                                              action="select", delivery_mode="background"))
        try_route("S2 click a child cell (PostMessage fallback)", child_click)
        try_route("S3 right-click + escape", right_then_escape)
        try_route("S4 type-ahead 'p1' (window-level type_text)", type_ahead)

    def calc_probes(self) -> None:
        print("Calculator (T3: typing digits)")
        btn = lambda lbl: (lambda: self.find("Button", lbl, CALC))  # noqa: E731
        self.calc()

        def three_clicks():
            for x in ("One", "Two", "Three"):
                ok, txt = self.click(btn(x))
                if not ok:
                    return ok, txt
            return True, ""

        self.run("C1 click buttons One, Two, Three", three_clicks, lambda: self.display("123"), CALC)
        self.calc()
        calc_win = lambda: next((w for w in self.rp._app_windows(CALC) if w.title == "Calculator"), None)  # noqa: E731
        self.run("C2 press_key 7 (window, no element)", lambda: self.key_win(calc_win(), "7"),
                 lambda: self.display("7"), CALC)
        self.calc()
        self.run("C3 press_key 7 (element: Clear button)", lambda: self.key_el(btn("Clear"), "7"),
                 lambda: self.display("7"), CALC)


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["notepad", "explorer", "calc", "select"])
    a = ap.parse_args()
    if bench.running("notepad.exe"):
        sys.exit("Notepad is open. Close it yourself first (the probe closes Notepad).")
    p = Probe()
    out = Path("runs") / f"probe_bg_{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    try:
        groups = {"notepad": p.notepad_probes, "explorer": p.explorer_probes, "calc": p.calc_probes,
                  "select": p.select_probes}
        for name, group in groups.items():
            if (a.only and name != a.only) or (not a.only and name == "select"):
                continue
            try:
                group()
            except Exception as e:  # noqa: BLE001 - one broken group must not hide the others
                p.rows.append({"probe": group.__name__, "worked": None, "detail": f"group aborted: {type(e).__name__}: {e}"})
                print(f"  group aborted: {type(e).__name__}: {e}")
    finally:
        bench.close_test_apps()
        p.rp.close()
        out.write_text(json.dumps(p.rows, indent=2, ensure_ascii=False), encoding="utf-8")
    ok = sum(1 for r in p.rows if r.get("worked"))
    print(f"\n{ok}/{len(p.rows)} routes worked | {out}")


if __name__ == "__main__":
    main()
