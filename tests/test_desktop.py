"""Desktop driver, tasks D1-D3 and their runner (DESIGN_PREDICTIVE §7), offline: fake windows, no mouse, no model."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "scripts", ROOT / "benchmarks" / "web"):
    sys.path.insert(0, str(p))

from reflex_replay.drivers.base import DriverError
from reflex_replay.drivers.desktop import (
    DesktopDriver,
    TaskReplayer,
    format_elements,
    label_has,
    same_label,
    to_png,
)
from reflex_replay.predict.executor import run_segment
from reflex_replay.predict.plan import validate


class FailSafeException(Exception):  # same name as pyautogui's
    pass


def el(i, role, label, parent=None, value=None, enabled=True, frame=(10, 10, 20, 20)):
    fr = NS(x=frame[0], y=frame[1], w=frame[2], h=frame[3]) if frame else None
    return NS(element_index=i, role=role, label=label, parent_index=parent, value=value, enabled=enabled, frame=fr)


def win(i, app, title):
    return NS(window_id=i, pid=i, app_name=app, title=title)


class FakeDesk(TaskReplayer):
    """User's windows: 1 (a chat app) and 2 (their own Explorer). Task windows: added by the tests."""

    def __init__(self, apps, wins=(), els=None):
        self.all = [win(1, "chat.exe", "Private chat"), win(2, "explorer.exe", "My documents")]
        self.els = {1: [el(0, "Button", "Send")], 2: [el(0, "ListItem", "a.log")], **(els or {})}
        self.log, self.fg, self.at_point, self.classes = [], None, None, {}
        self._cache, self.CACHE_S, self.fallbacks, self.last_read = {}, 0.5, 0, None
        self.start_scope(apps)
        self.all += wins

    def _user_windows(self):
        return {w.window_id for w in self.all}

    def _list(self):
        return list(self.all)

    def _class_of(self, w):
        return self.classes.get(w.window_id, "")

    def _snapshot(self, w):
        got = self.els[w.window_id]
        if isinstance(got, Exception):
            raise got
        return got

    def _fail_safe(self):
        if self.fg == "corner":
            raise FailSafeException("mouse in the corner")

    def _fg(self):
        return self.fg

    def _bring_front(self, w):
        self.log.append(("front", w.window_id))

    def _root_at(self, x, y):
        return self.at_point

    def _mouse(self, x, y, clicks, button, ctrl=False):
        self.log.append(("mouse", x, y, clicks, "ctrl" if ctrl else button))

    def _bg_click(self, w, e, step):
        self.log.append(("background", e.label))

    def _foreground_keys(self, w, keys):
        self.log.append(("keys", w.window_id, keys))

    def _launch(self, step):
        self.log.append(("launch", step["value"], step["args"]))

    def _settle(self, w):
        self.log.append(("settle", w.window_id))


def driver(apps, wins=(), els=None):
    rp = FakeDesk(apps, wins, els)
    d = DesktopDriver(apps, replayer=rp)
    d.FIRST_LOOK_S = d.QUIET_S = 0.0
    return d, rp


# ---------------- G3: scope ----------------
def test_only_new_windows_of_the_tasks_apps_are_seen_and_touched():
    d, rp = driver(["explorer.exe"])
    assert d.snapshot() == "apps you can launch: explorer.exe\n(no window of this task is open yet)"
    rp.all += [win(3, "explorer.exe", "d3"), win(4, "mail.exe", "New mail")]
    rp.els |= {3: [el(0, "ListItem", "b.log")], 4: [el(0, "Button", "Reply")]}
    snap = d.snapshot()
    assert 'window "d3" app=explorer.exe' in snap and "b.log" in snap
    assert not any(x in snap for x in ("Private", "My documents", "a.log", "New mail", "Send", "Reply"))
    for role, label in (("Button", "Send"), ("ListItem", "a.log"), ("Button", "Reply")):  # no window_app: still scoped
        assert not d.check({"exists": {"role": role, "label": label}})
    assert not d.check({"exists": {"role": "ListItem", "label": "a.log", "window_app": "explorer.exe"}})
    assert not d.check({"window_title_contains": "Private"}) and d.check({"window_title_contains": "d3"})
    with pytest.raises(DriverError, match="no window"):
        d.act({"action": "key", "value": "ctrl+a", "window_app": "chat.exe"})


