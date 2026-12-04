"""Replay one skill through the SDK (no fallback): python scripts\\run_skill.py <id> '{"k": "v"}' [--skills-dir skills]"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("REFLEX_HOME", str(ROOT / "runs" / "sdk_home"))
import reflex_replay as rr  # noqa: E402

sd = sys.argv[sys.argv.index("--skills-dir") + 1] if "--skills-dir" in sys.argv else str(ROOT / "skills")
r = rr.run(sys.argv[1], json.loads(sys.argv[2]), fallback=False, confirm="auto", skills_dir=sd)
print("RUN", "PASS" if r.ok else "FAIL", f"{r.elapsed_s:.2f}s", f"{r.steps_done}/{r.steps_total}", r.error[:200])
