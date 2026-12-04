"""Cleaner search logic against a fake record + fake replay (no Windows)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reflex_replay.cleaner import clean  # noqa: E402
from reflex_replay.compiler import CompileError  # noqa: E402

# a recorded run: 0 launch, 1 junk error-dialog OK (blocks replay), 2 type, 3 harmless junk click,
# 4 save (task done), 5-6 retries after success (fail in replay: their dialog is gone)
NEEDED, BLOCKER, HARMLESS, TAIL = {0, 2, 4}, {1}, {3}, {5, 6}


def compile_fn(drop):
    if {5, 6} <= drop and 4 in drop and 2 in drop and 0 in drop:
        raise CompileError("empty")
    return {"steps": [{"src_seq": [s]} for s in range(7) if s not in drop]}


class Runner:
    """Like the real replay: post(i) = pre(i+1), so a step that cannot run (junk dialog gone,
    or nothing launched yet) shows up as the PREVIOUS step's post failing."""

    def __init__(self, needed=NEEDED, blockers=BLOCKER, tail=TAIL, keyless=frozenset()):
        self.calls = 0
        self.needed, self.blockers, self.tail, self.keyless = needed, blockers, tail, keyless

    def __call__(self, skill, probe):
        self.calls += 1
        done = set()
        for k, st in enumerate(skill["steps"]):
            s = st["src_seq"][0]
            cannot = (s in self.blockers or (s in self.tail and self.needed <= done)
                      or (0 not in done and s != 0))
            if cannot:
                if s in self.keyless:      # no target -> no chained pre: fails its own post
                    return False, None, k, "post"
                return (False, None, k - 1, "post") if k > 0 else (False, None, 0, "pre")
            done.add(s)
            if probe and self.needed <= done:
                return True, k, None, None
        ok = self.needed <= done
        return ok, None, (None if ok else len(skill["steps"]) - 1), (None if ok else "post")


def test_finds_minimal_drop():
    r = clean(compile_fn, Runner())
    assert r.verified and r.drop == frozenset(BLOCKER | HARMLESS | TAIL)
    assert [s["src_seq"][0] for s in r.skill["steps"]] == [0, 2, 4]
    phases = [(e["phase"], e["dropped"]) for e in r.log if e["dropped"]]
    assert ("unblock", True) in phases and ("truncate", True) in phases and ("minimise", True) in phases


def test_dropping_launch_is_not_progress():
    """Regression (T1 run 1): measuring the failed step's own seq accepted dropping the launch."""
    r = clean(compile_fn, Runner())
    assert 0 not in r.drop
    assert not any(e["unit"] == [0] and e["dropped"] for e in r.log)


def test_base_drop_is_kept():
    r = clean(compile_fn, Runner(), base_drop=frozenset({3}))
    assert 3 in r.drop and r.verified


def test_verify_walks_back_when_result_is_flaky():
    # skills with <= 3 steps "fail" on the verify runs -> the 3-step result is rejected,
    # the cleaner falls back to the last accepted 4-step version
    class Flaky(Runner):
        def __call__(self, skill, probe):
            ok, d, f, ph = super().__call__(skill, probe)
            if not probe and ok and len(skill["steps"]) <= 3 and self.calls > 8:
                return False, None, 2, "post"
            return ok, d, f, ph

    r = clean(compile_fn, Flaky())
    assert r.verified and len(r.skill["steps"]) == 4


def test_gives_up_when_never_done():
    def never(skill, probe):
        return False, None, 0, "pre"

    r = clean(compile_fn, never)
    assert not r.verified and r.log[-1]["why"].startswith("never reached")


def test_chained_blockers_like_t2():
    """T2 run 1: pass 1 of the renames works in replay, so the recorded junk OK (4) and the whole
    retried pass 2 (5-7, its files are already renamed) block one after another. Each single drop
    only moves the blocker to the next unit; v2's metric saw no progress and gave up."""
    needed, blockers = {0, 1, 2, 3, 8}, {4, 5, 6, 7}

    def comp(drop):
        return {"steps": [{"src_seq": [q]} for q in range(9) if q not in drop]}

    r = clean(comp, Runner(needed=needed, blockers=blockers, tail=set(), keyless={6, 7}))
    assert r.verified and r.drop == frozenset(blockers)


def test_group_junk_needs_block_drop():
    """T2 run 2: 4 junk steps that only work together (wrong name -> conflict prompt -> fix) survive
    every single-unit drop. Here 3 and 4 must go together; either alone breaks the replay."""
    def comp(drop):
        return {"steps": [{"src_seq": [q]} for q in range(6) if q not in drop]}

    def run(skill, probe):
        seqs = [st["src_seq"][0] for st in skill["steps"]]
        ok = {0, 1, 2, 5} <= set(seqs) and ((3 in seqs) == (4 in seqs))
        if probe and ok:
            return True, len(seqs) - 1, None, None
        return ok, None, (None if ok else 0), (None if ok else "post")

    assert clean(comp, run, max_block=1).drop == frozenset()          # singles only: stuck
    assert clean(comp, run).drop == frozenset({3, 4})                 # with blocks: found


def test_no_extra_round_when_only_singles_dropped():
    """T1 run 6: a single-unit drop re-ran the whole minimise pass for nothing."""
    calls = Runner()
    clean(compile_fn, calls)
    phases = [e["phase"] for e in clean(compile_fn, Runner()).log]
    assert phases.count("minimise") <= len(NEEDED) + len(HARMLESS) + 1


def test_never_drops_a_param():
    """⑤ T4: dropping the steps that type a param still replayed (the app remembered the text),
    but the cleaned skill must keep every param it started with."""
    def compile_p(drop):
        steps = [{"src_seq": [s]} for s in range(7) if s not in drop]
        return {"steps": steps, "params": {"text": "str"} if 2 not in drop else {}}

    res = clean(compile_p, Runner(needed={0, 4}, blockers=frozenset(), tail=frozenset()))
    assert res.verified and 2 not in res.drop  # seq 2 types the param: kept although not "needed"

