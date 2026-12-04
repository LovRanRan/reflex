"""Find every claude_desktop_config.json under AppData (read-only): path, size, mtime, mcpServers keys."""
import json
import os
import time
from pathlib import Path

roots = [os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")]
for root in filter(None, roots):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in {"temp", "cache", "code cache", "gpucache", "crashpad"}]
        if dirpath.count(os.sep) - root.count(os.sep) > 6:
            dirnames[:] = []
            continue
        for f in filenames:
            if f.lower().startswith("claude_desktop_config"):
                p = Path(dirpath) / f
                try:
                    keys = list((json.loads(p.read_text(encoding="utf-8") or "{}").get("mcpServers") or {}).keys())
                except Exception as e:
                    keys = f"unreadable: {e}"
                print(p, p.stat().st_size, time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime)), keys)
