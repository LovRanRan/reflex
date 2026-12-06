r"""README demo: the same browser task the first and the second time, side by side, in real time
(DESIGN_PREDICTIVE §8 K4, N2).

  python scripts\demo_web_gif.py                             # -> docs/demo_web.gif (about $0.13)
  python scripts\demo_web_gif.py --render runs\demo_web_x    # draw the GIF again, no model

First time (arm R: Claude plans) | second time (arm S: replays the compiled skill). --arms B0,R,S adds the screenshot
agent. It runs the benchmark's own arms, headless, on the local test shop. Each way runs --runs times (default 3) and the
GIF shows the run with the MEDIAN time, not the best one. The browser sends the pictures by itself whenever the page
changes (CDP screencast), so recording adds no pauses between actions; the clock is the run's real time.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "benchmarks" / "web"):
    sys.path.insert(0, str(p))

TITLES = {"B0": "Screenshot agent", "R": "First time: Claude plans", "S": "Second time: replay"}
PANEL, GAP, HEAD, FOOT, TICK_S, HOLD_S = (480, 240), 12, 34, 34, 0.2, 4.0

CROP = (0.75, 0.6)  # the part of the page L2 uses: left 75 %, top 60 % (the rest is empty)

class Recorder:
    """Pictures the browser sends by itself, and model calls, in seconds since the start of the run."""

    def __init__(self) -> None:
        self.t0 = time.time()  # wall clock: the browser stamps its frames with it
        self.shots: list[tuple[float, bytes]] = []
        self.calls: list[list[float]] = []

    def now(self) -> float:
        return time.time() - self.t0

    def watch(self, context: Any, page: Any) -> None:
        cdp = context.new_cdp_session(page)

        def frame(e: dict[str, Any]) -> None:
            self.shots.append((e["metadata"]["timestamp"] - self.t0, base64.b64decode(e["data"])))
            try:
                cdp.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})
            except Exception:  # noqa: BLE001, S110 - the tab or the browser is closing
                pass

        cdp.on("Page.screencastFrame", frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "maxWidth": 800, "maxHeight": 500})


class Client:
    """The Anthropic client, noting when each call starts and ends."""

    def __init__(self, client: Any, rec: Recorder) -> None:
        self.client, self.rec, self.messages = client, rec, self

    def create(self, **kw: Any) -> Any:
        self.rec.calls.append([self.rec.now(), float("inf")])
        try:
            return self.client.messages.create(**kw)
        finally:
            self.rec.calls[-1][1] = self.rec.now()


def record(arm: str, task: dict[str, Any], skills: Path, out: Path, client: Any) -> dict[str, Any]:
    import arms as A
    import judges
    from server import SiteServer

    from reflex_replay.predict.skill import load as load_skill

    rec = Recorder()

    class Driver(A.BrowserDriver):
        def __init__(self, *a: Any, **kw: Any) -> None:
            super().__init__(*a, **kw)
            self.context.on("page", lambda pg: rec.watch(self.context, pg))  # a link that opens a new tab
            rec.watch(self.context, self.page)

    real = A.BrowserDriver
    out.mkdir(parents=True, exist_ok=True)
    with SiteServer() as srv:
        srv.reset(task["seeds"][0])
        A.BrowserDriver = Driver
        try:
            rec.t0 = time.time()
            res = A.run_arm(arm, judges.task_text(task, 0), srv.url(task["start"].removeprefix("local:")), out,
                            client=Client(client, rec), params=task["params"][0], effort="low",
                            skill=load_skill(skills / "S" / f"{task['id']}.json") if arm == "S" else None)
        finally:
            A.BrowserDriver = real
        ok, detail = judges.judge(task, 0, srv.snapshot_state(), res.answer)
    rec.shots.sort(key=lambda x: x[0])
    for i, (_, data) in enumerate(rec.shots):
        (out / f"{i:03d}.jpg").write_bytes(data)
    info = {"arm": arm, "ok": ok, "detail": detail, "seconds": round(res.elapsed_s, 2), "actions": res.actions, "calls": rec.calls,
            "shots": [round(t, 3) for t, _ in rec.shots], "cost_usd": res.cost_usd}
    (out / "demo.json").write_text(json.dumps(info), encoding="utf-8")
    return info


def median_run(d: Path, arm: str) -> tuple[Path, dict[str, Any]]:
    runs = sorted(((f.parent, json.loads(f.read_text(encoding="utf-8"))) for f in d.glob(f"{arm}_*/demo.json")),
                  key=lambda x: x[1]["seconds"])
    if not runs or not all(i["ok"] for _, i in runs):
        raise SystemExit(f"{arm}: a run failed, look at {d}")  # never show only the runs that worked
    return runs[len(runs) // 2]


def render(d: Path, gif: Path, arm_list: list[str]) -> None:
    from PIL import Image, ImageDraw, ImageFont

    def font(name: str, size: int) -> Any:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            return ImageFont.load_default()

    bold, plain = font("arialbd.ttf", 18), font("arial.ttf", 17)
    panels = []
    for arm, title in ((a, TITLES[a]) for a in arm_list):
        path, info = median_run(d, arm)
        pics = []
        for i in range(len(info["shots"])):
            im = Image.open(io.BytesIO((path / f"{i:03d}.jpg").read_bytes())).convert("RGB")
            pics.append(im.resize(PANEL, Image.LANCZOS, box=(0, 0, im.width * CROP[0], im.height * CROP[1])))
        panels.append((title, info, pics))
    w, h = len(panels) * (PANEL[0] + GAP) + GAP, HEAD + PANEL[1] + FOOT + GAP
    end = max(i["seconds"] for _, i, _ in panels)
    frames = []
    for n in range(int(end / TICK_S) + 2):
        t = n * TICK_S
        img = Image.new("RGB", (w, h), "white")
        dr = ImageDraw.Draw(img)
        for k, (title, info, pics) in enumerate(panels):
            x, done = GAP + k * (PANEL[0] + GAP), t >= info["seconds"]
            dr.text((x, 8), title, font=bold, fill="#111111")
            seen = [p for at, p in zip(info["shots"], pics) if at <= t]
            if seen:
                img.paste(seen[-1], (x, HEAD))
            calls = sum(a <= t for a, _ in info["calls"])
            thinking = any(a <= t < b for a, b in info["calls"])
            state, color = (("done", "#15803d") if done else ("waiting for the model", "#b45309") if thinking
                            else ("acting", "#1d4ed8") if seen else ("starting the browser", "#666666"))
            dr.rectangle([x - 1, HEAD - 1, x + PANEL[0], HEAD + PANEL[1]], outline=color if done else "#bbbbbb",
                         width=3 if done else 1)
            dr.text((x, HEAD + PANEL[1] + 8), f"{min(t, info['seconds']):.1f} s", font=bold, fill=color)
            dr.text((x + 62, HEAD + PANEL[1] + 8), f"{state} · {calls} model call{'s' * (calls != 1)}", font=plain, fill=color)
        frames.append(img)
    both = Image.new("RGB", (w, 2 * h))  # colours of a running and of a finished frame
    both.paste(frames[len(frames) // 12], (0, 0))
    both.paste(frames[-1], (0, h))
    pal = both.quantize(128)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    q[0].save(gif, save_all=True, append_images=q[1:], loop=0, optimize=True,
              duration=[int(TICK_S * 1000)] * (len(q) - 1) + [int(HOLD_S * 1000)])
    frames[-1].save(d / "last_frame.png")
    frames[len(frames) // 3].save(d / "middle_frame.png")
    print(f"{gif} {gif.stat().st_size / 1e6:.2f} MB: " + ", ".join(
        f"{title} {i['seconds']:.1f} s / {len(i['calls'])} calls" for title, i, _ in panels))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", default="L2", help="a local benchmark task")
    ap.add_argument("--arms", default="R,S")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--skills", type=Path, default=ROOT / "benchmarks" / "web" / "skills",
                    help="directory with S/<task>.json (scripts/learn_skills_web.py)")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "demo_web.gif")
    ap.add_argument("--render", type=Path, help="only draw the GIF from this recording")
    a = ap.parse_args()
    d, arm_list = a.render, a.arms.split(",")
    if d is None:
        import anthropic
        import judges

        from reflex_replay.mcp_server import load_user_env

        load_user_env()
        client, d = anthropic.Anthropic(), ROOT / "runs" / time.strftime("demo_web_%Y%m%d-%H%M%S")
        task = next(t for t in judges.load_tasks() if t["id"] == a.task and t["kind"] == "state")
        for run in range(a.runs):
            for arm in arm_list:
                i = record(arm, task, a.skills, d / f"{arm}_{run}", client)
                print(f"{arm} run {run}: ok={i['ok']} {i['seconds']} s, {len(i['calls'])} calls, {i['actions']} actions, {len(i['shots'])} pictures, ${i['cost_usd'] or 0:.3f} {i['detail'][:60]}")
    render(d, a.out, arm_list)


if __name__ == "__main__":
    main()
