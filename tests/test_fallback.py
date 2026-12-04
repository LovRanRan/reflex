"""Fallback + candidate logic, without Windows or the API: a fake UI and a scripted fake Claude.

Covers the two D26 scenarios end to end through the real replay loop:
  rename: skill expects 'Filename:', dialog says 'File name:'  -> rebind, candidate restores it
  exists: 'replace?' dialog after Save                         -> click Yes inserted after step 4
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from reflex_replay import skills as store  # noqa: E402
from reflex_replay.compiler import add_dialog_gone  # noqa: E402
from reflex_replay.fallback import Fallback, apply_repair, rebind_steps, unsub  # noqa: E402
from reflex_replay.replay import Replayer, substitute  # noqa: E402

SKILL = json.loads((ROOT / "skills" / "notepad_save.v1.json").read_text(encoding="utf-8"))
MAIN = "*Reflex benchmark T1 - Notepad"


def relabel(x, old, new):
    if isinstance(x, dict):
        return {k: (new if k == "label" and v == old else relabel(v, old, new)) for k, v in x.items()}
    if isinstance(x, list):
        return [relabel(v, old, new) for v in x]
    return x


# ---------------- fake Notepad ----------------
class FakeUI:
    def __init__(self, path: Path, file_exists_first: bool = False):
        self.path, self.confirm_first = path, file_exists_first
        self.windows: list[str] = []
        self.values: dict[tuple[str, str], str] = {}
        if file_exists_first:
            path.write_text("old")
            import os
            os.utime(path, (0, 0))

    def elements(self, title: str):
        if title == MAIN:
            spec = [("Document", "Text editor")]
        elif title == "Save as":
            spec = [("Pane", "Save as"), ("ComboBox", "File name:"), ("Edit", "File name:"), ("Button", "Save")]
        elif title == "Confirm Save As":
            spec = [("Text", "note.txt already exists. Do you want to replace it?"), ("Button", "Yes"), ("Button", "No")]
        else:
            spec = []
        out = []
        for i, (role, label) in enumerate(spec):
            out.append(NS(role=role, label=label, value=self.values.get((title, label)), element_index=i,
                          parent_index=0 if (role == "Edit" and i > 0) else None, element_token=f"{title}/{i}",
                          frame=NS(x=0, y=0, w=10, h=10), enabled=True, selected=False))
        return out

    def act(self, step):
        a = step["action"]
        t = step.get("target") or {}
        if a == "launch":
            self.windows = [MAIN]
        elif a == "set_value":
            self.values[(t["window_title"], t["label"])] = step["value"]
        elif a == "key" and step["value"].lower() == "ctrl+s":
            self.windows.insert(0, "Save as")
        elif a == "key" and step["value"].lower() == "return" and self.windows[0] == "Save as":
            if self.path.exists() and self.confirm_first:
                self.windows.insert(0, "Confirm Save As")
            else:
                self._save()
        elif a == "click" and t.get("label") == "Yes":
            self.windows.remove("Confirm Save As")
            self._save()
        else:
            raise AssertionError(f"unexpected action {step}")

    def _save(self):
        self.path.write_text(self.values.get((MAIN, "Text editor"), ""))
        self.windows.remove("Save as")


class FakeReplayer(Replayer):
    def __init__(self, ui: FakeUI):  # no Cua Driver
        self.ui, self.fallbacks, self.debug, self._cache, self.CACHE_S = ui, 0, False, {}, 0.0
        import time
        self.t_wall = time.time()

    def _app_windows(self, app):
        return [NS(pid=1, window_id=i + 1, title=t, app_name="Notepad.exe", z_index=i)
                for i, t in enumerate(self.ui.windows)]

    def _snapshot(self, w):
        return self.ui.elements(w.title)

    def act(self, step):
        if step["action"] in ("click", "set_value") and self.find(step["target"]) is None:
            from reflex_replay.replay import StepFailed
            raise StepFailed("act", "target vanished between pre-check and action")
        self.ui.act(step)

    def _front_after_launch(self, rest, rec):
        pass

    def _report(self, *a):
        pass


# ---------------- scripted fake Claude ----------------
class FakeClient:
    """Reads the element list in the last prompt and answers with one scripted tool call."""

    def __init__(self, want: str):
        self.want, self.calls = want, 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        text = "\n".join(b.get("text", "") for b in kw["messages"][-1]["content"] if isinstance(b, dict))
        if self.want == "rebind":
            n = re.search(r"#(\d+) Edit 'File name:'", text).group(1)
            call = {"name": "rebind", "input": {"id": int(n)}}
        else:
            n = re.search(r"#(\d+) Button 'Yes'", text).group(1)
            call = {"name": "click", "input": {"id": int(n), "side_effect": "irreversible"}}
        block = {"type": "tool_use", "id": f"tu{self.calls}", **call}
        return NS(content=[block], usage=NS(input_tokens=1000, output_tokens=50,
                                            cache_creation_input_tokens=0, cache_read_input_tokens=0))


def params(tmp_path):
    return {"text": "hello\nworld", "path": str(tmp_path / "note.txt")}


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr("reflex_replay.replay.POLL_S", 0.0)
    monkeypatch.setattr(Fallback, "_shot", staticmethod(lambda: None))


def short(skill):
    s = copy.deepcopy(skill)
    for st in s["steps"]:
        st["timeout_ms"] = 50
    return s


# ---------------- tests ----------------
def test_pure_replay_passes(tmp_path):
    ui = FakeUI(tmp_path / "note.txt")
    r = FakeReplayer(ui).replay(short(SKILL), params(tmp_path), tmp_path / "run", confirm="auto")
    assert r.ok and not r.repairs and (tmp_path / "note.txt").read_text() == "hello\nworld"


def test_exists_without_fallback_now_fails(tmp_path):
    """D28: before, file_exists passed with the 'replace?' dialog still open."""
    ui = FakeUI(tmp_path / "note.txt", file_exists_first=True)
    r = FakeReplayer(ui).replay(short(SKILL), params(tmp_path), tmp_path / "run", confirm="auto")
    assert not r.ok and r.failed_step == 4 and "post" in r.error


def test_rename_scenario_rebind_and_candidate(tmp_path):
    bad = relabel(SKILL, "File name:", "Filename:")
    ui = FakeUI(tmp_path / "note.txt")
    rp = FakeReplayer(ui)
    fb = Fallback(FakeClient("rebind"))
    r = rp.replay(short(bad), params(tmp_path), tmp_path / "run1", confirm="auto", fallback=fb)
    assert r.ok, r.error
    assert [x["kind"] for x in r.repairs] == ["rebind"] and r.repairs[0]["step"] == 2
    assert r.model_calls == 1 and len(r.repaired_steps) == len(bad["steps"])
    assert "Filename:" not in json.dumps(r.repaired_steps)  # every reference swapped (step 2 post + step 3)
    # candidate -> verify run without fallback -> promote
    sdir = tmp_path / "skills"; sdir.mkdir()
    (sdir / "notepad_save.v1.json").write_text(json.dumps(bad))
    store.write_candidate(bad, r.repaired_steps, {"step": 2}, sdir)
    cand, path, is_cand = store.load(sdir, "notepad_save")
    assert is_cand and cand["version"] == 2
    (tmp_path / "note.txt").unlink()
    r2 = FakeReplayer(FakeUI(tmp_path / "note.txt")).replay(short(cand), params(tmp_path), tmp_path / "run2", confirm="auto")
    assert r2.ok and not r2.repairs
    out = store.promote(path)
    assert out.name == "notepad_save.v2.json" and store.load(sdir, "notepad_save")[2] is False


def test_exists_scenario_inserts_click_yes(tmp_path):
    ui = FakeUI(tmp_path / "note.txt", file_exists_first=True)
    fb = Fallback(FakeClient("yes"))
    r = FakeReplayer(ui).replay(short(SKILL), params(tmp_path), tmp_path / "run1", confirm="auto", fallback=fb)
    assert r.ok, r.error
    assert [x["kind"] for x in r.repairs] == ["actions"]
    st = r.repaired_steps
    assert len(st) == 6 and st[5]["action"] == "click" and st[5]["target"]["label"] == "Yes"
    assert st[5]["side_effect"] == "irreversible" and st[5]["post"] == SKILL["steps"][4]["post"]
    # D44: the dialog is new to the skill -> the inserted click is optional, Return accepts either outcome
    assert st[5]["optional"] is True
    assert st[4]["post"] == [{"any_of": [[{"exists": st[5]["target"]}], SKILL["steps"][4]["post"]]}]
    # the candidate replays clean when the file exists again (clicks Yes) ...
    ui2 = FakeUI(tmp_path / "note.txt", file_exists_first=True)
    cand = {**SKILL, "steps": st}
    r2 = FakeReplayer(ui2).replay(short(cand), params(tmp_path), tmp_path / "run2", confirm="auto")
    assert r2.ok and (tmp_path / "note.txt").read_text() == "hello\nworld"
    # ... and when it does not (no dialog -> the optional step is skipped, §7.7 gap closed)
    (tmp_path / "note.txt").unlink()
    r3 = FakeReplayer(FakeUI(tmp_path / "note.txt")).replay(short(cand), params(tmp_path), tmp_path / "run3",
                                                            confirm="auto")
    assert r3.ok and (tmp_path / "note.txt").read_text() == "hello\nworld"
    assert [t.get("skipped") for t in r3.step_times][-1] == "optional"


class PopupUI(FakeUI):
    """An unrelated app's window (Updater.exe) pops up after Ctrl+S and hides the dialog until closed."""

    def __init__(self, path):
        super().__init__(path)
        self.popup = False

    def elements(self, title):
        if title == "Update":
            return [NS(role=r, label=l, value=None, element_index=i, parent_index=None, element_token=f"u/{i}",
                       frame=NS(x=0, y=0, w=10, h=10), enabled=True, selected=False)
                    for i, (r, l) in enumerate([("Text", "Updates are ready"), ("Button", "Later")])]
        if title == "Save as" and self.popup:
            return []
        return super().elements(title)

    def act(self, step):
        t = step.get("target") or {}
        if step["action"] == "click" and t.get("label") == "Later":
            self.popup = False
            return
        super().act(step)
        if step["action"] == "key" and step["value"].lower() == "ctrl+s":
            self.popup = True


