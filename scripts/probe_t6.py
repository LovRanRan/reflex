"""T6 probe (2026-12-03): T6 warm replay fails 0/8 since 12-03 (old commit too). Replay steps 0-3 to open
Properties, then look at the read-only CheckBox and try ways to tick it, reporting state after each.
  python scripts\\probe_t6.py
"""
from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reflex_replay import bench  # noqa: E402
from reflex_replay.replay import Replayer, label_eq  # noqa: E402


def state(rp, w):
    els = rp._snapshot(w)
    cb = [e for e in els if e.role == "CheckBox"]
    ap = [e for e in els if e.role == "Button" and label_eq(e.label, "应用(A)")]
    return els, {"checkboxes": [(e.label, e.value, e.enabled, list(e.actions or [])) for e in cb],
                 "apply_enabled": [e.enabled for e in ap]}


def main():
    bench.close_test_apps()
    bench.t6_setup()
    time.sleep(1.0)
    pre = bench.skill_preset("T6")
    skill = json.loads((ROOT / "skills" / "explorer_readonly.v1.json").read_text(encoding="utf-8"))
    part = copy.deepcopy(skill)
    part["steps"] = part["steps"][:4]
    part["steps"][-1]["post"] = [c for c in part["steps"][-1]["post"] if "exists" in c]
    rp = Replayer()
    try:
        r = rp.replay(part, pre["params"], ROOT / "runs" / "probe_t6", confirm="auto")
        print("replay steps 0-3:", r.ok, r.error[:200])
        tools = json.loads(rp._run(rp.d.list_tools_json()))
        names = [t.get("name") for t in (tools if isinstance(tools, list) else tools.get("tools", []))]
        print("cua tools:", names)
        w = next(w for w in rp._app_windows(None) if "属性" in (w.title or ""))
        print("dialog:", w.title, w.app_name, w.pid)
        els, st = state(rp, w)
        print("before:", st)
        mode = sys.argv[1] if len(sys.argv) > 1 else "typed2"
        for n in range(2):
            els, _ = state(rp, w)
            cb = next(e for e in els if e.role == "CheckBox" and label_eq(e.label, "只读(R)"))
            if mode == "typed2" or (mode == "tool_first" and n == 1):
                rp._bg_click(w, cb, {"count": 1})
                how = "typed d.click"
            else:
                rp._run(rp.d.call_tool("click", json.dumps({"pid": w.pid, "window_id": w.window_id,
                                                            "element_token": cb.element_token})))
                how = "call_tool click"
            time.sleep(0.5)
            print(f"click {n + 1} ({how}):", state(rp, w)[1])
            if n == 0 and mode == "typed2_ok":
                break
        els, _ = state(rp, w)
        ok = next(e for e in els if e.role == "Button" and label_eq(e.label, "确定"))
        rp._bg_click(w, ok, {"count": 1})
        time.sleep(1.0)
    finally:
        rp.close()
        bench.close_test_apps()
    print("readonly now:", bench.t6_check())


if __name__ == "__main__":
    main()
