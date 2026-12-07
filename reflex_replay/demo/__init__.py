"""reflex-demo: the same order placed twice in a small shop that runs on this computer.

With an API key Claude does it the first time, Reflex saves a skill and replays it, then once more for another product.
Without a key it replays the skill in order.json, which was learned the same way (reflex-demo --save order.json).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .. import sdk

HERE = Path(__file__).parent
TASK = ("Search the shop for {item}, put the cheapest one in the cart, choose gift wrap, apply the coupon {coupon} and place "
        "the order.")
PARAMS = {"item": "mouse", "coupon": "SAVE10"}


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a: object) -> None:
        pass


@contextmanager
def shop() -> Iterator[str]:
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(HERE / "shop")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    finally:
        srv.shutdown()
        srv.server_close()


def _calls(n: int) -> str:
    return "no model calls" if not n else f"{n} model call{'s' if n > 1 else ''}"


def demo(show: bool = True, save: Path | None = None) -> bool:
    key = sdk.has_api_key()
    ok = True
    with shop() as url, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["REFLEX_HOME"] = tmp  # leave the user's own skills and runs alone
        print(f"Task: {TASK.format(**PARAMS)}\n(The shop only exists on this computer.)\n")
        skill = Path(tmp) / "skills" / "demo_order.v1.json"
        if key:
            r = sdk.learn("demo_order", TASK, PARAMS, url=url, confirm="auto", show=show, log=lambda m: None)
            first = {"seconds": r.runs[0]["elapsed_s"], "calls": r.runs[0]["model_calls"]}
            print(f"First time, Claude works it out:   {first['seconds']:5.1f} s, {_calls(first['calls'])} (${r.cost_usd:.2f})")
            if save:
                save.write_text(json.dumps({**json.loads(skill.read_text(encoding="utf-8")), "first": first}, indent=1),
                                encoding="utf-8")
        else:
            d = json.loads((HERE / "order.json").read_text(encoding="utf-8"))
            skill.parent.mkdir(parents=True)
            skill.write_text(json.dumps({**d, "url": url}), encoding="utf-8")
            print(f"First time, Claude worked it out:  {d['first']['seconds']:5.1f} s, {_calls(d['first']['calls'])} "
                  "(recorded earlier: no API key here)")
        for what, params in [("Second time, Reflex replays it:", PARAMS)] + (
                [("Another product (keyboard):", {**PARAMS, "item": "keyboard"})] if key else []):
            g = sdk.run("demo_order", params, fallback=key, confirm="auto", show=show)
            ok &= g.ok
            print(f"{what:34} {g.elapsed_s:5.1f} s, {_calls(g.model_calls)}, browser start included"
                  if g.ok else f"{what} failed: {g.error}")
    print("\nNext: " + ("teach it something of your own" if key else "set ANTHROPIC_API_KEY and run this again")
          + ", see https://github.com/LovRanRan/reflex#try-it-windows-11")
    return ok


def main() -> None:
    from ..mcp_server import load_user_env

    ap = argparse.ArgumentParser(prog="reflex-demo", description="The same order placed twice: by Claude, then by Reflex.")
    ap.add_argument("--headless", action="store_true", help="do not show the browser")
    ap.add_argument("--no-key", action="store_true", help="as if there were no API key: costs nothing")
    ap.add_argument("--save", type=Path, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.no_key:
        for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            os.environ.pop(k, None)
    else:
        load_user_env()
    try:
        raise SystemExit(0 if demo(not a.headless, a.save) else 1)
    except (RuntimeError, sdk.LearnError) as e:
        raise SystemExit(f"reflex-demo: {e}") from e
