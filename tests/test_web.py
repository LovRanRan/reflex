"""Browser skills through learn(url=...), run() and the MCP tools (reflex_replay/web.py, DESIGN_PREDICTIVE §10):
local shop, headless Chromium, scripted model. No API."""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("playwright.sync_api")

from test_browser import SEARCH, site  # noqa: E402, F401
from test_skill_ask import Model  # noqa: E402

import reflex_replay as rr  # noqa: E402
from reflex_replay import mcp_server as M  # noqa: E402
from reflex_replay import web  # noqa: E402

TASK = "Find the price of the cheapest {item}"
LOOK = [{"steps": [{"action": "set_value", "target": SEARCH, "value": "mouse"},
                   {"action": "key", "value": "Enter", "expect": [{"url_contains": "q="}]}]},
        {"steps": [], "done": True, "answer": "Cheap Mouse, $9.99"}]
NO_MARKS = {"data": [], "looked_around": []}
ADD = {"action": "click", "target": {"role": "button", "label": "Add to cart",
                                     "within": {"role": "listitem", "text": "Cheap Mouse"}},
       "expect": [{"text_visible": "added"}]}
CART = {"action": "click", "target": {"role": "link", "label": "Cart (1)"}, "expect": [{"url_contains": "cart.html"}]}
ORDER = {"action": "click", "target": {"role": "button", "label": "Place order"},
         "expect": [{"title_contains": "Order placed"}]}


