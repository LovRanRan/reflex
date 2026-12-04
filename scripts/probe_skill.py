"""Replay the first N steps of a skill on a bench task's fresh setup, then report the task check and
the output file - to see why a clean-up probe did not count a step as "task done".
  python scripts\\probe_skill.py --task T7 --skill skills\\paint_resize.v1.candidate.json --upto 10 [--debug]
"""
import argparse
import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reflex_replay import bench  # noqa: E402
from reflex_replay.checks import passes  # noqa: E402
from reflex_replay.replay import Replayer  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--task", required=True)
ap.add_argument("--skill", type=Path, required=True)
ap.add_argument("--upto", type=int, required=True, help="replay steps 0..upto-1")
ap.add_argument("--debug", action="store_true")
ap.add_argument("--probe", action="store_true", help="whole skill with the clean-up's on_step check")
a = ap.parse_args()
pre = bench.skill_preset(a.task)
task = bench.TASKS[a.task]
sk = json.loads(a.skill.read_text(encoding="utf-8"))
part = copy.deepcopy(sk)
part["steps"] = part["steps"][:a.upto]
part["steps"][-1]["post"] = []
bench.close_test_apps()
task.setup()
time.sleep(1.0)
rp = Replayer()
rp.debug = a.debug
try:
    if a.probe:
        def on_step(k):
            got = [(list(c)[0], passes(rp, [c], pre["params"])) for c in pre["final_post"]]
            print(f"  on_step({k}):", got, flush=True)
            return all(g for _, g in got)
        r = rp.replay(sk, pre["params"], ROOT / "runs" / f"probe_{a.task}", confirm="auto", on_step=on_step)
        print("done_at:", r.done_at)
    else:
        r = rp.replay(part, pre["params"], ROOT / "runs" / f"probe_{a.task}", confirm="auto")
    time.sleep(float(__import__("os").environ.get("PROBE_WAIT", "1.5")))
    print("replay:", r.ok, r.steps_done, r.error[:200])
    import mss
    import mss.tools
    with mss.mss() as m:
        img = m.grab(m.monitors[1])
        mss.tools.to_png(img.rgb, img.size, output=str(ROOT / "runs" / f"probe_{a.task}" / "after.png"))
    for c in pre["final_post"]:
        print("check", c, passes(rp, [c], pre["params"]))
    for w in rp._app_windows(None)[:3]:
        import ctypes
        buf = ctypes.create_unicode_buffer(128)
        ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(w.window_id), buf, 128)
        print("window", w.title, w.app_name, w.bounds, "class:", buf.value)
        for e in rp._safe_snapshot(w) or []:
            if e.role == "Button" and e.label in ("OK", "Cancel", "保存", "取消"):
                by = {x.element_index: x for x in rp._safe_snapshot(w) or []}
                print("   ", e.role, e.label, e.frame, "path:", rp._path_of(e, by, 4))
    print("bench check:", task.check())
    for f in sorted(bench._app_dir(a.task).iterdir()):
        print(" ", f.name, f.stat().st_size, f.read_bytes()[:16])
finally:
    rp.close()
    bench.close_test_apps()