class PopupReplayer(FakeReplayer):
    def _app_windows(self, app):
        wins = [("Update", "Updater.exe")] if self.ui.popup else []
        wins += [(t, "Notepad.exe") for t in self.ui.windows]
        return [NS(pid=1, window_id=i + 1, title=t, app_name=a, z_index=i)
                for i, (t, a) in enumerate(wins) if app is None or a.lower() == app.lower()]


class Dismiss(FakeClient):
    def create(self, **kw):
        self.calls += 1
        text = "\n".join(b.get("text", "") for b in kw["messages"][-1]["content"] if isinstance(b, dict))
        n = re.search(r"#(\d+) Button 'Later'", text).group(1)
        block = {"type": "tool_use", "id": f"tu{self.calls}", "name": "click", "input": {"id": int(n)}}
        return NS(content=[block], usage=NS(input_tokens=1000, output_tokens=50,
                                            cache_creation_input_tokens=0, cache_read_input_tokens=0))


def test_unrelated_popup_is_closed_not_written(tmp_path):
    """D45: a window of another app is dismissed by the fallback and never becomes part of the skill."""
    ui = PopupUI(tmp_path / "note.txt")
    r = PopupReplayer(ui).replay(short(SKILL), params(tmp_path), tmp_path / "run", confirm="auto",
                                 fallback=Fallback(Dismiss("x")))
    assert r.ok, r.error
    assert [x["kind"] for x in r.repairs] == ["dismiss"] and r.repaired_steps is None
    assert (tmp_path / "note.txt").read_text() == "hello\nworld"