def buy(**order: Any) -> list[dict[str, Any]]:
    return [{"steps": [{"action": "set_value", "target": SEARCH, "value": "mouse"},
                       {"action": "key", "value": "Enter", "expect": [{"url_contains": "q="}]},
                       ADD, CART, {**ORDER, **order}], "done": True}]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("REFLEX_HOME", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
    return tmp_path


@pytest.fixture
def model(monkeypatch):
    """Scripted models, one per learn / run, in order."""
    queue: list[Model] = []
    monkeypatch.setattr(web, "_planner", lambda client, name: queue.pop(0))

    def add(*m: Model) -> None:
        queue.extend(m)

    add.clear = queue.clear
    return add


def learn(site, model, **kw):  # noqa: F811
    model(Model([NO_MARKS], LOOK))
    return rr.learn("cheapest", TASK, {"item": "mouse"}, url=site + "/index.html", log=lambda m: None, **kw)


def test_learn_saves_a_skill_and_run_replays_it(home, site, model):  # noqa: F811
    r = learn(site, model)
    assert r.answer == "Cheap Mouse, $9.99" and r.version == 1 and r.steps == 2 and r.needs_ok == []
    (s,) = rr.list_skills()
    assert (s["id"], s["kind"], s["url"], s["params"], s["candidate"]) == \
        ("cheapest", "browser", site + "/index.html", ["item"], False)
    m = Model([], [{"steps": [], "done": True, "answer": "Basic Keyboard, $19.50"}])
    model(m)
    got = rr.run("cheapest", {"item": "keyboard"})
    assert got.ok and got.answer == "Basic Keyboard, $19.50" and got.model_calls == 1 and got.mode == "replayed"
    assert got.steps_done == got.steps_total == 2 and "q=keyboard" in m.seen[0]["snapshot"]
    assert learn(site, model).version == 2


def test_without_model_calls_a_skill_that_must_answer_says_so(home, site, model):  # noqa: F811
    learn(site, model)
    model(Model([]))
    got = rr.run("cheapest", {"item": "mouse"}, fallback=False)
    assert not got.ok and got.model_calls == 0 and "needs Claude" in got.error
    with pytest.raises(ValueError, match="missing params"):
        rr.run("cheapest", {})


def test_an_answer_nobody_asked_for_costs_no_call_per_replay(home, site, model):  # noqa: F811
    done = [{**buy()[0], "answer": "Ordered one mouse."}]
    for reports, calls in ((False, 0), (True, 1)):
        model(Model([NO_MARKS, {"reports": reports}], done), Model([], [{"steps": [], "done": True, "answer": "Ordered."}]))
        rr.learn("order", "Order one {item}", {"item": "mouse"}, url=site + "/index.html", confirm="auto", log=lambda m: None)
        got = rr.run("order", {"item": "mouse"}, confirm="auto")
        assert got.ok and got.model_calls == calls


def test_works_inside_an_event_loop(home, site, model):  # noqa: F811
    async def cell():
        return learn(site, model)

    assert asyncio.run(cell()).answer


@pytest.mark.parametrize("mark", [{"side_effect": "irreversible"}, {"target": {"role": "button", "label": "Pay now"}}])
def test_learning_stops_before_what_cannot_be_undone(home, site, model, mark, monkeypatch):  # noqa: F811
    """Marked by the planner, or only known by the word list (the shop's button is renamed for that)."""
    if "target" in mark:
        real = web.open_browser

        def renamed(url, show=False, login=None):
            d = real(url, show, login)
            d.context.add_init_script("""addEventListener('DOMContentLoaded', () => {
                const b = document.getElementById('order'); if (b) b.textContent = 'Pay now'; })""")
            return d

        monkeypatch.setattr(web, "open_browser", renamed)
    kw = {"url": site + "/index.html", "log": lambda m: None}
    model(Model([], buy(**mark)))
    with pytest.raises(rr.NeedsOK, match="cannot be undone"):
        rr.learn("order", "Order one {item}", {"item": "mouse"}, confirm="no", **kw)
    assert rr.list_skills() == []
    asked = []
    model(Model([NO_MARKS], buy(**mark)))
    r = rr.learn("order", "Order one {item}", {"item": "mouse"}, confirm=lambda s: asked.append(s["why"]) or True, **kw)
    assert len(asked) == len(r.needs_ok) == 1 and "127.0.0.1" in asked[0]
    model(Model([]))
    got = rr.run("order", {"item": "mouse"}, confirm="no")
    assert not got.ok and got.needs_ok and got.steps_done == 4 and got.model_calls == 0
    model(Model([]))
    assert rr.run("order", {"item": "mouse"}, confirm="auto").ok


@pytest.mark.parametrize(("kw", "msg"), [
    ({"url": "example.com"}, "full address"), ({"url": "file:///C:/x.html"}, "full address"),
    ({"workdir": "C:/x"}, "desktop tasks"), ({"task": "{item} and {other}"}, "every"),
    ({"task": "{item} {b}", "params": {"item": "a", "b": "a"}}, "same value")])
def test_bad_input_is_refused_before_anything_runs(home, model, kw, msg):
    args = {"task": TASK, "params": {"item": "mouse"}, "url": "https://example.com", **kw}
    with pytest.raises(rr.LearnError, match=msg):
        rr.learn("x", args.pop("task"), args.pop("params"), **args)
    assert not (home / "runs").exists()


def test_a_task_that_is_not_done_saves_nothing(home, site, model):  # noqa: F811
    model(Model([], [{"steps": [{"action": "fly"}]}]))
    with pytest.raises(rr.LearnError, match="not done: .*fly"):
        rr.learn("x", TASK, {"item": "mouse"}, url=site + "/index.html", log=lambda m: None)
    assert rr.list_skills() == []


def test_no_marks_no_skill_but_the_answer_is_told(home, site, model):  # noqa: F811
    model(Model([], LOOK))  # both marking calls fail
    with pytest.raises(rr.LearnError, match=r"was done \(answer: 'Cheap Mouse, \$9.99'\), but no skill"):
        rr.learn("x", TASK, {"item": "mouse"}, url=site + "/index.html", log=lambda m: None)


# ---------------- MCP ----------------
def test_mcp_learn_list_run(home, site, model):  # noqa: F811
    rx = M.Reflex(lock_path=home / "desk.lock")
    model(Model([NO_MARKS], LOOK))
    with rx.desk.use("a desktop replay"):  # browser jobs run next to it
        r = rx.learn_skill("cheapest", TASK, {"item": "mouse"}, url=site + "/index.html")
    assert r["ok"] and r["answer"] == "Cheap Mouse, $9.99" and json.dumps(r)
    (s,) = rx.list_skills()
    assert s["kind"] == "browser" and s["foreground_steps"] == 0 and s["checked"]
    model(Model([], [{"steps": [], "done": True, "answer": "$19.50"}]))
    r = rx.run_skill("cheapest", {"item": "keyboard"})
    assert r["ran"] and r["ok"] and r["answer"] == "$19.50" and json.dumps(r)
    assert "missing params" in rx.run_skill("cheapest", {})["error"]
    assert "desktop tasks" in rx.learn_skill("x", TASK, {"item": "a"}, workdir="C:/x", url=site)["error"]


def test_mcp_asks_before_an_order(home, site, model):  # noqa: F811
    rx = M.Reflex(lock_path=home / "desk.lock")
    args = ("order", "Order one {item}", {"item": "mouse"})
    mark = {"side_effect": "irreversible"}
    model(Model([], buy(**mark)))
    r = rx.learn_skill(*args, url=site + "/index.html")
    assert r["needs_confirmation"] and "Place order" in r["message"] and rx.list_skills() == []
    model(Model([NO_MARKS], buy(**mark)))
    r = rx.learn_skill(*args, url=site + "/index.html", allow_irreversible=True)
    assert r["ok"] and len(r["needs_ok"]) == 1
    r = rx.run_skill("order", {"item": "mouse"})
    assert r["needs_confirmation"] and not r["ran"]  # nothing opened
    model(Model([]))
    assert rx.run_skill("order", {"item": "mouse"}, allow_irreversible=True)["ok"]


def test_mcp_stops_before_an_order_claude_adds_during_a_run(home, site, model):  # noqa: F811
    rx = M.Reflex(lock_path=home / "desk.lock")
    learn(site, model)
    model(Model([], [{"steps": [ADD, CART, {**ORDER, "side_effect": "irreversible"}], "done": True}]))
    r = rx.run_skill("cheapest", {"item": "mouse"})
    assert r["ran"] and not r["ok"] and r["needs_confirmation"] and "Place order" in r["message"]


def test_mcp_slow_browser_jobs_return_a_job_and_queue(home, monkeypatch):
    rx = M.Reflex(lock_path=home / "desk.lock")
    monkeypatch.setattr(M, "WAIT_S", 0.05)
    go, order = threading.Event(), []
    a = rx._in_browser("a", lambda log: go.wait(5) and order.append("a") or {"ok": True, "n": 1})
    b = rx._in_browser("b", lambda log: order.append("b") or {"ok": True, "n": 2})
    assert a["status"] == b["status"] == "running"
    assert rx.get_job(b["job_id"])["log_tail"] == ["waiting for another browser job"] and order == []
    go.set()
    end = time.time() + 5
    while rx.get_job(b["job_id"])["status"] == "running" and time.time() < end:
        time.sleep(0.02)
    assert order == ["a", "b"] and json.dumps(rx.get_job(b["job_id"])["result"]) == '{"ok": true, "n": 2}'


def test_mcp_server_offers_its_tools(home):
    pytest.importorskip("mcp")
    mcp = M.build_server(M.Reflex(lock_path=home / "desk.lock"))
    tools = asyncio.run(mcp.list_tools())
    by = {t.name: t for t in tools}
    assert set(by) == {"list_skills", "run_skill", "learn_skill", "log_in", "get_job"}
    schema = getattr(by["learn_skill"], "input_schema", None) or by["learn_skill"].inputSchema
    assert {"url", "login", "allow_irreversible", "show", "workdir"} <= set(schema["properties"])
    assert schema["required"] == ["skill_id", "task"]


def test_asked_model_answers_at_once_if_the_page_shows_it(home, site, model):  # noqa: F811
    """No step follows {n}: the model sees the old steps first. An answer with steps still to run is not taken."""
    model(Model([NO_MARKS], LOOK))
    rr.learn("top", "Report the {n} cheapest mouse", {"n": "first"}, url=site + "/index.html", log=lambda m: None)
    m = Model([{"note": "", "picked": [], "run": [{"use": 1, "to": 2}], "done": False, "answer": "too early"},
               {"note": "", "picked": [], "run": [], "done": True, "answer": "Travel Mouse"}])
    model(m)
    got = rr.run("top", {"n": "second"})
    assert got.ok and got.answer == "Travel Mouse" and got.mode == "asked" and got.model_calls == 2
    assert "No old step depends on n ('first' last time, 'second' now)" in m.prompts[0]
