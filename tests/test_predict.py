"""Predictive execution without a browser, Windows UI or the API: a fake shop site behind the Driver
interface, a scripted planner, and a fake Anthropic client (docs/DESIGN_PREDICTIVE.md, Roadmap 4.②)."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reflex_replay.drivers.base import Driver, DriverError  # noqa: E402
from reflex_replay.drivers.browser import BrowserDriver  # noqa: E402
from reflex_replay.drivers.desktop import DesktopDriver, format_elements  # noqa: E402
from reflex_replay.predict import escalate  # noqa: E402
from reflex_replay.predict.executor import run_segment, run_task  # noqa: E402
from reflex_replay.predict.plan import MAX_STEPS, PlanError, parse_reply, validate  # noqa: E402
from reflex_replay.predict.planner import Planner, system_prompt  # noqa: E402
from reflex_replay.replay import StepFailed  # noqa: E402


# ---------------- fake shop ----------------
class FakeShop(Driver):
    """/ (search) -> /results?q=.. -> /item/1 -> /cart -> /done. `late` = element -> seconds before it shows."""
    kind = "browser"
    ACTIONS = BrowserDriver.ACTIONS
    PREDICATES = BrowserDriver.PREDICATES
    TARGET_KEYS = BrowserDriver.TARGET_KEYS
    DEFAULT_TIMEOUT_S = 0.05
    POLL_S = 0.005

    def __init__(self, late: dict[tuple[str, str], float] | None = None) -> None:
        self.url = "/"
        self.values: dict[str, str] = {}
        self.acts: list[dict[str, Any]] = []
        self.late = dict(late or {})
        self.t0 = time.perf_counter()
        self.shots = 0

    def elements(self) -> list[tuple[str, str]]:
        if self.url == "/":
            return [("textbox", "Search"), ("button", "Search")]
        if self.url.startswith("/results"):
            return [("link", "Cheap Mouse"), ("link", "Fancy Mouse")]
        if self.url == "/item/1":
            return [("heading", "Cheap Mouse"), ("text", "9.99"), ("button", "Add to cart")]
        if self.url == "/cart":
            return [("heading", "Cart"), ("button", "Place order")]
        return [("heading", "Thank you")]

    def _visible(self, role: str, label: str | None) -> list[tuple[str, str]]:
        out = []
        for r, lb in self.elements():
            if r == role and (label is None or lb == label):
                if time.perf_counter() - self.t0 < self.late.get((r, lb), 0):
                    continue
                out.append((r, lb))
        return out

    def snapshot(self) -> str:
        return f"url {self.url}\n" + "\n".join(f'{r} "{lb}"' for r, lb in self.elements())

    def act(self, step: dict[str, Any]) -> str | None:
        self.acts.append(step)
        a, t = step["action"], step.get("target") or {}
        if a == "goto":
            self.url = step["value"]
            return None
        if t and not self._visible(t["role"], t["label"]):
            raise DriverError(f"no {t['role']} {t['label']!r}")
        if a == "set_value":
            self.values[t["label"]] = step["value"]
        elif a == "read":
            return "9.99"
        elif a == "click":
            nxt = {("button", "Search"): f"/results?q={self.values.get('Search', '')}",
                   ("link", "Cheap Mouse"): "/item/1", ("button", "Add to cart"): "/cart",
                   ("button", "Place order"): "/done"}.get((t["role"], t["label"]))
            if nxt:
                self.url = nxt
        return None

    def check(self, pred: dict[str, Any], target: dict[str, Any] | None = None) -> bool:
        (kind, arg), = pred.items()
        res = lambda x: target if x == "@target" else x  # noqa: E731
        if kind == "url_contains":
            return arg in self.url
        if kind == "exists":
            t = res(arg)
            return bool(self._visible(t["role"], t["label"]))
        if kind == "gone":
            t = res(arg)
            return not self._visible(t["role"], t["label"])
        if kind == "value_equals":
            return self.values.get(res(arg[0])["label"]) == arg[1]
        if kind == "text_visible":
            return any(arg in lb for _, lb in self.elements())
        raise DriverError(f"unknown check {kind}")

    def screenshot(self) -> bytes:
        self.shots += 1
        return b"\x89PNG fake"


SEARCH = {"role": "textbox", "label": "Search"}
SEARCH_BTN = {"role": "button", "label": "Search"}
CHEAP = {"role": "link", "label": "Cheap Mouse"}
ADD = {"role": "button", "label": "Add to cart"}
ORDER = {"role": "button", "label": "Place order"}


class ScriptedPlanner:
    """Replies are plan objects (validated like the real planner's) or a PlanError to raise."""

    def __init__(self, replies: list[Any]) -> None:
        self.replies = list(replies)
        self.calls, self.cost_usd = 0, 0.0
        self.seen: list[dict[str, Any]] = []

    def plan(self, **kw: Any):
        self.calls += 1
        self.cost_usd += 0.01
        self.seen.append({**kw, "history": list(kw["history"])})  # as it was at this call (the list keeps growing)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return validate(r, kw["driver"], kw["known_vars"])


# ---------------- plan.py ----------------
def test_validate_normalises_to_skill_steps():
    seg = validate({"steps": [
        {"action": "set_value", "target": SEARCH, "value": "{item}"},
        {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q="}]},
    ], "then": "pick"}, FakeShop)
    s0, s1 = seg.steps
    assert s0["pre"] == [{"exists": "@target"}] and s0["post"] == [{"value_equals": ["@target", "{item}"]}]
    assert s1 == {"action": "click", "target": SEARCH_BTN, "pre": [{"exists": "@target"}],
                  "post": [{"url_contains": "q="}], "side_effect": "none"}
    assert not seg.done and seg.then == "pick" and "expect defaulted" in seg.notes[0]


@pytest.mark.parametrize("step,msg", [
    ({"action": "hover", "target": SEARCH, "expect": [{"url_contains": "x"}]}, "unknown action"),
    ({"action": "click", "target": SEARCH_BTN, "expect": [{"looks_done": True}]}, "unknown expectation"),
    ({"action": "click", "expect": [{"url_contains": "x"}]}, "target must be"),
    ({"action": "click", "target": SEARCH_BTN}, "at least one expectation"),
    ({"action": "goto", "expect": [{"url_contains": "x"}]}, "needs a string"),
    ({"action": "click", "target": {"role": "button", "label": "x", "css": "#a"},
      "expect": [{"url_contains": "x"}]}, "unknown target keys"),
    ({"action": "set_value", "target": SEARCH, "value": "{$price}"}, "not read by an earlier step"),
    ({"action": "click", "target": SEARCH_BTN, "expect": [{"count": [SEARCH]}]}, "takes [target, value]"),
    ({"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "x"}], "side_effect": "maybe"},
     "side_effect"),
])
def test_validate_rejects(step, msg):
    with pytest.raises(PlanError, match=msg.replace("[", r"\[")):
        validate({"steps": [step]}, FakeShop)


def test_validate_vars_cut_and_done():
    seg = validate({"steps": [
        {"action": "read", "target": {"role": "text", "label": None}, "var": "price"},
        {"action": "set_value", "target": SEARCH, "value": "{$price}"}]}, FakeShop)
    assert seg.steps[0]["var"] == "price" and seg.steps[0]["post"] == []
    assert validate({"steps": [{"action": "set_value", "target": SEARCH, "value": "{$p}"}]},
                    FakeShop, known_vars={"p"}).steps
    many = [{"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q"}]}] * (MAX_STEPS + 2)
    seg = validate({"steps": many, "done": True}, FakeShop)
    assert len(seg.steps) == MAX_STEPS and not seg.done and "cut" in seg.notes[0]
    assert validate({"steps": [], "done": True}, FakeShop).done
    with pytest.raises(PlanError, match="no steps"):
        validate({"steps": []}, FakeShop)


def test_parse_reply():
    assert parse_reply('Sure:\n```json\n{"steps": [], "done": true}\n```')["done"] is True
    with pytest.raises(PlanError, match="no JSON"):
        parse_reply("I cannot do that")
    with pytest.raises(PlanError, match="not valid JSON"):
        parse_reply('{"steps": [}')


# ---------------- executor: run_segment ----------------
def _seg(*steps, done=False):
    return validate({"steps": list(steps), "done": done}, FakeShop).steps


def test_segment_runs_across_pages_with_a_read_var():
    d = FakeShop()
    steps = _seg({"action": "set_value", "target": SEARCH, "value": "{item}"},
                 {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q=mouse"}]},
                 {"action": "click", "target": CHEAP, "expect": [{"url_contains": "/item/1"}]},
                 {"action": "read", "target": {"role": "text", "label": None}, "var": "price"},
                 {"action": "click", "target": ADD, "expect": [{"exists": {"role": "heading", "label": "Cart"}}]})
    r = run_segment(d, steps, {"item": "mouse"})
    assert r.ok and len(r.executed) == 5 and d.url == "/cart"
    assert r.values["$price"] == "9.99" and r.executed[3]["read"] == "9.99"
    assert r.executed[0]["raw"]["value"] == "{item}" and r.executed[0]["step"]["value"] == "mouse"


def test_segment_post_mismatch_reports_expected_and_rest():
    d = FakeShop()
    steps = _seg({"action": "set_value", "target": SEARCH, "value": "mouse"},
                 {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "/search"}]},
                 {"action": "click", "target": CHEAP, "expect": [{"url_contains": "/item"}]})
    r = run_segment(d, steps, {})
    f = r.failure
    assert not r.ok and len(r.executed) == 1
    assert (f.index, f.phase, f.pending) == (1, "post", [{"url_contains": "/search"}])
    assert f.remaining == steps[2:]
    text = escalate.describe(f)
    assert "the action ran, but the expected state did not appear" in text
    assert '"url_contains": "/search"' in text and "Cheap Mouse" in text and '"pre"' not in text


