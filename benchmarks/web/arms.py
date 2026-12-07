"""Benchmark arms (docs/BENCH_WEB.md §2) behind one call:

    run_arm(arm, task_text, start_url, run_dir, client=..., limits=...) -> ArmResult

  R / RH  run_task, plans of <= 8 steps with expectations (Sonnet / Haiku)
  M       run_task, <= 8 steps, no expectations (only "target is there")
  B1      run_task, 1 step per call, no expectations
  B0      agent.py screenshot loop (Claude computer use) on the same headless Chromium (PageComputer)
  B2      browser-use in its own venv (.venv-bu), see arm_browser_use.py

Same model (Sonnet 5.5) everywhere but RH; same viewport; a fresh browser per run; irreversible steps are
confirmed automatically (local sites only; public tasks are read-only).
effort (run_arm): how much every arm's model thinks, B2 included; None = each default (Sonnet 5.5 high, Haiku 5.5 and
browser-use medium), which is what full runs v1-v3 used (BENCH_WEB §7.5).
"""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from reflex_replay.drivers.browser import BrowserDriver  # noqa: E402
from reflex_replay.predict.executor import run_task  # noqa: E402
from reflex_replay.predict.plan import PlanError  # noqa: E402
from reflex_replay.predict.planner import Planner  # noqa: E402

SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"
PREDICT_ARMS = {
    "R": {"model": SONNET, "max_steps": 8, "expectations": True},
    "RH": {"model": HAIKU, "max_steps": 8, "expectations": True},
    "M": {"model": SONNET, "max_steps": 8, "expectations": False},
    "B1": {"model": SONNET, "max_steps": 1, "expectations": False},
}
# 4.⑥ (DESIGN_PREDICTIVE §6): replay a skill compiled from a successful run of the source arm, R takes over
# SA (4.⑩, §9): the same run as S, as a skill that asks where something was picked from the page (predict/ask.py)
SKILL_ARMS = {"S": "R", "SM": "M", "SA": "R"}  # skill arm -> arm whose run it was compiled from
ARMS = ["B0", "B1", "M", "R", "RH", "B2", *SKILL_ARMS]
BU_PYTHON = ROOT / ".venv-bu" / "Scripts" / "python.exe"


@dataclass
class Limits:
    max_calls: int = 30
    max_seconds: float = 300.0
    max_cost_usd: float = 1.5


@dataclass
class ArmResult:
    arm: str
    status: str = ""             # done | failed | max_calls | budget | timeout | error | ...
    answer: str | None = None
    elapsed_s: float = 0.0
    model_s: float = 0.0
    model_calls: int = 0
    cost_usd: float = 0.0
    actions: int = 0             # steps / tool actions executed in the browser
    segments: int = 0
    escalations: int = 0
    extra: dict[str, Any] = field(default_factory=dict)
    error: str = ""


def may_do(start_url: str) -> Any:
    """confirm= for a run: everything on the local sites; on other people's sites nothing called order, pay, send ..."""
    from reflex_replay.marks import certain

    if start_url.startswith(("http://127.0.0.1", "http://localhost")):
        return lambda s: True
    return lambda s: not certain({"action": s["action"], "target": s.get("target") or {}})


# ---------------- R / RH / M / B1 ----------------
def run_predict(arm: str, task: str, start_url: str, run_dir: Path, client: Any, limits: Limits,
                headless: bool = True, make_driver: Any = None, effort: str | None = None) -> ArmResult:
    """make_driver() -> Driver: another driver than the browser, effort: see Planner (scripts/bench_desktop.py)."""
    cfg = PREDICT_ARMS[arm]
    res = ArmResult(arm)
    t0 = time.perf_counter()
    planner = Planner(client=client, model=cfg["model"], max_steps=cfg["max_steps"],
                      expectations=cfg["expectations"], effort=effort)
    d = make_driver() if make_driver else BrowserDriver(url=start_url, headless=headless)
    try:
        r = run_task(d, task, planner, confirm=may_do(start_url), max_calls=limits.max_calls,
                     budget_usd=limits.max_cost_usd, max_seconds=limits.max_seconds, run_dir=run_dir)
        res.status, res.answer, res.error = r.reason, r.answer, r.error
        res.model_s, res.model_calls, res.cost_usd = r.model_s, r.model_calls, r.cost_usd
        res.actions, res.segments, res.escalations = len(r.trace), len(r.segments), r.escalations
        res.extra = {"steps_per_segment": [s["executed"] for s in r.segments], "start_url": start_url}
    except Exception as e:  # noqa: BLE001 - a crash is a failed run, recorded (with what it had spent)
        res.status, res.error = "error", f"{type(e).__name__}: {e}"
        res.model_calls, res.cost_usd = planner.calls, planner.cost_usd
    finally:
        d.close()
        res.elapsed_s = round(time.perf_counter() - t0, 3)
    return res


