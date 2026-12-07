"""Live check of browser skills through a real MCP client (stdio), as Claude would call them (DESIGN_PREDICTIVE §10).

  python scripts\check_mcp_web.py        about $0.15, headless: no window opens, the desktop is not touched

1. learn on books.toscrape.com (Travel), list, replay with another category (Poetry), two replays at once
2. the local test shop: learning an order stops and asks; nothing is ordered before the yes
Skills and runs go to a temporary REFLEX_HOME.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "benchmarks" / "web")]

from server import SiteServer  # noqa: E402

from reflex_replay.mcp_server import load_user_env  # noqa: E402

BOOKS = "Find the cheapest book in the {category} category and report its title and price."
ORDER = ("In the Mini Shop, find the cheapest {category} product that is in stock, add {qty} of it to the cart, and check "
         "out with standard shipping under the name {name}.")


async def main() -> int:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    load_user_env()
    failed = 0

    def check(what: str, ok: bool, more: object = "") -> None:
        nonlocal failed
        failed += not ok
        print("OK  " if ok else "FAIL", what, more, flush=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home, SiteServer() as srv:
        orders = lambda: srv.snapshot_state()["shop"]["orders"]  # noqa: E731
        env = {**os.environ, "REFLEX_HOME": home, "PYTHONPATH": str(ROOT)}
        params = StdioServerParameters(command=sys.executable, args=["-m", "reflex_replay.mcp_server"], env=env)
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()

            async def call(tool: str, **args: object) -> object:
                t0 = time.perf_counter()
                res = await s.call_tool(tool, args)
                out = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
                out = out.get("result", out) if out else json.loads(res.content[0].text)
                while isinstance(out, dict) and out.get("status") == "running":
                    print("     ... job", out["job_id"], flush=True)
                    await asyncio.sleep(5)
                    job = json.loads((await s.call_tool("get_job", {"job_id": out["job_id"]})).content[0].text)
                    out = out if job["status"] == "running" else job["result"] or {"ok": False, "error": job["error"]}
                if isinstance(out, dict):
                    out["_s"] = round(time.perf_counter() - t0, 1)
                return out

            x = await call("learn_skill", skill_id="cheapest_book", task=BOOKS, params={"category": "Travel"},
                           url="https://books.toscrape.com")
            check("learn", x.get("ok") and "23.21" in (x["answer"] or ""), x)
            x = await call("list_skills")
            check("list", [k["kind"] for k in x] == ["browser"], x)
            x = await call("run_skill", skill_id="cheapest_book", params={"category": "Poetry"})
            check("run, other category", x.get("ok") and x["model_calls"] <= 3, x)
            two = await asyncio.gather(*(call("run_skill", skill_id="cheapest_book", params={"category": c})
                                         for c in ("Travel", "Mystery")))
            check("two at once", all(y.get("ok") for y in two) and "23.21" in two[0]["answer"],
                  [(y.get("answer"), y["_s"]) for y in two])

            shop = {"skill_id": "order", "task": ORDER, "url": srv.url("shop/index.html"),
                    "params": {"category": "Keyboards", "qty": "2", "name": "Sam Lee"}}
            x = await call("learn_skill", **shop)
            check("learning an order stops and asks", x.get("needs_confirmation") and not orders(), x)
            x = await call("learn_skill", **shop, allow_irreversible=True)
            check("learned after the yes", x.get("ok") and len(orders()) == 1 and x["needs_ok"], x)
            new = {"category": "Mice", "qty": "1", "name": "Ana Ortiz"}
            x = await call("run_skill", skill_id="order", params=new)
            check("replaying it asks first", x.get("needs_confirmation") and len(orders()) == 1, x)
            x = await call("run_skill", skill_id="order", params=new, allow_irreversible=True)
            check("replayed after the yes", x.get("ok") and len(orders()) == 2, (x, orders()[-1]))
    print("all passed" if not failed else f"{failed} failed")
    return int(bool(failed))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(asyncio.run(main()))