def test_segment_missing_target_is_a_pre_failure():
    r = run_segment(FakeShop(), _seg({"action": "click", "target": CHEAP, "expect": [{"url_contains": "x"}]}), {})
    assert r.failure.phase == "pre" and r.failure.pending == [{"exists": "@target"}]
    assert "target never showed up" in escalate.describe(r.failure)


def test_slow_element_is_waited_for_once_up_to_the_timeout():
    step = {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q="}], "timeout_s": 0.6}
    r = run_segment(FakeShop(late={("button", "Search"): 0.2}), _seg(step), {})
    assert r.ok and 0.15 <= r.executed[0]["pre_s"] < 0.6
    f = run_segment(FakeShop(late={("button", "Search"): 60}), _seg(step), {}).failure
    assert f.phase == "pre" and 0.6 <= f.waited_s < 1.1  # one wait, no second one


def test_irreversible_needs_confirmation():
    d = FakeShop()
    d.url = "/cart"
    steps = _seg({"action": "click", "target": ORDER, "expect": [{"url_contains": "/done"}],
                  "side_effect": "irreversible"})
    r = run_segment(d, steps, {})
    assert r.failure.phase == "confirm" and d.acts == []
    asked = []
    assert run_segment(d, steps, {}, confirm=lambda s: asked.append(s) or True).ok and d.url == "/done"
    assert asked[0]["target"] == ORDER


def test_driver_error_in_act_is_a_mismatch():
    class Refuses(FakeShop):
        def act(self, step):
            raise DriverError("element is covered by a cookie banner")

    r = run_segment(Refuses(), _seg({"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q"}]}), {})
    assert r.failure.phase == "act" and "cookie banner" in escalate.describe(r.failure)