def test_second_fallback_is_takeover(tmp_path):
    """D22: a second mismatch in one replay escalates to takeover (not written back)."""
    bad = relabel(SKILL, "File name:", "Filename:")
    ui = FakeUI(tmp_path / "note.txt", file_exists_first=True)

    class Both(FakeClient):
        def create(self, **kw):
            text = "\n".join(b.get("text", "") for b in kw["messages"][-1]["content"] if isinstance(b, dict))
            self.want = "yes" if "TAKE OVER" in text or "Confirm Save As" in text else "rebind"
            return super().create(**kw)

    r = FakeReplayer(ui).replay(short(bad), params(tmp_path), tmp_path / "run", confirm="auto",
                                fallback=Fallback(Both("rebind")))
    assert r.ok and r.takeover and r.repaired_steps is None
    assert [x["kind"] for x in r.repairs] == ["rebind", "takeover"]


def test_budget_exhausted_fails(tmp_path):
    class Lost(FakeClient):
        def create(self, **kw):
            self.calls += 1
            return NS(content=[{"type": "text", "text": "hmm"}],
                      usage=NS(input_tokens=10, output_tokens=5, cache_creation_input_tokens=0, cache_read_input_tokens=0))

    ui = FakeUI(tmp_path / "note.txt", file_exists_first=True)
    c = Lost("x")
    r = FakeReplayer(ui).replay(short(SKILL), params(tmp_path), tmp_path / "run", confirm="auto",
                                fallback=Fallback(c, step_turns=2, takeover_turns=3))
    assert not r.ok and c.calls == 5 and "budget" in r.error


