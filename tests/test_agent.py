"""Agent loop tests with a fake model client and fake computer (no network, no desktop)."""

from __future__ import annotations

import json
from types import SimpleNamespace

from reflex_replay.agent import HALT_TEXT, run_task


def _usage(i=100, o=20):
    return SimpleNamespace(input_tokens=i, output_tokens=o,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)


def _tool(id_, name, inp=None):
    return {"type": "tool_use", "id": id_, "name": name, "input": inp or {}, "toolset_name": "computer"}


class FakeClient:
    def __init__(self, responses):
        self._r = list(responses)
        self.requests = []
        self.messages = self

    def create(self, **kw):
        self.requests.append(json.loads(json.dumps(kw)))  # snapshot
        content, stop = self._r.pop(0)
        return SimpleNamespace(content=content, usage=_usage(), stop_reason=stop)


class FakeComputer:
    def __init__(self, fail_on=None):
        self.calls, self.fail_on = [], fail_on

    def execute(self, name, args):
        self.calls.append(name)
        if name == self.fail_on:
            raise RuntimeError("boom")
        return [{"type": "text", "text": "OK"}]


def test_done_after_one_batch(tmp_path):
    client = FakeClient([
        ([_tool("a", "left_click", {"coordinate": [10, 10]}), _tool("b", "screenshot")], "tool_use"),
        ([{"type": "text", "text": "DONE: clicked"}], "end_turn"),
    ])
    comp = FakeComputer()
    s = run_task("t", comp, client, model="claude-haiku-5-5", run_dir=tmp_path)
    assert s.status == "done" and s.model_calls == 2 and s.actions == 2
    assert comp.calls == ["left_click", "screenshot"]
    # second request carries one tool_result per tool_use, echoing toolset_name
    results = client.requests[1]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["a", "b"]
    assert all(r["toolset_name"] == "computer" for r in results)
    # exactly one rolling cache breakpoint
    n_cc = sum(1 for m in client.requests[1]["messages"] if isinstance(m["content"], list)
               for b in m["content"] if "cache_control" in b)
    assert n_cc == 1
    assert (tmp_path / "summary.json").exists() and (tmp_path / "trace.jsonl").exists()
    assert s.cost_usd > 0


def test_batch_stops_at_first_failure(tmp_path):
    client = FakeClient([
        ([_tool("a", "type", {"text": "x"}), _tool("b", "key", {"text": "enter"}),
          _tool("c", "screenshot")], "tool_use"),
        ([{"type": "text", "text": "FAILED: could not"}], "end_turn"),
    ])
    comp = FakeComputer(fail_on="key")
    s = run_task("t", comp, client, model="claude-haiku-5-5", run_dir=tmp_path)
    assert comp.calls == ["type", "key"]  # screenshot never executed
    results = client.requests[1]["messages"][-1]["content"]
    assert results[1]["is_error"] and results[2]["is_error"]
    assert results[2]["content"][0]["text"] == HALT_TEXT
    assert s.status == "failed" and s.action_errors == 1


def test_max_turns(tmp_path):
    client = FakeClient([([_tool(str(i), "screenshot")], "tool_use") for i in range(5)])
    s = run_task("t", FakeComputer(), client, model="claude-haiku-5-5", max_turns=3, run_dir=tmp_path)
    assert s.status == "max_turns" and s.model_calls == 3
