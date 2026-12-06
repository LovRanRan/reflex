"""B2 arm (docs/BENCH_WEB.md §2): browser-use 1.0, run in its own venv so its dependencies never touch ours.

  .venv-bu\\Scripts\\python -I benchmarks\\web\\arm_browser_use.py --task "..." --url URL --out result.json

Settings: browser-use defaults except what keeps the run local and comparable -
  local Chromium (Playwright's build: chrome-headless-shell, the binary the other arms run) instead of the default Browser Use cloud browser;
  telemetry and update checks off (nothing about the run leaves the machine but the model calls);
  judge=False (its extra after-run model call is an evaluation aid, not part of doing the task);
  highlight_actions=False (visual aid only). Same model as the other arms (ChatAnthropic, Sonnet 5.5).
browser-use 1.0 has no start-page option, so the task says where to start (costs it about one action).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import time
from pathlib import Path

os.environ["ANONYMIZED_TELEMETRY"] = "false"
os.environ["BROWSER_USE_NO_UPDATE_CHECK"] = "1"


def chromium_path(headless: bool = True) -> str | None:
    """The binary Playwright itself launches for the other arms: chrome-headless-shell when headless (the full
    chrome.exe of Playwright's build is only for headed runs; on some Windows builds it does not even start,
    WinError 14001)."""
    pat = (r"%LOCALAPPDATA%\ms-playwright\chromium_headless_shell-*\chrome-headless-shell-win64\chrome-headless-shell.exe"
           if headless else r"%LOCALAPPDATA%\ms-playwright\chromium-*\chrome-win64\chrome.exe")
    hits = sorted(glob.glob(os.path.expandvars(pat)))
    return hits[-1] if hits else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--max-steps", type=int, default=30)
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--reasoning", choices=["low", "medium", "high"], help="browser-use's default: medium")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    from browser_use import Agent
    from browser_use.browser.browser import Browser
    from browser_use.llm import ChatAnthropic

    out: dict = {"status": "error", "answer": None, "model_calls": 0, "cost_usd": None, "actions": None}
    t0 = time.perf_counter()
    try:
        browser = Browser("chromium", headless=not a.headed, executable_path=chromium_path(not a.headed))
        agent = Agent(f"Start page: {a.url}\n\n{a.task}", ChatAnthropic(a.model), browser=browser,
                      judge=False, highlight_actions=False, **({"reasoning": a.reasoning} if a.reasoning else {}))
        r = agent.run_sync(max_steps=a.max_steps, timeout=a.timeout)
        status = r.status
        if status == "completed":
            status = "failed" if r.success is False else "done"
        out.update(status=status, answer=r.text, model_calls=r.steps, cost_usd=r.cost_usd,
                   usage=dict(r.usage), bu_duration_s=r.duration_s, error=r.error or "")
    except Exception as e:  # noqa: BLE001 - recorded as a failed run
        out["error"] = f"{type(e).__name__}: {e}"
    out["elapsed_s"] = round(time.perf_counter() - t0, 3)
    Path(a.out).write_text(json.dumps(out, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