def test_keys_go_to_the_task_window_in_front():
    d, rp = driver(["explorer"], [win(3, "explorer.exe", "one"), win(4, "explorer.exe", "two")])
    d.act({"action": "key", "value": "ctrl+v", "window_app": "Explorer"})
    rp.fg = 3
    d.act({"action": "key", "value": "ctrl+v"})
    rp.fg = 2  # the user's own window in front is never used
    d.act({"action": "key", "value": "ctrl+v"})
    assert [x[1] for x in rp.log] == [4, 3, 4]


def test_launch_settles_and_titles_match_in_any_case():
    d, rp = driver(["notepad.exe"], [win(3, "Notepad.exe", "Untitled - Notepad"), win(4, "Notepad.exe", "Save as")])
    d.act({"action": "launch", "value": "notepad.exe"})
    assert rp.log == [("launch", "notepad.exe", []), ("settle", 4)]  # before the next step types into it
    assert d.check({"window_title_contains": "Save As"}) and not d.check({"window_title_contains": "Open"})


def test_menus_are_searched_but_get_no_keys():
    d, rp = driver(["explorer.exe"], [win(3, "explorer.exe", "d3"), win(4, "explorer.exe", "主机弹出窗口"),
                                      win(5, "explorer.exe", ""), win(6, "explorer.exe", "")],
                   {3: [], 4: [el(0, "MenuItem", "Rename")], 5: [el(0, "MenuItem", "Classic")], 6: [el(0, "Button", "Junk")]})
    rp.classes[5] = "#32768"
    d.act({"action": "click", "target": {"role": "MenuItem", "label": "Rename"}})
    d.act({"action": "click", "target": {"role": "MenuItem", "label": "Classic"}})
    d.act({"action": "key", "value": "escape"})
    assert rp.log == [("background", "Rename"), ("background", "Classic"), ("keys", 3, ["escape"])]
    assert "Junk" not in d.snapshot()


def test_launch_parses_arguments_and_stays_inside_the_tasks_apps(tmp_path):
    d, rp = driver(["notepad.exe", "explorer.exe"])
    folder = tmp_path / "my files"
    folder.mkdir()
    for value in ("notepad.exe C:\\my notes\\a.txt", 'Notepad "C:\\my notes\\a.txt"', "notepad",
                  '"C:\\Windows\\notepad.exe" C:\\my notes\\a.txt', f"explorer.exe {folder}"):
        d.act({"action": "launch", "value": value})
    note = ["C:\\my notes\\a.txt"]
    assert [x[1:] for x in rp.log] == [("notepad.exe", note), ("notepad.exe", note), ("notepad.exe", []),
                                       ("notepad.exe", note), ("explorer.exe", [str(folder)])]
    (folder / "x.bat").write_text("")
    for bad in ("cmd.exe /c dir", "powershell", "notepad.exe.lnk", f"explorer.exe {folder / 'x.bat'}",
                "explorer.exe https://example.com", "C:\\my notes\\a.txt"):
        with pytest.raises(DriverError):
            d.act({"action": "launch", "value": bad})
    assert len(rp.log) == 5


# ---------------- G4: the other gaps ----------------
ROWS = [el(0, "List", "Items"), el(1, "ListItem", "a.log", 0), el(2, "Edit", "Name", 1, "a.log"),
        el(3, "ListItem", "b.log", 0), el(4, "Edit", "Name", 3, "b.log"), el(5, "Button", "Cut", None)]


def test_within_picks_one_of_several():
    d, _ = driver(["explorer.exe"], [win(3, "explorer.exe", "d3")], {3: ROWS})
    name = {"role": "Edit", "label": "Name"}
    with pytest.raises(DriverError, match='2 matches.*add "within"'):
        d.act({"action": "read", "target": name, "var": "x"})
    assert d.check({"exists": name}) and not d.check({"gone": name})  # several matches: it is there
    for within in ({"role": "ListItem", "label": "b.log"}, {"role": "ListItem", "text": "b.log"}):
        assert d.act({"action": "read", "target": {**name, "within": within}, "var": "x"}) == "b.log"
    assert not d.check({"exists": {**name, "within": {"role": "ListItem", "label": "c.log"}}})