def test_failed_wait_is_timed_and_a_check_the_driver_cannot_run_counts_as_unmet():
    step = {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "/search"}], "timeout_s": 0.1}
    f = run_segment(FakeShop(), _seg(step), {}).failure
    assert f.phase == "post" and 0.1 <= f.waited_s < 1

    class BadCheck(FakeShop):
        def check(self, pred, target=None):
            if "text_visible" in pred:
                raise DriverError("cannot look for text here")
            return super().check(pred, target)

    d = BadCheck()
    r = run_segment(d, _seg({"action": "click", "target": SEARCH_BTN,
                             "expect": [{"url_contains": "q="}, {"text_visible": "Results"}]},
                            {"action": "click", "target": CHEAP, "expect": [{"url_contains": "/item"}]}), {})
    # the click ran and moved the page: the step stays on record (a skill must repeat it), all of it unchecked
    assert r.failure.phase == "post" and d.url.startswith("/results") and r.acted is not None
    assert r.failure.pending == r.acted["step"]["post"] and len(r.failure.pending) == 2
    text = escalate.describe(r.failure, where="Step 7 of the skill", planned="The skill's next steps (not run): ")
    assert text.startswith("Step 7 of the skill failed: the action ran") and "cannot look for text" in text
    assert "The skill's next steps (not run): [" in text and "You had planned" not in text


