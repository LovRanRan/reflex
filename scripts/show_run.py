"""Print summary.json / the end of trace.jsonl of a run dir (read-only): python scripts\\show_run.py <dir>"""
import sys
from pathlib import Path

d = Path(sys.argv[1])
for f in ("summary.json", "trace.jsonl"):
    p = d / f
    if p.exists():
        print("==", p)
        print(p.read_text(encoding="utf-8", errors="replace")[-1500:])
