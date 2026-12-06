"""Driver interface shared by the browser and the desktop (docs/DESIGN_PREDICTIVE.md P9).

The predictive executor (reflex_replay/predict) only talks to a Driver:
  snapshot()            -> the current UI as text (accessibility tree), for the planner
  act(step)             -> run one step (same step dict as a skill step); a `read` step returns the text
  check(pred, target)   -> one expectation, e.g. {"exists": {...}} / {"url_contains": "page=2"}
  wait(preds, target, timeout_s) -> the expectations still unmet when time ran out ([] = all met)
  screenshot()          -> PNG bytes, only when the planner needs to see the screen (escalation)

Targets are semantic (P3): {"role": ..., "label": ...} - the accessible role + name, the same pair a
skill target uses ("label" = Playwright's `name`). "@target" inside an expectation = the step's target.

A driver raises DriverError for anything the plan should hear about (target ambiguous, action refused);
the executor turns it into a mismatch and goes back to the model. Any other exception is a crash.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, ClassVar


class DriverError(Exception):
    """A step could not run as written (not a crash): the planner gets the message."""


class Driver(ABC):
    kind: str = ""
    # action -> one-line description for the planner prompt (the names match skill step actions)
    ACTIONS: ClassVar[dict[str, str]] = {}
    # expectation kind -> one-line description for the planner prompt (P2: a fixed set, checked locally)
    PREDICATES: ClassVar[dict[str, str]] = {}
    # extra keys a target may carry besides role + label (e.g. "within" on the web, "window_app" on desktop)
    TARGET_KEYS: ClassVar[dict[str, str]] = {}
    # the planner prompt's rule on what to expect; EXPECT_OPTIONAL: a step may have none ("expect": [])
    EXPECT_RULE: str = (
        "- Every step except read has at least one expectation. Expect only what must be true if the step worked:\n"
        "  prefer a URL / title change, an element appearing or disappearing, a box's value. No guessed texts.")
    EXPECT_OPTIONAL: bool = False
    DEFAULT_TIMEOUT_S: float = 3.0
    POLL_S: float = 0.1

    @abstractmethod
    def snapshot(self) -> str: ...

    @abstractmethod
    def act(self, step: dict[str, Any]) -> str | None: ...

    @abstractmethod
    def check(self, pred: dict[str, Any], target: dict[str, Any] | None = None) -> bool: ...

    @abstractmethod
    def screenshot(self) -> bytes: ...

    def wait(self, preds: list[dict[str, Any]], target: dict[str, Any] | None,
             timeout_s: float) -> list[dict[str, Any]]:
        """Poll until every expectation holds; return the ones still unmet at the timeout."""
        t0 = time.perf_counter()
        while True:
            pending = [p for p in preds if not self.check(p, target)]
            if not pending or time.perf_counter() - t0 >= timeout_s:
                return pending
            self.sleep(self.POLL_S)

    def sleep(self, seconds: float) -> None:
        """Pause between polls; a driver whose state arrives as events overrides it (Playwright)."""
        time.sleep(seconds)

    def close(self) -> None:
        pass

    def __enter__(self) -> Driver:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