# ---------------- executor: run_task ----------------
def test_task_two_segments_done(tmp_path):
    d = FakeShop()
    p = ScriptedPlanner([
        {"steps": [{"action": "set_value", "target": SEARCH, "value": "{item}"},
                   {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q=mouse"}]}],
         "then": "pick the cheapest"},
        {"steps": [{"action": "click", "target": CHEAP, "expect": [{"url_contains": "/item/1"}]},
                   {"action": "click", "target": ADD, "expect": [{"url_contains": "/cart"}]}], "done": True},
    ])
    r = run_task(d, "add the cheapest mouse to the cart", p, params={"item": "mouse"}, run_dir=tmp_path)
    assert r.ok and r.reason == "done" and r.model_calls == 2 and r.escalations == 0
    assert [s["executed"] for s in r.segments] == [2, 2] and len(r.trace) == 4
    assert p.seen[1]["history"][1] == "click button 'Search' (ok)" and "/results" in p.seen[1]["snapshot"]
    saved = json.loads((tmp_path / "predict.json").read_text(encoding="utf-8"))
    assert saved["ok"] and saved["model_calls"] == 2


def test_task_keeps_notes_in_history():
    d = FakeShop()
    long = "the code is WINTER15 " + "x" * 400
    p = ScriptedPlanner([
        {"note": "Help page says the code is WINTER15", "steps": [
            {"action": "set_value", "target": SEARCH, "value": "mouse"},
            {"action": "click", "target": {"role": "button", "label": "Go"}, "expect": [{"url_contains": "q"}]}]},
        {"note": long, "steps": [{"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q=mouse"}]}]},
        {"steps": [], "done": True},
    ])
    r = run_task(d, "search mouse", p)
    assert r.ok and r.model_calls == 3 and r.escalations == 1
    # the note stays even when its segment failed; it comes before that segment's steps; long notes are cut
    assert p.seen[1]["history"] == ["note: Help page says the code is WINTER15", "set_value textbox 'Search' 'mouse' (ok)"]
    h = p.seen[2]["history"]
    assert h[2].startswith("note: the code is WINTER15") and h[2].endswith("…") and len(h[2]) == len("note: ") + 301
    assert h[3] == "click button 'Search' (ok)" and r.segments[0]["note"] == "Help page says the code is WINTER15"
    assert p.seen[0]["history"] == []


def test_task_trace_keeps_acted_steps_segments_and_snapshots():
    d = FakeShop()
    p = ScriptedPlanner([
        {"steps": [{"action": "set_value", "target": SEARCH, "value": "mouse"},
                   {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "/product"}],
                    "timeout_s": 0.05}]},
        {"steps": [{"action": "click", "target": CHEAP, "expect": [{"url_contains": "/item/1"}]}], "done": True},
    ])
    r = run_task(d, "open the cheap mouse", p)
    assert r.ok and [t["seg"] for t in r.trace] == [0, 0, 1]
    assert r.trace[1]["post_unmet"] == [{"url_contains": "/product"}]  # the click ran: the page changed
    assert all("post_unmet" not in t for t in (r.trace[0], r.trace[2]))
    assert len(p.seen[1]["history"]) == 1  # the failed step is not reported as done
    assert 'textbox "Search"' in r.segments[0]["snapshot"] and "/results" in r.segments[1]["snapshot"]


