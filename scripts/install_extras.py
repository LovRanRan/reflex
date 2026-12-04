"""Install this repo into the venv as reflex-replay (editable) with the MCP extra; drop the old
'reflex-agent' install (its package dir 'reflex/' was renamed to 'reflex_replay/', D55).
  python scripts\\install_extras.py
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pip(*args: str) -> int:
    print("$ pip", " ".join(args), flush=True)
    return subprocess.call([sys.executable, "-m", "pip", *args], cwd=ROOT)


pip("uninstall", "-y", "reflex-agent")
code = pip("install", "-e", ".[mcp]")
subprocess.call([sys.executable, "-c", "import mcp, importlib.metadata as m; print('mcp', m.version('mcp'));"
                 "import reflex_replay; print('reflex_replay', reflex_replay.__version__)"])
sys.exit(code)