def warm_up(arm_list: list[str], client: Any, driver: Any, effort: str | None = None) -> dict[str, float]:
    """One throw-away call per reply schema. The API compiles a new schema on its first use (8-15 s extra, then
    cached): without this it lands in whichever run comes first. driver: the class. Returns seconds per arm."""
    out = {}
    for arm in (a for a in arm_list if a in PREDICT_ARMS):
        cfg, t0 = PREDICT_ARMS[arm], time.perf_counter()
        Planner(client=client, model=cfg["model"], max_steps=cfg["max_steps"], expectations=cfg["expectations"],
                effort=effort).plan(task="Nothing to do: reply done.", snapshot="(no window)", driver=driver,
                                    history=[], params={}, known_vars=set())
        out[arm] = round(time.perf_counter() - t0, 1)
    if "SA" in arm_list:
        from reflex_replay.predict.ask import ask

        t0 = time.perf_counter()
        try:
            ask(Planner(client=client, model=SONNET, effort=effort), driver, {"data": {}}, [],
                "Nothing to do: reply done with an empty run list.", "(no window)", [], set(), None)
        except PlanError:  # whatever it answered, the schema is compiled now
            pass
        out["SA"] = round(time.perf_counter() - t0, 1)
    return out


# ---------------- B0: screenshots + pixels on the same browser ----------------
B0_SYSTEM = (
    "You operate a web browser showing one page (1280x800 screenshots; there is no address bar - use the "
    "page's own links; Alt+Left goes back, Ctrl+W closes a tab that a link opened). Complete the user's task "
    "efficiently: batch several actions per turn when the next screen state is predictable, and end each batch "
    "with a screenshot. When the task is done, reply with a short final message starting with 'DONE:' (include "
    "anything the task asks you to report) and do not call tools. If it is impossible, start with 'FAILED:'."
)

_PW_KEYS = {
    "ctrl": "Control", "control": "Control", "alt": "Alt", "shift": "Shift", "super": "Meta", "cmd": "Meta",
    "meta": "Meta", "win": "Meta", "return": "Enter", "enter": "Enter", "esc": "Escape", "escape": "Escape",
    "backspace": "Backspace", "tab": "Tab", "delete": "Delete", "space": "Space", "page_up": "PageUp",
    "pageup": "PageUp", "page_down": "PageDown", "pagedown": "PageDown", "home": "Home", "end": "End",
    "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft", "right": "ArrowRight", "insert": "Insert",
    "minus": "-", "plus": "+", "equal": "=", "period": ".", "comma": ",", "slash": "/",
}


def pw_combo(combo: str) -> str:
    """xdotool-style 'ctrl+shift+a' -> Playwright 'Control+Shift+a'."""
    out = []
    for k in (x.strip() for x in combo.split("+") if x.strip()):
        low = k.lower()
        out.append(_PW_KEYS.get(low) or (k.upper() if len(low) > 1 and low[0] == "f" and low[1:].isdigit() else k))
    return "+".join(out)


