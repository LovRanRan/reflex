"""Browser skills behind learn(url=...) and run() (DESIGN_PREDICTIVE §10, Y1-Y4).

  learn  Claude does the task once in a fresh browser (predict.run_task); the run is compiled (predict.skill), one more
         call marks what was picked from page data (predict.ask), and the skill is saved next to the desktop skills.
         It is not replayed to verify it (Y4): a replay that does not match goes on with Claude.
  run    predict.ask.replay in a fresh browser on the skill's start page

Both stop before a step that cannot be undone unless confirm allows it (Y3): the steps Claude marked while planning,
and the word list of marks.certain. The browser is empty, unless the skill was learned with login=True: then it runs in
the profile where the user logged in (logins.py), stays on that website, and stops when the site asks to log in (§11).
Nothing here prints: in the MCP server stdout is the protocol.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import home, logins, marks, sdk

LEARN_USD, RUN_USD = 0.50, 0.25  # per learn / run; checked before every call, so one call may go over it
MAX_CALLS, MAX_SECONDS = 30, 300.0
EFFORT = "low"  # BENCH_WEB §7: as right as the default, faster


def _apart(fn: Callable[[], Any]) -> Any:
    """Call fn; in a thread of its own if this one runs an event loop (Jupyter): sync Playwright refuses to start there."""
    if asyncio._get_running_loop() is None:
        return fn()
    out: dict[str, Any] = {}

    def body() -> None:
        try:
            out["value"] = fn()
        except BaseException as e:  # noqa: BLE001 - raised again in the caller's thread
            out["error"] = e

    t = threading.Thread(target=body, name="reflex-browser")
    t.start()
    t.join()
    if "error" in out:
        raise out["error"]
    return out["value"]


def open_browser(url: str, show: bool = False, login: dict[str, Any] | None = None) -> Any:
    """login: from logins.find. A window (show) is the PC's own Chrome or Edge: Playwright's does not start when it was
    installed from inside the Claude desktop app (Windows keeps a packaged app's files somewhere else). In the background
    it is Playwright's own, or the PC's if that was never installed."""
    try:
        from playwright.sync_api import Error as PwError

        from .drivers.browser import BrowserDriver
    except ImportError as e:
        raise RuntimeError('browser skills need Playwright: pip install "reflex-replay[browser]"') from e
    how: dict[str, Any] = {"headless": not show, "passwords": False}
    if login:
        if logins.in_use(login["profile"]):
            raise RuntimeError(f"the browser for {login['site']} is open: close the login window (or wait for the other "
                               "run), then try again")
        how.update(channel=login["browser"], profile=login["profile"], stay_on=login["site"])
    found = logins.installed()
    if show and not login and found:
        how["channel"] = found[0]
    try:
        try:
            return BrowserDriver(url, **how)
        except PwError as e:
            if "Executable doesn't exist" not in str(e) and "playwright install" not in str(e):
                raise
            if "channel" in how or not found:
                raise RuntimeError("no browser found: install Chrome, or run python -m playwright install chromium") from e
            return BrowserDriver(url, **how, channel=found[0])
    except PwError as e:
        raise RuntimeError(f"could not open {url}: {str(e).splitlines()[0][:200]}") from e


def _planner(client: Any, model: str) -> Any:
    from .predict.planner import Planner

    return Planner(client, model=model, effort=EFFORT)


def _in_browser(url: str, show: bool, login: dict[str, Any] | None, planner: Any, run_dir: Path,
                body: Callable[[Any], Any]) -> Any:
    """body(browser) -> its result. NeedsLogin if the site wants a login, LearnError / RuntimeError for a password."""
    from .drivers.browser import LoginPage
    from .predict.planner import LOGGED_IN, NEEDS_LOGIN

    def go() -> Any:
        browser = open_browser(url, show, login)
        try:
            if login:
                browser.look()  # before any model call
            return body(browser)
        finally:
            browser.close()
            if login:
                _without_pages(run_dir)

    if login:
        planner.extra = LOGGED_IN.format(site=login["site"])
    try:
        r = _apart(go)
    except LoginPage as e:
        raise sdk.NeedsLogin(url, str(e)) from e
    if login and NEEDS_LOGIN in (r.answer or ""):
        raise sdk.NeedsLogin(url, f"{login['site']} asks to log in")
    return r


def _without_pages(run_dir: Path) -> None:
    """The run's record keeps every page Claude saw. With a login those are private: drop them."""
    for name in ("predict.json", "replay.json"):
        p = run_dir / name
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            for s in d.get("segments", []):
                s.pop("snapshot", None)
            p.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")


def _says(step: dict[str, Any], url: str) -> str:
    return f"{marks.says(step)} (on {urlsplit(url).netloc})"


REPORTS = """You get a task for a browser agent. "reports": true if the user wants to be told something at the end (a question, a
report, a value read back); false if they only want something done, even if something has to be looked up for it."""


def _wants_answer(planner: Any, task: str) -> bool:
    """Claude often adds an answer nobody asked for, and a skill with an answer needs a model call in every replay. A call
    of its own: as one more question in ask.MARK, fewer texts were marked (2026-12-07, L3: 7 of 8 times)."""
    schema = {"type": "object", "properties": {"reports": {"type": "boolean"}}, "required": ["reports"],
              "additionalProperties": False}
    try:
        text = planner._call(REPORTS, [{"role": "user", "content": f"Task: {task}"}],
                             {"format": {"type": "json_schema", "schema": schema}, "effort": "low"})
        return json.loads(text)["reports"] is not False
    except Exception:  # noqa: BLE001 - not worth losing the skill: an answer too many only costs a call
        return True


def _why(r: Any, limit_usd: float) -> str:
    """Why a run ended without being done."""
    return {"budget": f"the cost limit of ${limit_usd:.2f} was reached",
            "max_calls": f"not done after {r.model_calls} model calls",
            "timeout": f"not done after {MAX_SECONDS:.0f} s"}.get(r.reason, r.error or r.reason)


def learn(skill_id: str, task: str, params: dict[str, str], url: str, *, login: bool, confirm: marks.Confirm, model: str,
          max_cost_usd: float | None, client: Any, sdir: Path, show: bool, log: Callable[[str], None]) -> Any:
    """Called by sdk.learn, which has checked the id, the key and that the task uses every parameter."""
    from .drivers.browser import PasswordBox
    from .predict.ask import prepare
    from .predict.executor import run_task
    from .predict.skill import compile_trace

    if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).netloc:
        raise sdk.LearnError(f"url: a full address like https://example.com, not {url!r}")
    try:
        text = task.format(**params)
    except (KeyError, IndexError, ValueError) as e:
        raise sdk.LearnError(f"task: every {{name}} needs a value in params, and no other braces are allowed ({e!r})") from e
    if len(set(params.values())) < len(params):  # compile_trace would refuse, after the task was done
        raise sdk.LearnError("two params have the same value: use different ones, or a step could not tell which it used")
    limit = LEARN_USD if max_cost_usd is None else max_cost_usd
    account = logins.find(url) if login else None
    if login and not account:
        raise sdk.NeedsLogin(url, f"there is no login for {logins.site_of(url)} yet")
    run_dir = home.runs_dir() / f"learn_{time.strftime('%Y%m%d-%H%M%S')}_{skill_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    planner = _planner(client, model)

    log(f"[learn {skill_id}] Claude does the task once on {url}" + (" in your account" if account else ""))
    try:
        r = _in_browser(url, show, account, planner, run_dir, lambda browser: run_task(
            browser, text, planner, confirm=lambda s: marks.allowed(confirm, s, _says(s, url)), max_calls=MAX_CALLS,
            budget_usd=limit, max_seconds=MAX_SECONDS, run_dir=run_dir))
    except PasswordBox as e:
        shutil.rmtree(run_dir, ignore_errors=True)  # the password is in it
        raise sdk.LearnError("the task types a password, and a skill would keep it readable in its file. Log in yourself "
                             f"with rr.log_in({url!r}), leave the password out of the task, and learn with login=True") from e
    if r.reason == "needs_confirmation":
        raise sdk.NeedsOK(_says(r.pending_confirm, url))
    if not r.ok:
        raise sdk.LearnError(f"the task was not done: {_why(r, limit)} - see {run_dir}")
    log(f"  -> done | {r.elapsed_s:.1f}s | {r.model_calls} calls | ${r.cost_usd:.3f}")
    skill = compile_trace(asdict(r), task, params, start_url=url, skill_id=skill_id, source=run_dir.name)
    for attempt in (0, 1):
        try:
            skill = prepare(skill, asdict(r), planner, url)
            break
        except Exception as e:
            if attempt:
                raise sdk.LearnError(f"the task was done (answer: {r.answer!r}), but no skill was saved: "
                                     f"{type(e).__name__}: {str(e)[:200]}") from e
    skill["answer"] = skill["answer"] and _wants_answer(planner, task)
    for s in skill["steps"]:
        if marks.certain(s):
            s["side_effect"] = "irreversible"
    version = sdk._next_version(sdir, skill_id)
    skill.update(skill_id=skill_id, version=version, url=url, example_params=dict(params), marked=True,
                 **({"login": account["site"]} if account else {}))
    path = sdir / f"{skill_id}.v{version}.json"
    path.write_text(json.dumps(skill, indent=2, ensure_ascii=False), encoding="utf-8")
    res = sdk.LearnResult(skill_id=skill_id, path=path, version=version, steps=len(skill["steps"]), verified=False,
                          check=None, answer=r.answer, cost_usd=planner.cost_usd, run_dir=run_dir,
                          runs=[{"run": 1, "ok": True, "elapsed_s": round(r.elapsed_s, 1), "model_calls": r.model_calls,
                                 "cost_usd": round(r.cost_usd, 4)}],
                          needs_ok=[marks.says(s) for s in skill["steps"] if s.get("side_effect") == "irreversible"])
    if skill["uncovered"]:
        res.notes.append(f"no step depends on {skill['uncovered']}: with another value Claude looks at the steps first")
    log(f"[learn {skill_id}] saved: {path} ({res.steps} steps, ${res.cost_usd:.3f})")
    return res


