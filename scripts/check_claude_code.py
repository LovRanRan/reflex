"""Is the Claude Code CLI installed, and is a 'reflex' MCP server registered? (read-only)"""
import shutil
import subprocess

exe = shutil.which("claude")
print("claude:", exe)
if exe:
    for args in (["--version"], ["mcp", "list"]):
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=60, errors="replace")
        print("$ claude", " ".join(args)); print((r.stdout + r.stderr).strip()[:1500])
