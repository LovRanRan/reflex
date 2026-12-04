"""D87 check: in a process WITHOUT the key, does reflex-mcp pick it up from the user's environment?"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.pop("ANTHROPIC_API_KEY", None)
from reflex_replay import mcp_server, sdk  # noqa: E402

print("before:", sdk.has_api_key())
print("loaded:", mcp_server.load_user_env())
print("after:", sdk.has_api_key(), "| prefix ok:", os.environ.get("ANTHROPIC_API_KEY", "").startswith("sk-ant-"))
