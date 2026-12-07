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
  get_job(job_id)                       progress / result of a job
  log_in(url)                           opens a browser window where the user logs in to a website
With url, learn_skill does the task in a browser in the background, and run_skill replays it there
(DESIGN_PREDICTIVE §10; with login=true in the user's account, §11). These are jobs: if one is not finished after
WAIT_S, the tool returns its job_id.
stdout carries the protocol: everything Reflex prints goes to stderr while a tool runs. Only one job
that drives the desktop runs at a time; browser jobs run next to it, one after the other.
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

from . import logins, marks, sdk

MAX_FALLBACK_USD = 0.10  # desktop; browser skills: web.RUN_USD
WAIT_S = 45.0            # some clients give up on a tool call after 60 s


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

    def start(self, desk: Desk | None, what: str, fn) -> dict[str, Any]:
        """desk None: a browser job. It does not touch the desktop and prints nothing, so stdout stays as it is (two jobs
        redirecting it at once would put it back in the wrong order)."""
        if desk:
            desk.acquire(what)
        jid = uuid.uuid4().hex[:8]
        job = {"job_id": jid, "what": what, "status": "running", "started": time.time(), "log": [],
               "result": None, "error": None, "over": threading.Event()}
        self.jobs[jid] = job

        def log(msg: str) -> None:
            job["log"].append(str(msg))
            print(msg, file=sys.stderr, flush=True)

        def body() -> None:
            try:
                with contextlib.redirect_stdout(sys.stderr) if desk else contextlib.nullcontext():
                    job["result"] = fn(log)
                job["status"] = "done"
            except Exception as e:  # noqa: BLE001 - reported to the client
                job["status"], job["error"] = "failed", f"{type(e).__name__}: {e}"
                traceback.print_exc(file=sys.stderr)
            finally:
                job["ended"] = time.time()
                if desk:
                    desk.release()
                job["over"].set()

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
    fg = 0 if skill.get("driver") == "browser" else \
        sum(1 for st in steps if st["action"] == "type_text" or (st["action"] == "key" and not st.get("bg")))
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
        self.browser = threading.Lock()

    def list_skills(self) -> list[dict[str, Any]]:
        from . import skills as store

        out = []
        for s in sdk.list_skills(self.skills_dir):
            sk, _, _ = store.load(Path(s["path"]).parent, s["id"])
            out.append({**s, **skill_facts(sk)})
        return out

    def _in_browser(self, what: str, fn) -> dict[str, Any]:
        """Run fn(log) -> result as a browser job; its result, or after WAIT_S its job_id."""
        def queued(log):
            if not self.browser.acquire(blocking=False):
                log("waiting for another browser job")
                self.browser.acquire()
            try:
                return fn(log)
            finally:
                self.browser.release()

        return self._wait(self.jobs.start(None, what, queued),
                          "Still working in a browser in the background; the user can go on using the PC. "
                          "Call get_job(job_id) in about 20 seconds.")

    @staticmethod
    def _wait(job: dict[str, Any], note: str) -> dict[str, Any]:
        if not job["over"].wait(WAIT_S):
            return {"job_id": job["job_id"], "status": "running", "note": note}
        return job["result"] if job["status"] == "done" else {"ok": False, "error": job["error"]}

    def log_in(self, url: str) -> dict[str, Any]:
        """Not in the queue of browser jobs: the user may take minutes. A run that needs this login says the window is
        still open (logins.in_use)."""
        def fn(log):
            site = logins.log_in(url, log=log)
            return {"ok": True, "site": site, "message": f"The user closed the window; the login for {site} is kept for "
                    "skills with login=true. If the site still asks to log in, the user has to tick 'stay signed in'."}

        return self._wait(self.jobs.start(None, f"log_in {url}", fn),
                          "The login window is open. Wait until the user says they have logged in and closed it, then "
                          "call get_job(job_id).")

    @staticmethod
    def _login_first(url: str, again: str) -> dict[str, Any]:
        return {"needs_login": True, "message": "The user has to log in first. Tell them a browser window will open, call "
                                                f"log_in(url={url!r}), and when that is done call {again} again."}

    def _run_web(self, skill_id: str, params: dict[str, str] | None, allow: bool, fallback: bool, note: str | None,
                 show: bool) -> dict[str, Any]:
        def fn(log):
            r = sdk.run(skill_id, params or {}, fallback=fallback, model=self.model, confirm="auto" if allow else "no",
                        skills_dir=self.skills_dir, show=show)
            out = {"ran": True, **jsonable(asdict(r)), **({"note": note} if note else {})}
            if r.needs_ok:
                out.update(needs_confirmation=True, message=(
                    f"Stopped after {r.steps_done} steps, before something that cannot be undone: {r.needs_ok}. Ask the "
                    "user, then call run_skill again with allow_irreversible=true. It starts again in a new browser."))
            if r.needs_login:
                out.update(self._login_first(r.needs_login, "run_skill"))
            return out

        return self._in_browser(f"run_skill {skill_id}", fn)

    def _learn_web(self, skill_id: str, task: str, params: dict[str, str] | None, url: str, login: bool, allow: bool,
                   show: bool) -> dict[str, Any]:
        def fn(log):
            try:
                r = sdk.learn(skill_id, task, params or {}, url=url, login=login, model=self.model, skills_dir=self.skills_dir,
                              confirm="auto" if allow else "no", show=show, log=log)
            except sdk.NeedsLogin as e:
                return {"ok": False, "error": str(e), **self._login_first(e.url, "learn_skill")}
            except sdk.NeedsOK as e:
                return {"ok": False, "needs_confirmation": True, "message": (
                    f"Stopped before something that cannot be undone: {e.what}. No skill was saved. Ask the user; only "
                    "after their yes call learn_skill again with allow_irreversible=true. Then it is really done.")}
            keep = ("skill_id", "version", "answer", "steps", "needs_ok", "cost_usd", "notes", "path")
            return {"ok": True, **{k: v for k, v in jsonable(asdict(r)).items() if k in keep}}

        return self._in_browser(f"learn_skill {skill_id}", fn)

    def run_skill(self, skill_id: str, params: dict[str, str] | None = None, allow_irreversible: bool = False,
                  fallback: bool = True, show: bool = False) -> dict[str, Any]:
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
        if sk.get("driver") == "browser":
            return self._run_web(skill_id, params, allow_irreversible, fallback, note, show)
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
                    repeat: bool = False, url: str | None = None, allow_irreversible: bool = False,
                    show: bool = False, login: bool = False) -> dict[str, Any]:
        if login and not url:
            return {"ok": False, "error": "login is for websites: give url too"}
        if url:
            if check or workdir or repeat:
                return {"ok": False, "error": "check, workdir and repeat are for desktop tasks, not with url"}
            return self._learn_web(skill_id, task, params, url, login, allow_irreversible, show)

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

    import anyio.to_thread  # mcp brings it

    mcp = Server("reflex")

    @mcp.tool()
    def list_skills() -> list[dict[str, Any]]:
        """List the skills Reflex can replay on this Windows PC, kind desktop or browser: id, params, the task
        each was learned from, steps that cannot be undone, and steps that use the real keyboard."""
        return rx.list_skills()

    @mcp.tool()
    async def run_skill(skill_id: str, params: dict[str, str] | None = None, allow_irreversible: bool = False,
                        fallback: bool = True, show: bool = False) -> dict[str, Any]:
        """Replay a learned skill with these params: no model calls, seconds, mostly in the background.
        If a step no longer matches the UI, Claude repairs that one step (max $0.10) unless fallback=false.
        needs_confirmation=true in the result means a step cannot be undone (it sends, pays, deletes,
        overwrites): tell the user what it is, and only after their yes call again with
        allow_irreversible=true. ok=true only if the skill's end-state check passed.
        Browser skills run in a separate browser in the background (show=true to see it). Reflex asks Claude
        where something has to be chosen or reported (max $0.25); answer has the result. needs_login=true: the
        user has to log in first, see log_in. A slow run returns job_id: call get_job."""
        return await anyio.to_thread.run_sync(
            lambda: rx.run_skill(skill_id, params, allow_irreversible, fallback, show))

    @mcp.tool()
    async def learn_skill(skill_id: str, task: str, params: dict[str, str] | None = None,
                          url: str | None = None, login: bool = False, allow_irreversible: bool = False,
                          show: bool = False,
                          check: list[dict[str, Any]] | None = None, workdir: str | None = None,
                          repeat: bool = False) -> dict[str, Any]:
        """Teach Reflex a new task, on a website (give url) or on the desktop (no url). task is plain English
        with {name} for each value that changes between runs; params gives the values for this run.

        WEBSITE: url is the page to start on. Claude does the task once in a separate browser in the
        background, usually in under a minute (max $0.50), and answer has the result. The browser is empty,
        unless login=true: then it uses the login the user made with log_in, and stays on that website. Use it
        only if the task needs the user's account. Never put a password in task or params.
        Only url, login, allow_irreversible and show (see the browser) apply. It stops before a step that cannot
        be undone (order, pay, send, submit, delete) with needs_confirmation=true: tell the
        user what it is, and only after their yes call again with allow_irreversible=true. Then it is REALLY
        done. A slow run returns job_id: call get_job.

        DESKTOP: use param values that differ from the app's defaults. check: optional end-state predicates,
        e.g. [{"file_updated": "{path}"}]. workdir: a small folder the task works in, restored before each
        clean-up trial (needed to clean up).
        Learning REALLY does the task with these values: an email is sent, a file is deleted. With workdir
        it is done dozens of times, unless it has effects that putting the files back does not undo; then
        it is done once. repeat=true lifts that: only if the user says repeating is fine (a test account).
        Starts a background job of several minutes that drives the REAL mouse and keyboard - tell the
        user first. Returns job_id; poll get_job."""
        return await anyio.to_thread.run_sync(
            lambda: rx.learn_skill(skill_id, task, params, check, workdir, repeat, url, allow_irreversible, show,
                                   login))

    @mcp.tool()
    async def log_in(url: str) -> dict[str, Any]:
        """Let the user log in to a website for skills with login=true. Opens a browser WINDOW on their screen:
        tell them first. They log in there themselves (with "stay signed in" ticked) and close the window; you never
        see the password, and never ask for it. The login stays on this PC, in a browser profile of Reflex's own.
        After that, pages of this website that a skill opens are sent to the Claude API. Returns job_id while
        the window is open."""
        return await anyio.to_thread.run_sync(lambda: rx.log_in(url))

    @mcp.tool()
    def get_job(job_id: str) -> dict[str, Any]:
        """Status of a learn_skill, run_skill or log_in job: running / done / failed, recent log lines, and the result."""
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
    try:
        mcp = build_server(Reflex(a.skills_dir, a.model))
    except ImportError as e:
        raise SystemExit(f'reflex-mcp: pip install "reflex-replay[mcp,browser]" first ({e})') from e
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
