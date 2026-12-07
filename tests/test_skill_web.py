"""Browser skills (reflex_replay/predict/skill.py, DESIGN_PREDICTIVE §6): compile rules on plain dicts, replay on
the local benchmark sites. The source run is a real run_task with a scripted planner (no API), so the trace,
segments and snapshots are what a model run records. Headless Chromium; browser tests skip without Playwright."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks" / "web"))
sys.path.insert(0, str(ROOT / "tests"))

import judges  # noqa: E402
from server import SiteServer  # noqa: E402

from reflex_replay.predict import skill as S  # noqa: E402
from reflex_replay.predict.executor import run_task  # noqa: E402
from reflex_replay.predict.plan import validate  # noqa: E402

TASKS = {t["id"]: t for t in judges.load_tasks()}
B = lambda label, **kw: {"role": "button", "label": label, **kw}  # noqa: E731
L = lambda label: {"role": "link", "label": label}  # noqa: E731
T = lambda label: {"role": "textbox", "label": label}  # noqa: E731
C = lambda label: {"role": "combobox", "label": label}  # noqa: E731


class ScriptedPlanner:
    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.replies, self.calls, self.cost_usd, self.seen = list(replies), 0, 0.0, []

    def plan(self, **kw: Any):
        self.calls += 1
        self.seen.append({**kw, "history": list(kw["history"])})
        return validate(self.replies.pop(0), kw["driver"], kw["known_vars"])


# ---------------- compile rules (no browser) ----------------
def rec(raw: dict[str, Any], seg: int = 0, **kw: Any) -> dict[str, Any]:
    return {"raw": raw, "step": raw, "seg": seg, **kw}


def test_compile_drops_url_checks_with_one_word_of_a_parameter():
    post = [{"url_contains": "q=Buffalo"}, {"url_contains": "forms"}, {"text_visible": "Buffalo wins"}]
    result = {"ok": True, "answer": "x", "segments": [{"snapshot": ""}],
              "trace": [rec({"action": "key", "value": "Enter", "post": post})]}
    sk = S.compile_trace(result, "best year of {team}", {"team": "Buffalo Sabres"})
    assert sk["steps"][0]["post"] == post[1:]


def test_compile_params_unmet_origin_fixed_and_copied():
    post_wrong = [{"url_contains": "product"}, {"exists": B("Add to cart")}]
    result = {"ok": True, "answer": None, "segments": [{"snapshot": "inbox"}, {"snapshot": "Use code WINTER15 today"}],
              "trace": [
                  rec({"action": "click", "target": L("Keyboards"), "post": [{"url_contains": "c=Keyboards"}]}),
                  rec({"action": "click", "target": L("Compact Keyboard"), "post": post_wrong}, 0,
                      post_unmet=[{"url_contains": "product"}]),
                  rec({"action": "set_value", "target": {"role": "spinbutton", "label": "Quantity"}, "value": "2",
                       "post": [{"value_equals": [{"role": "spinbutton", "label": "Quantity"}, "2"]}]}),
                  rec({"action": "click", "target": L("Cart (2)")}, 1),
                  rec({"action": "goto", "value": "http://127.0.0.1:5555/shop/cart.html"}, 1),
                  rec({"action": "set_value", "target": T("Coupon code"), "value": "WINTER15"}, 1),
                  rec({"action": "set_value", "target": C("Sort"), "value": "Oldest first today"}, 1),
                  rec({"action": "set_value", "target": T("Full name"), "value": "Sam Lee"}, 1),
              ]}
    task = "Buy {qty} {category} as {name}; ship {n}."
    params = {"category": "Keyboards", "qty": "2", "name": "Sam Lee", "n": "3"}
    sk = S.compile_trace(result, task, params, start_url="http://127.0.0.1:5555/shop/index.html")
    st = sk["steps"]
    assert st[0]["target"]["label"] == "{category}" and st[0]["post"] == [{"url_contains": "c={category}"}]
    assert st[1]["post"] == [{"exists": B("Add to cart")}]  # the wrong expectation went, the click stayed
    assert st[2]["value"] == "{qty}" and st[2]["post"][0]["value_equals"][1] == "{qty}"  # short: whole value only
    assert st[3]["target"]["label"] == "Cart (2)"  # ... never inside a label
    assert st[4]["value"] == "{origin}/shop/cart.html"
    assert st[5]["copied"] == ["WINTER15"] and "copied" not in st[6] and "copied" not in st[7]
    assert sk["fixed_params"] == {"n": "3"} and sk["answer"] is False and sk["driver"] == "browser"
    assert [s["seg"] for s in st] == [0, 0, 0, 1, 1, 1, 1, 1]
    with pytest.raises(S.CompileError, match="share a value"):
        S.compile_trace(result, task, {**params, "n": "2"})
    with pytest.raises(S.CompileError, match="successful"):
        S.compile_trace({**result, "ok": False}, task, params)


def test_compile_a_parameter_spelled_another_way_drops_the_check_or_fixes_the_parameter():
    # rule 3: an expectation with the value in another spelling cannot follow the parameter (S/P2, 2026-12-06:
    # url_contains "travel" made every other category wait 10 s and hand over)
    result = {"ok": True, "answer": "x", "segments": [{"snapshot": "Books: Travel, Poetry"}], "trace": [
        rec({"action": "click", "target": L("Travel"),
             "post": [{"url_contains": "travel"}, {"title_contains": "Travel"}]}),
        rec({"action": "click", "target": L("next"), "post": [{"url_contains": "books/travel_2/page-2.html"}]})]}
    sk = S.compile_trace(result, "List the {category} books", {"category": "Travel"})
    a, b = sk["steps"]
    assert a["target"]["label"] == "{category}" and a["post"] == [{"title_contains": "{category}"}]
    assert "unchecked" not in a and b["post"] == [] and b["unchecked"] is True and sk["fixed_params"] == {}
    assert S.respelled("Sam%20Lee", "Sam Lee") and S.respelled("sam-lee", "Sam Lee") and S.respelled("SAMLEE", "Sam Lee")
    assert not S.respelled("bobsled", "Bob") and not S.respelled("{name}", "Sam Lee") and not S.respelled("2", "2")

    # rule 1: the form refused the phone as given, the run typed it another way -> the skill would type that
    # person's phone for everyone; the same when a box that had the parameter later gets other text
    result = {"ok": True, "answer": None, "segments": [{"snapshot": "form"}, {"snapshot": "like 555-123-4567"}],
              "trace": [
                  rec({"action": "set_value", "target": T("Date"), "value": "2027-01-21"}),
                  rec({"action": "set_value", "target": T("Phone"), "value": "(555) 304-9921"}),
                  rec({"action": "click", "target": B("Confirm"), "post": [{"title_contains": "confirmed"}]}, 0,
                      post_unmet=[{"title_contains": "confirmed"}]),
                  rec({"action": "set_value", "target": T("Date"), "value": "21/01/2027"}, 1),
                  rec({"action": "set_value", "target": T("Phone"), "value": "555-304-9921"}, 1),
                  rec({"action": "click", "target": B("Confirm"), "post": [{"title_contains": "confirmed"}]}, 1)]}
    params = {"date": "2027-01-21", "phone": "(555) 304-9921", "name": "Ana Ortiz"}
    sk = S.compile_trace(result, "Book {date} for {name}, phone {phone}", params)
    assert [s.get("value") for s in sk["steps"]] == ["{date}", "{phone}", None, "21/01/2027", "555-304-9921", None]
    assert sk["fixed_params"] == params  # name: never used; phone: respelled; date: its box got other text
    assert sk["steps"][2]["unchecked"] is True and "unchecked" not in sk["steps"][5]


def test_compile_word_boundaries_given_placeholders_old_traces_and_reads():
    result = {"ok": True, "answer": None, "segments": [{"snapshot": "tv"}], "trace": [
        rec({"action": "click", "target": L("Samsung TV")}),
        rec({"action": "set_value", "target": T("Note"), "value": "Sam's order #1007T100 for Sam"}),
        rec({"action": "set_value", "target": T("City"), "value": "{city}"})]}  # the run was given {city}
    sk = S.compile_trace(result, "Order for {name} in {city}, {n} units", {"name": "Sam", "n": "100", "city": "Oslo"})
    assert sk["steps"][0]["target"]["label"] == "Samsung TV"  # never inside a longer word or number
    assert sk["steps"][1]["value"] == "{name}'s order #1007T{n} for {name}" and sk["fixed_params"] == {}
    cjk = {"ok": True, "answer": None, "segments": [{"snapshot": ""}], "trace": [
        rec({"action": "click", "target": L("给张小三的信")}), rec({"action": "click", "target": L("Keyboards")}),
        rec({"action": "set_value", "target": T("Item"), "value": "Keyboard"})]}
    sk2 = S.compile_trace(cjk, "{who} {item}", {"who": "张小三", "item": "Keyboard"})
    assert sk2["steps"][0]["target"]["label"] == "给{who}的信"  # no word boundaries in Chinese
    assert sk2["fixed_params"] == {"item": "Keyboard"}  # a link "Keyboards" does not follow {item}
    with pytest.raises(S.CompileError, match="segment index"):  # a trace from before 4.⑥ has no seg / snapshots
        S.compile_trace({**result, "trace": [{"raw": result["trace"][0]["raw"], "step": {}}]}, "x", {})

    # rule 2 also counts what an earlier segment read: the snapshot cuts a long text, the read gives all of it
    help_ = {"role": "text", "label": "Thank you"}
    result = {"ok": True, "answer": None, "segments": [{"snapshot": "Thank you for shopping …"}, {"snapshot": "cart"}],
              "trace": [rec({"action": "read", "target": help_, "var": "promo"}, 0, read="... use code SPRING42."),
                        rec({"action": "set_value", "target": T("Gift note"), "value": "SPRING42"}, 0),
                        rec({"action": "set_value", "target": T("Coupon code"), "value": "SPRING42"}, 1)]}
    sk = S.compile_trace(result, "Apply the promo code", {})
    assert "copied" not in sk["steps"][1]  # same segment: the planner wrote it before the read ran
    assert sk["steps"][2]["copied"] == ["SPRING42"]


def test_copied_tokens_ignore_task_words_and_the_box_label():
    pages = ["Hi all, we moved the project sync to room 4B-12 at 3pm. Thanks!"]
    task = "find out which room the project sync is in, then reply"
    assert S.copied_tokens("Hi {recipient}, the project sync is in room 4B-12.", pages, task) == ["4B-12"]
    assert S.copied_tokens("Thanks", pages, task, label="Thanks") == []
    assert S.copied_tokens("see you at 3pm", ["see you at 3pm"], "") == ["see", "you", "3pm"]  # cautious: replans


# ---------------- replay on a fake driver ----------------
def _skill(task: str, groups: list[list[dict[str, Any]]], expectations: bool = True) -> dict[str, Any]:
    from test_predict import FakeShop

    steps = [{**s, "seg": g} for g, grp in enumerate(groups)
             for s in validate({"steps": grp}, FakeShop, expectations=expectations).steps]
    return {"format": S.FORMAT, "driver": "browser", "task": task, "fixed_params": {}, "answer": False,
            "steps": steps}


def test_takeover_prompt_shows_the_skills_next_steps_with_this_runs_values():
    from test_predict import SEARCH, SEARCH_BTN, FakeShop

    sk = _skill("Buy {title} ({item}) for {friend}", [[
        {"action": "set_value", "target": SEARCH, "value": "{item}"},
        {"action": "click", "target": SEARCH_BTN, "expect": [{"url_contains": "q={item}"}]},
        {"action": "click", "target": L("{title}"), "expect": [{"url_contains": "/item"}]},
        {"action": "set_value", "target": T("Gift note"), "value": "for {friend}"}]])
    p = ScriptedPlanner([{"steps": [], "done": True}])
    r = S.replay(FakeShop(), sk, {"item": "mouse", "title": "Quiet Mouse", "friend": "Kim"}, p)
    assert r.mode == "takeover" and r.replayed == 2 and r.takeover == "step 3: pre failed" and r.waited_s > 0
    seen = p.seen[0]
    assert seen["history"] == ["(skill) set_value textbox 'Search' 'mouse' (ok)", "(skill) click button 'Search' (ok)"]
    f = seen["failure"]
    assert f.startswith("While replaying a learned skill for this task:\nStep 3 of the skill failed: its target never")
    assert '"label": "Quiet Mouse"' in f and "The skill's next steps (not run): [" in f and '"value": "for Kim"' in f
    assert "{friend}" not in f and "{title}" not in f and "You had planned" not in f
    assert r.model_calls == 1 and r.ok


def test_replay_counts_what_it_read_as_seen_and_ends_with_a_look_after_an_unchecked_last_step():
    from test_predict import ADD, SEARCH, FakeShop

    class Cut(FakeShop):  # the snapshot never shows the price (a long text is cut); only the read gives it
        price = "9.99"

        def snapshot(self) -> str:
            return f"url {self.url}"

        def act(self, step):
            out = super().act(step)
            return self.price if step["action"] == "read" else out

    sk = _skill("Search for the price", [
        [{"action": "read", "target": {"role": "text", "label": None}, "var": "price"}],
        [{"action": "goto", "value": "/"}, {"action": "set_value", "target": SEARCH, "value": "9.99"}]], False)
    sk["steps"][2]["copied"] = ["9.99"]
    d, p = Cut(), ScriptedPlanner([])
    d.url = "/item/1"
    r = S.replay(d, sk, {}, p)
    assert r.ok and r.mode == "replayed" and r.replayed == 3 and p.calls == 0 and d.values["Search"] == "9.99"
    d, p = Cut(), ScriptedPlanner([{"steps": [], "done": True}])
    d.url, d.price = "/item/1", "12.50"  # the price changed: the old one must not be typed
    r = S.replay(d, sk, {}, p)
    assert r.mode == "takeover" and r.replayed == 2 and "copied ['9.99']" in r.takeover and "Search" not in d.values

    # the last step lost its only expectation at compile time: nothing says the task is done -> the planner looks
    sk = _skill("Add the mouse to the cart", [[{"action": "click", "target": ADD}]], False)
    sk["steps"][0]["unchecked"] = True
    d, p = FakeShop(), ScriptedPlanner([{"steps": [], "done": True}])
    d.url = "/item/1"
    r = S.replay(d, sk, {}, p)
    assert r.ok and r.mode == "replayed" and r.takeover == "end check" and p.calls == 1 and d.url == "/cart"
    assert "Nothing checked its last step" in p.seen[0]["failure"] and "unchecked" not in json.dumps(r.trace)


# ---------------- replay on the local sites ----------------
@pytest.fixture(scope="module")
def srv():
    with SiteServer() as s:
        yield s


@pytest.fixture
def drv():
    pytest.importorskip("playwright.sync_api")
    from reflex_replay.drivers.browser import BrowserDriver

    try:
        d = BrowserDriver()
    except Exception as e:  # noqa: BLE001
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium not downloaded")
        raise
    yield d
    d.close()


def open_task(srv, drv, tid: str, k: int) -> str:
    t = TASKS[tid]
    srv.reset(t["seeds"][k])
    url = srv.url(t["start"].removeprefix("local:"))
    drv.act({"action": "goto", "value": url})
    return url


def learn(srv, drv, tid: str, replies: list[dict[str, Any]]) -> dict[str, Any]:
    url = open_task(srv, drv, tid, 0)
    t = TASKS[tid]
    r = run_task(drv, judges.task_text(t, 0), ScriptedPlanner(replies), confirm=lambda s: True)
    assert r.ok and judges.judge(t, 0, srv.snapshot_state(), r.answer)[0]
    from dataclasses import asdict

    return S.compile_trace(asdict(r), t["task"], t["params"][0], start_url=url, answer=t["kind"] == "answer")


def again(srv, drv, sk, tid: str, k: int, replies: list[dict[str, Any]] | None = None):
    open_task(srv, drv, tid, k)
    p = ScriptedPlanner(replies or [])
    r = S.replay(drv, sk, TASKS[tid]["params"][k], p, confirm=lambda s: True)
    return r, p, judges.judge(TASKS[tid], k, srv.snapshot_state(), r.answer)[0]


L5_RUN = [
    {"steps": [{"action": "set_value", "target": C("Date"), "value": "2027-01-15"},
               {"action": "set_value", "target": C("Time"), "value": "19:30"},
               {"action": "set_value", "target": C("Party size"), "value": "4"},
               {"action": "click", "target": B("Next"), "expect": [{"exists": {"role": "radio", "label": "Window"}}]}]},
    {"steps": [{"action": "set_value", "target": {"role": "radio", "label": "Window"}, "value": "true"},
               {"action": "set_value", "target": T("Name"), "value": "Sam Lee"},
               {"action": "set_value", "target": T("Phone"), "value": "555-201-7788"},
               {"action": "click", "target": B("Confirm booking"), "side_effect": "irreversible", "timeout_s": 0.5,
                "expect": [{"title_contains": "Booking confirmed"}]}], "done": True},
]


def test_L5_same_params_replay_without_the_model_new_params_hand_over_at_the_phone(srv, drv):
    sk = learn(srv, drv, "L5", L5_RUN)
    assert sk["fixed_params"] == {} and [s["seg"] for s in sk["steps"]] == [0, 0, 0, 0, 1, 1, 1, 1]
    assert {s.get("value") for s in sk["steps"]} >= {"{date}", "{time}", "{party}", "{name}", "{phone}"}
    r, p, ok = again(srv, drv, sk, "L5", 0)
    assert ok and r.ok and r.mode == "replayed" and r.model_calls == 0 and p.calls == 0 and r.replayed == 8
    fix = {"steps": [{"action": "set_value", "target": T("Phone"), "value": "555-304-9921"},
                     {"action": "click", "target": B("Confirm booking"), "side_effect": "irreversible",
                      "expect": [{"title_contains": "Booking confirmed"}]}], "done": True}
    r, p, ok = again(srv, drv, sk, "L5", 1, [fix])  # "(555) 304-9921" is refused by the form
    assert ok and r.mode == "takeover" and r.model_calls == 1 and r.replayed == 7 and "post failed" in r.takeover
    assert r.waited_s >= 0.5  # the step's timeout: what the wrong phone cost before the planner was asked
    seen = p.seen[0]
    assert seen["history"][0].startswith("(skill) set_value combobox 'Date' '2027-01-21'")
    assert "While replaying a learned skill" in seen["failure"] and "Booking confirmed" in seen["failure"]


L3_RUN = [
    {"steps": [{"action": "click", "target": L("Re: Project sync"), "expect": [{"text_visible": "moved the project"}]}]},
    {"steps": [{"action": "click", "target": L("Inbox"), "expect": [{"exists": L("Where is the sync?")}]},
               {"action": "click", "target": L("Where is the sync?"), "expect": [{"text_visible": "which room"}]},
               {"action": "click", "target": B("Reply"), "expect": [{"url_contains": "compose.html"}]},
               {"action": "set_value", "target": T("Message"), "value": "Hi Alice, it is in room 4B-12."},
               {"action": "click", "target": B("Send"), "expect": [{"text_visible": "Message sent"}],
                "side_effect": "irreversible"}], "done": True},
]


def test_L3_text_copied_from_a_page_is_checked_before_it_is_typed(srv, drv, monkeypatch):
    import data

    sk = learn(srv, drv, "L3", L3_RUN)
    msg = sk["steps"][4]
    assert msg["value"] == "Hi {recipient}, it is in room 4B-12." and msg["copied"] == ["4B-12"]
    assert sk["fixed_params"] == {"sender": "Bob"}  # same subject for every sender: the steps never name Bob
    r, p, ok = again(srv, drv, sk, "L3", 0)  # same mail: the room is on Bob's email again
    assert ok and r.mode == "replayed" and p.calls == 0
    r, p, ok = again(srv, drv, sk, "L3", 1, [{"steps": [], "done": True}])
    assert r.mode == "planned" and "sender" in r.takeover and p.seen[0]["history"] == []
    # same people, the sync moved: replaying would send the old room; the copied text stops it
    monkeypatch.setitem(data.MAIL_SEEDS, "moved", {"room": "9Z-99", "people": {"sender": "Bob", "recipient": "Alice"}})
    srv.reset({"mail": "moved"})
    drv.act({"action": "goto", "value": srv.url("mail/index.html")})
    send = {"steps": [{"action": "set_value", "target": T("Message"), "value": "Hi Alice, it is in room 9Z-99."},
                      {"action": "click", "target": B("Send"), "expect": [{"text_visible": "Message sent"}],
                       "side_effect": "irreversible"}], "done": True}
    p = ScriptedPlanner([send])
    r = S.replay(drv, sk, TASKS["L3"]["params"][0], p, confirm=lambda s: True)
    assert r.ok and r.mode == "takeover" and r.replayed == 4 and "4B-12" in r.takeover and p.calls == 1
    assert "not on the pages seen now" in p.seen[0]["failure"] and len(p.seen[0]["history"]) == 4
    assert srv.snapshot_state()["mail"]["sent"][0]["body"].endswith("9Z-99.")


def test_L4_unused_parameter_means_plan_from_scratch(srv, drv):
    want = [1031, 1003]
    steps = [{"action": "set_value", "target": C("Status"), "value": "Pending"},
             {"action": "set_value", "target": C("Sort"), "value": "Oldest first"}]
    for oid in want:
        steps += [{"action": "click", "target": B("Mark shipped", within={"role": "row", "text": f"#{oid}"}),
                   "expect": [{"exists": {"role": "dialog", "label": "Confirm shipment"}}]},
                  {"action": "click", "target": B("Confirm"), "expect": [{"text_visible": f"Order #{oid} marked"}]}]
    sk = learn(srv, drv, "L4", [{"steps": steps, "done": True}])
    assert sk["fixed_params"] == {"n": "2"}
    r, p, ok = again(srv, drv, sk, "L4", 0)
    assert ok and r.mode == "replayed" and p.calls == 0
    r, p, ok = again(srv, drv, sk, "L4", 1, [{"steps": [], "done": True}])
    assert r.mode == "planned" and r.replayed == 0 and "['n']" in r.takeover
    assert p.seen[0]["history"] == [] and p.seen[0]["failure"] is None and not ok  # nothing shipped


def test_answer_task_asks_the_planner_once_after_the_replay(srv, drv):
    run = [{"steps": [{"action": "click", "target": L("Re: Project sync"),
                       "expect": [{"text_visible": "moved the project"}]}]},
           {"steps": [], "done": True, "answer": "room 4B-12"}]
    url = open_task(srv, drv, "L3", 0)
    r = run_task(drv, "Which room?", ScriptedPlanner(run))
    from dataclasses import asdict

    sk = S.compile_trace(asdict(r), "Which room did {sender} say?", {"sender": "Bob"}, start_url=url)
    assert sk["answer"] is True
    open_task(srv, drv, "L3", 0)
    p = ScriptedPlanner([{"steps": [], "done": True, "answer": "4B-12"}])
    r = S.replay(drv, sk, {"sender": "Bob"}, p)
    assert r.ok and r.answer == "4B-12" and r.mode == "replayed" and r.takeover == "answer" and p.calls == 1
    assert "every check passed" in p.seen[0]["failure"]