def test_task_takes_over_with_history_failure_and_values():
    d = FakeShop()
    p = ScriptedPlanner([{"steps": [{"action": "set_value", "target": SEARCH, "value": "{$item}"}], "done": True}])
    r = run_task(d, "x", p, history=["(skill) goto '/' (ok)"], failure="replay stopped", values={"$item": "mouse"})
    assert r.ok and d.values["Search"] == "mouse"
    assert p.seen[0]["history"] == ["(skill) goto '/' (ok)"] and p.seen[0]["failure"] == "replay stopped"
    assert p.seen[0]["known_vars"] == {"item"}


def test_task_replans_after_a_mismatch_and_sends_screenshot_on_second():
    d = FakeShop()
    wrong = {"steps": [{"action": "click", "target": {"role": "button", "label": "Go"},
                        "expect": [{"url_contains": "q"}]}]}
    p = ScriptedPlanner([
        wrong, wrong,
        {"steps": [{"action": "set_value", "target": SEARCH, "value": "mouse"},
                   {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q=mouse"}]}],
         "done": True},
    ])
    r = run_task(d, "search mouse", p)
    assert r.ok and r.model_calls == 3 and r.escalations == 2
    assert p.seen[0]["failure"] is None and p.seen[0]["screenshot"] is None
    assert "target never showed up" in p.seen[1]["failure"] and p.seen[1]["screenshot"] is None
    assert p.seen[2]["screenshot"] == b"\x89PNG fake" and d.shots == 1


def test_task_stops_for_confirmation_and_limits():
    d = FakeShop()
    d.url = "/cart"
    p = ScriptedPlanner([{"steps": [{"action": "click", "target": ORDER, "expect": [{"url_contains": "/done"}],
                                     "side_effect": "irreversible"}], "done": True}])
    r = run_task(d, "place the order", p)
    assert not r.ok and r.reason == "needs_confirmation" and r.pending_confirm["target"] == ORDER
    loop = {"steps": [{"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q="}]}]}
    r = run_task(FakeShop(), "x", ScriptedPlanner([loop] * 5), max_calls=3)
    assert r.reason == "max_calls" and r.model_calls == 3
    r = run_task(FakeShop(), "x", ScriptedPlanner([loop] * 5), budget_usd=0.02)
    assert r.reason == "budget" and r.model_calls == 2
    r = run_task(FakeShop(), "x", ScriptedPlanner([PlanError("bad plan")]))
    assert r.reason == "planner_error" and r.error == "bad plan"
    r = run_task(FakeShop(), "x", ScriptedPlanner([{"steps": [], "done": True, "answer": "9.99"}]))
    assert r.ok and r.model_calls == 1 and r.trace == [] and r.answer == "9.99"


def test_answer_fills_in_what_was_read():
    shop = FakeShop()
    shop.url = "/item/1"
    read = {"action": "read", "target": {"role": "heading", "label": "Cheap Mouse"}, "var": "name"}
    r = run_task(shop, "x", ScriptedPlanner([{"steps": [read], "done": True, "answer": "{$name}, not {$other} or {x}"}]))
    assert r.answer == f"{r.values['$name']}, not {{$other}} or {{x}}" and r.values["$name"]


# ---------------- planner.py (fake Anthropic client) ----------------
class FakeClient:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kw: Any):
        self.requests.append(kw)
        return NS(content=[NS(type="text", text=self.replies.pop(0))],
                  usage=NS(model_dump=lambda: {"input_tokens": 1000, "output_tokens": 100}))


PLAN_OK = json.dumps({"steps": [{"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q="}]}],
                      "done": True})


def _plan(p: Planner, **kw: Any):
    args = dict(task="t", snapshot='button "Search"', driver=FakeShop, history=[], params={}, known_vars=set())
    args.update(kw)
    return p.plan(**args)