def test_clicks_real_mouse_or_background():
    d, rp = driver(["explorer.exe"], [win(3, "explorer.exe", "d3")], {3: ROWS + [el(6, "ListItem", "far", 0, frame=None)]})
    row = {"role": "ListItem", "label": "a.log"}
    with pytest.raises(DriverError, match="covered"):
        d.act({"action": "click", "target": row})  # another window is at that point
    assert not [x for x in rp.log if x[0] == "mouse"]
    rp.at_point, rp.log = 3, []
    for a in ("click", "double_click", "right_click", "ctrl_click"):
        d.act({"action": a, "target": row})
    d.act({"action": "click", "target": {"role": "Button", "label": "Cut"}})
    assert [x for x in rp.log if x[0] != "front"] == [("mouse", 20, 20, 1, "left"), ("mouse", 20, 20, 2, "left"),
                                                     ("mouse", 20, 20, 1, "right"), ("mouse", 20, 20, 1, "ctrl"),
                                                     ("background", "Cut")]
    with pytest.raises(DriverError, match="not visible"):
        d.act({"action": "click", "target": {"role": "ListItem", "label": "far"}})


def test_errors_go_back_to_the_model_but_the_fail_safe_stops():
    d, rp = driver(["notepad.exe"], [win(3, "Notepad.exe", "a")], {3: RuntimeError("access denied")})
    assert not d.check({"exists": {"role": "Button", "label": "x"}})  # unreadable now: poll again
    assert not d.check({"gone": {"role": "Button", "label": "x"}})    # and not proof that it is gone
    assert "cannot be read now" in d.snapshot()
    with pytest.raises(DriverError, match="no target"):
        d.check({"value_equals": ["@target", "x"]}, None)
    with pytest.raises(DriverError, match="KeyError"):
        d.check({"window_gone": {"app": "notepad.exe"}})
    assert d.screenshot() == b""
    rp.fg = "corner"
    with pytest.raises(FailSafeException):
        d.act({"action": "key", "value": "a"})


def test_snapshot_waits_until_two_reads_agree():
    d, rp = driver(["notepad.exe"], [win(3, "Notepad.exe", "a")])
    states = iter([[el(0, "Text", "Loading")], [el(0, "Text", "Almost")]])
    rp._snapshot = lambda w: next(states, [el(0, "Text", "Ready")])
    rp._cache["old"] = 1
    assert "Ready" in d.snapshot() and not rp._cache
    n = iter(range(10**9))
    rp._snapshot = lambda w: [el(0, "Text", f"clock {next(n)}")]
    d.SETTLE_S = 0.05
    assert "clock" in d.snapshot()  # never quiet: goes on after SETTLE_S


def test_tree_shows_text_and_folds_empty_cells():
    long = "x" * 3000
    lines = format_elements([el(0, "Document", "Text editor", value="one\r\ntwo"), el(1, "Edit", "Big", value=long),
                             el(2, "DataItem", "A1", value="Amount"), el(3, "DataItem", "A2"), el(4, "DataItem", "B2"),
                             el(5, "DataItem", "svchost"), el(6, "Text", "y" * 100)], 50)
    assert lines[0].strip() == 'Document "Text editor" = "one\\ntwo"'
    assert lines[1].endswith("cut, 3000 characters in all")
    assert lines[2].strip() == 'DataItem "A1" = "Amount"' and lines[3].strip() == 'DataItem "svchost"'
    assert lines[-1].strip() == '… 2 empty cells not listed (DataItem "A2" and so on)'
    cut = lines[4].strip().removeprefix('Text "').removesuffix('"')
    assert cut.endswith("…") and same_label("y" * 100, cut) and not same_label("y" * 50, cut)


def test_tree_marks_the_selection():
    row = el(0, "ListItem", "a.log")
    row.selected = True
    assert format_elements([row, el(1, "ListItem", "b.log")], 9) == ['  ListItem "a.log" (selected)', '  ListItem "b.log"']


def test_new_actions_validate():
    d, _ = driver(["explorer.exe"])
    seg = validate({"steps": [{"action": "double_click", "target": {"role": "ListItem", "label": "Old logs",
                                                                    "within": {"role": "List", "label": "Items"}},
                               "expect": [{"window_title_contains": "Old logs"}]}], "done": False}, d)
    assert seg.steps[0]["pre"] == [{"exists": "@target"}]


