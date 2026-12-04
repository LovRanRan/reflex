"""Print the JSON schema of one Cua Driver tool:  python scripts\\cua_tool_schema.py click"""
import asyncio
import json
import sys

from cua_driver import CuaDriver


async def main():
    d = CuaDriver.create()
    try:
        tools = json.loads(await d.list_tools_json())
        tools = tools if isinstance(tools, list) else tools.get("tools", [])
        for t in tools:
            if t.get("name") in sys.argv[1:]:
                print(json.dumps(t, indent=1, ensure_ascii=False)[:4000])
    finally:
        await d.shutdown()

asyncio.run(main())
