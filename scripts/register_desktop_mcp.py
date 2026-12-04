"""Register reflex-mcp in the Claude desktop app's config (Haichuan asked for it, 2026-12-04).

Backs up claude_desktop_config.json first (…json.bak-<time>), adds / replaces only mcpServers.reflex,
keeps everything else. The Store app (18.x) reads %LOCALAPPDATA%\\Claude-Data\\claude_*\\ - NOT the
Packages\\…\\Roaming\\Claude copy (found 2026-12-04). It rewrites the file while running, so
--wait-exit waits until claude.exe has quit, then edits; reopen the app afterwards.
  python scripts\\register_desktop_mcp.py [--dry-run] [--wait-exit]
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

dirs = [Path(p) for p in glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "Claude-Data", "claude_*"))]
dirs = dirs or [Path(os.environ["APPDATA"]) / "Claude"]  # non-Store install
if "--wait-exit" in sys.argv:
    import subprocess

    def running() -> bool:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq claude.exe"], capture_output=True, text=True).stdout
        return "claude.exe" in out.lower()

    print("waiting for the Claude app to quit (tray icon -> Quit) ...", flush=True)
    t0, gone = time.time(), 0.0
    while time.time() - t0 < 600:
        if running():
            gone = 0.0
        elif gone == 0.0:
            gone = time.time()
        elif time.time() - gone > 3:
            break
        time.sleep(0.5)
    else:
        sys.exit("the app did not quit within 10 minutes - nothing changed")
    print("app has quit", flush=True)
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
