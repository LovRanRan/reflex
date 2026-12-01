"""Automatic trace clean-up: find the --drop list by replaying, instead of a human (DESIGN §8).

Works on recorded seqs (G1): a "unit" = the seqs that compile into one step (its src_seq).
Dropping a unit = adding its seqs to --drop and recompiling, so check chaining stays the compiler's.

Phases (G2, G3):
  1. unblock   only if the full skill fails before the task is done: front to back, drop a unit if
               the replay then passes or gets blocked LATER (mid-run junk such as clicking OK on an error
               dialog that never appears in replay blocks everything after it)
  2. truncate  one probe replay that runs the task check after every step; everything after the
               first step where the task already passes is cut (retries after success)
  3. minimise  back to front, drop a unit only if the replay still passes; then the same with
               contiguous blocks of 2..4 units (junk that only works as a group); repeat if a block went
  4. verify    the result must pass N times in a row; otherwise walk back through accepted drops

The replay itself is injected (run_fn), so this module has no Windows dependency and is unit-tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .compiler import CompileError

Skill = dict[str, Any]
# run_fn(skill, probe) -> (ok, done_at, failed_step, failed_phase)
#   probe=True: check the task after every step and stop at the first pass (done_at = that step)
#   failed_phase: "find" / "pre" / "act" / "post" / ... (StepFailed.phase), None if not failed
RunFn = Callable[[Skill, bool], tuple[bool, int | None, int | None, str | None]]
CompileFn = Callable[[frozenset[int]], Skill]


@dataclass
class CleanResult:
    drop: frozenset[int]
    skill: Skill | None
    verified: bool = False
    trials: int = 0
    units_start: int = 0
    log: list[dict[str, Any]] = field(default_factory=list)


def units(skill: Skill) -> list[frozenset[int]]:
    return [frozenset(s["src_seq"]) for s in skill["steps"]]


def _blocked_at(skill: Skill, failed_step: int | None, phase: str | None) -> int:
    """Where a failed replay got stuck = the recorded seq of the first step it could not REACH.
    post failed at step i -> blocked by step i+1 (post(i) = pre(i+1));
    find / pre / act failed at step i -> blocked by step i itself.
    v1 used the failed step's own seq (T1: dropping the launch looked like progress); v2 the
    highest completed seq (T2: Return and the typing before it share seq 22, so getting past
    the junk '确定' at seq 25 to the next blocker at seq 28 looked like no progress)."""
    if failed_step is None:
        return 1 << 30
    i = failed_step + 1 if phase == "post" else failed_step
    if i >= len(skill["steps"]):
        return 1 << 30
    return min(skill["steps"][max(i, 0)]["src_seq"])


def clean(compile_fn: CompileFn, run_fn: RunFn, base_drop: frozenset[int] = frozenset(),
          verify_n: int = 3, max_block: int = 4, max_rounds: int = 3) -> CleanResult:
    drop = frozenset(base_drop)
    skill = compile_fn(drop)
    res = CleanResult(drop=drop, skill=skill, units_start=len(skill["steps"]))
    # ⑤ T4: a step whose effect is already in the environment (Notepad remembers the last find /
    # replace text) replays fine without it - but then the skill silently loses that param.
    # A cleaned skill must keep every param it started with.
    required = set(skill.get("params") or {})
    accepted: list[frozenset[int]] = [drop]

    def run(sk: Skill, probe: bool = False) -> tuple[bool, int | None, int | None, str | None]:
        res.trials += 1
        return run_fn(sk, probe)

    def try_drop(extra: frozenset[int]) -> Skill | None:
        try:
            cand = compile_fn(drop | extra)
        except CompileError:
            return None
        if not required <= set(cand.get("params") or {}):
            return None  # would drop a param: treated like "does not compile"
        return cand

    def note(phase: str, unit: frozenset[int] | None, kept: bool, why: str) -> None:
        res.log.append({"phase": phase, "unit": sorted(unit) if unit else None, "dropped": kept, "why": why})

    # ---- 1 + 2: probe; unblock if it never reaches "task done" ----
    ok, done_at, failed, phase = run(skill, probe=True)
    if done_at is None:
        base_fail = _blocked_at(skill, failed, phase)
        for u in units(skill):
            if done_at is not None:
                break
            if not (u - drop):
                continue
            cand = try_drop(u)
            if cand is None:
                note("unblock", u, False, "does not compile")
                continue
            ok2, done2, failed2, phase2 = run(cand, probe=True)
            if done2 is not None or _blocked_at(cand, failed2, phase2) > base_fail:
                drop, skill, done_at = drop | u, cand, done2
                base_fail = _blocked_at(cand, failed2, phase2)
                accepted.append(drop)
                note("unblock", u, True, "passes" if done2 is not None else f"gets further (now blocked at seq {base_fail})")
            else:
                note("unblock", u, False, "no progress")
        if done_at is None:
            res.drop, res.skill = drop, skill
            note("unblock", None, False, "never reached task done - give up")
            return res

    # ---- 2: truncate after the step where the task first passed ----
    tail = frozenset().union(*units(skill)[done_at + 1:]) if done_at + 1 < len(skill["steps"]) else frozenset()
    if tail:
        cand = try_drop(tail)
        if cand is not None and run(cand)[0]:
            drop, skill = drop | tail, cand
            accepted.append(drop)
            note("truncate", tail, True, f"task already done after step {done_at}")
        else:
            note("truncate", tail, False, "truncated skill does not pass - kept")

    # ---- 3: minimise, back to front: single units, then contiguous blocks of 2..max_block ----
    #      (T2: junk that only works as a group - type a wrong name, Return on the conflict
    #      prompt, F2 again - survives every single-unit drop; dropping the block passes)
    for _round in range(max_rounds):
        changed = False
        for size in range(1, max_block + 1):
            cursor = 1 << 30
            while True:
                us = units(skill)
                starts = [i for i in range(len(us) - size + 1)
                          if max(us[i + size - 1]) < cursor and any(u - drop for u in us[i:i + size])]
                if not starts:
                    break
                i = starts[-1]
                block = frozenset().union(*us[i:i + size])
                cursor = max(us[i + size - 1])  # next window ends before this one's end
                cand = try_drop(block)
                tag = "minimise" if size == 1 else f"block{size}"
                if cand is None:
                    note(tag, block, False, "does not compile")
                    continue
                if run(cand)[0]:
                    drop, skill = drop | block, cand
                    accepted.append(drop)
                    changed = changed or size > 1  # only a block drop can unlock new single drops
                    note(tag, block, True, "still passes")
                else:
                    note(tag, block, False, "needed")
        if not changed or max_block == 1:
            break

    # ---- 4: verify N in a row; walk back through accepted drop sets on failure ----
    for d in reversed(accepted):
        sk = compile_fn(d)
        passes = 0
        for _ in range(verify_n):
            if not run(sk)[0]:
                break
            passes += 1
        note("verify", None, passes == verify_n, f"{passes}/{verify_n} with {len(sk['steps'])} steps")
        if passes == verify_n:
            res.drop, res.skill, res.verified = d, sk, True
            return res
    res.drop, res.skill = drop, skill
    return res
