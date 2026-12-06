"""Benchmark runner and arms (scripts/bench_web.py, benchmarks/web/arms.py) without the API: a fake Anthropic
client answers R / M / B1 / B0 through the real runner, real sites and headless Chromium; B2's result parsing
with a stubbed subprocess; the report from the rows."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "benchmarks" / "web"))

import arms as A  # noqa: E402
import bench_web  # noqa: E402
import judges  # noqa: E402
import report_web  # noqa: E402

TASKS = {t["id"]: t for t in judges.load_tasks()}


def _usage(n_in=1000, n_out=100):
    return NS(input_tokens=n_in, output_tokens=n_out, cache_creation_input_tokens=0, cache_read_input_tokens=0,
              model_dump=lambda: {"input_tokens": n_in, "output_tokens": n_out})


class FakeClient:
    """Replies by arm, told apart by the system prompt the planner sends."""

    def __init__(self, replies: dict[str, list[Any]]) -> None:
        self.replies = {k: list(v) for k, v in replies.items()}
        self.messages = self
        self.seen: list[str] = []

    def create(self, **kw: Any):
        system = kw.get("system", "")
        arm = ("B0" if kw.get("tools") else "B1" if "NEXT SINGLE ACTION" in system
               else "M" if "only checks that each target" in system else "R")
        self.seen.append(arm)
        r = self.replies[arm].pop(0)
        if arm == "B0":
            return NS(content=r, usage=_usage(), stop_reason="end_turn")
        return NS(content=[NS(type="text", text=json.dumps(r))], usage=_usage())


def l4_steps(expect: bool) -> list[dict[str, Any]]:
    steps = [{"action": "set_value", "target": {"role": "combobox", "label": "Status"}, "value": "Pending"},
             {"action": "set_value", "target": {"role": "combobox", "label": "Sort"}, "value": "Oldest first"}]
    for oid in (1031, 1003):
        steps += [{"action": "click", "target": {"role": "button", "label": "Mark shipped",
                                                 "within": {"role": "row", "text": f"#{oid}"}},
                   "expect": [{"exists": {"role": "dialog", "label": "Confirm shipment"}}]},
                  {"action": "click", "target": {"role": "button", "label": "Confirm"},
                   "expect": [{"text_visible": f"Order #{oid} marked as shipped"}]}]
    if not expect:
        steps = [{k: v for k, v in s.items() if k != "expect"} for s in steps]
    return steps


@pytest.fixture
def need_browser():
    pytest.importorskip("playwright.sync_api")


def test_schedule_interleaves_arms():
    plan = bench_web.schedule(["B0", "B1", "R"], [TASKS["L1"], TASKS["L2"]], runs=2)
    assert len(plan) == 12
    firsts = [plan[i][2] for i in range(0, 12, 3)]
    assert firsts == ["B0", "B1", "B1", "R"]  # rotated by run + task
    for i in range(0, 12, 3):
        assert sorted(a for _, _, a in plan[i:i + 3]) == ["B0", "B1", "R"]


def test_runner_R_M_B1_on_L4_then_report_and_resume(tmp_path, need_browser):
    done = {"steps": [], "done": True}
    client = FakeClient({
        "R": [{"steps": l4_steps(True), "done": True}],
        "M": [{"steps": l4_steps(False), "done": True}, done],  # done with unchecked steps -> one more call
        "B1": [{"steps": [s]} for s in l4_steps(False)] + [done],
    })
    logs: list[str] = []
    rows = bench_web.run_bench(["B1", "M", "R"], [TASKS["L4"]], 1, tmp_path, client, log=logs.append)
    by = {r["arm"]: r for r in rows}
    assert all(r["ok"] for r in rows), [r["detail"] for r in rows]
    assert (by["R"]["model_calls"], by["M"]["model_calls"], by["B1"]["model_calls"]) == (1, 2, 7)
    assert by["R"]["actions"] == 6 and by["R"]["extra"]["steps_per_segment"] == [6]
    assert (tmp_path / "R" / "L4_k0_r0" / "predict.json").exists() and len(logs) == 3

    text = report_web.report(tmp_path)
    assert "| calls R/B1 | 0.14 | ≤ 0.50 | ✅ |" in text and "B1 → M (multi-step plans)" in text
    assert "| L4 | 1/1 | 1/1 | 1/1 |" in text
    assert bench_web.run_bench(["B1", "M", "R"], [TASKS["L4"]], 1, tmp_path, FakeClient({}), log=logs.append) == []


def test_b0_screenshot_loop_on_the_same_browser(tmp_path, need_browser):
    client = FakeClient({"B0": [
        [{"type": "tool_use", "id": "t1", "name": "screenshot", "input": {}}],
        [{"type": "text", "text": "DONE: Hello World!"}],
    ]})
    with __import__("server").SiteServer() as srv:
        res = A.run_arm("B0", "say hi", srv.url("shop/index.html"), tmp_path, client=client)
    assert (res.status, res.answer, res.model_calls, res.actions) == ("done", "DONE: Hello World!", 2, 1)
    assert judges.judge(TASKS["P1"], 0, None, res.answer)[0]
    trace = (tmp_path / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(trace[0])["actions"][0]["status"] == "ok"


def test_page_computer_clicks_types_and_tabs(need_browser):
    from reflex_replay.drivers.browser import BrowserDriver
    from server import SiteServer

    with SiteServer() as srv:
        srv.reset({"shop": "coupon_a"})
        d = BrowserDriver(url=srv.url("shop/cart.html"))
        try:
            pc = A.PageComputer(d, settle_s=0)
            shot = pc.execute("screenshot", {})[0]
            assert shot["type"] == "image" and shot["source"]["media_type"] == "image/png"
            box = d.page.get_by_role("textbox", name="Coupon code").bounding_box()
            pc.execute("left_click", {"coordinate": [box["x"] + 5, box["y"] + 5]})
            pc.execute("type", {"text": "winter15"})
            pc.execute("key", {"text": "ctrl+a"})
            pc.execute("type", {"text": "WINTER15"})
            assert d.page.get_by_role("textbox", name="Coupon code").input_value() == "WINTER15"
            help_link = d.page.get_by_role("link", name="Help").bounding_box()
            pc.execute("left_click", {"coordinate": [help_link["x"] + 3, help_link["y"] + 3]})
            d.page.wait_for_timeout(300)
            assert pc.page.url.endswith("help.html")       # followed the new tab
            pc.execute("key", {"text": "ctrl+w"})          # closes it, back on the cart
            assert pc.page.url.endswith("cart.html")
            pc.execute("scroll", {"coordinate": [600, 400], "scroll_direction": "down", "scroll_amount": 2})
            assert pc.execute("cursor_position", {})[0]["text"] == "X=600, Y=400"
            with pytest.raises(ValueError):
                pc.execute("teleport", {})
        finally:
            d.close()


def test_pw_combo_and_bu_cost():
    assert A.pw_combo("ctrl+shift+a") == "Control+Shift+a"
    assert A.pw_combo("Return") == "Enter" and A.pw_combo("f5") == "F5" and A.pw_combo("page_down") == "PageDown"
    # input counts cached tokens: 1000 in (300 cached read, 100 written) -> 600 fresh
    want = (600 * 2 + 300 * 0.1 + 100 * 2.5 + 50 * 10) / 1e6
    assert A.bu_cost(A.SONNET, {"input": 1000, "output": 50, "cache_read": 300, "cache_write": 100}) == pytest.approx(want)


def test_b2_result_parsing(tmp_path, monkeypatch):
    def fake_run(cmd, **kw):
        assert cmd[1] == "-I" and "--url" in cmd and kw["cwd"] == tmp_path.resolve() and kw["check"] is False
        out = Path(cmd[cmd.index("--out") + 1])
        assert out.is_absolute() and Path(cmd[2]).is_absolute()  # the subprocess runs in run_dir
        out.write_text(json.dumps({"status": "done", "answer": "Hello World!", "model_calls": 4, "cost_usd": None,
                                   "usage": {"input": 2000, "output": 100, "cache_read": 0, "cache_write": 0}}))
        return subprocess.CompletedProcess(cmd, 0, "log", "")

    monkeypatch.setattr(A.subprocess, "run", fake_run)
    res = A.run_arm("B2", "t", "https://x", tmp_path)
    assert (res.status, res.answer, res.model_calls) == ("done", "Hello World!", 4)
    assert res.cost_usd == pytest.approx((2000 * 2 + 100 * 10) / 1e6) and res.extra["usage"]["input"] == 2000
    assert (tmp_path / "browser_use.log").exists()


def test_api_failure_is_discarded_and_run_again(tmp_path, monkeypatch):
    calls: list[str] = []

    def fake_arm(arm, task, start, rd, **kw):
        calls.append(start)
        rd.mkdir(parents=True, exist_ok=True)
        if len(calls) == 1:
            return A.ArmResult(arm, status="error", cost_usd=0.01, elapsed_s=18.0,
                               error="InternalServerError: Error code: 500 - api_error")
        return A.ArmResult(arm, status="done", answer="Hello World!", model_calls=2, cost_usd=0.02)

    monkeypatch.setattr(A, "run_arm", fake_arm)
    logs: list[str] = []
    rows = bench_web.run_bench(["R"], [TASKS["P1"]], 1, tmp_path, None, log=logs.append, retry_wait_s=0)
    assert len(calls) == 2 and rows[0]["ok"] and rows[0]["model_calls"] == 2
    assert rows[0]["api_discarded"] == [{"error": "InternalServerError: Error code: 500 - api_error",
                                         "cost_usd": 0.01, "elapsed_s": 18.0}]
    assert (tmp_path / "R" / "P1_k0_r0_apifail0").is_dir() and "discarded" in logs[0]
    # an arm's own error is a failed run, not retried
    calls.clear()
    monkeypatch.setattr(A, "run_arm", lambda arm, *a, **kw: calls.append(1) or A.ArmResult(arm, status="error", error="DriverError: x"))
    assert not bench_web.run_bench(["M"], [TASKS["P1"]], 1, tmp_path, None, log=logs.append, retry_wait_s=0)[0]["ok"]
    assert len(calls) == 1


def test_planner_no_expect_prompts_and_done_rule():
    from reflex_replay.drivers.browser import BrowserDriver
    from reflex_replay.predict.plan import validate
    from reflex_replay.predict.planner import system_prompt

    assert "NEXT SINGLE ACTION" in system_prompt(BrowserDriver, 1, False)
    assert "url_contains" not in system_prompt(BrowserDriver, 8, False) and "at most 8" in system_prompt(BrowserDriver, 8, False)
    seg = validate({"steps": [{"action": "click", "target": {"role": "button", "label": "Go"},
                               "expect": [{"url_contains": "x"}]}] * 3, "done": True}, BrowserDriver,
                   max_steps=1, expectations=False)
    assert len(seg.steps) == 1 and seg.steps[0]["post"] == [] and not seg.done
    assert seg.steps[0]["pre"] == [{"exists": "@target"}]


def test_rejudge_answer_runs(tmp_path):
    import rejudge_web

    ans = 'The Active view shows "buy milk" and "pay rent". "call mom" is completed and hidden.'
    rows = [{"arm": "R", "task": "P3", "run": 0, "k": 0, "status": "done", "ok": False, "detail": "old", "answer": ans},
            {"arm": "B1", "task": "P3", "run": 0, "k": 0, "status": "done", "ok": True, "detail": "d",
             "answer": "Active: buy milk, pay rent"},
            {"arm": "R", "task": "L4", "run": 0, "k": 0, "status": "done", "ok": False, "detail": "shipped 3"}]
    (tmp_path / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    changed = rejudge_web.rejudge(tmp_path)
    assert [(r["arm"], r["ok"], r["ok_v0"], r["detail_v0"]) for r in changed] == [("R", True, False, "old")]
    new = report_web.load(tmp_path)
    assert [r["ok"] for r in new] == [True, True, False] and "ok_v0" not in new[1]
    assert len(report_web.load(tmp_path)) == 3 and (tmp_path / "results_v0.jsonl").exists()
    assert rejudge_web.rejudge(tmp_path) == []  # idempotent; results_v0 keeps the first version
    assert json.loads((tmp_path / "results_v0.jsonl").read_text().splitlines()[0])["ok"] is False
