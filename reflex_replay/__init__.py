"""Reflex: skill compilation and verified replay for computer-use agents (Windows).

    import reflex_replay as rr
    rr.learn(...)   # Claude does the task once, Reflex compiles it into a skill
    rr.run(...)     # replay with zero model calls; only a mismatched step goes back to Claude
    rr.learn(..., url="https://...")   # the same for a website, in a browser in the background
"""

__version__ = "0.2.0"

from .logins import log_in, log_out  # noqa: E402
from .sdk import LearnError, LearnResult, NeedsLogin, NeedsOK, RunResult, learn, list_skills, mark, run  # noqa: E402

__all__ = ["learn", "run", "list_skills", "mark", "LearnResult", "RunResult", "LearnError", "NeedsOK",
           "NeedsLogin", "log_in", "log_out", "__version__"]
