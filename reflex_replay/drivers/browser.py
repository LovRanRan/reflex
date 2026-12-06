"""Browser driver: Playwright Chromium behind the Driver interface (docs/DESIGN_PREDICTIVE.md, Roadmap 4.③).

  P3 targets  -> page.get_by_role(role, name=label, exact) [inside `within`]; label null = any label;
                 a label ending in "…" (cut in the snapshot) matches by prefix; role "text" = visible text
  P4 snapshot -> url + title + aria_snapshot of the page, compressed (compress_aria): link URLs dropped,
                 long texts cut, runs of more than MAX_ITEMS same-role siblings cut
  P2 checks   -> PREDICATES, evaluated locally against the live page (no model)

A target must match exactly one VISIBLE element to be acted on ("绝不盲点", like D2 on the desktop);
several matches -> DriverError asking for `within`. Expectations count visible elements only.
Clicks that open a new tab move the driver to that tab. JS dialogs are dismissed (Playwright default).
"""

from __future__ import annotations

import re
import time
from typing import Any, ClassVar

from .base import Driver, DriverError

MAX_ITEMS = 50       # same-role siblings kept in the snapshot before "… N more" (15 hid a 50-category sidebar)
MAX_TEXT = 160       # characters of a text / name kept in the snapshot
ACT_TIMEOUT_MS = 5000
_TOGGLES = {"checkbox", "radio", "switch", "menuitemcheckbox", "menuitemradio"}
_TRUE = {"true", "on", "yes", "checked", "1"}

# Settling: after an action and before a snapshot, wait until the page's own requests are done and its content
# has stopped changing. domcontentloaded alone let the model see a list still "Loading…" and a table from before
# the last change (full run v1, 2026-12-06: L4 shipped a third order off a stale table).
SETTLE_CAP_S = 3.0        # give up waiting (a page that never goes quiet: polling, tickers)
SETTLE_QUIET_MS = 150     # content unchanged this long = settled; also the least time from an action to a look
STUCK_REQUEST_S = 10.0    # a request open longer than this (long poll, stream) no longer counts
_SETTLE_TYPES = {"fetch", "xhr", "document"}
# last time the page's text or elements changed (attribute changes = animations, ignored)
_MUTATION_JS = """window.__rxMut = performance.now();
new MutationObserver(() => { window.__rxMut = performance.now(); })
  .observe(document, {subtree: true, childList: true, characterData: true});"""


# ---------------- snapshot compression (pure, unit-tested) ----------------
class _Node:
    __slots__ = ("children", "line")

    def __init__(self, line: str) -> None:
        self.line, self.children = line, []


def _unquote(line: str) -> str:
    """aria_snapshot is YAML: a line whose name holds ": " comes single-quoted (- 'link "A: b"':)."""
    m = re.match(r"-\s+'(.*)'(:?)$", line)
    return f"- {m.group(1).replace(chr(39) * 2, chr(39))}{m.group(2)}" if m else line


def _parse(text: str) -> list[_Node]:
    roots: list[_Node] = []
    stack: list[tuple[int, _Node]] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        ind = len(raw) - len(raw.lstrip(" "))
        node = _Node(_unquote(raw.strip()))
        while stack and stack[-1][0] >= ind:
            stack.pop()
        (stack[-1][1].children if stack else roots).append(node)
        stack.append((ind, node))
    return roots


def _role(line: str) -> str:
    m = re.match(r"-\s+([\w/-]+)", line)
    return m.group(1) if m else ""


_LINE = re.compile(r'(-\s+[^\s":]+)(\s+"((?:[^"\\]|\\.)*)")?(.*)$')


def _cut(line: str, n: int) -> str:
    """Cut a long name or trailing text; a cut name ends in … (the driver matches it by prefix)."""
    m = _LINE.match(line)
    if not m:
        return line
    head, name, rest = m.group(1), m.group(3), m.group(4)
    if name is not None and len(name) > n:
        name = name[: n - 1] + "…"
    i = rest.find(": ")
    if i >= 0 and len(rest) - i - 2 > n:
        rest = rest[: i + 2 + n - 1] + "…"
    return head + (f' "{name}"' if name is not None else "") + rest


