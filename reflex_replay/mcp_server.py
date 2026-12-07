"""Reflex as an MCP server (DESIGN §16, D82-D84): Claude Code / Codex list, run and learn skills.

    pip install "reflex-replay[mcp]"
    claude mcp add reflex -- <venv>\\Scripts\\reflex-mcp.exe          # optional: --skills-dir <dir>

Tools:
  list_skills()                         what is there, its params, irreversible / foreground steps
  run_skill(skill_id, params, ...)      verified replay, 0 model calls; one mismatched step -> Claude
                                        (fallback, max $0.10 per run, D84); without
                                        allow_irreversible=true it refuses skills with steps that cannot
                                        be undone (D83) and skills never checked for them, and stops
                                        before a repair or an optional step that cannot be undone (D93)
  learn_skill(skill_id, task, params)   background job (minutes): Claude does the task, Reflex compiles it
  get_job(job_id)                       progress / result of a learn job
stdout carries the protocol: everything Reflex prints goes to stderr while a tool runs. Only one job
that drives the desktop runs at a time.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
import threading
import time
import traceback
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import marks, sdk

MAX_FALLBACK_USD = 0.10


class Desk:
    """One desktop, one driver at a time: a learn job or a replay (they both move windows / keys).
    D86: the Claude desktop app started TWO reflex-mcp processes - a thread lock alone does not see the
    other one, so a file lock (~/.reflex/desk.lock) guards across processes too."""

    def __init__(self, lock_path: str | Path | None = None) -> None:
        self.lock = threading.Lock()
        self.busy: str | None = None
        self.path = Path(lock_path) if lock_path else sdk.home.home() / "desk.lock"
        self._fh = None

    def acquire(self, what: str) -> None:
        if not self.lock.acquire(blocking=False):
            raise RuntimeError(f"the desktop is busy: {self.busy}. Wait for it (get_job) and try again.")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fh = open(self.path, "a+")
            try:
                if sys.platform == "win32":
                    import msvcrt

                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                fh.close()
                raise RuntimeError("the desktop is busy in another Reflex process (a run or learn job). "
                                   "Wait and try again.") from None
        except BaseException:
            self.lock.release()
            raise
        self._fh, self.busy = fh, what

    def release(self) -> None:
        fh, self._fh, self.busy = self._fh, None, None
        try:
            if fh is not None:
                if sys.platform == "win32":
                    import msvcrt

                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                fh.close()  # closing also drops an flock
        finally:
            self.lock.release()

    @contextlib.contextmanager
    def use(self, what: str):
        self.acquire(what)
        try:
            yield
        finally:
            self.release()


class Jobs:
    def __init__(self) -> None:
        self.jobs: dict[str, dict[str, Any]] = {}

    def start(self, desk: Desk, what: str, fn) -> dict[str, Any]:
        desk.acquire(what)
        jid = uuid.uuid4().hex[:8]
        job = {"job_id": jid, "what": what, "status": "running", "started": time.time(), "log": [],
               "result": None, "error": None}
        self.jobs[jid] = job

        def log(msg: str) -> None:
            job["log"].append(str(msg))
            print(msg, file=sys.stderr, flush=True)

        def body() -> None:
            try:
                with contextlib.redirect_stdout(sys.stderr):
                    job["result"] = fn(log)
                job["status"] = "done"
            except Exception as e:  # noqa: BLE001 - reported to the client
                job["status"], job["error"] = "failed", f"{type(e).__name__}: {e}"
                traceback.print_exc(file=sys.stderr)
            finally:
                job["ended"] = time.time()
                desk.release()

        threading.Thread(target=body, daemon=True, name=f"reflex-job-{jid}").start()
        return job

    def view(self, jid: str, tail: int = 15) -> dict[str, Any]:
        job = self.jobs.get(jid)
        if job is None:
            return {"error": f"no job {jid!r}", "known": list(self.jobs)}
        out = {k: job[k] for k in ("job_id", "what", "status", "result", "error")}
        out["elapsed_s"] = round((job.get("ended") or time.time()) - job["started"], 1)
        out["log_tail"] = job["log"][-tail:]
        return out


def skill_facts(skill: dict[str, Any]) -> dict[str, Any]:
    steps = skill.get("steps", [])
    irr = [{"step": i, "action": st["action"], "target": (st.get("target") or {}).get("label") or st.get("value"),
            **({"only_if_asked": True} if st.get("optional") else {})}  # e.g. "Yes" if the file exists already
           for i, st in enumerate(steps) if st.get("side_effect") == "irreversible"]
    fg = sum(1 for st in steps if st["action"] == "type_text" or (st["action"] == "key" and not st.get("bg")))
    return {"irreversible_steps": irr, "checked": bool(skill.get("marked")), "foreground_steps": fg}


def gate(skill: dict[str, Any], allow_irreversible: bool) -> dict[str, Any] | None:
    """D83: None = go; else the refusal to return instead of running."""
    if allow_irreversible:
        return None
    irr = [s for s in skill_facts(skill)["irreversible_steps"] if not s.get("only_if_asked")]
    if not skill.get("marked"):
        return {"ok": False, "ran": False, "needs_confirmation": True, "irreversible_steps": irr,
                "steps": marks.describe(skill.get("steps", [])),
                "message": "This skill was never checked for steps that cannot be undone. Show the user what it "
                           "does, ask, then call run_skill again with allow_irreversible=true."}
    if irr:
        return {"ok": False, "ran": False, "needs_confirmation": True, "irreversible_steps": irr,
                "message": "This skill has steps that cannot be undone (listed). Ask the user to confirm, "
                           "then call run_skill again with allow_irreversible=true."}
    return None


def jsonable(x: Any) -> Any:
    if isinstance(x, Path):
        return str(x)
    if isinstance(x, dict):
        return {k: jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    return x


class Reflex:
    """The tool bodies, independent of the MCP SDK (unit-tested without it)."""

    def __init__(self, skills_dir: str | Path | None = None, model: str = sdk.DEFAULT_MODEL,
                 lock_path: str | Path | None = None) -> None:
        self.skills_dir, self.model = skills_dir, model
        self.desk, self.jobs = Desk(lock_path), Jobs()

    def list_skills(self) -> list[dict[str, Any]]:
        from . import skills as store

        out = []
        for s in sdk.list_skills(self.skills_dir):
            sk, _, _ = store.load(Path(s["path"]).parent, s["id"])
            out.append({**s, **skill_facts(sk)})
        return out

    def run_skill(self, skill_id: str, params: dict[str, str] | None = None, allow_irreversible: bool = False,
                  fallback: bool = True) -> dict[str, Any]:
        from . import skills as store

        sdir = Path(self.skills_dir) if self.skills_dir else None
        try:
            sk, _, _ = store.load(sdir or sdk.home.skills_dir(), skill_id)
        except FileNotFoundError:
            return {"ok": False, "ran": False, "error": f"no skill {skill_id!r}", "skills": [s["id"] for s in self.list_skills()]}
        refusal = gate(sk, allow_irreversible)
        if refusal:
            return refusal
        note = None
        if fallback and not sdk.has_api_key():  # a mismatch would crash the repair: plain replay instead
            fallback, note = False, "fallback off: " + sdk.NO_KEY
        with self.desk.use(f"run_skill {skill_id}"), contextlib.redirect_stdout(sys.stderr):
            r = sdk.run(skill_id, params or {}, fallback=fallback, model=self.model,
                        confirm="auto" if allow_irreversible else "no",
                        skills_dir=self.skills_dir, max_fallback_usd=MAX_FALLBACK_USD)
        out = {"ran": True, **jsonable(asdict(r)), **({"note": note} if note else {})}
        if r.needs_ok:
            out.update(needs_confirmation=True, message=(
                f"Stopped after {r.steps_done} of {r.steps_total} steps, before something that cannot be undone: "
                f"{r.needs_ok}. Ask the user. allow_irreversible=true starts again from the first step, so what was "
                "done so far is done again; an open dialog may have to be closed first."))
        return out

    def learn_skill(self, skill_id: str, task: str, params: dict[str, str] | None = None,
                    check: list[dict[str, Any]] | None = None, workdir: str | None = None,
                    repeat: bool = False) -> dict[str, Any]:
        def fn(log):
            r = sdk.learn(skill_id, task, params or {}, check=check, workdir=workdir, model=self.model,
                          skills_dir=self.skills_dir, repeat=repeat, log=log)
            return jsonable(asdict(r))

        job = self.jobs.start(self.desk, f"learn_skill {skill_id}", fn)
        return {"job_id": job["job_id"], "status": "running",
                "note": "Claude now uses the real mouse and keyboard for several minutes (3 runs + clean-up "
                        "replays). The user should not touch them. Poll get_job(job_id) about once a minute."}

    def get_job(self, job_id: str) -> dict[str, Any]:
        return self.jobs.view(job_id)


def build_server(rx: Reflex):
    try:  # SDK v2 (protocol 2026-07-28)
        from mcp.server import MCPServer as Server
    except ImportError:  # SDK v1
        from mcp.server.fastmcp import FastMCP as Server

    mcp = Server("reflex")

    @mcp.tool()
    def list_skills() -> list[dict[str, Any]]:
        """List the desktop skills Reflex can replay on this Windows PC: id, params, the task each was
        learned from, steps that cannot be undone, and steps that use the real keyboard."""
        return rx.list_skills()

    @mcp.tool()
    def run_skill(skill_id: str, params: dict[str, str] | None = None, allow_irreversible: bool = False,
                  fallback: bool = True) -> dict[str, Any]:
        """Replay a learned skill with these params: no model calls, seconds, mostly in the background.
        If a step no longer matches the UI, Claude repairs that one step (max $0.10) unless fallback=false.
        needs_confirmation=true in the result means a step cannot be undone (it sends, pays, deletes,
        overwrites): tell the user what it is, and only after their yes call again with
        allow_irreversible=true. ok=true only if the skill's end-state check passed."""
        return rx.run_skill(skill_id, params, allow_irreversible, fallback)

    @mcp.tool()
    def learn_skill(skill_id: str, task: str, params: dict[str, str] | None = None,
                    check: list[dict[str, Any]] | None = None, workdir: str | None = None,
                    repeat: bool = False) -> dict[str, Any]:
        """Teach Reflex a new desktop task. task is plain English with {name} for each value that
        changes between runs; params gives the values for this run (use values that differ from the app's
        defaults). check: optional end-state predicates, e.g. [{"file_updated": "{path}"}]. workdir: a
        small folder the task works in, restored before each clean-up trial (needed to clean up).
        Learning REALLY does the task with these values: an email is sent, a file is deleted. With workdir
        it is done dozens of times, unless it has effects that putting the files back does not undo; then
        it is done once. repeat=true lifts that: only if the user says repeating is fine (a test account).
        Starts a background job of several minutes that drives the REAL mouse and keyboard - tell the
        user first. Returns job_id; poll get_job."""
        return rx.learn_skill(skill_id, task, params, check, workdir, repeat)

    @mcp.tool()
    def get_job(job_id: str) -> dict[str, Any]:
        """Status of a learn_skill job: running / done / failed, recent log lines, and the result."""
        return rx.get_job(job_id)

    return mcp