# Headless Chromium draws an open <select> in the screenshot, but mouse clicks go to the page behind the list. In a
# normal window they choose the option, so B0 gets a list that looks the same and takes clicks and keys.
_SELECT_JS = """(() => {
  if (window.__rxSelect) return;
  window.__rxSelect = true;
  let box = null, sel = null, at = 0;
  const close = () => { if (box) box.remove(); box = sel = null; };
  const paint = () => [...box.children].forEach((o, i) => {
    o.style.background = i === at ? '#1967d2' : '#fff'; o.style.color = i === at ? '#fff' : '#000';
    if (i === at) o.scrollIntoView({block: 'nearest'}); });
  const pick = i => { const s = sel; close();
    if (!s.options[i] || s.options[i].disabled || s.selectedIndex === i) return;
    s.selectedIndex = i;
    for (const t of ['input', 'change']) s.dispatchEvent(new Event(t, {bubbles: true})); };
  const inBox = e => box && box.contains(e.target);
  const open = s => {
    const r = s.getBoundingClientRect();
    sel = s; at = s.selectedIndex; box = document.createElement('div');
    box.style.cssText = 'position:fixed;z-index:2147483647;box-sizing:border-box;border:1px solid #767676;background:#fff;'
      + `overflow-y:auto;font:13.33px Arial;min-width:${r.width}px;left:${r.left}px;max-height:${Math.max(innerHeight - r.bottom, r.top)}px`;
    for (const o of s.options) { const d = document.createElement('div');
      d.textContent = o.text; d.style.cssText = 'padding:0 4px;height:24px;line-height:24px;white-space:nowrap'; box.append(d); }
    document.documentElement.append(box);
    box.style.top = (r.bottom + box.offsetHeight <= innerHeight ? r.bottom : Math.max(0, r.top - box.offsetHeight)) + 'px';
    paint(); };
  addEventListener('mousedown', e => {
    if (inBox(e)) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    const s = e.target.closest && e.target.closest('select'), was = sel;
    close();
    if (!s || e.button || s.disabled || s.multiple || s.size > 1) return;
    e.preventDefault(); s.focus();
    if (s !== was) open(s); }, true);
  addEventListener('mouseup', e => { if (inBox(e)) e.stopImmediatePropagation(); }, true);
  addEventListener('click', e => { if (!inBox(e)) return;
    e.preventDefault(); e.stopImmediatePropagation();
    const i = [...box.children].indexOf(e.target); if (i >= 0) pick(i); }, true);
  addEventListener('keydown', e => { if (!box) return;
    const n = box.children.length, to = {ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: n - 1}[e.key];
    if (to !== undefined) { at = Math.min(n - 1, Math.max(0, to)); paint(); }
    else if (e.key === 'Enter') pick(at);
    else { close(); if (e.key !== 'Escape') return; }
    e.preventDefault(); e.stopImmediatePropagation(); }, true);
})()"""
_ZOOMS = [0.25, 0.33, 0.5, 0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5]  # Chrome's steps


