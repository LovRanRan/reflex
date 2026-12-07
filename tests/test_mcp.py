"""MCP server tool bodies (D82-D84), without the MCP SDK and without Windows."""

from __future__ import annotations

import json
import threading
import time

import pytest

from reflex_replay import mcp_server as M


def _skill(tmp_path, irreversible=False, **more):
    sd = tmp_path / "skills"
    sd.mkdir()
    steps = [{"action": "launch", "value": "notepad.exe"},
             {"action": "click", "target": {"role": "Button", "label": "Delete"},
              "side_effect": "irreversible" if irreversible else "none"},
             {"action": "key", "value": "ctrl+s"}]
    (sd / "wipe.v1.json").write_text(json.dumps({"skill_id": "wipe", "version": 1, "params": {"path": "str"},
                                                 "steps": steps, "task": "delete {path}", "marked": True, **more}))
    return sd


def test_list_skills_reports_irreversible_and_foreground(tmp_path):
    rx = M.Reflex(_skill(tmp_path, irreversible=True), lock_path=tmp_path / 'desk.lock')
    (s,) = rx.list_skills()
    assert s["id"] == "wipe" and s["foreground_steps"] == 1
    assert s["irreversible_steps"] == [{"step": 1, "action": "click", "target": "Delete"}]


def test_run_refuses_irreversible_until_allowed_d83(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    rx = M.Reflex(_skill(tmp_path, irreversible=True), lock_path=tmp_path / 'desk.lock')
    ran = []
    from reflex_replay.sdk import RunResult

    monkeypatch.setattr(M.sdk, "run", lambda *a, **k: ran.append(k) or RunResult("wipe", 1, True, 1.0, 3, 3))
    r = rx.run_skill("wipe", {"path": "x"})
    assert r["needs_confirmation"] and not r["ran"] and ran == []
    r = rx.run_skill("wipe", {"path": "x"}, allow_irreversible=True)
    assert r["ran"] and ran[0]["confirm"] == "auto" and ran[0]["max_fallback_usd"] == M.MAX_FALLBACK_USD


def test_run_unknown_skill(tmp_path):
    rx = M.Reflex(_skill(tmp_path), lock_path=tmp_path / 'desk.lock')
    r = rx.run_skill("nope")
    assert not r["ran"] and r["skills"] == ["wipe"]


def test_jobs_one_desktop_driver_at_a_time(tmp_path):
    rx = M.Reflex(_skill(tmp_path), lock_path=tmp_path / 'desk.lock')
    gate = threading.Event()

    def slow(log):
        log("working")
        print("this goes to stderr, not the protocol")
        gate.wait(5)
        return {"done": True}

    job = rx.jobs.start(rx.desk, "learn_skill a", slow)
    with pytest.raises(RuntimeError, match="busy"):
        rx.jobs.start(rx.desk, "learn_skill b", slow)
    with pytest.raises(RuntimeError, match="busy"):
        with rx.desk.use("run_skill wipe"):
            pass
    assert rx.get_job(job["job_id"])["status"] == "running"
    gate.set()
    for _ in range(50):
        if rx.get_job(job["job_id"])["status"] != "running":
            break
        time.sleep(0.05)
    v = rx.get_job(job["job_id"])
    assert v["status"] == "done" and v["result"] == {"done": True} and v["log_tail"] == ["working"]
    with rx.desk.use("run_skill wipe"):  # free again
        pass


def test_failed_job_reports_error(tmp_path):
    rx = M.Reflex(_skill(tmp_path), lock_path=tmp_path / 'desk.lock')

    def boom(log):
        raise ValueError("no successful run")

    job = rx.jobs.start(rx.desk, "learn_skill x", boom)
    for _ in range(50):
        if rx.get_job(job["job_id"])["status"] != "running":
            break
        time.sleep(0.05)
    assert rx.get_job(job["job_id"])["status"] == "failed" and "no successful run" in rx.get_job(job["job_id"])["error"]


def test_run_without_key_turns_fallback_off(tmp_path, monkeypatch):
    from reflex_replay.sdk import RunResult

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    seen = []
    monkeypatch.setattr(M.sdk, "run", lambda *a, **k: seen.append(k) or RunResult("wipe", 1, True, 1.0, 3, 3))
    r = M.Reflex(_skill(tmp_path), lock_path=tmp_path / 'desk.lock').run_skill("wipe", {"path": "x"})
    assert seen[0]["fallback"] is False and "ANTHROPIC_API_KEY" in r["note"]


def test_desk_lock_holds_across_two_servers_d86(tmp_path):
    """Two reflex-mcp processes (the desktop app started two) share one lock file."""
    a, b = M.Desk(tmp_path / "desk.lock"), M.Desk(tmp_path / "desk.lock")
    with a.use("run_skill x"):
        with pytest.raises(RuntimeError, match="another Reflex process"):
            with b.use("learn_skill y"):
                pass
    with b.use("learn_skill y"):  # released: the other one may go now
        pass


def test_load_user_env_never_overrides(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-process")
    M.load_user_env(("ANTHROPIC_API_KEY",))
    import os
    assert os.environ["ANTHROPIC_API_KEY"] == "from-process"