def compress_aria(text: str, max_items: int = MAX_ITEMS, max_text: int = MAX_TEXT) -> str:
    out: list[str] = []

    def emit(nodes: list[_Node], depth: int) -> None:
        run_role, run = "", 0
        skipped: dict[str, int] = {}
        for nd in nodes:
            if nd.line.startswith("- /url:"):
                continue
            role = _role(nd.line)
            run = run + 1 if role == run_role else 1
            run_role = role
            if run > max_items and role not in ("text", "/placeholder"):
                skipped[role] = skipped.get(role, 0) + 1
                continue
            out.append("  " * depth + _cut(nd.line, max_text))
            emit(nd.children, depth + 1)
        for role, k in skipped.items():
            out.append("  " * depth + f"- … {k} more {role}")

    emit(_parse(text), 0)
    return "\n".join(out)


# ---------------- driver ----------------
class BrowserDriver(Driver):
    kind = "browser"
    ACTIONS: ClassVar[dict[str, str]] = {
        "goto": "open a URL: value = the URL",
        "click": "click the target",
        "set_value": "fill a text box / pick an option of a select (by its text) / tick a checkbox (\"true\" or "
                     "\"false\"): target + value",
        "key": "press a key or combo on the focused element (the last box filled or clicked), e.g. Enter: value",
        "read": "read the target's text into a variable: target + var; later steps write {$var}. "
                "Target role \"text\" + label = an element whose visible text contains label",
    }
    PREDICATES: ClassVar[dict[str, str]] = {
        "url_contains": "the page URL contains this text",
        "title_contains": "the page title contains this text",
        "exists": "an element (role + label) is visible on the page",
        "gone": "no visible element matches (role + label)",
        "text_visible": "this text is visible somewhere on the page",
        "value_equals": "[target, text]: a box's value (a select's chosen option text) is exactly text",
        "count": "[target, n]: exactly n visible elements match the target (label null = any label)",
    }
    TARGET_KEYS: ClassVar[dict[str, str]] = {
        "within": "a container to look inside when the same role + label appears more than once: "
                  "{\"role\": ..., \"label\": ...} or {\"role\": \"listitem\", \"text\": \"text it contains\"}",
    }
    DEFAULT_TIMEOUT_S = 5.0

    def __init__(self, url: str | None = None, headless: bool = True, viewport: tuple[int, int] = (1280, 800),
                 slow_mo_ms: int = 0) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch(headless=headless, slow_mo=slow_mo_ms)
            self.context = self._browser.new_context(viewport={"width": viewport[0], "height": viewport[1]})
            self.context.set_default_timeout(ACT_TIMEOUT_MS)
            self.context.add_init_script(_MUTATION_JS)
            self._inflight: dict[Any, float] = {}
            # plain functions, not bound methods: Playwright tags its handlers
            self.context.on("request", lambda r: self._inflight.__setitem__(r, time.monotonic())
                            if r.resource_type in _SETTLE_TYPES else None)
            self.context.on("requestfinished", lambda r: self._inflight.pop(r, None))
            self.context.on("requestfailed", lambda r: self._inflight.pop(r, None))
            self.page = self.context.new_page()
            self._new_pages: list[Any] = []
            self.context.on("page", lambda pg: self._new_pages.append(pg))  # a plain function: Playwright tags it
            self._acted = 0.0  # time.monotonic() when the last action returned
            if url:
                self.page.goto(url, wait_until="domcontentloaded")
                self._acted = time.monotonic()
        except Exception:
            self._pw.stop()
            raise

    # ---- locating ----
    def _scope(self, within: Any) -> Any:
        if within is None:
            return self.page
        if not isinstance(within, dict) or not isinstance(within.get("role"), str):
            raise DriverError(f"within must be {{role, label}} or {{role, text}}, got {within!r}")
        loc = self._by_role(self.page, within["role"], within.get("label"))
        if within.get("text"):
            loc = loc.filter(has_text=within["text"])
        return loc

    @staticmethod
    def _by_role(scope: Any, role: str, label: str | None) -> Any:
        if role == "text":
            if not label:
                raise DriverError('role "text" needs a label (the text to find)')
            return scope.get_by_text(label.rstrip("…"))
        if label is None:
            return scope.get_by_role(role)
        if label.endswith("…"):
            return scope.get_by_role(role, name=re.compile("^" + re.escape(label[:-1])))
        return scope.get_by_role(role, name=label, exact=True)

    def _locator(self, target: dict[str, Any]) -> Any:
        if not isinstance(target, dict) or not isinstance(target.get("role"), str):
            raise DriverError(f"bad target {target!r}")
        return self._by_role(self._scope(target.get("within")), target["role"], target.get("label")) \
            .filter(visible=True)

    def _one(self, target: dict[str, Any]) -> Any:
        loc = self._locator(target)
        n = loc.count()
        if n == 1:
            return loc
        what = f"{target['role']} {target.get('label')!r}"
        if n == 0:
            raise DriverError(f"no visible {what}")
        raise DriverError(f"{n} visible matches for {what}; add \"within\" to say which one")

    # ---- Driver ----
    def _sync_page(self) -> None:
        """Follow a tab the page opened (target=_blank, window.open); fall back if ours was closed."""
        from playwright.sync_api import Error as PwError

        if self._new_pages:
            self.page = self._new_pages[-1]
            self._new_pages.clear()
            try:
                self.page.wait_for_load_state("domcontentloaded")
            except PwError:
                if not self.page.is_closed():  # a popup that closed itself is no error
                    raise
        if self.page.is_closed() and self.context.pages:
            self.page = self.context.pages[-1]

    def _pause(self, ms: float) -> None:
        """Let the page run for ms; if our tab closes meanwhile (a popup's Save button), go back to the last one."""
        from playwright.sync_api import Error as PwError

        try:
            self.page.wait_for_timeout(ms)
        except PwError:
            if not self.page.is_closed():
                raise
            time.sleep(0.05)
            self._sync_page()

    def _settle(self, cap_s: float = SETTLE_CAP_S, quiet_ms: float = SETTLE_QUIET_MS) -> None:
        """Wait (at most cap_s) until no fetch / XHR / document request is open and the page's content has not
        changed for quiet_ms. page.wait_for_timeout, not time.sleep: sync Playwright only takes in browser
        events (request finished, navigation) inside its own calls."""
        from playwright.sync_api import Error as PwError

        end = time.monotonic() + cap_s
        while True:
            self._sync_page()
            now = time.monotonic()
            for r in [r for r, t in self._inflight.items() if now - t >= STUCK_REQUEST_S]:
                self._inflight.pop(r, None)
            if not self._inflight:
                try:
                    if self.page.evaluate("() => performance.now() - (window.__rxMut ?? 0)") >= quiet_ms:
                        return
                except PwError:  # navigating right now
                    pass
            if now >= end:
                return
            self._pause(50)

    def _after_action(self) -> bool:
        """Before looking at the page (snapshot, read): give the last action SETTLE_QUIET_MS to show its effect,
        then settle; False = that time had passed already. _settle alone counts quiet time from before the action: a page that was idle and re-renders
        15 ms after a click (TodoMVC's filter links) passed as settled, and the planner got the old list
        (skill replay of P3, 2026-12-06: every answer call saw the completed todo still listed)."""
        self._sync_page()
        left = SETTLE_QUIET_MS - (time.monotonic() - self._acted) * 1000
        if left <= 0:
            return False
        self._pause(left)
        self._settle()
        return True

    def snapshot(self) -> str:
        from playwright.sync_api import Error as PwError

        if not self._after_action():  # a read skips this: on a page that never goes quiet each would cost 3 s
            self._settle()
        for attempt in (0, 1):
            try:
                self.page.wait_for_load_state("domcontentloaded")
                tree = self.page.locator("body").aria_snapshot()
                return f"url: {self.page.url}\ntitle: {self.page.title()}\n{compress_aria(tree)}"
            except PwError:  # navigating right now
                if attempt:
                    raise
                self._pause(300)
                self._sync_page()
        raise AssertionError("unreachable")

    def act(self, step: dict[str, Any]) -> str | None:
        if step["action"] == "read":
            self._after_action()
            return self._act(step)
        out = self._act(step)
        self._acted = time.monotonic()
        self._settle()
        return out

    def _act(self, step: dict[str, Any]) -> str | None:
        from playwright.sync_api import Error as PwError

        a = step["action"]
        self._sync_page()
        try:
            if a == "goto":
                self.page.goto(step["value"], wait_until="domcontentloaded")
                return None
            if a == "key":
                self.page.keyboard.press(step["value"])
                return None
            loc = self._one(step["target"])
            if a == "click":
                loc.click()
                return None
            if a == "set_value":
                self._set(loc, step["target"]["role"], step["value"])
                return None
            if a == "read":
                tag = loc.evaluate("e => e.tagName")
                got = loc.input_value() if tag in ("INPUT", "TEXTAREA", "SELECT") else loc.inner_text()
                return " ".join(got.split())
        except PwError as e:
            raise DriverError(str(e).splitlines()[0][:300]) from e
        raise DriverError(f"unsupported action {a!r}")

    def _set(self, loc: Any, role: str, value: str) -> None:
        if role in _TOGGLES:
            loc.set_checked(value.strip().lower() in _TRUE)
        elif loc.evaluate("e => e.tagName") == "SELECT":
            try:
                loc.select_option(label=value)
            except Exception:  # noqa: BLE001 - not an option label: try it as an option value
                loc.select_option(value=value)
        else:
            loc.fill(value)

    def check(self, pred: dict[str, Any], target: dict[str, Any] | None = None) -> bool:
        from playwright.sync_api import Error as PwError

        (kind, arg), = pred.items()
        res = lambda t: target if t == "@target" else t
        try:
            self._sync_page()
            if kind == "url_contains":
                return str(arg) in self.page.url
            if kind == "title_contains":
                return str(arg) in self.page.title()
            if kind == "exists":
                return self._locator(res(arg)).count() > 0
            if kind == "gone":
                return self._locator(res(arg)).count() == 0
            if kind == "text_visible":
                return self.page.get_by_text(str(arg)).filter(visible=True).count() > 0
            if kind == "count":
                return self._locator(res(arg[0])).count() == int(arg[1])
            if kind == "value_equals":
                loc = self._locator(res(arg[0]))
                if loc.count() != 1:
                    return False
                toggle, got = loc.evaluate(
                    "e => (e.type === 'checkbox' || e.type === 'radio') ? [true, String(e.checked)]"
                    " : [false, e.tagName === 'SELECT' ? (e.options[e.selectedIndex]?.text ?? '')"
                    " : ('value' in e ? e.value : e.innerText)]")
                want = str(arg[1])
                if toggle:  # "on" / "checked" / "yes" mean ticked, as in set_value
                    want = "true" if want.strip().lower() in _TRUE else "false"
                return " ".join(str(got).split()) == " ".join(want.split())
        except PwError:  # page navigating / context destroyed: not there yet
            return False
        raise DriverError(f"unknown expectation {kind!r}")

    def sleep(self, seconds: float) -> None:
        # sync Playwright only processes browser events (navigation -> page.url) inside its own calls;
        # time.sleep would leave page.url stale forever
        self.page.wait_for_timeout(seconds * 1000)

    def screenshot(self) -> bytes:
        return self.page.screenshot()

    def close(self) -> None:
        try:
            self._browser.close()
        finally:
            self._pw.stop()