class PageComputer:
    """`computer_toolset_20260801` members on a Playwright page (agent.Computer protocol). Model pixels =
    viewport pixels. Follows new tabs through the BrowserDriver. Since v5 (BENCH_WEB §7.6) it waits for the page
    between actions and before a picture exactly as the Reflex arms do, dropdown lists take clicks, Ctrl +/- zooms."""

    def __init__(self, driver: BrowserDriver) -> None:
        self.d, self.pos, self.zoom = driver, (0, 0), 1.0
        driver.context.add_init_script(_SELECT_JS)
        driver.page.evaluate(_SELECT_JS)  # the start page is open already

    @property
    def page(self) -> Any:
        self.d._sync_page()
        return self.d.page

    def _png(self, **kw: Any) -> dict[str, Any]:
        data = base64.b64encode(self.page.screenshot(**kw)).decode()
        return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}

    def _click(self, args: dict[str, Any], count: int = 1, button: str = "left") -> None:
        mods = [pw_combo(m) for m in (args.get("text") or "").split("+") if m.strip()]
        pg = self.page
        for m in mods:
            pg.keyboard.down(m)
        try:
            x, y = args.get("coordinate") or self.pos
            self.pos = (x, y)
            pg.mouse.click(x, y, click_count=count, button=button)
        finally:
            for m in reversed(mods):
                pg.keyboard.up(m)

    def _key(self, combo: str) -> None:
        c = pw_combo(combo)
        pg = self.page
        if c in ("Control+w", "Control+W"):
            if len(self.d.context.pages) > 1:
                pg.close()
                self.d.page = self.d.context.pages[-1]
            return
        if c in ("Alt+ArrowLeft", "Alt+Left"):
            pg.go_back()
            return
        if c in ("Alt+ArrowRight",):
            pg.go_forward()
            return
        if c in ("F5", "Control+r"):
            pg.reload()
            return
        if c in ("Control+-", "Control++", "Control+=", "Control+0"):
            i = _ZOOMS.index(self.zoom) + (-1 if c[-1] == "-" else 1)
            self.zoom = 1.0 if c[-1] == "0" else _ZOOMS[min(len(_ZOOMS) - 1, max(0, i))]
            pg.evaluate("z => { document.documentElement.style.zoom = z }", self.zoom)
            return
        pg.keyboard.press(c)

    def execute(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        if name in ("wait", "cursor_position"):
            return self._execute(name, args)
        if not self.d._after_action():  # the same waits as BrowserDriver.snapshot
            self.d._settle()
        try:
            return self._execute(name, args)
        finally:
            if name not in ("screenshot", "zoom"):
                self.d._acted = time.monotonic()

    def _execute(self, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        ok = [{"type": "text", "text": "OK"}]
        pg = self.page
        if name == "screenshot":
            return [self._png()]
        if name == "zoom":
            x0, y0, x1, y1 = args["region"]
            return [self._png(clip={"x": x0, "y": y0, "width": max(1, x1 - x0), "height": max(1, y1 - y0)})]
        if name in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
            self._click(args, count={"double_click": 2, "triple_click": 3}.get(name, 1),
                        button={"right_click": "right", "middle_click": "middle"}.get(name, "left"))
            return ok
        if name == "mouse_move":
            self.pos = tuple(args["coordinate"])
            pg.mouse.move(*self.pos)
            return ok
        if name == "left_click_drag":
            pg.mouse.move(*args["start_coordinate"])
            pg.mouse.down()
            pg.mouse.move(*args["coordinate"], steps=8)
            pg.mouse.up()
            self.pos = tuple(args["coordinate"])
            return ok
        if name == "left_mouse_down":
            pg.mouse.down()
            return ok
        if name == "left_mouse_up":
            pg.mouse.up()
            return ok
        if name == "cursor_position":
            return [{"type": "text", "text": f"X={self.pos[0]}, Y={self.pos[1]}"}]
        if name == "scroll":
            if args.get("coordinate"):
                self.pos = tuple(args["coordinate"])
                pg.mouse.move(*self.pos)
            amt, d = 100 * int(args.get("scroll_amount", 3)), args["scroll_direction"]
            pg.mouse.wheel(amt * {"left": -1, "right": 1}.get(d, 0), amt * {"up": -1, "down": 1}.get(d, 0))
            return ok
        if name == "type":
            parts = args["text"].replace("\r\n", "\n").split("\n")  # xdotool: "\n" = Enter
            for i, part in enumerate(parts):
                if part:
                    pg.keyboard.type(part)
                if i < len(parts) - 1:
                    pg.keyboard.press("Enter")
            return ok
        if name == "key":
            for _ in range(int(args.get("repeat", 1))):
                self._key(args["text"])
            return ok
        if name == "hold_key":
            keys = pw_combo(args["text"]).split("+")
            for k in keys:
                pg.keyboard.down(k)
            pg.wait_for_timeout(float(args["duration"]) * 1000)
            for k in reversed(keys):
                pg.keyboard.up(k)
            return ok
        if name == "wait":
            pg.wait_for_timeout(float(args["duration"]) * 1000)
            return ok
        raise ValueError(f"Unknown computer tool: {name}")


def run_b0(task: str, start_url: str, run_dir: Path, client: Any, limits: Limits,
           headless: bool = True, effort: str | None = None) -> ArmResult:
    from reflex_replay import agent

    res = ArmResult("B0")
    t0 = time.perf_counter()
    d = BrowserDriver(url=start_url, headless=headless)
    try:
        s = agent.run_task(task, PageComputer(d), client, model=SONNET, max_turns=limits.max_calls,
                           max_cost_usd=limits.max_cost_usd, run_dir=run_dir, system=B0_SYSTEM,
                           max_seconds=limits.max_seconds, effort=effort)
        res.status, res.answer = s.status, s.final_text
        res.model_s, res.model_calls, res.cost_usd, res.actions = s.model_time_s, s.model_calls, s.cost_usd, s.actions
        res.extra = {"action_errors": s.action_errors}
        if s.status == "error":
            res.error = s.final_text
    except Exception as e:  # noqa: BLE001
        res.status, res.error = "error", f"{type(e).__name__}: {e}"
    finally:
        d.close()
        res.elapsed_s = round(time.perf_counter() - t0, 3)
    return res


# ---------------- S / SM: skill replay, R takes over (4.⑥) ----------------
def run_skill(arm: str, task: str, start_url: str, run_dir: Path, client: Any, limits: Limits,
              headless: bool = True, skill: dict[str, Any] | None = None,
              params: dict[str, str] | None = None, effort: str | None = None) -> ArmResult:
    if arm == "SA":
        from reflex_replay.predict.ask import replay
    else:
        from reflex_replay.predict.skill import replay

    res = ArmResult(arm)
    if skill is None:
        res.status, res.error = "error", "no skill for this task"
        return res
    cfg = PREDICT_ARMS["R"]
    t0 = time.perf_counter()
    planner = Planner(client=client, model=cfg["model"], max_steps=cfg["max_steps"],
                      expectations=cfg["expectations"], effort=effort)
    d = BrowserDriver(url=start_url, headless=headless)
    try:
        r = replay(d, skill, params or {}, planner, confirm=may_do(start_url), max_calls=limits.max_calls,
                   budget_usd=limits.max_cost_usd, max_seconds=limits.max_seconds, run_dir=run_dir)
        res.status, res.answer, res.error = r.reason, r.answer, r.error
        res.model_s, res.model_calls, res.cost_usd = r.model_s, r.model_calls, r.cost_usd
        res.actions, res.segments, res.escalations = len(r.trace), len(r.segments), r.escalations
        res.extra = {"mode": r.mode, "replayed": r.replayed, "total": r.total, "takeover": r.takeover,
                     "waited_s": r.waited_s, "skill": skill.get("source", "")}
    except Exception as e:  # noqa: BLE001 - a crash is a failed run, recorded (with what it had spent)
        res.status, res.error = "error", f"{type(e).__name__}: {e}"
        res.model_calls, res.cost_usd = planner.calls, planner.cost_usd
    finally:
        d.close()
        res.elapsed_s = round(time.perf_counter() - t0, 3)
    return res


# ---------------- B2: browser-use (own venv, subprocess) ----------------
def bu_cost(model: str, usage: dict[str, int]) -> float:
    """browser-use usage {'input', 'output', 'cache_read', 'cache_write'} -> USD with our price table, for when
    it does not know the model's price. Its 'input' counts the cached tokens too (Pydantic AI); if the numbers
    say otherwise, treat all input as uncached."""
    from reflex_replay.pricing import cost_usd

    cr, cw, inp = usage.get("cache_read", 0), usage.get("cache_write", 0), usage.get("input", 0)
    fresh = inp - cr - cw if inp >= cr + cw else inp
    return cost_usd(model, {"input_tokens": fresh, "output_tokens": usage.get("output", 0),
                            "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw})


def run_b2(task: str, start_url: str, run_dir: Path, client: Any, limits: Limits,
           headless: bool = True, effort: str | None = None) -> ArmResult:
    res = ArmResult("B2")
    run_dir = run_dir.resolve()  # the subprocess runs in run_dir, so every path it gets is absolute
    run_dir.mkdir(parents=True, exist_ok=True)
    out = run_dir / "browser_use.json"
    cmd = [str(BU_PYTHON), "-I", str(Path(__file__).with_name("arm_browser_use.py")), "--task", task,
           "--url", start_url, "--model", SONNET, "--max-steps", str(limits.max_calls), "--out", str(out)]
    if effort:
        cmd += ["--reasoning", effort]
    if not headless:
        cmd.append("--headed")
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=limits.max_seconds + 60, cwd=run_dir, check=False)
        (run_dir / "browser_use.log").write_text(p.stdout + "\n--- stderr ---\n" + p.stderr, encoding="utf-8")
        if not out.exists():
            res.status, res.error = "error", (p.stderr or p.stdout).strip()[-500:]
        else:
            j = json.loads(out.read_text(encoding="utf-8"))
            for k in ("status", "answer", "model_calls", "actions", "error"):
                if j.get(k) is not None:
                    setattr(res, k, j[k])
            res.cost_usd = j["cost_usd"] if j.get("cost_usd") is not None else bu_cost(SONNET, j.get("usage") or {})
            res.extra = {k: v for k, v in j.items() if k not in asdict(res)}
    except subprocess.TimeoutExpired:
        res.status = "timeout"
    finally:
        res.elapsed_s = round(time.perf_counter() - t0, 3)
    return res


def run_arm(arm: str, task: str, start_url: str, run_dir: Path, client: Any = None,
            limits: Limits | None = None, headless: bool = True, skill: dict[str, Any] | None = None,
            params: dict[str, str] | None = None, effort: str | None = None) -> ArmResult:
    limits = limits or Limits()
    if arm in SKILL_ARMS:
        return run_skill(arm, task, start_url, run_dir, client, limits, headless, skill, params, effort)
    if arm in PREDICT_ARMS:
        return run_predict(arm, task, start_url, run_dir, client, limits, headless, effort=effort)
    if arm == "B0":
        return run_b0(task, start_url, run_dir, client, limits, headless, effort)
    if arm == "B2":
        return run_b2(task, start_url, run_dir, client, limits, headless, effort)
    raise ValueError(f"unknown arm {arm!r} (use {ARMS})")
