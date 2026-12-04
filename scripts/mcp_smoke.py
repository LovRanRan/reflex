"""User version ② smoke test: talk to `reflex-mcp` over stdio like Claude Code would (D82-D84).

  python scripts\\mcp_smoke.py
Lists the tools, calls list_skills, then run_skill on T4 (Notepad find & replace, real replay,
fallback off) and checks the file. Close Notepad first; hands off for ~10 s.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters, stdio_client  # noqa: E402

from reflex_replay import bench  # noqa: E402


def data(r):
    if getattr(r, "structured_content", None) is not None:
        return r.structured_content
    return [getattr(b, "text", b) for b in r.content]


async def main() -> int:
    exe = Path(sys.executable).with_name("reflex-mcp.exe")
    server = StdioServerParameters(command=str(exe), args=["--skills-dir", str(ROOT / "skills")], env=dict(os.environ))
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as s:
            init = await s.initialize()
            print("server:", getattr(init, "server_info", None) or getattr(init, "serverInfo", None))
            tools = await s.list_tools()
            print("tools:", [t.name for t in tools.tools])
            r = await s.call_tool("list_skills", {})
            sk = data(r)
            sk = sk.get("result", sk) if isinstance(sk, dict) else sk
            print(f"list_skills: {len(sk)} skills;", json.dumps(sk[0], ensure_ascii=False)[:300] if sk else "")
            if bench.busy_apps():
                print("skip run_skill:", bench.busy_apps(), "open")
                return 1
            bench.close_test_apps()
            bench.TASKS["T4"].setup()
            pre = bench.skill_preset("T4")
            r = await s.call_tool("run_skill", {"skill_id": pre["id"], "params": pre["params"], "fallback": False})
            out = data(r)
            print("run_skill:", json.dumps(out, ensure_ascii=False)[:500])
            ok, why = bench.TASKS["T4"].check()
            print("bench check:", ok, why)
            r = await s.call_tool("get_job", {"job_id": "nope"})
            print("get_job(nope):", json.dumps(data(r), ensure_ascii=False)[:200])
            bench.close_test_apps()
            return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
