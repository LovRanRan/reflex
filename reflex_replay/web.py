"""Browser skills behind learn(url=...) and run() (DESIGN_PREDICTIVE §10, Y1-Y4).

  learn  Claude does the task once in a fresh browser (predict.run_task); the run is compiled (predict.skill), one more
         call marks what was picked from page data (predict.ask), and the skill is saved next to the desktop skills.
         It is not replayed to verify it (Y4): a replay that does not match goes on with Claude.
  run    predict.ask.replay in a fresh browser on the skill's start page

Both stop before a step that cannot be undone unless confirm allows it (Y3): the steps Claude marked while planning,
and the word list of marks.certain. No login yet: every browser starts empty (Roadmap §5 ④).
Nothing here prints: in the MCP server stdout is the protocol.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import home, marks, sdk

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


def open_browser(url: str, show: bool = False) -> Any:
    try:
        from playwright.sync_api import Error as PwError

        from .drivers.browser import BrowserDriver
    except ImportError as e:
        raise RuntimeError('browser skills need Playwright: pip install "reflex-replay[browser]", then '
                           "python -m playwright install chromium") from e
    try:
        return BrowserDriver(url, headless=not show)
    except PwError as e:
        if "Executable doesn't exist" in str(e) or "playwright install" in str(e):
            raise RuntimeError("the browser is not installed: python -m playwright install chromium") from e
        raise RuntimeError(f"could not open {url}: {str(e).splitlines()[0][:200]}") from e


def _planner(client: Any, model: str) -> Any:
    from .predict.planner import Planner

    return Planner(client, model=model, effort=EFFORT)


def _says(step: dict[str, Any], url: str) -> str:
    return f"{marks.says(step)} (on {urlsplit(url).netloc})"


def _why(r: Any, limit_usd: float) -> str:
    """Why a run ended without being done."""
    return {"budget": f"the cost limit of ${limit_usd:.2f} was reached",
            "max_calls": f"not done after {r.model_calls} model calls",
            "timeout": f"not done after {MAX_SECONDS:.0f} s"}.get(r.reason, r.error or r.reason)


def learn(skill_id: str, task: str, params: dict[str, str], url: str, *, confirm: marks.Confirm, model: str,
          max_cost_usd: float | None, client: Any, sdir: Path, show: bool, log: Callable[[str], None]) -> Any:
    """Called by sdk.learn, which has checked the id, the key and that the task uses every parameter."""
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
    run_dir = home.runs_dir() / f"learn_{time.strftime('%Y%m%d-%H%M%S')}_{skill_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    planner = _planner(client, model)

    def body() -> Any:
        log(f"[learn {skill_id}] Claude does the task once on {url}")
        browser = open_browser(url, show)
        try:
            return run_task(browser, text, planner, confirm=lambda s: marks.allowed(confirm, s, _says(s, url)),
                            max_calls=MAX_CALLS, budget_usd=limit, max_seconds=MAX_SECONDS, run_dir=run_dir)
        finally:
            browser.close()

    r = _apart(body)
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
    for s in skill["steps"]:
        if marks.certain(s):
            s["side_effect"] = "irreversible"
    version = sdk._next_version(sdir, skill_id)
    skill.update(skill_id=skill_id, version=version, url=url, example_params=dict(params), marked=True)
    path = sdir / f"{skill_id}.v{version}.json"
    path.write_text(json.dumps(skill, indent=2, ensure_ascii=False), encoding="utf-8")
    res = sdk.LearnResult(skill_id=skill_id, path=path, version=version, steps=len(skill["steps"]), verified=False,
                          check=None, answer=r.answer, cost_usd=planner.cost_usd, run_dir=run_dir,
                          runs=[{"run": 1, "ok": True, "elapsed_s": round(r.elapsed_s, 1), "model_calls": r.model_calls,
                                 "cost_usd": round(r.cost_usd, 4)}],
                          needs_ok=[marks.says(s) for s in skill["steps"] if s.get("side_effect") == "irreversible"])
    if skill["uncovered"]:
        res.notes.append(f"no step depends on {skill['uncovered']}: with another value Claude does the task from the start")
    log(f"[learn {skill_id}] saved: {path} ({res.steps} steps, ${res.cost_usd:.3f})")
    return res


def run(skill: dict[str, Any], params: dict[str, str], *, fallback: bool, model: str, confirm: marks.Confirm,
        client: Any, max_cost_usd: float | None, show: bool) -> Any:
    """Called by sdk.run. fallback=False: no model calls, so it only gets through if nothing has to be chosen or told."""
    from .predict.ask import replay

    sid, url, limit = skill["skill_id"], skill["url"], RUN_USD if max_cost_usd is None else max_cost_usd
    run_dir = home.runs_dir() / f"run_{time.strftime('%Y%m%d-%H%M%S')}_{sid}"
    planner = _planner(client if fallback else object(), model)

    def body() -> Any:
        browser = open_browser(url, show)
        try:
            return replay(browser, skill, params, planner, confirm=lambda s: marks.allowed(confirm, s, _says(s, url)),
                          max_calls=MAX_CALLS if fallback else 0, budget_usd=limit, max_seconds=MAX_SECONDS,
                          run_dir=run_dir)
        finally:
            browser.close()

    t0 = time.perf_counter()
    r = _apart(body)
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
