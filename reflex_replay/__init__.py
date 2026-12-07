"""Reflex: skill compilation and verified replay for computer-use agents (Windows).

    import reflex_replay as rr
    rr.learn(...)   # Claude does the task once, Reflex compiles it into a skill
    rr.run(...)     # replay with zero model calls; only a mismatched step goes back to Claude
"""

__version__ = "0.1.0"

from .sdk import LearnError, LearnResult, RunResult, learn, list_skills, mark, run  # noqa: E402

__all__ = ["learn", "run", "list_skills", "mark", "LearnResult", "RunResult", "LearnError", "__version__"]
