"""Skills that ask (reflex_replay/predict/ask.py, DESIGN_PREDICTIVE §9): marks, the model's edits, and replays on the
local sites with a scripted model (no API). Only parameter sets 0 and 1 and data made up here: sets 2 and 3 are the
frozen test set (V4-A)."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks" / "web"))
sys.path.insert(0, str(ROOT / "tests"))

import judges  # noqa: E402
from test_skill_web import (  # noqa: E402, F401
    L3_RUN,
    L5_RUN,
    TASKS,
    B,
    C,
    ScriptedPlanner,
    T,
    drv,
    open_task,
    srv,
)

from reflex_replay.drivers.browser import BrowserDriver  # noqa: E402
from reflex_replay.predict import ask as Q  # noqa: E402
from reflex_replay.predict import skill as S  # noqa: E402
from reflex_replay.predict.executor import run_task  # noqa: E402
from reflex_replay.predict.plan import PlanError  # noqa: E402


class Model(ScriptedPlanner):
    """answers: raw replies to ask / prepare calls; replies: plan segments for a takeover."""

    effort = "low"

    def __init__(self, answers: list[dict[str, Any]], replies: list[dict[str, Any]] | None = None) -> None:
        super().__init__(replies or [])
        self.answers, self.log, self.prompts = list(answers), [], []

    def _call(self, system: str, messages: list[dict[str, Any]], fmt: dict[str, Any] | None = None,
              max_tokens: int | None = None) -> str:
        self.calls += 1
        self.prompts.append(messages[-1]["content"])
        return json.dumps(self.answers.pop(0))


def mark(text: str, why: str = "picked", *params: str) -> dict[str, Any]:
    return {"text": text, "why": why, "params": list(params)}


def learn(srv, drv, tid: str, replies: list[dict[str, Any]], data: list[dict[str, Any]],  # noqa: F811
          look: list[int] | None = None) -> dict[str, Any]:
    url = open_task(srv, drv, tid, 0)
    t = TASKS[tid]
    r = run_task(drv, judges.task_text(t, 0), ScriptedPlanner(replies), confirm=lambda s: True)
    assert r.ok and judges.judge(t, 0, srv.snapshot_state(), r.answer)[0]
    sk = S.compile_trace(asdict(r), t["task"], t["params"][0], start_url=url, answer=t["kind"] == "answer")
    return Q.prepare(sk, asdict(r), Model([{"data": data, "looked_around": look or []}]), url)


def again(srv, drv, sk, tid: str, k: int, answers=(), replies=None):  # noqa: F811
    open_task(srv, drv, tid, k)
    m = Model(list(answers), replies)
    r = Q.replay(drv, sk, TASKS[tid]["params"][k], m, confirm=lambda s: True)
    return r, m, judges.judge(TASKS[tid], k, srv.snapshot_state(), r.answer)[0]


# ---------------- no browser ----------------
def test_texts_are_swapped_in_one_pass_and_short_ones_only_whole():
    assert Q._swap({"role": "a", "label": "#1 and #2x"}, {"#1 ": "#2x ", "#2x": "#3x"}) == \
        {"role": "a", "label": "#2x and #3x"}
    assert Q._swap(["2", "Cart (2)"], {"2": "3"}) == ["3", "Cart (2)"]
    assert Q.has("2", "2") and not Q.has("2", "Cart (2)") and Q.has("Mouse", "Travel Mouse")


STEPS = [{"action": "click", "target": {"role": "link", "label": "Compact Keyboard"}, "pre": [{"exists": "@target"}],
          "post": [{"text_visible": "Compact Keyboard, 3 left"}], "side_effect": "none"},
         {"action": "click", "target": B("Add"), "pre": [], "post": [{"text_visible": "Cart (2)"}, {"url_contains": "x"}],
          "side_effect": "none"}]
DATA = {"Compact Keyboard": {"why": "", "params": []}, "Cart (2)": {"why": "", "params": []}}


def expand(*run: dict[str, Any], done: bool = False):
    return Q.expand({"run": list(run), "done": done}, STEPS, DATA, BrowserDriver, set())


def test_an_answer_becomes_steps_and_every_old_choice_has_to_be_made_again():
    two = [{"old": "Compact Keyboard", "new": "Mouse"}]
    out = expand({"use": 1, "to": 2, "change": two}, {"use": 1, "change": [{"old": "Compact Keyboard", "new": "Pad"}]})
    assert [s["target"]["label"] for s in out] == ["Mouse", "Add", "Pad"]
    assert out[0]["post"] == [{"text_visible": "Mouse, 3 left"}]
    assert out[1]["post"] == [{"url_contains": "x"}]  # "Cart (2)" was not confirmed for today: the check is dropped
    assert expand({"use": 2, "change": two})[0]["target"] == B("Add")  # a change for another step does nothing
    assert expand({"use": 1, "change": [{"old": "Compact", "new": "Big"}]})[0]["target"]["label"] == "Big Keyboard"
    assert STEPS[1]["post"][0] == {"text_visible": "Cart (2)"}  # the skill itself is untouched
    new = {"step": {"action": "click", "target": B("OK"), "expect": [{"gone": B("OK")}]}}
    assert expand(new, done=True)[0]["pre"] == [{"exists": "@target"}] and expand(done=True) == []
    assert [s["target"]["label"] for s in Q.expand(
        {"picked": two, "run": [{"use": 1}, {"use": 1, "change": [{"old": "Compact Keyboard", "new": "Pad"}]}]},
        STEPS, DATA, BrowserDriver, set())] == ["Mouse", "Pad"]  # picked once for all steps, changed for a repeat
    for bad, why in (([{"use": 1}], "picked from last time's data"), ([{"use": 2, "to": 3}], "no old steps"),
                     ([{"use": 2, "change": [{"old": "Pen", "new": "x"}]}], "not in the old steps"), ([], "nothing to run"),
                     ([{"use": 2, "to": 2}] * 41, "too many"),
                     ([{"step": {"action": "click", "target": B("OK"), "expect": []}}], "expectation")):
        with pytest.raises(PlanError, match=why):
            expand(*bad)


def test_prepare_keeps_real_marks_and_adds_what_code_knows():
    row = "#1031 Ann 2026-12-03 Pending"
    raw = [{"action": "click", "target": B("Ship", within={"role": "row", "label": row}), "post": []},
           {"action": "set_value", "target": T("Note"), "value": "room 4B-12", "post": []},
           {"action": "click", "target": {"role": "link", "label": "TRAVEL"}, "post": [], "pre": []}]
    snap = "row '#1031 Ann 2026-12-03'\nrow '#1032 Bob 2026-12-03'\nin 4B-12 TRAVEL"
    res = {"ok": True, "segments": [{"snapshot": snap + " http://h:1/a", "note": "Ann is oldest"}],
           "trace": [{"raw": s, "step": s, "seg": 0, "post_s": w} for s, w in zip(raw, (0.1, 0.6, 5.0))]}
    params = {"n": "2", "topic": "Travel", "who": "Zed"}
    sk = S.compile_trace(res, "ship {n} for {who}, {topic}", params, start_url="http://h:1/a")
    m = Model([{"data": [mark("2026-12-03", "oldest", "n"), mark("#1031", "oldest", "n", "bogus"), mark("not there"),
                         mark(row),
                         mark("{topic}")], "looked_around": [3, 9]}])
    out = Q.prepare(sk, res, m, "http://h:1/a")
    assert set(out["data"]) == {"#1031", "4B-12", "TRAVEL"} and out["look"] == [3]
    assert out["data"]["#1031"]["params"] == ["n"] and out["data"]["TRAVEL"]["params"] == ["topic"]
    assert out["steps"][0]["target"]["within"] == {"role": "row", "text": "#1031"}  # the date is on two rows
    assert [s["timeout_ms"] for s in out["steps"]] == [2000, 3000, 5000]
    assert out["uncovered"] == ["who"]  # no step and no choice follows it: another value is asked about first
    assert out["pages"] == [Q.page_hash(snap + " http://h:2/a", "http://h:2")]  # another port, same page
    assert "reason given then: Ann is oldest" in m.prompts[0] and "within" in sk["steps"][0]["target"]


def _made(steps: list[dict[str, Any]], answers: list[dict[str, Any]], answer: bool = True, **rec: Any) -> dict[str, Any]:
    res = {"ok": True, "answer": "x", "segments": [{"snapshot": "", "note": ""}],
           "trace": [{"raw": s, "step": s, "seg": 0, **rec} for s in steps]}
    sk = S.compile_trace(res, "the {which} person in {office}", {"which": "oldest", "office": "Rome"}, start_url="",
                         answer=answer)
    return Q.prepare(sk, res, Model(answers))


SEARCH_ROME = {"action": "set_value", "target": T("Search"), "value": "Rome", "post": []}
NONE = {"data": [], "looked_around": []}


def test_which_parameters_only_matter_for_the_answer():
    yes = {"params": [{"param": "which", "why": "compare ages", "same_steps": True}]}
    assert _made([SEARCH_ROME], [NONE, yes])["reads_only"] == ["which"]
    assert _made([SEARCH_ROME], [NONE, {"params": [{**yes["params"][0], "same_steps": False}]}])["reads_only"] == []
    assert _made([SEARCH_ROME], [NONE, {"params": [{**yes["params"][0], "param": "office"}]}])["reads_only"] == []
    assert _made([SEARCH_ROME], [NONE])["reads_only"] == []  # the call failed: ask first, as before
    assert _made([SEARCH_ROME], [NONE], answer=False)["reads_only"] == []  # nobody looks at the last page: not even asked


def test_numbers_in_addresses_and_wrong_guesses_do_not_hold_a_replay_up():
    go = {"action": "click", "target": B("Go"), "post": [{"url_contains": "/elections/2"}, {"url_contains": "/{office}/"},
                                                         {"url_contains": "list"}]}
    sk = _made([SEARCH_ROME, go], [NONE], answer=False)
    assert list(sk["data"]) == ["/elections/2"]
    (a, b) = Q.without_old_data(sk["steps"][1], sk["data"])["post"]
    assert "list" in str(b) and "/elections/2" not in str(a)
    home = {"action": "goto", "value": "http://h/elections/2", "post": [{"url_contains": "/elections/2"}]}
    assert _made([SEARCH_ROME, home], [NONE], answer=False)["data"] == {}  # the step itself goes there: the check is right
    assert _made([SEARCH_ROME], [NONE], answer=False, post_s=5.0)["steps"][0]["timeout_ms"] == 5000
    unmet = _made([SEARCH_ROME], [NONE], answer=False, post_s=5.0, post_unmet=[{"text_visible": "?"}])
    assert unmet["steps"][0]["timeout_ms"] == 2000


def test_a_check_for_a_piece_of_the_old_choice_is_dropped():
    old = [{"action": "click", "target": B("€Euro"), "post": [{"text_visible": "€"}, {"text_visible": "Currency"}]},
           {"action": "click", "target": B("Pay"), "post": [{"text_visible": "€"}]}]
    pick = lambda new: {"picked": [{"old": "€Euro", "new": new}], "run": [{"use": 1, "to": 2}], "done": True}  # noqa: E731
    one, two = Q.expand(pick("£Pound"), old, {"€Euro": {"why": ""}}, BrowserDriver, set())
    assert one["target"]["label"] == "£Pound" and one["post"] == [{"text_visible": "Currency"}] and len(two["post"]) == 1
    assert len(Q.expand(pick("€Euro"), old, {"€Euro": {"why": ""}}, BrowserDriver, set())[0]["post"]) == 2
    new = {"picked": [], "run": [{"step": {"action": "click", "target": B("X"), "expect": [{"text_visible": "y"}]}}], "done": True}
    assert Q.expand(new, old, {}, BrowserDriver, set())[0]["timeout_ms"] == 2000


# ---------------- on the local sites ----------------
L3_DATA = [mark("Re: Project sync", "the email with the room", "sender"),
           mark("Where is the sync?", "newest email", "recipient"), mark("4B-12", "room in the email", "sender")]


def test_L3_same_page_no_question_new_people_one_per_choice_and_changed_data_is_noticed(srv, drv, monkeypatch):  # noqa: F811
    import data

    sk = learn(srv, drv, "L3", L3_RUN, L3_DATA)
    assert sk["uncovered"] == [] and len(sk["pages"]) == 2 and sk["info"] == [0, 1]
    r, m, ok = again(srv, drv, sk, "L3", 0)
    assert ok and r.ok and r.mode == "replayed" and m.calls == 0 and r.takeover == ""
    rest = {"use": 2, "to": 6, "change": [{"old": "Where is the sync?", "new": "Where is the sync?"},
                                          {"old": "4B-12", "new": "7C-03"}]}
    r, m, ok = again(srv, drv, sk, "L3", 1, [
        {"note": "Dana's email", "run": [{"use": 1, "change": [{"old": "Re: Project sync", "new": "Re: Project sync"}]}],
         "done": False},
        {"note": "room 7C-03", "run": [rest], "done": True}])
    assert ok and r.ok and r.mode == "asked" and m.calls == 2 and r.takeover == "step 1: choice", m.log
    assert "Hi Erin" in m.prompts[0] and "note: Dana's email" in m.prompts[1]
    # same people, same inbox, but the email now says another room
    monkeypatch.setitem(data.MAIL_SEEDS, "moved", {"room": "9Z-99", "people": {"sender": "Bob", "recipient": "Alice"}})
    srv.reset({"mail": "moved"})
    drv.act({"action": "goto", "value": srv.url("mail/index.html")})
    rest["change"][1]["new"] = "9Z-99"
    rest.update(use=3)
    m = Model([{"note": "", "run": [rest], "done": True}])
    r = Q.replay(drv, sk, TASKS["L3"]["params"][0], m, confirm=lambda s: True)
    assert r.ok and r.replayed == 2 and m.calls == 1 and "step 3: choice" in r.takeover
    assert m.prompts[0].count("A page passed this time") == 1 and "9Z-99" in m.prompts[0]
    assert srv.snapshot_state()["mail"]["sent"][0]["body"].endswith("9Z-99.")


def ship(oid: int) -> list[dict[str, Any]]:
    return [{"action": "click", "target": B("Mark shipped", within={"role": "row", "text": f"#{oid}"}),
             "expect": [{"exists": {"role": "dialog", "label": "Confirm shipment"}}]},
            {"action": "click", "target": B("Confirm"), "expect": [{"text_visible": f"Order #{oid} marked"}]}]


def test_L4_a_step_repeated_more_often_and_two_failures_hand_over(srv, drv):  # noqa: F811
    from data import oldest_pending

    first = [{"action": "set_value", "target": C("Status"), "value": "Pending"},
             {"action": "set_value", "target": C("Sort"), "value": "Oldest first"}]
    a, b = oldest_pending(2)
    sk = learn(srv, drv, "L4", [{"steps": first, "done": False}, {"steps": ship(a) + ship(b), "done": True}],
               [mark(f"#{a}", "oldest", "n"), mark(f"#{b}", "second oldest", "n")])
    three = [{"use": 3, "to": 4, "change": [{"old": f"#{a}", "new": f"#{o}"}]} for o in oldest_pending(3)]
    r, m, ok = again(srv, drv, sk, "L4", 1, [{"note": "", "run": three, "done": True}])
    assert ok and r.mode == "asked" and m.calls == 1 and r.replayed == 2
    assert [x["step"]["target"]["label"] for x in r.trace[2:]] == ["Mark shipped", "Confirm"] * 3
    # an order that is not in the list, twice: the planner does the rest
    gone = {"note": "", "run": [{"use": 3, "to": 4, "change": [{"old": f"#{a}", "new": "#1"}]}], "done": True}
    sk["steps"] = [{**s, "timeout_ms": 300} for s in sk["steps"]]
    plan = {"steps": [x for o in oldest_pending(3) for x in ship(o)], "done": True}
    r, m, ok = again(srv, drv, sk, "L4", 1, [gone, gone], [plan])
    assert ok and r.mode == "takeover" and m.calls == 3 and r.escalations == 2
    assert "A step failed" in m.prompts[1] and "A step failed" in m.seen[0]["failure"]
    # no step follows n: the model sees the old steps and the new value before anything runs
    sk["uncovered"] = ["n"]
    r, m, ok = again(srv, drv, sk, "L4", 1, [{"note": "", "run": [{"use": 1, "to": 2}, *three], "done": True}])
    assert ok and r.mode == "asked" and m.calls == 1 and r.replayed == 0 and "n ('2' last time, '3' now)" in m.prompts[0]
    # ... unless it only matters for the answer: the steps run, and whoever answers is told about the new value
    sk.update(answer=True, reads_only=["n"], data={})
    r, m, ok = again(srv, drv, sk, "L4", 1, [], [{"steps": [], "done": True, "answer": "two"}])
    assert r.mode == "replayed" and m.calls == 1 and "do not depend on n ('2' last time, '3' now)" in m.seen[0]["failure"]
    for change in ({"answer": False}, {"steps": [*sk["steps"][:-1], {**sk["steps"][-1], "side_effect": "irreversible"}]}):
        r, m, _ = again(srv, drv, {**sk, **change}, "L4", 1, [{"note": "", "run": [], "done": True, "answer": "-"}])
        assert r.replayed == 0 and m.calls == 1 and "Nothing has run yet" in m.prompts[0]
    sk.update(answer=False)
    sk["uncovered"] = []
    r, m, ok = again(srv, drv, sk, "L4", 0, [])  # the same value: as always
    assert r.mode != "planned" and m.prompts == []


def test_L5_no_choices_runs_locally_a_refused_value_is_asked_about(srv, drv):  # noqa: F811
    sk = learn(srv, drv, "L5", L5_RUN, [])
    fix = {"note": "digits and dashes", "done": True,
           "run": [{"use": 7, "change": [{"old": "(555) 304-9921", "new": "555-304-9921"}]}, {"use": 8}]}
    r, m, ok = again(srv, drv, sk, "L5", 1, [fix])
    assert ok and r.mode == "asked" and m.calls == 1 and r.replayed == 7 and "post failed" in r.takeover
    # an invalid answer gets one correction, then the planner takes over
    r, m, ok = again(srv, drv, sk, "L5", 1, [{"note": "", "run": [{"use": 99}], "done": True}, fix])
    assert ok and m.calls == 2 and "That answer is invalid" in m.prompts[1]


def test_a_last_step_without_a_check_is_looked_at_once(srv, drv):  # noqa: F811
    sk = learn(srv, drv, "L5", L5_RUN, [mark("Booking confirmed")])
    sk["steps"][-1]["post"] = []
    r, m, ok = again(srv, drv, sk, "L5", 0, [], [{"steps": [], "done": True}])
    assert ok and r.ok and r.mode == "replayed" and r.takeover == "end check" and m.calls == 1