# ---------------- I1: wrong guesses about names (§7.2) ----------------
def test_exists_accepts_part_of_a_label_but_targets_stay_exact():
    for got, want, ok in (("File name:", "File name", True), ("选中 1 个项目 19 字节", "选中 1 个项目", True),
                          ("选中 11 个项目", "选中 1 个项目", False), ("A10", "A1", False), ("Save As", "save as", True),
                          ("Text editor", "", False), ("", "x", False), ("anything", None, True)):
        assert label_has(got, want) is ok, (got, want)
    d, _ = driver(["notepad.exe"], [win(3, "Notepad.exe", "Save as")], {3: [el(0, "Edit", "File name:", value="a.txt")]})
    guess = {"role": "Edit", "label": "File name"}
    assert d.check({"exists": guess}) and d.check({"gone": guess})  # "gone" needs the exact label too
    assert not d.check({"exists": "@target"}, guess)  # what a step waits for before it acts
    with pytest.raises(DriverError, match="not found"):
        d.act({"action": "read", "target": guess, "var": "x"})
    assert not d.check({"exists": {"role": "ComboBox", "label": "File name"}})


class Clock:
    """Time passes only in sleep() and in window reads (0.05 s each)."""

    def __init__(self, monkeypatch, d, rp, states):
        from reflex_replay.drivers import desktop

        self.t, self.reads, real = 0.0, 0, rp._snapshot
        monkeypatch.setattr(desktop.time, "perf_counter", lambda: self.t)
        d.sleep = lambda s: setattr(self, "t", self.t + s)

        def read(w):
            self.t += 0.05
            self.reads += 1
            return next((els for since, els in reversed(states) if self.t >= since), None) or real(w)

        rp._snapshot = read


@pytest.mark.parametrize(("changes", "pred", "timeout", "want"), [
    ([(0.1, "Dialog")], {"exists": {"role": "Edit", "label": "Wrong"}}, 3.0, (1.0, 1.6)),   # changed, then still
    ([], {"exists": {"role": "Edit", "label": "Wrong"}}, 3.0, (3.0, 3.3)),                  # nothing happened yet
    ([(0.1, "Busy"), (1.0, "Dialog")], {"exists": {"role": "Edit", "label": "Wrong"}}, 3.0, (1.9, 2.5)),
    ([(0.1, "Dialog")], {"file_exists": "Z:/nowhere"}, 3.0, (3.0, 3.3)),                    # files: no UI change needed
    ([(0.1, "Dialog")], {"exists": {"role": "Edit", "label": "Wrong"}}, 5.0, (5.0, 5.3)),   # the step asked for more
    ([(0.1, "Dialog")], {"exists": "@target"}, 3.0, (3.0, 3.3)),                            # before a step, and all of B1
])
def test_a_wait_ends_early_once_the_ui_changed_and_stands_still(monkeypatch, changes, pred, timeout, want):
    d, rp = driver(["notepad.exe"], [win(3, "Notepad.exe", "a")], {3: [el(0, "Text", "Start")]})
    d.snapshot()
    d.act({"action": "key", "value": "ctrl+s", "post": [pred]})
    c = Clock(monkeypatch, d, rp, [(t, [el(0, "Text", x)]) for t, x in changes])
    assert d.wait([pred], {"role": "Edit", "label": "Wrong"}, timeout) == [pred]
    assert want[0] <= c.t <= want[1], c.t


def test_one_poll_reads_each_window_once_and_a_late_element_is_still_found(monkeypatch):
    d, rp = driver(["notepad.exe"], [win(3, "Notepad.exe", "a")], {3: [el(0, "Text", "Start")]})
    d.snapshot()
    c = Clock(monkeypatch, d, rp, [(0.5, [el(0, "Text", "One"), el(1, "Text", "Two")])])
    preds = [{"exists": {"role": "Text", "label": x}} for x in ("One", "Two")]
    assert d.wait(preds, None, 3.0) == [] and c.t < 0.8 and c.reads == round((c.t - 0.05) / 0.15) + 1
    assert rp.reads is None