def test_cost_budget_stops_repairs_d84(tmp_path):
    class Pricey(FakeClient):
        def create(self, **kw):
            self.calls += 1
            return NS(content=[{"type": "text", "text": "hmm"}],
                      usage=NS(input_tokens=20000, output_tokens=500, cache_creation_input_tokens=0, cache_read_input_tokens=0))

    ui = FakeUI(tmp_path / "note.txt", file_exists_first=True)
    c = Pricey("x")  # $0.045 per call on Sonnet -> the 3rd call would pass $0.10
    r = FakeReplayer(ui).replay(short(SKILL), params(tmp_path), tmp_path / "run", confirm="auto",
                                fallback=Fallback(c, step_turns=20, takeover_turns=20, max_cost_usd=0.10))
    assert not r.ok and c.calls == 3 and "cost budget" in r.error


# ---------------- pure helpers ----------------
def test_unsub_longest_first():
    p = {"dir": r"C:\sb", "path": r"C:\sb\note.txt", "x": "ab"}
    assert unsub(r"save C:\sb\note.txt in C:\sb ab", p) == "save {path} in {dir} ab"


def test_rebind_counts_and_params():
    steps = SKILL["steps"]
    p = {"text": "t", "path": r"C:\x\note.txt"}
    old = substitute(steps[3]["target"], p)
    new = {**steps[3]["target"], "label": "Name:"}
    out, n = rebind_steps(steps, old, new, p)
    assert n == 2 and out[2]["post"][0]["exists"]["label"] == "Name:" and out[3]["target"]["label"] == "Name:"


def test_apply_repair_replace_on_pre():
    steps = SKILL["steps"]
    act = {"action": "click", "target": {"role": "Button", "label": "OK", "path": [], "window_app": "a",
                                         "window_title": "w"}, "side_effect": "none"}
    out, nxt = apply_repair(steps, 1, "pre", [act])
    assert len(out) == len(steps) and out[1]["action"] == "click" and out[1]["post"] == steps[1]["post"] and nxt == 2


