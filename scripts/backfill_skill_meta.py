"""D85: give the T1-T6 skills (compiled before the SDK) a task description, an end-state check and
example params, so list_skills (MCP) tells Claude what each does and how to fill it. Steps unchanged.
  python scripts\\backfill_skill_meta.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reflex_replay import bench  # noqa: E402
from reflex_replay import skills as store  # noqa: E402

TASKS = {
    "T1": "Open Notepad, type {text} and save it as {path}.",
    "T2": "In File Explorer, rename {old1}, {old2} and {old3} in the folder {src_dir} to {new1}, {new2} and "
          "{new3}, then move them to the folder {dst_dir}.",
    "T3": "Compute ({a} + {b}) x {c} in Calculator, then save the result with Notepad as {path}.",
    "T4": "Open {path} in Notepad, replace every {old} with {new}, then save the file.",
    "T5": "In the folder {dir}, create a new folder named {folder} with File Explorer and move {file} into it.",
    "T6": "Using File Explorer's Properties dialog, make the file {file} in the folder {dir} read-only.",
}
for tid, task in TASKS.items():
    pre = bench.skill_preset(tid)
    sk, path = store.latest(ROOT / "skills", pre["id"])
    missing = [k for k in sk["params"] if "{" + k + "}" not in task]
    assert not missing, (tid, missing)
    sk.update(task=task, check=pre["final_post"], example_params={k: pre["params"][k] for k in sk["params"]})
    path.write_text(json.dumps(sk, indent=2, ensure_ascii=False), encoding="utf-8")
    print(tid, path.name, "params:", sorted(sk["params"]))
for tid in bench.APP_TASKS:  # T7-T10: learned before D85 - task / check are there, examples are not
    pre = bench.skill_preset(tid)
    sk, path = store.latest(ROOT / "skills", pre["id"])
    sk["example_params"] = {k: pre["params"][k] for k in sk["params"]}
    path.write_text(json.dumps(sk, indent=2, ensure_ascii=False), encoding="utf-8")
    print(tid, path.name, "example params added")