def test_steps_without_expectations_on_the_desktop_only():
    d, rp = driver(["explorer.exe"], [win(3, "explorer.exe", "d3")], {3: ROWS})
    keys = [{"action": "key", "value": "ctrl+shift+n", "expect": []}, {"action": "type_text", "value": "Old logs", "expect": []}]
    last = {"action": "key", "value": "enter", "expect": [{"exists": {"role": "ListItem", "label": "a.log"}}]}
    assert validate({"steps": [*keys, last], "done": True}, d).done
    seg = validate({"steps": keys, "done": True}, d)
    assert not seg.done and "unchecked last step" in seg.notes[0]  # one more call to see the result
    rp._foreground_paste = lambda w, text: rp.log.append(("type", text))
    looks = []
    d._tree = lambda: looks.append(len(rp.log)) or "same"
    assert run_segment(d, seg.steps, {}).ok
    assert [x[0] for x in rp.log] == ["keys", "type"] and looks == [1, 1]  # the UI settles between the two


def test_window_picture_is_png():
    import base64
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (4, 3)).save(buf, "JPEG")
    assert to_png(buf.getvalue()).startswith(b"\x89PNG") and to_png(b"\x89PNG rest") == b"\x89PNG rest"
    d, rp = driver(["notepad.exe"])
    assert d.screenshot() == b""  # no window yet
    rp.all.append(win(3, "Notepad.exe", "a"))
    asked = []
    rp.d = NS(get_window_state=lambda i: asked.append(i.window_id) or NS(
        images=[NS(mime_type="image/jpeg", data_base64=base64.b64encode(buf.getvalue()).decode())]))
    rp._run = lambda x: x
    assert d.screenshot().startswith(b"\x89PNG") and asked == [3]


# ---------------- tasks ----------------
@pytest.fixture
def tasks(tmp_path, monkeypatch):
    monkeypatch.setenv("REFLEX_SANDBOX", str(tmp_path))
    from benchmarks.desktop import tasks as T

    for t in T.TASKS.values():
        t.setup()
        assert str(tmp_path) in t.text() and not t.check()[0]
    return T


def test_d1_and_d2_judges(tasks, tmp_path):
    out = tmp_path / "d1" / "minutes_v2.txt"
    out.write_text(tasks.D1_TEXT.rstrip() + tasks.D1_LINE, encoding="utf-8")  # glued onto the last line
    assert not tasks.d1_check()[0]
    out.write_text(tasks.D1_TEXT + tasks.D1_LINE, encoding="utf-8")
    assert tasks.d1_check() == (True, "ok")
    (tmp_path / "d1" / "minutes.txt").write_text("other")
    assert not tasks.d1_check()[0]
    top = tmp_path / "d2" / "top.txt"
    top.write_text("Litware")
    assert not tasks.d2_check()[0]
    top.write_text("Tailspin\n")
    assert tasks.d2_check()[0]
    assert max(tasks.D2_ROWS[1:], key=lambda r: float(r[2]))[1] == tasks.D2_ANSWER
    (tmp_path / "d2" / "orders.xlsx").write_bytes(b"changed")
    assert not tasks.d2_check()[0]


def test_d3_judge(tasks, tmp_path):
    d = tmp_path / "d3"
    (d / tasks.D3_FOLDER).mkdir()
    for n in tasks.D3_LOGS[:2]:
        (d / n).rename(d / tasks.D3_FOLDER / n)
    assert not tasks.d3_check()[0]
    (d / tasks.D3_LOGS[2]).rename(d / tasks.D3_FOLDER / tasks.D3_LOGS[2])
    assert tasks.d3_check()[0]
    (d / "changelog.txt").rename(d / tasks.D3_FOLDER / "changelog.txt")
    assert not tasks.d3_check()[0]


# ---------------- runner ----------------
def test_runner_rows_resume_abort_and_report(tasks, tmp_path, monkeypatch):
    import arms as A
    import bench_desktop as B

    cleaned, calls, script = [], [], {}
    monkeypatch.setattr(B, "clean_up", lambda: cleaned.append(1))

    def fake(arm, t, rd, client, limits):
        calls.append((arm, t.id))
        if arm == "R" and t.id == "D2":
            (tmp_path / "d2" / "top.txt").write_text("Tailspin")
        return A.ArmResult(arm, status="done", elapsed_s=5 if arm == "R" else 9, model_calls=2, cost_usd=0.01,
                           error=script.pop((arm, t.id), ""))

    monkeypatch.setattr(B, "run_arm", fake)
    out, sel = tmp_path / "out", [tasks.TASKS["D2"], tasks.TASKS["D3"]]
    go = lambda: B.run_bench(["B0", "R"], sel, 1, out, None, A.Limits(), 8.0, log=lambda *_: None, pause_s=0)
    script[("R", "D3")] = "FailSafeException: mouse in the corner"
    rows = go()
    assert ("R", "D3") in calls and ("R", "D3") not in {(r["arm"], r["task"]) for r in rows} and cleaned
    n = len(calls)
    rows = go()  # resume: only the missing rows run
    assert len(rows) == 4 and len(calls) - n == 4 - len({*calls[:n]} - {("R", "D3")})
    text = B.report(out)
    assert "| D2 | 0/1" in text and "1/1 · 5.0 s" in text and "R 5.0 s, B0 9.0 s ✅" in text and "## Failed runs" in text
    assert B.run_bench(["B0"], sel, 3, out, None, A.Limits(), 0.0, log=lambda *_: None, pause_s=0) == rows  # budget


