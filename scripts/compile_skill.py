"""Compile one recorded run into a skill JSON (prints a step table for manual review).

Examples (from D:\\Reflex, venv active):
  python scripts\\compile_skill.py --task T1 --record runs\\<bench>_rec\\T1_2\\record.jsonl
  python scripts\\compile_skill.py --task T1 --record ... --drop 5,6 --irreversible 30
Re-run with more --drop seqs until the table only has the steps you want (D10 manual review).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex import bench  # noqa: E402
from reflex.compiler import CompileError, compile_record, describe  # noqa: E402


def ints(s: str) -> set[int]:
    return {int(x) for x in s.split(",") if x.strip()} if s else set()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=["T1", "T2", "T3"])
    ap.add_argument("--record", required=True, type=Path)
    ap.add_argument("--drop", default="", help="record seq numbers to drop (manual clean-up)")
    ap.add_argument("--irreversible", default="", help="record seq numbers marked irreversible (D8)")
    ap.add_argument("--out", type=Path, default=Path("skills"))
    a = ap.parse_args()

    p = bench.skill_preset(a.task)
    try:
        skill, notes = compile_record(a.record, p["id"], p["params"], ints(a.drop),
                                      ints(a.irreversible), p["final_post"])
    except CompileError as e:
        sys.exit(f"COMPILE ERROR: {e}")
    print(describe(skill))
    for n in notes:
        print("  note:", n)
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out / f"{skill['skill_id']}.v{skill['version']}.json"
    out.write_text(json.dumps(skill, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(skill['steps'])} steps -> {out}")


if __name__ == "__main__":
    main()