def load_user_env(names: tuple[str, ...] = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "REFLEX_HOME")) -> list[str]:
    """D87: MCP clients start stdio servers with a small whitelist of environment variables (the Claude
    desktop app dropped ANTHROPIC_API_KEY although it was a user variable). On Windows, take the
    variables the user persisted (HKCU, then HKLM Environment) when they are missing here. Returns names."""
    if sys.platform != "win32":
        return []
    import winreg

    got = []
    for name in names:
        if os.environ.get(name):
            continue
        for root, sub in ((winreg.HKEY_CURRENT_USER, "Environment"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
            try:
                with winreg.OpenKey(root, sub) as k:
                    v, _ = winreg.QueryValueEx(k, name)
            except OSError:
                continue
            if str(v).strip():
                os.environ[name] = os.path.expandvars(str(v).strip())
                got.append(name)
                break
    return got


def main() -> None:
    ap = argparse.ArgumentParser(prog="reflex-mcp")
    ap.add_argument("--skills-dir", help="default: ~/.reflex/skills (or $REFLEX_HOME/skills)")
    ap.add_argument("--model", default=sdk.DEFAULT_MODEL)
    a = ap.parse_args()
    import logging

    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    loaded = load_user_env()
    if loaded:
        print(f"reflex-mcp: took {loaded} from the user's persisted environment", file=sys.stderr)
    mcp = build_server(Reflex(a.skills_dir, a.model))
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