def test_ctrl_is_released_even_in_the_fail_safe_corner(monkeypatch):
    log = []

    def click(*a, **kw):
        raise FailSafeException("mouse in the corner")

    fake = NS(keyDown=lambda k: log.append("down"), click=click, platformModule=NS(_keyUp=lambda k: log.append("up")))
    monkeypatch.setitem(sys.modules, "pyautogui", fake)
    with pytest.raises(FailSafeException):
        TaskReplayer._mouse(None, 1, 1, 1, "left", ctrl=True)
    assert log == ["down", "up"]


def test_typing_keeps_files_on_the_clipboard(monkeypatch):
    import ctypes

    from reflex_replay import computer as C

    assert C.key_events("a\n") == [(0, 97, 4), (0, 97, 6), (13, 0, 0), (13, 0, 2)]
    assert [k[1] for k in C.key_events("中😀")] == [0x4E2D, 0x4E2D, 0xD83D, 0xDE00, 0xD83D, 0xDE00]
    assert ctypes.sizeof(C._Input) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
    d, rp = driver(["explorer.exe"], [win(3, "explorer.exe", "d3")])
    monkeypatch.setattr(C, "clipboard_has_files", lambda: True)
    monkeypatch.setattr(C, "type_unicode", lambda text: rp.log.append(("typed", text)))
    d.act({"action": "type_text", "value": "Old logs"})
    assert rp.log == [("front", 3), ("typed", "Old logs")]
    C.ScreenshotComputer._paste(None, "Old logs\n")  # the screenshot arm too
    assert rp.log[-1] == ("typed", "Old logs\n")


def test_every_desktop_arm_sends_low_effort(tasks, tmp_path, monkeypatch):
    import arms as A
    import bench_desktop as B

    from reflex_replay import computer
    from reflex_replay.drivers import desktop

    sent = []

    def create(**kw):
        sent.append(kw["output_config"])
        text = "DONE: x" if "tools" in kw else '{"steps": [], "done": true}'
        return NS(content=[NS(type="text", text=text, model_dump=lambda **_: {"type": "text", "text": text})],
                  usage=NS(input_tokens=1, output_tokens=1), stop_reason="end_turn")

    monkeypatch.setattr(computer, "ScreenshotComputer", lambda: None)
    monkeypatch.setattr(desktop, "TaskReplayer", FakeDesk)
    monkeypatch.setattr(FakeDesk, "close", lambda self: None)
    client = NS(messages=NS(create=create))
    for arm in B.ARMS:
        assert B.run_arm(arm, tasks.TASKS["D1"], tmp_path / arm, client, A.Limits()).status == "done"
    assert set(B.warm_up(B.ARMS, client)) == {"B1", "R"} and [x for x in sent[3:]] == sent[1:3]  # same schemas
    del sent[3:]
    assert [x["effort"] for x in sent] == ["low"] * 3 and ["format" in x for x in sent] == [False, True, True]


def test_screenshot_agent_stops_on_the_fail_safe(tmp_path):
    from reflex_replay import agent

    class Corner:
        def execute(self, name, args):
            raise FailSafeException("mouse in the corner")

    block = {"type": "tool_use", "id": "1", "name": "left_click", "input": {"coordinate": [1, 1]}}
    client = NS(messages=NS(create=lambda **kw: NS(content=[block], usage=NS(input_tokens=1, output_tokens=1),
                                                  stop_reason="tool_use")))
    s = agent.run_task("x", Corner(), client, run_dir=tmp_path, max_turns=5)
    assert s.model_calls == 1 and s.status == "error" and s.final_text.startswith("Aborted")
    assert json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))["status"] == "error"
