"""User-version SDK (D52-D56): pure parts only - no Windows, no model."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from reflex_replay import checks, env, sdk
from reflex_replay.replay import _read_text


# ---------------- env ----------------
def test_plan_tidy_kills_new_processes_closes_new_windows_of_old_ones():
    base_h, base_p = {1, 2}, {100, 200}
    now = [(1, 100, "notepad.exe"),          # was there -> untouched
           (3, 300, "mspaint.exe"),          # new process -> kill
           (4, 200, "explorer.exe"),         # new window of a running process -> WM_CLOSE
           (5, 400, "explorer.exe"),         # never kill Explorer even if new
           (6, 999, "python.exe")]           # ourselves -> untouched
    kill, close = env.plan_tidy(base_h, base_p, now, self_pids={999})
    assert kill == {300}
    assert close == {4, 5}


def test_snapshot_restore_roundtrip_incl_readonly(tmp_path):
    wd = tmp_path / "work"
    (wd / "inbox").mkdir(parents=True)
    (wd / "inbox" / "a.txt").write_text("A")
    snap = env.snapshot(wd, tmp_path / "snap")
    # the "task" renames, adds, makes something read-only
    (wd / "inbox" / "a.txt").rename(wd / "b.txt")
    (wd / "new").mkdir()
    (wd / "new" / "c.txt").write_text("C")
    os.chmod(wd / "b.txt", stat.S_IREAD)
    env.restore(wd, snap)
    files = sorted(str(p.relative_to(wd)).replace("\\", "/") for p in wd.rglob("*"))
    assert files == ["inbox", "inbox/a.txt"]
    assert (wd / "inbox" / "a.txt").read_text() == "A"


def test_workdir_refuses_home_and_big(tmp_path, monkeypatch):
    with pytest.raises(env.WorkdirError):
        env.check_workdir(Path.home())
    with pytest.raises(env.WorkdirError):
        env.check_workdir(tmp_path / "missing")
    monkeypatch.setattr(env, "MAX_FILES", 2)
    for i in range(3):
        (tmp_path / f"{i}.txt").write_text("x")
    with pytest.raises(env.WorkdirError):
        env.check_workdir(tmp_path)


# ---------------- checks ----------------
def test_validate_accepts_known_and_param_refs():
    c = checks.validate([{"file_updated": "{path}"}, {"file_contains": ["{path}", "{text}"]}],
                        {"path": "x", "text": "y"})
    assert c[1] == {"file_contains": ["{path}", "{text}"]}


@pytest.mark.parametrize("bad", [
    [], [{"exists": "x"}], [{"file_exists": "{nope}"}], [{"file_contains": "x"}],
    [{"file_exists": "a", "file_absent": "b"}],
])
def test_validate_rejects(bad):
    with pytest.raises(checks.CheckError):
        checks.validate(bad, {"path": "x"})


def test_parse_finds_array_in_chatter():
    assert checks.parse('Sure:\n```json\n[{"file_exists": "{p}"}]\n```') == [{"file_exists": "{p}"}]
    with pytest.raises(checks.CheckError):
        checks.parse("no idea")


class _Msg:
    def __init__(self, text):
        self.content = [type("B", (), {"type": "text", "text": text})()]
        self.usage = {"input_tokens": 1000, "output_tokens": 50, "cache_read_input_tokens": None}


def test_propose_one_call_validated():
    calls = []

    class C:
        class messages:
            @staticmethod
            def create(**kw):
                calls.append(kw)
                return _Msg('[{"file_updated": "{path}"}]')

    got, cost = checks.propose(C, "claude-sonnet-5-5", "save {text} to {path}", {"text": "a", "path": "b"})
    assert got == [{"file_updated": "{path}"}] and len(calls) == 1 and cost > 0


def test_read_text_encodings(tmp_path):
    p = tmp_path / "f.txt"
    for data in ["héllo 你好".encode("utf-8"), "héllo 你好".encode("utf-8-sig"), "héllo 你好".encode("utf-16")]:
        p.write_bytes(data)
        assert _read_text(str(p)) == "héllo 你好"


# ---------------- sdk ----------------
def test_pick_best_prefers_all_params_then_fewest_steps():
    assert sdk.pick_best([(0, 9, 20, "a"), (0, 7, 30, "b"), (1, 3, 5, "c")]) == "b"
    with pytest.raises(sdk.LearnError):
        sdk.pick_best([(1, 3, 5, "c")])


@pytest.mark.parametrize("kw,msg", [
    ({"skill_id": "Bad Id"}, "skill_id"),
    ({"params": {"text": "x", "other": "y"}}, "does not use"),
    ({"runs": 3}, "needs workdir"),
    ({"check": [{"exists": "x"}]}, "unknown check"),
])
def test_learn_rejects_bad_input_before_doing_anything(kw, msg, tmp_path, monkeypatch):
    monkeypatch.setenv("REFLEX_HOME", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")  # the key check runs first; never called
    args = {"skill_id": "save_note", "task": "type {text}", "params": {"text": "x"}, **kw}
    with pytest.raises((sdk.LearnError, checks.CheckError), match=msg):
        sdk.learn(args.pop("skill_id"), args.pop("task"), **args)
    assert not (tmp_path / "runs").exists() or not any((tmp_path / "runs").iterdir())


def test_list_skills_and_home(tmp_path, monkeypatch):
    monkeypatch.setenv("REFLEX_HOME", str(tmp_path))
    sd = tmp_path / "skills"
    sd.mkdir()
    base = {"skill_id": "save_note", "params": {"text": "x"}, "steps": [{}, {}], "task": "type {text}"}
    (sd / "save_note.v1.json").write_text(json.dumps({**base, "version": 1}))
    (sd / "save_note.v2.candidate.json").write_text(json.dumps({**base, "version": 2, "steps": [{}]}))
    got = sdk.list_skills()
    assert got == [{"id": "save_note", "kind": "desktop", "version": 2, "candidate": True, "params": ["text"], "example_params": {},
                    "steps": 1, "task": "type {text}", "path": str(sd / "save_note.v2.candidate.json")}]


def test_recorder_splits_trailing_enter_d63():
    from reflex_replay.recorder import RecordingComputer

    rc = RecordingComputer.__new__(RecordingComputer)
    calls = []
    rc._execute_one = lambda name, args: calls.append((name, args["text"])) or [{"type": "text", "text": "OK"}]
    rc.execute("type", {"text": "C:\\w\\n.txt\n"})
    rc.execute("type", {"text": "two\nlines"})
    rc.execute("type", {"text": "\n"})
    assert calls == [("type", "C:\\w\\n.txt"), ("key", "Return"), ("type", "two\nlines"), ("type", "\n")]


def _toggle_rp(lands_on):
    """lands_on: the click number that changes the box (None = never; 'unknown' = unreadable)."""
    from types import SimpleNamespace as NS

    from reflex_replay.replay import Replayer

    rp = Replayer.__new__(Replayer)
    rp._cache, rp.TOGGLE_WAIT_S = {}, 0.02
    clicks = []
    rp._check_state = lambda w, label: None if lands_on == "unknown" else int(
        lands_on is not None and len(clicks) >= lands_on)
    rp._bg_click = lambda w, e, step: clicks.append(1)
    rp.find = lambda t, reuse=False: None
    return rp, clicks, NS(role="CheckBox", label="只读(R)"), NS(app_name="explorer.exe", title="p")


def test_toggle_click_retries_a_swallowed_first_click_d64(monkeypatch):
    monkeypatch.setattr("reflex_replay.replay.POLL_S", 0.0)
    rp, clicks, e, w = _toggle_rp(2)
    rp._toggle_click(w, e, {})
    assert len(clicks) == 2


def test_toggle_click_once_when_it_lands_or_state_unknown(monkeypatch):
    monkeypatch.setattr("reflex_replay.replay.POLL_S", 0.0)
    for lands in (1, "unknown"):
        rp, clicks, e, w = _toggle_rp(lands)
        rp._toggle_click(w, e, {})
        assert len(clicks) == 1


def test_toggle_click_gives_up_after_two(monkeypatch):
    from reflex_replay.replay import StepFailed

    monkeypatch.setattr("reflex_replay.replay.POLL_S", 0.0)
    rp, clicks, e, w = _toggle_rp(None)
    with pytest.raises(StepFailed, match="did not change"):
        rp._toggle_click(w, e, {})
    assert len(clicks) == 2


def test_app_fixtures_and_office_text(tmp_path, monkeypatch):
    """T7-T10 (D65): fixtures build, checks fail before the task, Office text is readable."""
    from reflex_replay import bench

    monkeypatch.setenv("REFLEX_SANDBOX", str(tmp_path))
    for tid in ("T7", "T8", "T9", "T10"):
        bench.TASKS[tid].setup()
        ok, why = bench.TASKS[tid].check()
        assert not ok, (tid, why)
        assert "{" not in bench.TASKS[tid].prompt()
        pre = bench.skill_preset(tid)
        assert set(pre["params"]) == {n for n in pre["params"] if "{" + n + "}" in pre["task"]}
    txt = _read_text(str(tmp_path / "t10" / "sales.xlsx"))
    assert "Northwind" in txt and "980" in txt and "Contoso" not in txt
    assert "Quarterly report draft." in _read_text(str(tmp_path / "t9" / "report.docx"))
    checks.validate(bench.skill_preset("T7")["final_post"], bench.skill_preset("T7")["params"])


def test_resolve_exe_keeps_path_programs_and_absolute(tmp_path):
    from reflex_replay.replay import resolve_exe

    assert resolve_exe("python") == "python" or resolve_exe("python").endswith("python")
    f = tmp_path / "x.exe"
    f.write_text("")
    assert resolve_exe(str(f)) == str(f)
    assert resolve_exe("surely_not_a_program_123.exe") == "surely_not_a_program_123.exe"


def test_toggle_click_skips_a_box_already_as_wanted_d78(monkeypatch):
    monkeypatch.setattr("reflex_replay.replay.POLL_S", 0.0)
    rp, clicks, e, w = _toggle_rp(1)
    rp._check_state = lambda w_, l_: 0  # unchecked, and unchecked is what was recorded
    rp._toggle_click(w, e, {"want_checked": 0})
    assert clicks == []


def test_path_param_folder_and_name_d79(tmp_path):
    from reflex_replay.compiler import _check_params, _sub
    from reflex_replay.replay import substitute

    order = _check_params({"book": "D:\\x\\t10\\sales.xlsx", "customer": "Contoso"})
    used: set[str] = set()
    assert _sub("D:\\x\\t10", order, used) == "{book:dir}"
    assert _sub("sales.xlsx", order, used) == "{book:name}" and used == {"book"}
    assert _sub("D:\\x\\t10\\sales.xlsx", order, set()) == "{book}"  # the whole value still wins
    p = {"book": "E:\\other\\q4.xlsx"}
    assert substitute(["{book:dir}", "{book:name}", "{book}"], p) == ["E:\\other", "q4.xlsx", "E:\\other\\q4.xlsx"]


def test_learn_without_api_key_fails_before_the_desktop(tmp_path, monkeypatch):
    monkeypatch.setenv("REFLEX_HOME", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    with pytest.raises(sdk.LearnError, match="ANTHROPIC_API_KEY"):
        sdk.learn("x_task", "type {t}", {"t": "a"})


def test_file_ends_with_check_d88(tmp_path):
    from types import SimpleNamespace as NS

    from reflex_replay.replay import Replayer

    f = tmp_path / "todo.txt"
    f.write_bytes("first item\r\nbuy milk 42\r\n".encode())
    rp = Replayer.__new__(Replayer)
    assert rp._check({"file_ends_with": [str(f), "buy milk 42"]}, None)
    f.write_text("buy milk 42")  # wiped and replaced: still "contains", still "ends with" - pair it with a
    assert rp._check({"file_ends_with": [str(f), "buy milk 42"]}, None)  # content check of the rest
    f.write_text("buy milk 42\nfirst item")
    assert not rp._check({"file_ends_with": [str(f), "buy milk 42"]}, None)
    checks.validate([{"file_ends_with": ["{p}", "x"]}], {"p": "a"})


def test_file_last_line_catches_a_glued_line_d89(tmp_path):
    from reflex_replay.replay import Replayer

    f = tmp_path / "todo.txt"
    rp = Replayer.__new__(Replayer)
    f.write_bytes(b"first item\r\nbuy milk 42call mom at 7pm")
    chk = {"file_last_line": [str(f), "call mom at 7pm"]}
    assert not rp._check(chk, None) and rp._check({"file_ends_with": [str(f), "call mom at 7pm"]}, None)
    f.write_bytes(b"first item\r\nbuy milk 42\r\ncall mom at 7pm\r\n")
    assert rp._check(chk, None)
