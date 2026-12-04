"""Recompile the cold-run records of a learn() run dir and print each result or CompileError.
  python scripts\\compile_records.py <learn run dir> --task T7
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reflex_replay import bench  # noqa: E402
from reflex_replay.compiler import CompileError, compile_record, describe  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("dir", type=Path)
ap.add_argument("--task", required=True)
a = ap.parse_args()
pre = bench.skill_preset(a.task)
for rec in sorted(a.dir.glob("cold_*/record.jsonl")):
    print("==", rec.parent.name)
    try:
        sk, notes = compile_record(rec, pre["id"], pre["params"], set(), set(), pre["final_post"])
        print(describe(sk))
        print("unused params:", sorted(set(pre["params"]) - set(sk["params"])))
    except CompileError as e:
        print("CompileError:", e)
        import json
        for l in rec.open(encoding="utf-8"):
            r = json.loads(l)
            print("  ", r["seq"], r["name"], str(r["args"])[:80], r.get("status"), "| before:",
                  ((r.get("before") or {}).get("element") or {}).get("label"), "| err:", r.get("capture_error", ""))
