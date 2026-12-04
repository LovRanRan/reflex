"""Adaptive timeouts (§9): formula, warm-up, window, skipped pre."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reflex_replay import timeouts as tmo  # noqa: E402


def runs(n, pre=0.1, post=0.2, skipped=False):
    st = {"steps": {}, "runs": 0}
    for _ in range(n):
        tmo.record(st, [{"step": 0, "pre_s": pre, "post_s": post, **({"pre_skipped": True} if skipped else {})}])
    return st


def test_needs_three_samples():
    assert tmo.learned(runs(2)) == {}
    assert tmo.learned(runs(3)) == {0: (1.0, 1.0)}  # 3 x 0.2 = 0.6 -> floor 1 s


def test_three_times_longest_and_ceiling():
    st = runs(3, post=1.49)
    assert tmo.learned(st)[0][1] == 4.47          # Ctrl+S -> Save dialog: 3 s was too tight
    assert tmo.learned(runs(3, post=9.0))[0][1] == 15.0


def test_window_forgets_old_slow_runs():
    st = runs(1, post=4.0)
    for _ in range(tmo.WINDOW):
        tmo.record(st, [{"step": 0, "post_s": 0.5}])
    assert tmo.learned(st)[0][1] == 1.5 and len(st["steps"]["0"]["post"]) == tmo.WINDOW


def test_skipped_pre_is_not_a_sample():
    assert tmo.learned(runs(5, skipped=True))[0] == (None, 1.0)


def test_save_load_roundtrip(tmp_path):
    p = tmo.stats_path(tmp_path, {"skill_id": "x", "version": 2})
    tmo.save(p, runs(3))
    assert p.name == "x.v2.json" and tmo.learned(tmo.load(p)) == {0: (1.0, 1.0)}
    assert tmo.load(tmp_path / "missing.json") == {"steps": {}, "runs": 0}