def test_planner_prompt_and_cost():
    c = FakeClient([PLAN_OK])
    p = Planner(client=c)
    seg = _plan(p, history=["goto '/' (ok)"], params={"item": "mouse"}, failure="Step 1 failed", screenshot=b"png")
    assert seg.done and p.calls == 1 and p.cost_usd == pytest.approx((1000 * 2 + 100 * 10) / 1e6)
    req = c.requests[0]
    assert req["model"] == "claude-sonnet-5-5" and "url_contains" in req["system"] and "within" in req["system"]
    for exp in (True, False):
        assert 'Your note is kept in "Done so far"' in system_prompt(FakeShop, expectations=exp)
    text, img = req["messages"][0]["content"]
    assert "Task: t" in text["text"] and "1. goto '/' (ok)" in text["text"] and '"item": "mouse"' in text["text"]
    assert "Step 1 failed" in text["text"] and img["type"] == "image"
    assert p.log[0]["reply"] == PLAN_OK


def test_planner_one_correction_round():
    c = FakeClient(['{"steps": [{"action": "hover"}]}', PLAN_OK])
    p = Planner(client=c)
    assert _plan(p).done and p.calls == 2
    assert "unknown action" in c.requests[1]["messages"][-1]["content"]
    p = Planner(client=FakeClient(["nope", "still nope"]))
    with pytest.raises(PlanError):
        _plan(p)
    assert p.calls == 2 and "error" in p.log[1]


def test_segment_schema_sent_and_matches_real_plans():
    jsonschema = pytest.importorskip("jsonschema")
    from reflex_replay.drivers.browser import BrowserDriver
    from reflex_replay.predict.schema import segment_schema

    c = FakeClient([PLAN_OK])
    _plan(Planner(client=c))  # on by default
    fmt = c.requests[0]["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"] == segment_schema(FakeShop)
    assert list(fmt["schema"]["properties"])[0] == "note" and "note" not in fmt["schema"]["required"]
    assert '{"note": "one short sentence' in c.requests[0]["system"]
    c = FakeClient([PLAN_OK])
    _plan(Planner(client=c, structured=False))
    assert "output_config" not in c.requests[0]
    noted = json.loads(PLAN_OK) | {"note": "the cart is empty, so add the item first"}
    assert _plan(Planner(client=FakeClient([json.dumps(noted)]))).done  # validate ignores the note

    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                yield node
            for v in node.values():
                yield from objects(v)
        elif isinstance(node, list):
            for v in node:
                yield from objects(v)

    within = {"role": "row", "text": "#1031"}
    browser_plan = {"steps": [
        {"action": "set_value", "target": {"role": "combobox", "label": "Sort"}, "value": "Oldest first",
         "expect": [{"value_equals": ["@target", "Oldest first"]}]},
        {"action": "click", "target": {"role": "button", "label": "Mark shipped", "within": within},
         "expect": [{"exists": {"role": "dialog", "label": "Confirm shipment"}}, {"count": [{"role": "row", "label": None}, 3]}],
         "side_effect": "irreversible", "timeout_s": 8},
        {"action": "read", "target": {"role": "text", "label": "Total"}, "var": "total", "expect": []},
        {"action": "goto", "value": "http://x/{$total}", "expect": [{"url_contains": "x"}, {"gone": "@target"}]}],
        "done": True, "then": "", "answer": "42", "note": "the total is on screen"}
    desktop_plan = {"steps": [
        {"action": "key", "value": "ctrl+s", "window_app": "Notepad.exe",
         "expect": [{"window_gone": {"title": "a.txt - Notepad", "app": "Notepad.exe"}},
                    {"file_last_line": ["C:\\a.txt", "done"]}, {"file_updated": "C:\\a.txt"}]}], "done": False}
    for drv, good in ((BrowserDriver, browser_plan), (DesktopDriver, desktop_plan)):
        for expectations in (True, False):
            sch = segment_schema(drv, expectations)
            assert all(o.get("additionalProperties") is False for o in objects(sch))
            ok = good if expectations else {
                **{k: v for k, v in good.items() if k != "then"},
                "steps": [{k: v for k, v in st.items() if k not in ("expect", "timeout_s")} for st in good["steps"]]}
            jsonschema.validate(ok, sch)
            for bad in ({"steps": [{"action": "hover"}], "done": False},
                        {"steps": [], "done": True, "extra": 1},
                        {"steps": [{"action": "click", "target": {"role": "button"}}], "done": False}):
                with pytest.raises(jsonschema.ValidationError):
                    jsonschema.validate(bad, sch)
    no_expect_step = {"steps": [{"action": "click", "target": {"role": "radio", "label": "Standard (free)"}}], "done": False}
    jsonschema.validate(no_expect_step, segment_schema(BrowserDriver, False))
    with pytest.raises(jsonschema.ValidationError):  # R must write "expect" on every step
        jsonschema.validate(no_expect_step, segment_schema(BrowserDriver, True))
    with pytest.raises(jsonschema.ValidationError):  # no expectations in the no-expect arms' schema
        jsonschema.validate(browser_plan, segment_schema(BrowserDriver, False))


