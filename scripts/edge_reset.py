"""Open Edge once and close it normally, so a 'Restore pages' prompt left by a forced kill goes away."""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reflex_replay.bench import graceful_close, running  # noqa: E402
from reflex_replay.replay import resolve_exe  # noqa: E402

for i in range(2):
    subprocess.Popen([resolve_exe("msedge.exe"), "about:blank"])
    time.sleep(5)
    graceful_close(("msedge.exe",), wait_s=5)
    time.sleep(2)
    print("round", i + 1, "edge still running:", running("msedge.exe"))
