"""Read-off-screen steps (D37) + T3 operands (D36), without Windows: a synthetic T3 record,
a fake Calculator + Notepad, and the real compiler and replay loop."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reflex import bench, reads  # noqa: E402
from reflex.compiler import compile_record  # noqa: E402
from reflex.replay import Replayer, substitute  # noqa: E402

RUN = {"app": "explorer.exe", "title": "运行"}
CALC = {"app": "ApplicationFrameHost.exe", "title": "Calculator"}
NOTE = {"app": "Notepad.exe", "title": "*4053 - Notepad"}
SAVE = {"app": "Notepad.exe", "title": "Save as"}


# ---------------- synthetic record of T3 (same shape as recorder.py output) ----------------
def _click(seq, win, role, label):
    return {"seq": seq, "name": "left_click", "args": {}, "status": "ok",
            "before": {"window": win, "element": {"role": role, "label": label},
                       "path": [{"role": role, "label": label}]}}


def _type(seq, win, text, into=None):
    return {"seq": seq, "name": "type", "args": {"text": text}, "status": "ok",
            "after": {"window": win, "typed_into": [into] if into else []}}


def _key(seq, win, k):
    return {"seq": seq, "name": "key", "args": {"text": k}, "status": "ok", "before": {"window": win}}


def record(tmp_path: Path, path: str) -> Path:
    recs = [_key(0, CALC, "super+r"), _type(1, RUN, "calc\n"),
            _click(2, CALC, "Button", "Clear"), _type(3, CALC, "123+456="),
            _click(4, CALC, "Button", "Multiply by"), _type(5, CALC, "7"),
            _click(6, CALC, "Button", "Equals"),
            _key(7, CALC, "super+r"), _type(8, RUN, "notepad\n"),
            _type(9, NOTE, "4053", {"role": "Document", "label": "Text editor"}),
            _key(10, NOTE, "ctrl+s"),
            _type(11, SAVE, path, {"role": "Edit", "label": "File name:"}),
            _key(12, SAVE, "Return")]
    f = tmp_path / "record.jsonl"
    f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")
    return f


def params(tmp_path, a="123", b="456", c="7"):
    return {"path": str(tmp_path / "result.txt"), "a": a, "b": b, "c": c}


SPEC_MATCH = {"window": NS(app_name="ApplicationFrameHost.exe", title="Calculator"),
              "element": NS(role="Text", label="Display is 4,053", value=None),
              "field": "label", "prefix": "Display is ", "suffix": ""}


def spec():
    return reads.spec("4053", "result", SPEC_MATCH, [("Group", "Display"), ("Text", "Display is 4,053")])


def compiled(tmp_path, with_read=True, drop=frozenset()):
    p = params(tmp_path)
    return compile_record(record(tmp_path, p["path"]), "calc_to_notepad", p, set(drop), {12},
                          [{"file_updated": "{path}"}], reads=[spec()] if with_read else None)


# ---------------- fake Calculator + Notepad ----------------
class Calc:
    """Standard mode: immediate execution, left to right."""

    def __init__(self):
        self.acc, self.op, self.cur, self.fresh = None, None, "0", True

    def press(self, ch):
        if ch.isdigit():
            self.cur = ch if self.fresh else self.cur + ch
            self.fresh = False
        elif ch in "+*=":
            v = int(self.cur)
            self.acc = v if self.op is None else (self.acc + v if self.op == "+" else self.acc * v)
            self.cur, self.fresh, self.op = str(self.acc), True, (None if ch == "=" else ch)

    def label(self):
        return f"Display is {int(self.cur):,}"


class FakeUI:
    def __init__(self, path: Path):
        self.path, self.calc, self.windows, self.doc, self.fname = path, None, [], "", ""
        self.display = None  # force a display text (error message)

    def elements(self, title):
        if title == "Calculator":
            spec_ = [("Group", "Display", None), ("Text", self.display or self.calc.label(), 0), ("Button", "Clear", None),
                     ("Button", "Multiply by", None), ("Button", "Equals", None)]
        elif title == "Untitled - Notepad":
            spec_ = [("Document", "Text editor", None)]
        elif title == "Save as":
            spec_ = [("Edit", "File name:", None), ("Button", "Save", None)]
        else:
            spec_ = []
        vals = {"Text editor": self.doc, "File name:": self.fname}
        return [NS(role=r, label=l, value=vals.get(l), element_index=i, parent_index=par,
                   element_token=f"{title}/{i}", frame=NS(x=0, y=0, w=10, h=10))
                for i, (r, l, par) in enumerate(spec_)]

    def act(self, step):
        a, t = step["action"], step.get("target") or {}
        if a == "launch" and step["value"] == "calc.exe":
            self.calc = self.calc or Calc()
            self.windows.append(("Calculator", "ApplicationFrameHost.exe"))
        elif a == "launch" and step["value"] == "notepad.exe":
            self.windows.insert(0, ("Untitled - Notepad", "Notepad.exe"))
        elif a == "click" and t.get("window_app") == "ApplicationFrameHost.exe":
            {"Clear": lambda: setattr(self, "calc", Calc()), "Multiply by": lambda: self.calc.press("*"),
             "Equals": lambda: self.calc.press("=")}[t["label"]]()
        elif a == "type_text" and step.get("window_app") == "ApplicationFrameHost.exe":
            for ch in step["value"]:
                self.calc.press(ch)
        elif a == "set_value" and t["label"] == "Text editor":
            self.doc = step["value"]
        elif a == "set_value" and t["label"] == "File name:":
            self.fname = step["value"]
        elif a == "key" and step["value"].lower() == "ctrl+s":
            self.windows.insert(0, ("Save as", "Notepad.exe"))
        elif a == "key" and step["value"].lower() == "return":
            Path(self.fname).write_text(self.doc)
            self.windows.remove(("Save as", "Notepad.exe"))
        else:
            raise AssertionError(f"unexpected action {step}")


class FakeReplayer(Replayer):
    def __init__(self, ui: FakeUI):  # no Cua Driver
        import time
        self.ui, self.fallbacks, self.debug, self._cache, self.CACHE_S = ui, 0, False, {}, 0.0
        self.t_wall = time.time()

    def _app_windows(self, app):
        return [NS(pid=1, window_id=i + 1, title=t, app_name=ap, z_index=i)
                for i, (t, ap) in enumerate(self.ui.windows) if app is None or ap.lower() == app.lower()]

    def _snapshot(self, w):
        return self.ui.elements(w.title)

    def act(self, step):
        if step["action"] == "read":
            return Replayer.act(self, step)  # the real read path (no Cua call in it)
        self.ui.act(step)

    def _front_after_launch(self, rest, rec):
        pass

    def _report(self, *a):
        pass


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr("reflex.replay.POLL_S", 0.0)


@pytest.fixture(autouse=True)
def t3_defaults():
    yield
    bench.t3_use(*bench.T3_DEFAULT)


# ---------------- pure helpers ----------------
def test_locate_and_extract():
    assert reads.locate_all("4053", "Display is 4,053") == [("Display is ", "")]
    for text in ("14053", "4,053,1", "1.4053", "12 4053", "Display is 579"):
        assert reads.locate_all("4053", text) == [], text
    assert reads.extract("Display is 2,333,331", "Display is ", "") == "2333331"
    assert reads.extract("Display is 9", "Display is ", "") == "9"
    assert reads.extract("Display is Cannot divide by zero", "Display is ", "") is None
    assert reads.glob_match("Display is 12,000", "Display is *")
    assert reads.glob_match("[x] a?", "[x] *") and not reads.glob_match("Result 1", "Display is *")


def test_scan_excludes_the_target_and_refuses_two():
    w = NS(app_name="Notepad.exe", title="n")
    els = [NS(role="Text", label="Display is 4,053", value=None), NS(role="Document", label="Text editor", value="4053")]
    ex = lambda _w, e: e.role == "Document"  # noqa: E731
    assert [m["element"].role for m in reads.scan([(w, els)], "4053", ex)] == ["Text"]
    assert len(reads.scan([(w, els)], "4053", lambda *_: False)) == 2  # caller refuses to guess


def test_dedupe_same_element_under_two_host_windows():
    """Seen on Windows: Settings ('设置') and Calculator share ApplicationFrameHost.exe and both
    listed 'Display is 4,053'. Same text = one element; the recorded title wins."""
    el = lambda: NS(role="Text", label="Display is 4,053", value=None)  # noqa: E731
    settings = NS(app_name="ApplicationFrameHost.exe", title="设置")
    calc = NS(app_name="ApplicationFrameHost.exe", title="Calculator")
    ms = reads.scan([(settings, [el()]), (calc, [el()])], "4053", lambda *_: False)
    assert len(ms) == 2
    one = reads.dedupe(ms, {"Calculator"})
    assert len(one) == 1 and one[0]["window"].title == "Calculator"
    other = NS(role="Text", label="Total 4053", value=None)  # different text -> still ambiguous
    assert len(reads.dedupe(reads.scan([(calc, [el(), other])], "4053", lambda *_: False), {"Calculator"})) == 2


# ---------------- compiler ----------------
def test_operands_become_params_and_4053_is_the_only_candidate(tmp_path):
    sk, _ = compiled(tmp_path, with_read=False)
    vals = [s.get("value") for s in sk["steps"]]
    assert "{a}+{b}=" in vals and "{c}" in vals and "4053" in vals
    assert set(sk["params"]) == {"a", "b", "c", "path"}
    assert reads.candidates(sk["steps"]) == [(7, "4053")]


def test_read_step_inserted_and_chained(tmp_path):
    sk, notes = compiled(tmp_path)
    acts = [s["action"] for s in sk["steps"]]
    k = acts.index("read")
    rd, consumer, before = sk["steps"][k], sk["steps"][k + 1], sk["steps"][k - 1]
    assert before["action"] == "launch" and consumer["value"] == "{$result}"
    assert rd["target"]["label"] == "Display is *" and rd["target"]["glob"] and rd["src_seq"] == consumer["src_seq"]
    assert "4053" not in json.dumps(sk["steps"][k:], ensure_ascii=False)
    # the launch still waits for Notepad (chained through the passive read), and for the display
    labels = [c["exists"]["label"] for c in before["post"] if "exists" in c]
    assert labels == ["Display is *", "Text editor"]
    assert rd["side_effect"] == "none" and sk["reads"][0]["var"] == "result"
    assert not reads.candidates(sk["steps"])


def test_dropping_the_consumer_skips_the_read(tmp_path):
    sk, notes = compiled(tmp_path, drop={9})
    assert "read" not in [s["action"] for s in sk["steps"]]
    assert any("skipped" in n for n in notes)


# ---------------- replay ----------------
@pytest.mark.parametrize("a,b,c,want", [("123", "456", "7", "4053"), ("1", "2", "3", "9"),
                                        ("999", "1", "12", "12000"), ("123456", "654321", "3", "2333331")])
def test_replay_types_what_the_calculator_shows(tmp_path, a, b, c, want):
    sk, _ = compiled(tmp_path)
    ui = FakeUI(tmp_path / "result.txt")
    r = FakeReplayer(ui).replay(sk, params(tmp_path, a, b, c), tmp_path / "run", confirm="auto")
    assert r.ok, r.error
    assert (tmp_path / "result.txt").read_text() == want
    assert [t["read"] for t in r.step_times if "read" in t] == [want]


def test_without_read_the_literal_is_typed(tmp_path):
    """Why D37 exists: the v1-style skill types the recorded 4053 whatever it computed."""
    sk, _ = compiled(tmp_path, with_read=False)
    ui = FakeUI(tmp_path / "result.txt")
    r = FakeReplayer(ui).replay(sk, params(tmp_path, "1", "2", "3"), tmp_path / "run", confirm="auto")
    assert r.ok and (tmp_path / "result.txt").read_text() == "4053"


def test_read_of_a_non_number_fails(tmp_path):
    sk, _ = compiled(tmp_path)
    ui = FakeUI(tmp_path / "result.txt")
    ui.display = "Display is Cannot divide by zero"
    r = FakeReplayer(ui).replay(sk, params(tmp_path), tmp_path / "run", confirm="auto")
    assert not r.ok and "not a number" in r.error and not (tmp_path / "result.txt").exists()


def test_substitute_vars():
    assert substitute({"v": "{$result}", "p": "{a}"}, {"$result": "9", "a": "1"}) == {"v": "9", "p": "1"}


# ---------------- bench (D36) ----------------
def test_t3_operands(monkeypatch, tmp_path):
    monkeypatch.setenv("REFLEX_SANDBOX", str(tmp_path / "sb"))
    assert bench.t3_expected() == "4053" and "(123 + 456) * 7" in bench.TASKS["T3"].prompt()
    bench.t3_use(999, 1, 12)
    p = bench.skill_preset("T3")["params"]
    assert (p["a"], p["b"], p["c"]) == ("999", "1", "12") and bench.t3_expected() == "12000"
    bench.t3_setup()
    (bench.sandbox() / "result.txt").write_text("12,000", encoding="utf-8")
    assert bench.t3_check()[0]
    (bench.sandbox() / "result.txt").write_text("4053", encoding="utf-8")
    ok, why = bench.t3_check()
    assert not ok and "want 12000" in why