def test_system_prompt_per_driver():
    assert "window_app" in system_prompt(DesktopDriver) and "file_last_line" in system_prompt(DesktopDriver)
    assert "url_contains" not in system_prompt(DesktopDriver)
    every = "Every step except read has at least one expectation"  # desktop: optional (DESIGN_PREDICTIVE §7.2 I1)
    assert every in system_prompt(FakeShop) and every not in system_prompt(DesktopDriver)


# ---------------- drivers ----------------
def test_base_wait_returns_unmet():
    d = FakeShop()
    assert d.wait([{"url_contains": "/"}], None, 0.02) == []
    assert d.wait([{"url_contains": "/"}, {"url_contains": "/x"}], None, 0.02) == [{"url_contains": "/x"}]


def _el(i, role, label, parent=None, value=None, enabled=True):
    return NS(element_index=i, role=role, label=label, parent_index=parent, value=value, enabled=enabled)


class FakeReplayer:
    def __init__(self) -> None:
        self.last_read = None
        self._cache: dict[str, Any] = {}
        self.calls: list[Any] = []
        self.wins = [NS(title="Untitled - Notepad", app_name="Notepad.exe")]
        self.els = [_el(0, "Window", "Untitled - Notepad"), _el(1, "Pane", None, 0),
                    _el(2, "Document", "Text editor", 1, value="hello"), _el(3, "Button", "Save", 1, enabled=False)]

    def task_windows(self, app=None):
        return self.wins

    def last_look(self):
        return {}

    def _safe_snapshot(self, w):
        return self.els

    def act(self, step):
        self.calls.append(step)
        if step["action"] == "read":
            self.last_read = "42"
        if step["action"] == "key":
            raise StepFailed("act", "keyboard step has no recorded app")

    def _check(self, pred, target):
        if "boom" in pred:
            raise StepFailed("find", "2 matches")
        return True


def test_desktop_driver_wraps_replayer():
    rp = FakeReplayer()
    d = DesktopDriver(["notepad.exe"], replayer=rp)
    assert d.snapshot().splitlines() == ['apps you can launch: notepad.exe',
                                         'window "Untitled - Notepad" app=Notepad.exe',
                                         '  Window "Untitled - Notepad"',
                                         '    Document "Text editor" = "hello"',
                                         '    Button "Save" (disabled)']
    assert d.act({"action": "read", "target": {"role": "Text", "label": None}, "var": "r"}) == "42"
    with pytest.raises(DriverError, match="no recorded app"):
        d.act({"action": "key", "value": "ctrl+s"})
    assert d.check({"exists": {"role": "Button", "label": "Save"}})
    with pytest.raises(DriverError, match="2 matches"):
        d.check({"boom": 1})
    d.close()  # not owned -> nothing to close


def test_format_elements_cuts_long_trees():
    els = [_el(0, "List", "Files")] + [_el(i, "ListItem", f"f{i}", 0) for i in range(1, 11)]
    lines = format_elements(els, 4)
    assert len(lines) == 5 and lines[-1].strip() == "… 7 more elements cut"
