"""Browser driver (Playwright Chromium) - skeleton; Roadmap 4.③ fills it in.

Agreed in docs/DESIGN_PREDICTIVE.md:
  P3 targets  -> page.get_by_role(role, name=label), optionally inside `within` (a container role + name)
  P4 snapshot -> page.locator("body").aria_snapshot(), interactive elements + headings / key text,
                 long lists cut; screenshots only on escalation
  P2 checks   -> the PREDICATES below, all evaluated locally (no model)

The action / predicate names are fixed now so the planner prompt, plan validation and tests can use them.
"""

from __future__ import annotations

from typing import Any, ClassVar

from .base import Driver


class BrowserDriver(Driver):
    kind = "browser"
    ACTIONS: ClassVar[dict[str, str]] = {
        "goto": "open a URL: value = the URL",
        "click": "click the target",
        "set_value": "fill a text box / pick an option of a select: target + value",
        "key": "press a key or combo on the focused element, e.g. Enter, Control+A: value",
        "read": "read the target's text into a variable: target + var; later steps write {$var}",
    }
    PREDICATES: ClassVar[dict[str, str]] = {
        "url_contains": "the page URL contains this text",
        "title_contains": "the page title contains this text",
        "exists": "an element (role + label) is on the page and visible",
        "gone": "an element (role + label) is no longer on the page",
        "text_visible": "this text is visible somewhere on the page",
        "value_equals": "[target, text]: a box's current value is exactly text",
        "count": "[target, n]: exactly n elements match the target (label null = any label)",
    }
    TARGET_KEYS: ClassVar[dict[str, str]] = {
        "within": "{role, label} of a container, when the same role + label appears more than once",
    }
    DEFAULT_TIMEOUT_S = 5.0

    def __init__(self, *_: Any, **__: Any) -> None:
        raise NotImplementedError("BrowserDriver: Roadmap 4.③ (Playwright)")

    def snapshot(self) -> str:
        raise NotImplementedError

    def act(self, step: dict[str, Any]) -> str | None:
        raise NotImplementedError

    def check(self, pred: dict[str, Any], target: dict[str, Any] | None = None) -> bool:
        raise NotImplementedError

    def screenshot(self) -> bytes:
        raise NotImplementedError