def test_add_dialog_gone_idempotent():
    st = copy.deepcopy(SKILL["steps"])
    assert add_dialog_gone(st) == []  # already applied to the shipped skill
    st[4]["post"] = [c for c in st[4]["post"] if "window_gone" not in c]
    assert add_dialog_gone(st) == ["step 4: + window_gone 'Save as'"]


def test_candidate_rejected_keeps_old(tmp_path):
    sdir = tmp_path / "s"; sdir.mkdir()
    (sdir / "k.v1.json").write_text(json.dumps({"skill_id": "k", "version": 1, "steps": []}))
    p = store.write_candidate({"skill_id": "k", "version": 1, "steps": []}, [], {}, sdir)
    assert store.load(sdir, "k")[2] is True
    store.reject(p, tmp_path / "run")
    s, path, cand = store.load(sdir, "k")
    assert not cand and s["version"] == 1 and (tmp_path / "run" / "rejected_k.v2.candidate.json").exists()


def test_probe_sees_task_done_when_only_the_chained_post_fails(tmp_path):
    """§8 (T1 clean run 2): junk after the save makes step 4's post wait for a Save button that
    never comes; the probe must still report the task done at step 4."""
    junk = {"action": "click", "target": {"role": "Button", "label": "Save", "path": [], "window_app": "Notepad.exe",
                                          "window_title": "Save as"}, "pre": [{"exists": "@target"}], "post": [],
            "timeout_ms": 50, "side_effect": "none", "src_seq": [29]}
    sk = short(SKILL)
    sk["steps"][4]["post"] = [{"exists": junk["target"]}]
    sk["steps"].append(junk)
    path = tmp_path / "note.txt"
    r = FakeReplayer(FakeUI(path)).replay(sk, params(tmp_path), tmp_path / "run", confirm="auto",
                                         on_step=lambda k: path.exists())
    assert r.ok and r.done_at == 4
    r2 = FakeReplayer(FakeUI(tmp_path / "n2.txt")).replay(sk, {**params(tmp_path), "path": str(tmp_path / "n2.txt")},
                                                         tmp_path / "run2", confirm="auto")
    assert not r2.ok and r2.failed_step == 4  # without the probe it is a normal failure


def test_learned_timeout_detects_mismatch_sooner(tmp_path):
    """§9: a learned 0.2 s post timeout fails in ~0.2 s where the compiled 3 s would wait 3 s."""
    import time
    sk = copy.deepcopy(SKILL)
    sk["steps"][2]["post"] = [{"exists": {"role": "Edit", "label": "Nope", "path": [], "window_app": "Notepad.exe",
                                          "window_title": "Save as"}}]
    t0 = time.perf_counter()
    r = FakeReplayer(FakeUI(tmp_path / "note.txt")).replay(sk, params(tmp_path), tmp_path / "run", confirm="auto",
                                                          learned={2: (None, 0.2)})
    took = time.perf_counter() - t0
    assert not r.ok and r.failed_step == 2 and took < 1.5
    assert r.step_times[0]["to"] == [10.0, 10.0]  # no learned value -> compiled default kept


def test_window_closing_mid_lookup_is_no_match(tmp_path):
    """④: a window listed, then gone before it is read (driver error) = no match there, not a crash."""
    class Gone(FakeReplayer):
        def _snapshot(self, w):
            if w.title == "Ghost":
                raise RuntimeError("Tool: tool='get_window_state', message='No window with window_id 1 exists'")
            return super()._snapshot(w)

        def _app_windows(self, app):
            return [NS(pid=1, window_id=99, title="Ghost", app_name="Notepad.exe", z_index=0)] + super()._app_windows(app)

    r = Gone(FakeUI(tmp_path / "note.txt")).replay(short(SKILL), params(tmp_path), tmp_path / "run", confirm="auto")
    assert r.ok, r.error