def run(skill: dict[str, Any], params: dict[str, str], *, fallback: bool, model: str, confirm: marks.Confirm,
        client: Any, max_cost_usd: float | None, show: bool) -> Any:
    """Called by sdk.run. fallback=False: no model calls, so it only gets through if nothing has to be chosen or told."""
    from .drivers.browser import PasswordBox
    from .predict.ask import replay

    sid, url, limit = skill["skill_id"], skill["url"], RUN_USD if max_cost_usd is None else max_cost_usd
    run_dir = home.runs_dir() / f"run_{time.strftime('%Y%m%d-%H%M%S')}_{sid}"
    planner = _planner(client if fallback else object(), model)
    t0 = time.perf_counter()

    def stopped_early(error: str, **kw: Any) -> Any:
        return sdk.RunResult(skill_id=sid, version=skill["version"], ok=False, steps_done=0,
                             elapsed_s=round(time.perf_counter() - t0, 3), steps_total=len(skill["steps"]), error=error,
                             model_calls=planner.calls, cost_usd=planner.cost_usd, run_dir=run_dir, **kw)

    site = skill.get("login")
    account = logins.find(url) if site else None
    try:
        if site and not account:
            raise sdk.NeedsLogin(url, f"there is no login for {site}")
        r = _in_browser(url, show, account, planner, run_dir, lambda browser: replay(
            browser, skill, params, planner, confirm=lambda s: marks.allowed(confirm, s, _says(s, url)),
            max_calls=MAX_CALLS if fallback else 0, budget_usd=limit, max_seconds=MAX_SECONDS, run_dir=run_dir))
    except sdk.NeedsLogin as e:
        return stopped_early(str(e), needs_login=e.url)
    except PasswordBox:
        return stopped_early("the page asks for a password, and Reflex does not type passwords")
    stopped = _says(r.pending_confirm, url) if r.reason == "needs_confirmation" else ""
    if r.ok:
        error = ""
    elif stopped:
        error = f"not allowed: {stopped}"
    elif not fallback and r.reason == "max_calls":
        error = f"this run needs Claude ({r.takeover or 'to write the answer'}), and fallback is off"
    else:
        error = _why(r, limit)
    return sdk.RunResult(skill_id=sid, version=skill["version"], ok=r.ok, elapsed_s=round(time.perf_counter() - t0, 3),
                         steps_done=sum("post_unmet" not in x for x in r.trace), steps_total=r.total,
                         model_calls=r.model_calls, cost_usd=r.cost_usd, error=error, needs_ok=stopped, run_dir=run_dir,
                         answer=r.answer, mode=r.mode)
