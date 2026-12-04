"""Diagnose the T2 v2 compile verify failure (DESIGN §11): after selecting scan_001.pdf by its name
cell, the post check never saw Button '重命名'. Replays steps 0-1 of the background T2 skill, then reads
the inbox window twice (driver default element cap vs 3000) and saves both trees.
Run (D:\\Reflex, venv, Notepad closed, hands off ~15 s):  python scripts\\diag_t2.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex_replay import bench  # noqa: E402
from reflex_replay import skills as store  # noqa: E402
from reflex_replay.compiler import compile_record  # noqa: E402
from reflex_replay.replay import Replayer  # noqa: E402


def main() -> None:
    p = bench.skill_preset("T2")
    base, _ = store.latest(Path("skills"), p["id"])
    irr = {q for st in base["steps"] if st.get("side_effect") == "irreversible" for q in st["src_seq"]}
    skill, _ = compile_record(Path(base["compiled_from"]), p["id"], p["params"], set(base["dropped_seq"]),
                              irr, p["final_post"])
    part = {**skill, "steps": [{**s, "post": [c for c in s["post"] if "重命名" not in json.dumps(c, ensure_ascii=False)]}
                               for s in skill["steps"][:2]]}
    out = Path("runs") / f"diag_t2_{time.strftime('%Y%m%d-%H%M%S')}"
    rp = Replayer()
    try:
        bench.close_test_apps()
        bench.TASKS["T2"].setup()
        time.sleep(1.5)
        r = rp.replay(part, p["params"], out / "replay", confirm="auto")
        print(f"steps 0-1: ok={r.ok} {r.error}")
        time.sleep(1.0)
        from cua_driver import GetWindowStateInput

        w = next(w for w in rp._app_windows("explorer.exe") if (w.title or "").startswith("inbox"))
        for cap in (None, 3000):
            st = rp._run(rp.d.get_window_state(GetWindowStateInput(
                pid=w.pid, window_id=w.window_id, session=None, query=None, include_accessibility_tree=True,
                include_screenshot=False, screenshot_out_file=None, max_elements=cap, max_depth=None,
                max_dimension=None, max_image_dimension=None)))
            els = list(st.elements or [])
            ren = [e for e in els if (e.label or "").startswith("重命名")]
            print(f"cap={cap}: returned={len(els)} total={st.total_element_count} truncated={st.truncated} "
                  f"complete={st.elements_complete} reason={st.truncation_reason}")
            print(f"   重命名: {[(e.role, e.label, e.enabled, e.element_token is not None) for e in ren]}")
            print("   buttons: " + ", ".join(sorted({e.label for e in els if e.role == 'Button' and e.label}))[:600])
            (out / f"tree_cap{cap}.md").write_text(st.tree_markdown or "", encoding="utf-8")
            (out / f"elements_cap{cap}.json").write_text(json.dumps(
                [{"i": e.element_index, "role": e.role, "label": e.label, "parent": e.parent_index,
                  "enabled": e.enabled, "token": bool(e.element_token)} for e in els], ensure_ascii=False, indent=0),
                encoding="utf-8")
        print(f"saved: {out}")
    finally:
        bench.close_test_apps()
        rp.close()


if __name__ == "__main__":
    main()
