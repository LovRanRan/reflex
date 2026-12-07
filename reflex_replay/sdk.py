"""Public API (D52): learn() a skill from your own task once, run() it with zero model calls.

    import reflex_replay as rr
    rr.learn("save_note", "Open Notepad, type {text} and save it as {path}",
             params={"text": "hello", "path": r"C:\\work\\note.txt"}, workdir=r"C:\\work")
    rr.run("save_note", params={"text": "bye", "path": r"C:\\work\\bye.txt"})

learn(): cold run(s) with Claude computer use while recording UI Automation targets -> pick the
cleanest run -> compile -> (with a check and a reset) clean up by replaying -> skill file.
run(): verified replay; a mismatched step goes to Claude (fallback) and the repair is saved as a
candidate version that the next clean pass promotes (D24).
learn() really does the task: an email in it is sent. Steps that cannot be undone are marked (marks.py, §17); if
putting the workdir back does not undo them, the task is done once and not repeated for the clean-up. run() asks
before a marked step.
Skills live in ~/.reflex/skills (D54). Windows only.

With url= the task is done in a browser in the background instead, once, and run() replays it there (web.py):
    rr.learn("cheapest_book", "Find the cheapest {category} book and report its title and price",
             params={"category": "Travel"}, url="https://books.toscrape.com")
    rr.run("cheapest_book", {"category": "Poetry"}).answer
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import home

DEFAULT_MODEL = "claude-sonnet-5-5"
GUI_ONLY = "\n\nUse the graphical interface only; do not use a terminal, scripts or the Run dialog for file work."
_ID = re.compile(r"^[a-z0-9][a-z0-9_]{0,63}$")


class LearnError(Exception):
    pass


class NeedsOK(LearnError):
    """learn(url=...) stopped before a step that cannot be undone; nothing was saved. what: the step."""

    def __init__(self, what: str) -> None:
        super().__init__(f"stopped before something that cannot be undone: {what}. If it may really be done, learn "
                         "again with confirm='auto'")
        self.what = what


class NeedsLogin(LearnError):
    """There is no login for this website, or it has run out: log_in(url), then again. Nothing was saved."""

    def __init__(self, url: str, why: str) -> None:
        self.url = "/".join(url.split("/")[:3])  # https://github.com
        super().__init__(f"{why}. Log in with rr.log_in({self.url!r}), then try again")


NO_KEY = ("no Anthropic API key in this process's environment. In PowerShell: setx ANTHROPIC_API_KEY \"<your key>\", then "
          "open a new terminal (for MCP, restart Claude). Keys: https://platform.claude.com/settings/keys")


def has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


@dataclass
class LearnResult:
    skill_id: str
    path: Path
    version: int
    steps: int
    verified: bool            # cleaned and passed N replays in a row -> promoted; else saved as candidate
    check: list[dict[str, Any]] | None
    runs: list[dict[str, Any]] = field(default_factory=list)
    clean_trials: int = 0
    cost_usd: float = 0.0
    notes: list[str] = field(default_factory=list)
    run_dir: Path | None = None
    needs_ok: list[str] = field(default_factory=list)  # steps run() will ask about
    answer: str | None = None  # browser: what the task asked to report


@dataclass
class RunResult:
    skill_id: str
    version: int
    ok: bool
    elapsed_s: float
    steps_done: int
    steps_total: int
    model_calls: int = 0
    cost_usd: float = 0.0
    repairs: list[str] = field(default_factory=list)
    skill_action: str = ""     # "promoted ..." / "rejected ..." / "candidate ..."
    error: str = ""
    needs_ok: str = ""         # stopped before this: it cannot be undone and was not allowed
    run_dir: Path | None = None
    answer: str | None = None  # browser: what the task asked to report
    mode: str = ""             # browser: replayed | asked | takeover | planned (by Claude from the start)
    needs_login: str = ""      # browser: log_in(this address) first, then run again


def _sdir(skills_dir: str | Path | None) -> Path:
    return Path(skills_dir) if skills_dir else home.skills_dir()


def _next_version(sdir: Path, skill_id: str) -> int:
    from .skills import _versions

    return max([v for v, _, _ in _versions(sdir, skill_id)] + [0]) + 1


def pick_best(cands: list[tuple[int, int, int, Any]]) -> Any:
    """cands: (unused params, compiled steps, recorded actions, record) -> the cleanest record (D49)."""
    ok = [c for c in cands if c[0] == 0]
    if not ok:
        raise LearnError("every successful run left some parameter unused - the skill would not be "
                         "parametric. Make sure the task text uses every {param}, then learn again")
    return min(ok, key=lambda c: c[:3])[3]


# ---------------- learn ----------------
def learn(skill_id: str, task: str, params: dict[str, str] | None = None, *,
          check: list[dict[str, Any]] | None = None, workdir: str | Path | None = None,
          setup: Callable[[], None] | None = None, runs: int | None = None,
          model: str = DEFAULT_MODEL, clean: bool = True, verify: int = 3,
          max_cost_usd: float | None = None, max_turns: int = 25, client: Any = None, repeat: bool = False,
          skills_dir: str | Path | None = None, records: list[str | Path] | None = None,
          url: str | None = None, login: bool = False, confirm: Any = "ask", show: bool = False,
          log: Callable[[str], None] = print) -> LearnResult:
    """task: what to do, with {name} for each param. check: end-state predicates (see checks.KINDS);
    None = Claude proposes them once. workdir / setup: how to reset between trials (D56); without
    either, runs defaults to 1 and no clean-up happens. max_cost_usd: per cold run (default 1.0).
    repeat: True = doing the task dozens of times is fine even if it sends, pays or deletes something
    outside the workdir (a test account). Default: one call per recording decides (D92).
    records: record.jsonl files of earlier successful runs of this task -> no cold runs, compile + clean
    from them; needs check=.
    url: the task starts on this page and is done in a browser, once. Only model, client, max_cost_usd (default 0.5),
    skills_dir and log apply, and: confirm, what to do before a step that cannot be undone (as in run(); 'no' raises
    NeedsOK), show=True to watch the browser, login=True to use the login made with log_in(url) (the skill then always
    does; the run stays on that website). Without it the browser is empty."""
    from . import marks
    from .checks import CheckError, passes, propose, validate
    from .env import Desktop, restore, snapshot
    from .replay import substitute

    if not _ID.match(skill_id):
        raise LearnError("skill_id: lowercase letters, digits and _ (max 64), e.g. 'save_invoice'")
    if client is None and not records and not has_api_key():
        raise LearnError(NO_KEY)  # fail before touching the desktop (cold runs died at 0 s, MCP test)
    params = {k: str(v) for k, v in (params or {}).items()}
    missing = [k for k in params if "{" + k + "}" not in task]
    if missing:
        raise LearnError(f"task text does not use param(s) {missing} - write them as {{name}}")
    if url is not None:
        from . import web

        if check or workdir or setup or records or repeat or (runs or 1) > 1:
            raise LearnError("check, workdir, setup, runs, records and repeat are for desktop tasks, not with url=")
        return web.learn(skill_id, task, params, url, login=login, confirm=confirm, model=model, max_cost_usd=max_cost_usd,
                         client=client, sdir=_sdir(skills_dir), show=show, log=log)
    if login:
        raise LearnError("login is for browser tasks: give url= too")
    max_cost_usd = 1.0 if max_cost_usd is None else max_cost_usd
    if check is not None:
        check = validate(check, params)
    wd = Path(workdir).resolve() if workdir else None
    can_reset = bool(wd or setup)
    runs = runs or (3 if can_reset else 1)
    if runs > 1 and not can_reset:
        raise LearnError("runs > 1 needs workdir= or setup= to reset between runs")
    sdir = _sdir(skills_dir)
    base = home.runs_dir() / f"learn_{time.strftime('%Y%m%d-%H%M%S')}_{skill_id}"
    base.mkdir(parents=True)
    res = LearnResult(skill_id=skill_id, path=base, version=0, steps=0, verified=False, check=check,
                      run_dir=base)

    desk = Desktop()
    snap = snapshot(wd, base / "workdir_snapshot") if wd else None

    def reset() -> None:
        desk.tidy()
        if snap:
            restore(wd, snap)
        if setup:
            setup()
        time.sleep(1.5)

    import anthropic

    from .agent import run_task
    from .compiler import CompileError, compile_record
    from .recorder import RecordingComputer
    from .replay import Replayer

    client = client or anthropic.Anthropic()
    prompt = substitute(task, params) + GUI_ONLY
    looked: dict[str, marks.Marks] = {}

    def look(rec: Path) -> marks.Marks:
        """Which steps of this recording cannot be undone, and may the task be repeated? (D91, D92)"""
        if str(rec) not in looked:
            try:
                steps = compile_record(rec, skill_id, params, set(), set(), check)[0]["steps"]
            except (CompileError, OSError):
                steps = []  # a failed run: judged by the task text
            m = looked[str(rec)] = marks.find(client, model, task, params, steps, wd, setup is not None)
            res.cost_usd += m.cost_usd
        return looked[str(rec)]

    computer = RecordingComputer()
    rp = Replayer()
    try:
        # ---- 1: cold runs, recorded (or earlier records reused, D67) ----
        if records:
            if check is None:
                raise LearnError("records= needs check= (there is no run to propose a check from)")
            res.runs = [{"run": i, "ok": True, "agent_status": "reused", "record": str(Path(p))}
                        for i, p in enumerate(records, start=1)]
            runs = 0
        for i in range(1, runs + 1):
            if i > 1:
                first = look(base / "cold_1" / "record.jsonl")
                if not (repeat or first.repeat_ok):
                    log(f"[learn {skill_id}] not repeated: {first.repeat_why}")
                    break
                reset()
            run_dir = base / f"cold_{i}"
            log(f"[learn {skill_id}] cold run {i}/{runs} ({model}) - hands off mouse and keyboard")
            computer.start(run_dir)
            rp.t_wall = time.time()  # file_updated: written during this run
            s = run_task(prompt, computer, client, model=model, max_turns=max_turns,
                         max_cost_usd=max_cost_usd, run_dir=run_dir)
            computer.stop()
            time.sleep(1.0)
            res.cost_usd += s.cost_usd
            if check is None and s.status == "done":
                try:
                    proposed, c = propose(client, model, task, params)
                    res.cost_usd += c
                    if passes(rp, proposed, params):
                        check = res.check = proposed
                        res.notes.append(f"check proposed by Claude: {json.dumps(check, ensure_ascii=False)}")
                    else:
                        res.notes.append(f"proposed check did not pass after a done run - dropped: {proposed}")
                except (CheckError, ValueError) as e:
                    res.notes.append(f"check proposal failed: {e}")
            ok = passes(rp, check, params) if check else s.status == "done"
            if s.status == "error":
                res.notes.append(f"cold run {i} error: {s.final_text[:300]}")
            res.runs.append({"run": i, "ok": ok, "agent_status": s.status, "elapsed_s": round(s.elapsed_s, 1),
                             "model_calls": s.model_calls, "cost_usd": round(s.cost_usd, 4),
                             "record": str(run_dir / "record.jsonl")})
            log(f"  -> {'PASS' if ok else 'FAIL'} | {s.elapsed_s:.1f}s | {s.model_calls} calls | ${s.cost_usd:.3f}")
        if check is None:
            res.notes.append("no end-state check: skill compiled but not cleaned; pass check= to clean")

        # ---- 2: cleanest run -> compile ----
        cands = []
        for r in res.runs:
            rec = Path(r["record"])
            if not r["ok"] or not rec.exists():
                continue
            try:
                sk, _ = compile_record(rec, skill_id, params, set(), set(), check)
            except CompileError as e:
                res.notes.append(f"cold run {r['run']} does not compile: {e}")
                continue
            n_rec = sum(1 for _ in rec.open(encoding="utf-8"))
            cands.append((len(set(params) - set(sk["params"])), len(sk["steps"]), n_rec, rec))
        if not cands:
            raise LearnError(f"no successful run could be compiled - see {base}\n  " + "\n  ".join(res.notes))
        record = pick_best(cands)
        version = _next_version(sdir, skill_id)
        found = look(record)
        full = compile_record(record, skill_id, params, set(), set(), check)[0]["steps"]
        if not found.ok:
            res.notes.append(f"steps that cannot be undone {found.repeat_why}: run() asks before the whole skill; "
                             "mark() tries again")
        if not (repeat or found.repeat_ok):
            if clean and can_reset:
                res.notes.append(f"done once, not repeated and not cleaned: {found.repeat_why}. Pass repeat=True if "
                                 "doing the task dozens of times is fine")
            clean = False

        def compile_fn(drop: frozenset[int]) -> dict[str, Any]:
            sk = marks.put(compile_record(record, skill_id, params, set(drop), set(), check)[0], full, found)
            sk.update(version=version, task=task, example_params=dict(params),  # D85: shows how to fill them
                      **({"check": check} if check else {}))
            return sk

        skill = compile_fn(frozenset())

        # ---- 3: clean-up by replaying (needs a check and a reset) ----
        if clean and check and can_reset:
            from .cleaner import clean as do_clean

            n = 0

            def run_fn(sk: dict[str, Any], probe: bool):
                nonlocal n
                n += 1
                reset()
                on_step = (lambda k: passes(rp, check, params)) if probe else None
                r = rp.replay(sk, params, base / "clean" / f"trial_{n:03d}", confirm="auto", on_step=on_step)
                if probe:
                    ok = r.ok and r.done_at is not None
                else:
                    time.sleep(1.0)
                    ok = r.ok and passes(rp, check, params)
                log(f"  clean trial {n:>3} {len(sk['steps']):>2} steps: {'PASS' if ok else 'FAIL'} {r.elapsed_s:.1f}s")
                phase = r.error.split(":", 1)[0].strip() if r.error else None
                return ok, r.done_at, r.failed_step, phase

            log(f"[learn {skill_id}] cleaning {len(skill['steps'])} steps by replaying (0 model calls)")
            cr = do_clean(compile_fn, run_fn, verify_n=verify)
            res.clean_trials = cr.trials
            (base / "clean_report.json").write_text(json.dumps(
                {"verified": cr.verified, "trials": cr.trials, "drop": sorted(cr.drop), "log": cr.log},
                indent=2, ensure_ascii=False, default=str), encoding="utf-8")
            if cr.verified and cr.skill:
                skill, res.verified = {**cr.skill, "cleaned": "auto"}, True
            else:
                res.notes.append("clean-up did not verify - saved the uncleaned skill as a candidate")
        elif clean and check and not can_reset:
            res.notes.append("no workdir= or setup= - not cleaned (each trial needs a reset)")

        # ---- 4: save: verified -> promoted version; otherwise a candidate the next run() verifies ----
        name = f"{skill_id}.v{version}.json" if res.verified else f"{skill_id}.v{version}.candidate.json"
        if not res.verified:
            skill["candidate"] = True
        out = sdir / name
        out.write_text(json.dumps(skill, indent=2, ensure_ascii=False), encoding="utf-8")
        res.path, res.version, res.steps = out, version, len(skill["steps"])
        res.needs_ok = [marks.says(s) for s in skill["steps"] if s.get("side_effect") == "irreversible"]
        (base / "learn_result.json").write_text(json.dumps(asdict(res), indent=2, ensure_ascii=False,
                                                           default=str), encoding="utf-8")
        log(f"[learn {skill_id}] {'VERIFIED' if res.verified else 'saved as candidate'}: {out} "
            f"({res.steps} steps, ${res.cost_usd:.3f})")
        return res
    finally:
        computer.close()
        rp.close()
        desk.tidy()


# ---------------- run ----------------
def run(skill_id: str, params: dict[str, str] | None = None, *, fallback: bool = True,
        model: str = DEFAULT_MODEL, confirm: Any = "ask", client: Any = None,
        skills_dir: str | Path | None = None, max_fallback_usd: float | None = None,
        show: bool = False) -> RunResult:
    """Replay the current version (a newer candidate first). fallback: hand a mismatched step to Claude
    (costs model calls). confirm, for steps that cannot be undone, Claude's repairs included: 'ask' on the
    console, 'auto' = yes, 'no' = stop there, or a function that gets the step (with "why") and returns True
    or False. A skill that was never checked for such steps is asked about once, as a whole.
    Browser skills: Claude is also asked where something has to be chosen or reported; max_fallback_usd defaults to
    0.25, and show=True shows the browser."""
    from . import marks
    from . import skills as store
    from . import timeouts as tmo
    from .checks import passes
    from .replay import Replayer

    sdir = _sdir(skills_dir)
    skill, spath, is_cand = store.load(sdir, skill_id)
    params = {k: str(v) for k, v in (params or {}).items()}
    lacking = [k for k in skill["params"] if k not in params]
    if lacking:
        raise ValueError(f"missing params {lacking} (skill {skill_id} takes {sorted(skill['params'])})")
    if not skill.get("marked"):
        why = f"skill {skill_id!r} was never checked for steps that cannot be undone"
        if not marks.allowed(confirm, {"action": "run", "skill_id": skill_id}, why):
            return RunResult(skill_id=skill_id, version=skill["version"], ok=False, elapsed_s=0.0, steps_done=0,
                             steps_total=len(skill["steps"]), error=f"not allowed: {why}", needs_ok=why)
    if skill.get("driver") == "browser":
        from . import web

        return web.run(skill, params, fallback=fallback, model=model, confirm=confirm, client=client,
                       max_cost_usd=max_fallback_usd, show=show)
    run_dir = home.runs_dir() / f"run_{time.strftime('%Y%m%d-%H%M%S')}_{skill_id}"
    fb = None
    if fallback:
        import anthropic

        from .fallback import Fallback

        fb = Fallback(client or anthropic.Anthropic(), model=model, confirm=confirm, max_cost_usd=max_fallback_usd)
    stats_p = tmo.stats_path(sdir, skill)
    stats = tmo.load(stats_p)
    rp = Replayer()
    try:
        r = rp.replay(skill, params, run_dir, confirm=confirm, fallback=fb, learned=tmo.learned(stats))
        time.sleep(0.5)
        ok = r.ok and (passes(rp, skill["check"], params) if skill.get("check") else True)
    finally:
        rp.close()
    if ok and not r.repairs:
        tmo.save(stats_p, tmo.record(stats, r.step_times))
    action = ""
    has_promoted = any(not c for _, c, _ in store._versions(sdir, skill_id))
    if is_cand and r.needs_ok:
        action = "kept candidate (stopped before a step that was not allowed)"
    elif is_cand and ok and not r.repairs:
        action = f"promoted {store.promote(spath).name}"
    elif is_cand and (has_promoted or (ok and r.repaired_steps)):
        # D24: an unverified candidate goes; a repair of it becomes the next candidate.
        # With no promoted version, a failed candidate is kept: it is the only skill there is (D59)
        action = f"rejected {store.reject(spath, run_dir).name}"
    elif is_cand:
        action = "kept candidate (failed, no promoted version yet)"
    if ok and r.repaired_steps:
        rep = {"step": r.repairs[0]["step"], "kinds": [x["kind"] for x in r.repairs],
               "run_dir": str(run_dir).replace("\\", "/")}
        action = (action + "; " if action else "") + \
            f"candidate {store.write_candidate(skill, r.repaired_steps, rep, sdir).name}"
    return RunResult(skill_id=skill_id, version=skill["version"], ok=ok, elapsed_s=r.elapsed_s,
                     steps_done=r.steps_done, steps_total=r.steps_total, model_calls=r.model_calls,
                     cost_usd=r.cost_usd, repairs=[x["kind"] for x in r.repairs], skill_action=action,
                     error=r.error, needs_ok=r.needs_ok, run_dir=run_dir)


def mark(skill_id: str, *, model: str = DEFAULT_MODEL, client: Any = None,
         skills_dir: str | Path | None = None) -> list[str]:
    """Check a skill for steps that cannot be undone (one model call) and save the marks. For skills learned
    with 0.1.0, or when the check failed in learn(). Marks already there stay. -> the steps run() asks about."""
    from . import marks
    from . import skills as store

    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    skill, path, _ = store.load(_sdir(skills_dir), skill_id)
    m = marks.find(client, model, skill.get("task", ""), skill.get("example_params", {}), skill["steps"])
    if not m.ok:
        raise LearnError(f"skill {skill_id!r} {m.repeat_why}")
    for i in m.steps:
        skill["steps"][i]["side_effect"] = "irreversible"
    skill["marked"] = True
    path.write_text(json.dumps(skill, indent=2, ensure_ascii=False), encoding="utf-8")
    return [marks.says(s) for s in skill["steps"] if s.get("side_effect") == "irreversible"]


def list_skills(skills_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Current version of every skill: id, kind (desktop / browser), version, candidate, params, steps, task."""
    from . import skills as store

    sdir = _sdir(skills_dir)
    ids = sorted({m["id"] for p in sdir.glob("*.v*.json") if (m := store._NAME.match(p.name))})
    out = []
    for sid in ids:
        sk, path, cand = store.load(sdir, sid)
        out.append({"id": sid, "kind": sk.get("driver", "desktop"), **{k: sk[k] for k in ("url", "login") if k in sk},
                    "version": sk["version"], "candidate": cand, "params": sorted(sk["params"]),
                    "example_params": sk.get("example_params", {}), "steps": len(sk["steps"]),
                    "task": sk.get("task", ""), "path": str(path)})
    return out
