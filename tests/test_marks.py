"""Steps that cannot be undone (DESIGN_SKILL_REPLAY §17, D90-D93): no Windows, scripted model.
Uses none of the frozen cases in benchmarks/marks/cases.json."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from test_fallback import SKILL, FakeClient, FakeReplayer, FakeUI, fast, params, short  # noqa: F401

from reflex_replay import marks as K
from reflex_replay import mcp_server as M
from reflex_replay import sdk
from reflex_replay import skills as store
from reflex_replay.fallback import Fallback


def click(label, title="App", app="app.exe", **kw):
    return {"action": "click", "target": {"role": "Button", "label": label, "window_title": title, "window_app": app}, **kw}


def key(value, title="App", app="app.exe", **kw):
    return {"action": "key", "value": value, "window_title": title, "window_app": app, **kw}


class Says:
    """Answers the marking question; None = the API is down."""

    def __init__(self, needs_ok=(), repeat_ok=True):
        self.reply = None if needs_ok is None else {
            "needs_ok": [{"why": w, "step": n} for n, w in needs_ok], "repeat_why": "because", "repeat_ok": repeat_ok}
        self.prompts, self.messages = [], self

    def create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        if self.reply is None:
            raise ConnectionError("down")
        return NS(content=[NS(type="text", text=json.dumps(self.reply))], usage={"input_tokens": 1000, "output_tokens": 100})


@pytest.mark.parametrize("step,sure", [
    (click("Send"), True), (click("Send to"), False), (click("发送"), True), (click("发送到"), False),
    (click("Delete"), True), (click("Deleted Items"), False), (click("删除线"), False), (click("Pay now"), True),
    (click("Replace all"), False), (click("OK"), False), (click("Payments"), False),
    (click("Yes", "Confirm Save As"), True), (click("No", "Confirm Save As"), False), (click("是(Y)", "确认另存为"), True),
    (click("Skip this file", "Replace or Skip Files"), False), (key("Return", "删除文件"), True),
    (key("Delete", "x - File Explorer", "explorer.exe"), True), (key("Delete", "x - Word", "WINWORD.EXE"), False),
    (key("alt+s", "Mail", "olk.exe"), True), (key("ctrl+s", "Mail", "olk.exe"), False),
])
def test_words_that_mean_one_thing(step, sure):
    assert bool(K.certain(step)) is sure


def test_find_joins_model_and_words_and_fails_closed():
    steps = [click("Open"), click("OK", "Book a table"), click("Delete")]
    c = Says([(2, "books a table")])
    m = K.find(c, "claude-sonnet-5-5", "book {n}", {"n": "2"}, steps, r"C:\w")
    assert m.ok and set(m.steps) == {1, 2} and m.repeat_ok and m.cost_usd > 0
    assert r"folder C:\w are put back" in c.prompts[0] and "2. click Button 'OK'" in c.prompts[0]
    assert not K.find(Says([], True), "m", "t", {}, [click("Submit")]).repeat_ok  # the word list overrules a yes
    for bad in (Says(None), Says([(9, "no such step")])):
        m = K.find(bad, "m", "t", {}, steps)
        assert not m.ok and not m.repeat_ok and "could not be checked" in m.repeat_why and set(m.steps) == {2}


def test_put_follows_the_recorded_action_not_the_position():
    full = [click("A", src_seq=[1]), {"action": "type_text", "value": "x", "src_seq": [2]}, key("Return", src_seq=[2]), click("OK", src_seq=[3])]
    m = K.Marks(ok=True, steps={2: "sends"})
    cleaned = {"steps": copy.deepcopy(full[1:])}
    assert [s.get("side_effect") for s in K.put(cleaned, full, m)["steps"]] == [None, "irreversible", None] and cleaned["marked"]
    other = {"steps": [click("Go", src_seq=[2]), click("OK", src_seq=[3])]}  # the key became a click
    assert [s.get("side_effect") for s in K.put(other, full, m)["steps"]] == ["irreversible", None]
    assert "marked" not in K.put({"steps": []}, full, K.Marks())


def test_allowed(monkeypatch):
    s = click("Send")
    assert K.allowed("auto", s, "w") and not K.allowed("no", s, "w")
    seen = []
    assert K.allowed(lambda x: seen.append(x) or True, s, "w") and seen[0]["why"] == "w"

    def no_console(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", no_console)
    assert not K.allowed("ask", s, "w")
    with pytest.raises(ValueError):
        K.allowed("yes", s, "w")


# ---------------- replay and repair ----------------
def test_replay_stops_before_a_marked_step(tmp_path):
    r = FakeReplayer(FakeUI(tmp_path / "note.txt")).replay(short(SKILL), params(tmp_path), tmp_path / "run", confirm="no")
    assert not r.ok and r.steps_done == 4 and "Return" in r.needs_ok and not (tmp_path / "note.txt").exists()


@pytest.mark.parametrize("label", ["irreversible", "none"])  # what Claude calls it does not matter for a known dialog
def test_repair_does_not_overwrite_without_ok_d93(tmp_path, label):
    class Yes(FakeClient):
        def create(self, **kw):
            r = super().create(**kw)
            r.content[0]["input"]["side_effect"] = label
            return r

    skill = short(SKILL)
    skill["steps"][4]["side_effect"] = "none"  # D90: saving itself needs no OK
    c = Yes("yes")
    r = FakeReplayer(FakeUI(tmp_path / "note.txt", file_exists_first=True)).replay(
        skill, params(tmp_path), tmp_path / "run", confirm="no", fallback=Fallback(c, confirm="no"))
    assert not r.ok and "'click Yes' in 'Confirm Save As'" in r.needs_ok and c.calls == 1
    assert (tmp_path / "note.txt").read_text() == "old"
    r = FakeReplayer(FakeUI(tmp_path / "note.txt", file_exists_first=True)).replay(
        skill, params(tmp_path), tmp_path / "run2", confirm="auto", fallback=Fallback(Yes("yes"), confirm="auto"))
    assert r.ok and r.repaired_steps[5]["optional"] and r.repaired_steps[5]["side_effect"] == "irreversible"


# ---------------- learn ----------------
STEPS = [click("New", src_seq=[1]), click("Go", src_seq=[2]), click("Close", src_seq=[3])]


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """learn() with the desktop, the agent and the compiler replaced; counts how often the task is done."""
    import reflex_replay.agent
    import reflex_replay.compiler
    import reflex_replay.env
    import reflex_replay.recorder
    import reflex_replay.replay

    monkeypatch.setenv("REFLEX_HOME", str(tmp_path / "home"))
    work = tmp_path / "work"
    work.mkdir()
    n = NS(cold=0, replays=0, work=work)

    def run_task(prompt, computer, client, run_dir, **kw):
        n.cold += 1
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "record.jsonl").write_text("{}\n")
        return NS(status="done", cost_usd=0.0, elapsed_s=1.0, model_calls=1, final_text="")

    class Rp:
        t_wall = 0.0

        def _check(self, c, t):
            return True

        def replay(self, sk, p, run_dir, **kw):
            n.replays += 1
            return NS(ok=True, done_at=len(sk["steps"]) - 1 if kw.get("on_step") else None, failed_step=None, error="", elapsed_s=0.1)

        def close(self):
            pass

    quiet = NS(start=lambda d: None, stop=lambda: None, close=lambda: None)
    monkeypatch.setattr(reflex_replay.agent, "run_task", run_task)
    monkeypatch.setattr(reflex_replay.recorder, "RecordingComputer", lambda: quiet)
    monkeypatch.setattr(reflex_replay.replay, "Replayer", Rp)
    monkeypatch.setattr(reflex_replay.env, "Desktop", lambda: NS(tidy=lambda: None))
    monkeypatch.setattr(reflex_replay.compiler, "compile_record", lambda rec, sid, p, drop, *a: (
        {"skill_id": sid, "version": 1, "params": {}, "steps": [copy.deepcopy(s) for s in STEPS if not set(s["src_seq"]) & drop]}, None))
    monkeypatch.setattr("time.sleep", lambda s: None)
    n.learn = lambda client, **kw: sdk.learn("t", "do it", {}, check=[{"file_exists": "x"}], workdir=work, client=client,
                                             log=lambda s: None, **kw)
    return n


def test_learn_does_a_task_with_outside_effects_once_d92(lab):
    r = lab.learn(Says([(2, "sends it")], repeat_ok=False))
    sk = json.loads(Path(r.path).read_text(encoding="utf-8"))
    assert lab.cold == 1 and lab.replays == 0 and not r.verified and sk["candidate"] and sk["marked"]
    assert [s.get("side_effect") for s in sk["steps"]] == [None, "irreversible", None] and "'click Go'" in r.needs_ok[0]
    assert any("done once" in x for x in r.notes)


@pytest.mark.parametrize("client,kw", [(Says(), {}), (Says([(2, "sends it")], repeat_ok=False), {"repeat": True})])
def test_learn_repeats_harmless_tasks_and_when_told_to(lab, client, kw):
    assert lab.learn(client, **kw).verified and lab.cold == 3 and lab.replays > 3


def test_learn_without_an_answer_keeps_the_skill_unmarked_d91(lab):
    r = lab.learn(Says(None))
    sk = json.loads(Path(r.path).read_text(encoding="utf-8"))
    assert lab.cold == 1 and lab.replays == 0 and "marked" not in sk and any("could not be checked" in x for x in r.notes)
    asked = []
    got = sdk.run("t", fallback=False, confirm=lambda s: asked.append(s["why"]))  # None = no
    assert not got.ok and "never checked" in got.needs_ok and len(asked) == 1 and lab.replays == 0
    assert "click Go" in sdk.mark("t", client=Says([(2, "sends it")]))[0]
    assert store.load(sdk.home.skills_dir(), "t")[0]["marked"]


# ---------------- MCP ----------------
def _rx(tmp_path, steps, **more):
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "x.v1.json").write_text(json.dumps({"skill_id": "x", "version": 1, "params": {}, "steps": steps, **more}))
    return M.Reflex(tmp_path / "s", lock_path=tmp_path / "desk.lock")


def test_mcp_asks_for_unchecked_skills_and_passes_no_to_the_replay(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(M.sdk, "run", lambda *a, **k: seen.append(k["confirm"]) or sdk.RunResult(
        "x", 1, k["confirm"] == "auto", 1.0, 1, 2, needs_ok="" if k["confirm"] == "auto" else "'click Yes' cannot be undone"))
    yes = click("Yes", "Confirm Save As", side_effect="irreversible", optional=True)
    rx = _rx(tmp_path, [click("Save"), yes])
    r = rx.run_skill("x")
    assert r["needs_confirmation"] and not r["ran"] and "never checked" in r["message"] and "1. click Button 'Save'" in r["steps"]
    sk = json.loads((tmp_path / "s" / "x.v1.json").read_text())
    (tmp_path / "s" / "x.v1.json").write_text(json.dumps({**sk, "marked": True}))
    r = rx.run_skill("x")  # the overwrite question is optional: run, and stop there if it comes up
    assert seen == ["no"] and r["ran"] and r["needs_confirmation"] and "1 of 2 steps" in r["message"]
    assert rx.run_skill("x", allow_irreversible=True)["ok"] and seen == ["no", "auto"]
    assert rx.list_skills()[0]["irreversible_steps"][0]["only_if_asked"]
