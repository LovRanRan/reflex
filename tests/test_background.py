"""Background rewrite (D39) on a T2-like run, without Windows: a synthetic Explorer record compiled by
the real compiler, replayed by the real act() against a fake Explorer (only driver calls are faked)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reflex_replay import background  # noqa: E402
from reflex_replay.compiler import compile_record  # noqa: E402
from reflex_replay.replay import Replayer  # noqa: E402

EX = "explorer.exe"


def W(title):
    return {"app": EX, "title": title}


def _key(seq, win, k):
    return {"seq": seq, "name": "key", "args": {"text": k}, "status": "ok", "before": {"window": win}}


def _type(seq, win, text, into):
    return {"seq": seq, "name": "type", "args": {"text": text}, "status": "ok",
            "after": {"window": win, "typed_into": [into] if into else []}}


def _click(seq, win, role, label, parent=None):
    path = ([{"role": parent[0], "label": parent[1]}] if parent else []) + [{"role": role, "label": label}]
    return {"seq": seq, "name": "left_click", "args": {}, "status": "ok",
            "before": {"window": win, "element": {"role": role, "label": label}, "path": path}}


def record(tmp_path, src, dst):
    inbox, arch = W("inbox - 文件资源管理器"), W("archive - 文件资源管理器")
    addr = {"role": "Edit", "label": "地址栏"}
    recs = [_key(0, inbox, "win+e"), _key(1, inbox, "ctrl+l"), _type(2, inbox, src + "\n", addr),
            _click(3, inbox, "ListItem", "a.txt", ("List", "项目视图")),
            _key(4, inbox, "F2"), _key(5, inbox, "ctrl+a"),
            _type(6, inbox, "b.txt", {"role": "Edit", "label": "b.txt"}),  # the box is named after its text
            _key(7, inbox, "Return"), _key(8, inbox, "ctrl+a"), _key(9, inbox, "ctrl+x"),
            _key(10, arch, "win+e"), _key(11, arch, "ctrl+l"), _type(12, arch, dst + "\n", addr),
            _key(13, arch, "ctrl+v")]
    f = tmp_path / "record.jsonl"
    f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")
    return f


def compiled(tmp_path, background_on=True):
    src, dst = str(tmp_path / "inbox"), str(tmp_path / "archive")
    p = {"src_dir": src, "dst_dir": dst, "old1": "a.txt", "new1": "b.txt"}
    return compile_record(record(tmp_path, src, dst), "explorer_rename_move", p, set(), set(),
                          [{"file_exists": "{dst_dir}/{new1}"}], background=background_on), p  # "/" works on both OSes


# ---------------- compiler ----------------
def test_rewrite_turns_every_key_into_a_background_route(tmp_path):
    (sk, notes), _ = compiled(tmp_path)
    got = [(s["action"], (s.get("target") or {}).get("label") or s.get("value"), bool(s.get("bg")))
           for s in sk["steps"]]
    assert got == [("launch", "explorer.exe", False), ("click", "名称", False), ("click", "重命名", False),
                   ("set_value", "{old1}", False), ("key", "Return", True),
                   ("click", "更多选项", False), ("click", "全部选择", False), ("click", "剪切", False),
                   ("launch", "explorer.exe", False), ("click", "粘贴", False)]
    sv, ret, sel = sk["steps"][3], sk["steps"][4], sk["steps"][6]
    assert sk["steps"][1]["target"]["path"][0] == {"role": "ListItem", "label": "{old1}"}  # the row's name cell
    assert sv["value"] == "{new1}" and sv["post"][0]["exists"]["label"] == "{new1}"  # box named after its text
    assert {"exists": {"role": "ListItem", "label": "{new1}", "path": [], "window_app": EX,
                       "window_title": "inbox - 文件资源管理器"}} in ret["post"]  # the rename really landed
    assert sel["target"]["path"][0] == {"role": "AppBar", "label": "FileExplorerCommandBar"}
    assert sk["steps"][2]["post"] == [{"exists": sv["target"]}]  # 重命名 waits for the box, once (dedup)
    assert not [n for n in notes if "D21" in n]


def test_without_background_the_keys_stay(tmp_path):
    (sk, _), _ = compiled(tmp_path, background_on=False)
    assert [s["value"] for s in sk["steps"] if s["action"] == "key"] == ["F2", "ctrl+a", "Return", "ctrl+a", "ctrl+x", "ctrl+v"]


def test_unmapped_shortcut_stays_foreground():
    notes: list[str] = []
    out = background.rewrite([{"action": "key", "value": "ctrl+z", "window_app": EX, "src_seq": [1]},
                              {"action": "key", "value": "Escape", "window_app": "foo.exe", "src_seq": [2]}], notes)
    assert out[0].get("bg") is None and out[1]["bg"] is True
    assert "foreground (D21)" in notes[0]


def test_key_after_foreground_typing_stays_foreground_d58():
    """Save As: path pasted in the foreground, then Return - a window-level key would miss the box."""
    NP = "Notepad.exe"
    notes: list[str] = []
    out = background.rewrite([
        {"action": "key", "value": "ctrl+shift+s", "window_app": NP, "src_seq": [1]},
        {"action": "type_text", "value": "{path}", "window_app": NP, "src_seq": [2]},
        {"action": "key", "value": "Return", "window_app": NP, "src_seq": [3]},
        {"action": "key", "value": "Escape", "window_app": "other.exe", "src_seq": [4]},
    ], notes)
    assert out[2].get("bg") is None and "(D58)" in notes[2]
    assert out[3]["bg"] is True  # another app: no shared focus chain


def test_save_as_path_with_enter_stays_in_the_dialog_d60(tmp_path):
    """Typed 'path\n' closes Save as, so the recorder saw the editor afterwards. The paste and its
    Return belong to the dialog (window before typing), in the foreground (D58), dialog closes last."""
    NP, ed, dlg = "Notepad.exe", {"app": "Notepad.exe", "title": "*hi - Notepad"}, {"app": "Notepad.exe", "title": "Save as"}
    recs = [_key(1, ed, "ctrl+shift+s"), _key(2, dlg, "ctrl+a"), _type(3, ed, "C:\\w\\n.txt\n", None)]
    f = tmp_path / "record.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
    sk, _ = compile_record(f, "save_as", {"path": "C:\\w\\n.txt"}, set(), set(), [{"file_updated": "{path}"}])
    tt, ret = sk["steps"][-2], sk["steps"][-1]
    assert (tt["action"], tt["window_app"], tt["window_title"]) == ("type_text", NP, "Save as")
    assert (ret["value"], ret["window_title"], ret.get("bg")) == ("Return", "Save as", None)
    assert {"window_gone": {"app": NP, "title": "Save as"}} in ret["post"] or any("window_gone" in c for c in ret["post"])
    opener = sk["steps"][0]  # D62: Ctrl+Shift+S waits for the dialog before ctrl+a is sent
    assert {"window_title_contains": "Save as"} in opener["post"]
    assert not any("window_title_contains" in c for c in sk["steps"][1]["post"])  # same window: no wait


def test_keyboard_step_without_app_is_refused_d60():
    rp = Replayer.__new__(Replayer)
    with pytest.raises(Exception, match="no recorded app"):
        rp._window_target(None)


def test_combo_click_with_unseen_list_pick_becomes_select_d69(tmp_path):
    """Save as type: click the combo, pick PNG from a list the recorder sees as the desktop -> one
    set_value on the combo with the value read afterwards; the 'desktop' click is dropped (D66)."""
    P = "mspaint.exe"
    ed, dlg = {"app": P, "title": "photo.png - Paint"}, {"app": P, "title": "Save as"}
    desk = {"app": "explorer.exe", "title": "Program Manager"}
    recs = [_key(1, ed, "ctrl+shift+s"),
            _click(2, dlg, "ComboBox", "Save as type:"),
            {**_click(3, desk, "ListItem", "VALORANT"), "combo_before": {"label": "Save as type:", "value": "Paint (*.paint)"}},
            {**_type(4, dlg, "C:\\w\\s.png", {"role": "Edit", "label": "File name:"}),
             "combo_before": {"label": "Save as type:", "value": "PNG (*.png)"}},  # read after the pick
            _key(5, dlg, "Return")]
    f = tmp_path / "record.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
    sk, notes = compile_record(f, "save_png", {"dst": "C:\\w\\s.png"}, set(), set(), [{"file_updated": "{dst}"}])
    acts = [(s["action"], (s.get("target") or {}).get("label"), s.get("value")) for s in sk["steps"]]
    assert ("set_value", "Save as type:", "PNG (*.png)") in acts
    assert not any(lbl == "VALORANT" for _, lbl, _ in acts)


def test_browser_address_bar_becomes_launch_d77_and_never_explorer_d17():
    from reflex_replay import compiler as C

    E, main, dlg = "msedge.exe", "新建标签页 - 个人 - Microsoft\u200b Edge", "另存为"
    steps = [{"action": "launch", "value": E, "src_seq": [1]},
             {"action": "key", "value": "ctrl+l", "window_app": E, "window_title": main, "src_seq": [2]},
             {"action": "type_text", "value": "{page}", "window_app": E, "window_title": main, "src_seq": [3]},
             {"action": "key", "value": "Return", "window_app": E, "window_title": main, "src_seq": [4]},
             {"action": "key", "value": "ctrl+a", "window_app": E, "window_title": dlg, "src_seq": [5]},
             {"action": "type_text", "value": "{pdf}", "window_app": E, "window_title": dlg, "src_seq": [6]},
             {"action": "key", "value": "Return", "window_app": E, "window_title": dlg, "src_seq": [7]}]
    notes: list[str] = []
    out = C._rewrite_browser_nav(C._rewrite_explorer_nav(steps, notes), notes)
    assert out[0] == {"action": "launch", "value": E, "args": ["{page}"], "src_seq": [1, 2, 3, 4]}
    assert [s["action"] for s in out[1:]] == ["key", "type_text", "key"]  # the Save as dialog is untouched
    # D17 must not fire for a browser's address box, nor for a file path
    edge_addr = [{"action": "set_value", "value": "D:\\x\\page.html", "src_seq": [1],
                  "target": {"role": "Edit", "label": "地址栏", "window_app": E, "window_title": main}},
                 {"action": "key", "value": "Return", "window_app": E, "src_seq": [2]}]
    assert all(s["action"] != "launch" or s["value"] != "explorer.exe" for s in C._rewrite_explorer_nav(edge_addr, []))


def test_typing_into_a_box_with_text_stays_typing_d88(tmp_path):
    """Ctrl+End then type a line into a document that already has text: set_value would wipe it."""
    NP, ed = "Notepad.exe", {"app": "Notepad.exe", "title": "todo.txt - Notepad"}
    doc = {"role": "Document", "label": "Text editor", "value": "first item\rbuy milk 42"}
    new = {"role": "Edit", "label": "File name:", "value": "C:\\w\\a.txt"}
    recs = [_key(1, ed, "ctrl+End"), _type(2, {**ed, "title": "*todo.txt - Notepad"}, "buy milk 42", doc),
            _type(3, {"app": NP, "title": "Save as"}, "C:\\w\\a.txt", new)]
    f = tmp_path / "record.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
    sk, notes = compile_record(f, "append", {"line": "buy milk 42", "path": "C:\\w\\a.txt"}, set(), set(),
                               [{"file_ends_with": ["{path}", "{line}"]}])
    acts = [(s["action"], s.get("value")) for s in sk["steps"]]
    assert ("key", "ctrl+End") in acts and ("type_text", "{line}") in acts
    tt = next(s for s in sk["steps"] if s["action"] == "type_text")
    assert tt["window_title"] == "todo.txt - Notepad"  # the window BEFORE typing, not '*todo.txt' after it
    assert ("set_value", "{path}") in acts  # a box that holds exactly what was typed is still set_value
    assert any("(D88)" in n for n in notes)


# ---------------- replay against a fake Explorer ----------------
class FakeExplorer:
    BAR = ["重命名", "剪切", "粘贴", "更多选项"]

    def __init__(self, root: Path):
        self.root, self.windows, self.sel, self.box, self.more, self.clip = root, [], set(), None, False, []
        self.log: list[str] = []

    def folder(self, title):
        return self.root / title.split(" - ")[0]

    def elements(self, title):
        d = self.folder(title)
        els = [("AppBar", "FileExplorerCommandBar", None), ("List", "项目视图", None)]
        els += [("Button", b + "\u200b\u200b", 0) for b in self.BAR]  # real names end in zero-width spaces
        for f in (sorted(d.iterdir()) if d.exists() else []):  # Details view: a row + its name cell
            els += [("ListItem", f.name, 1), ("Edit", "名称", len(els))]
        if self.more:  # Windows lists this button twice: a parentless popup copy + the one under AppBar
            els += [("Button", "全部选择", None), ("Button", "全部选择", 0)]
        if self.box and self.box[0] == title:
            els += [("Edit", self.box[1], None)]
        return [NS(role=r, label=l, value=l if r == "Edit" else None, element_index=i, parent_index=par,
                   element_token=f"{title}/{i}", selected=(r == "ListItem" and l in self.sel),
                   frame=NS(x=0, y=0, w=10, h=10)) for i, (r, l, par) in enumerate(els)]

    def click(self, title, e):
        e = NS(**{**vars(e), "label": e.label.replace("\u200b", "")})
        self.log.append(f"click {e.label}")
        d = self.folder(title)
        if e.role == "ListItem":
            raise AssertionError("UIA Invoke on a ListItem = OPEN the file (probe S0)")
        if (e.role, e.label) == ("Edit", "名称"):
            self.sel = {self.row_of(title, e)}
        elif e.label == "重命名":
            self.box = (title, next(iter(self.sel)))
            self.old = self.box[1]
        elif e.label == "更多选项":
            self.more = True
        elif e.label == "全部选择":
            assert e.parent_index == 0, "clicked the parentless popup copy"
            self.sel, self.more = {f.name for f in d.iterdir()}, False
        elif e.label == "剪切":
            self.clip = [d / n for n in self.sel]
        elif e.label == "粘贴":
            for f in self.clip:
                f.rename(d / f.name)
        else:
            raise AssertionError(e.label)

    def row_of(self, title, cell):
        return next(x.label for x in self.elements(title) if x.element_index == cell.parent_index)

    def key(self, title, key):
        assert key == "return" and self.box and self.box[0] == title
        d = self.folder(title)
        (d / self.old).rename(d / self.box[1])
        self.box = None


class FakeReplayer(Replayer):
    def __init__(self, ui):
        import time
        self.ui, self.fallbacks, self.debug, self._cache, self.CACHE_S = ui, 0, False, {}, 0.0
        self.t_wall = time.time()

    def _app_windows(self, app):
        return [NS(pid=1, window_id=i + 1, title=t, app_name=EX, z_index=i) for i, t in enumerate(self.ui.windows)]

    def _snapshot(self, w):
        return self.ui.elements(w.title)

    def _launch(self, step):
        self.ui.windows.insert(0, Path(step["args"][0]).name + " - 文件资源管理器")

    def _bg_click(self, w, e, step):
        self.ui.click(w.title, e)

    def _set_value(self, w, e, value):
        assert e.role == "Edit"
        self.ui.box = (w.title, value)

    def _bg_key(self, w, key):
        self.ui.key(w.title, key)

    def _foreground_keys(self, w, keys):
        raise AssertionError(f"foreground keys {keys}")

    def _foreground_paste(self, w, text):
        raise AssertionError("foreground paste")

    def _front_after_launch(self, rest, rec):
        pass

    def _report(self, *a):
        pass


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr("reflex_replay.replay.POLL_S", 0.0)


def test_replay_renames_and_moves_in_the_background(tmp_path):
    (sk, _), p = compiled(tmp_path)
    for s in sk["steps"]:
        s["timeout_ms"] = 50
    (tmp_path / "inbox").mkdir()
    (tmp_path / "archive").mkdir()
    (tmp_path / "inbox" / "a.txt").write_text("x")
    (tmp_path / "inbox" / "c.txt").write_text("y")  # 2 rows -> 2 name cells: only the parent path tells
    ui = FakeExplorer(tmp_path)
    r = FakeReplayer(ui).replay(sk, p, tmp_path / "run", confirm="auto")
    assert r.ok, r.error
    assert sorted(f.name for f in (tmp_path / "archive").iterdir()) == ["b.txt", "c.txt"]
    assert not list((tmp_path / "inbox").iterdir())
    assert not any(t.get("fallback") for t in r.step_times)  # 0 foreground steps
    assert ui.log == ["click 名称", "click 重命名", "click 更多选项", "click 全部选择", "click 剪切", "click 粘贴"]


def test_rename_that_did_not_land_is_caught(tmp_path):
    """The window-level Return goes to whatever has focus; if it misses, the new ListItem never shows."""
    (sk, _), p = compiled(tmp_path)
    for s in sk["steps"]:
        s["timeout_ms"] = 50
    (tmp_path / "inbox").mkdir()
    (tmp_path / "archive").mkdir()
    (tmp_path / "inbox" / "a.txt").write_text("x")
    ui = FakeExplorer(tmp_path)
    ui.key = lambda title, key: None  # the key went nowhere
    r = FakeReplayer(ui).replay(sk, p, tmp_path / "run", confirm="auto")
    assert not r.ok and r.failed_step == 4 and "b.txt" in r.error


def test_run_dialog_arguments_reach_the_launch(tmp_path):
    """⑤ T4: 'notepad <file>' typed into Run must reopen the file on replay (args were dropped)."""
    run = {"app": "explorer.exe", "title": "运行"}
    note = {"app": "Notepad.exe", "title": "report.txt - Notepad"}
    path = r"D:\sb\t4\report.txt"
    recs = [_key(0, note, "win+r"), _type(1, run, f"notepad {path}\n", None),
            _click(2, note, "MenuItem", "Edit")]
    f = tmp_path / "r.jsonl"
    f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")
    sk, _ = compile_record(f, "x", {"path": path}, set(), set(), None)
    assert sk["steps"][0] == {**sk["steps"][0], "action": "launch", "value": "notepad.exe", "args": ["{path}"]}

