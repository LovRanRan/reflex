"""Minimal computer-use agent loop (cold-start baseline) with per-turn tracing.

Trace (runs/<id>/trace.jsonl) records, per turn: model latency, tokens, cost, actions and
their execution time. summary.json holds totals. These are the "cold" numbers that Reflex's
warm replay will be compared against.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .computer import Computer
from .pricing import cost_usd

TOOLS = [{"type": "computer_toolset_20260801"}]
HALT_TEXT = "Not executed: an earlier computer action in this turn failed."

SYSTEM = (
    "You operate a Windows 11 desktop. Complete the user's task efficiently: batch several "
    "actions per turn when the next screen state is predictable, and end each batch with a "
    "screenshot. Prefer keyboard shortcuts when reliable. When the task is done, reply with "
    "a short final message starting with 'DONE:' and do not call tools. If the task is "
    "impossible, reply starting with 'FAILED:'."
)


@dataclass
class RunSummary:
    task: str
    model: str
    status: str = "running"  # done | failed | max_turns | budget | error
    turns: int = 0
    model_calls: int = 0
    actions: int = 0
    action_errors: int = 0
    elapsed_s: float = 0.0
    model_time_s: float = 0.0
    action_time_s: float = 0.0
    usage: dict[str, int] = field(default_factory=lambda: {
        "input_tokens": 0, "output_tokens": 0,
        "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
    })
    cost_usd: float = 0.0
    final_text: str = ""


def _as_dict(block: Any) -> dict[str, Any]:
    return block if isinstance(block, dict) else block.model_dump(exclude_none=True)


def _set_cache_breakpoint(messages: list[dict[str, Any]]) -> None:
    """Keep exactly one rolling cache breakpoint on the last block of the last message."""
    for m in messages:
        if isinstance(m["content"], list):
            for b in m["content"]:
                b.pop("cache_control", None)
    last = messages[-1]["content"]
    if isinstance(last, list) and last:
        last[-1]["cache_control"] = {"type": "ephemeral"}


def run_task(
    task: str,
    computer: Computer,
    client: Any,
    model: str = "claude-sonnet-5-5",
    max_turns: int = 25,
    max_cost_usd: float = 1.0,
    run_dir: Path | None = None,
    system: str = SYSTEM,
    max_seconds: float | None = None,
    effort: str | None = None,
) -> RunSummary:
    """effort: output_config.effort, None = the API's default.
    system / max_seconds: the browser benchmark's B0 arm (BENCH_WEB §2) uses its own prompt and a time cap."""
    s = RunSummary(task=task, model=model)
    run_dir = run_dir or Path("runs") / time.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    trace = (run_dir / "trace.jsonl").open("w", encoding="utf-8")

    messages: list[dict[str, Any]] = [{"role": "user", "content": [{"type": "text", "text": task}]}]
    t_start = time.perf_counter()
    try:
        while True:
            if s.turns >= max_turns:
                s.status = "max_turns"; break
            if s.cost_usd >= max_cost_usd:
                s.status = "budget"; break
            if max_seconds is not None and time.perf_counter() - t_start >= max_seconds:
                s.status = "timeout"; break
            s.turns += 1
            _set_cache_breakpoint(messages)

            t0 = time.perf_counter()
            resp = client.messages.create(
                model=model, max_tokens=2048, system=system, tools=TOOLS, messages=messages,
                **({"output_config": {"effort": effort}} if effort else {}),
            )
            dt_model = time.perf_counter() - t0
            s.model_calls += 1
            s.model_time_s += dt_model
            u = {k: int(getattr(resp.usage, k, 0) or 0) for k in s.usage}
            for k, v in u.items():
                s.usage[k] += v
            turn_cost = cost_usd(model, u)
            s.cost_usd += turn_cost

            content = [_as_dict(b) for b in resp.content]
            messages.append({"role": "assistant", "content": content})
            calls = [b for b in content if b.get("type") == "tool_use"]

            results, acts, failed = [], [], False
            for b in calls:
                name, args = b["name"], b.get("input", {})
                res: dict[str, Any] = {
                    "type": "tool_result", "tool_use_id": b["id"],
                    "toolset_name": b.get("toolset_name", "computer"),
                }
                if failed:
                    res.update(is_error=True, content=[{"type": "text", "text": HALT_TEXT}])
                    acts.append({"name": name, "status": "skipped"})
                else:
                    ta = time.perf_counter()
                    try:
                        res["content"] = computer.execute(name, args)
                        status = "ok"
                    except Exception as e:  # stop the batch at the first failure
                        if "FailSafe" in type(e).__name__:
                            raise  # mouse in the corner = the user wants to stop, not an error for the model
                        failed = True
                        s.action_errors += 1
                        res.update(is_error=True, content=[{"type": "text", "text": f"Error: {e}"}])
                        status = f"error: {e}"
                    dta = time.perf_counter() - ta
                    s.action_time_s += dta
                    s.actions += 1
                    acts.append({"name": name, "args": args, "status": status, "ms": round(dta * 1000)})
                results.append(res)

            text = " ".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
            trace.write(json.dumps({
                "turn": s.turns, "model_s": round(dt_model, 3), "usage": u,
                "cost_usd": round(turn_cost, 5), "stop_reason": resp.stop_reason,
                "text": text, "actions": acts,
            }, ensure_ascii=False) + "\n")
            trace.flush()
            print(f"  turn {s.turns}: model {dt_model:.1f}s, {len(calls)} actions, "
                  f"${s.cost_usd:.3f} total{' | ' + text[:80] if text else ''}")

            if not calls:
                s.final_text = text
                s.status = "done" if text.upper().startswith("DONE") else (
                    "failed" if text.upper().startswith("FAILED") else "done")
                break
            messages.append({"role": "user", "content": results})
    except KeyboardInterrupt:
        s.status = "error"; s.final_text = "Interrupted by user"
    except Exception as e:
        s.status = "error"; s.final_text = f"{type(e).__name__}: {e}"
        if "FailSafe" in type(e).__name__:
            s.final_text = "Aborted: mouse moved to screen corner (pyautogui failsafe)"
    finally:
        s.elapsed_s = time.perf_counter() - t_start
        trace.close()
        (run_dir / "summary.json").write_text(json.dumps(asdict(s), indent=2, ensure_ascii=False),
                                              encoding="utf-8")
    return s
