"""Register reflex-mcp in the Claude desktop app's config (Haichuan asked for it, 2026-12-04).

Backs up claude_desktop_config.json first (…json.bak-<time>), adds / replaces only mcpServers.reflex,
keeps everything else. Looks in %APPDATA%\\Claude and, for the Store install, in
%LOCALAPPDATA%\\Packages\\Claude_*\\LocalCache\\Roaming\\Claude. Restart the app afterwards.
  python scripts\\register_desktop_mcp.py [--dry-run]
"""
import glob
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
dry = "--dry-run" in sys.argv
exe = Path(sys.executable).with_name("reflex-mcp.exe")
entry = {"command": str(exe), "args": ["--skills-dir", str(ROOT / "skills")]}
if not exe.exists():
    sys.exit(f"{exe} missing - run scripts\\install_extras.py first")

dirs = [Path(os.environ["APPDATA"]) / "Claude"]
dirs += [Path(p) for p in glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "Packages", "Claude_*",
                                                 "LocalCache", "Roaming", "Claude"))]
found = [d for d in dirs if d.exists()]
print("config dirs found:", [str(d) for d in found] or "none")
if not found:
    sys.exit("no Claude desktop config folder found")
for d in found:
    f = d / "claude_desktop_config.json"
    cfg = json.loads(f.read_text(encoding="utf-8")) if f.exists() and f.read_text(encoding="utf-8").strip() else {}
    print(f"{f}: existing mcpServers = {list((cfg.get('mcpServers') or {}).keys())}")
    cfg.setdefault("mcpServers", {})["reflex"] = entry
    if dry:
        print("  dry run, would write:", json.dumps(cfg["mcpServers"]["reflex"]))
        continue
    if f.exists():
        bak = f.with_name(f"claude_desktop_config.json.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(f, bak)
        print("  backup:", bak)
    f.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print("  wrote mcpServers.reflex =", json.dumps(entry))
print("Restart the Claude desktop app (quit from the tray icon, then open it again).")
