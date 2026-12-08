"""Browser driver: Playwright Chromium behind the Driver interface (docs/DESIGN_PREDICTIVE.md, Roadmap 4.③).

  P3 targets  -> page.get_by_role(role, name=label) [inside `within`], the whole name, icon-font characters
                 ignored; label null = any label; "…" in a label (cut in the snapshot) stands for anything;
                 role "text" = visible text; within role "card" = the smallest box with a text and the target;
                 role "clickable" = an area that reacts to clicks but is no button or link for the browser;
                 a field without a name goes by the text next to it
  P4 snapshot -> url + title + aria_snapshot of the page, compressed (compress_aria): link URLs dropped,
                 long texts cut in the middle (not on a small page), runs of more than MAX_ITEMS same-role
                 siblings cut
  P2 checks   -> PREDICATES, evaluated locally against the live page (no model)

A target must match exactly one VISIBLE element to be acted on ("绝不盲点", like D2 on the desktop);
several matches -> DriverError asking for `within`. Expectations count visible elements only.
Clicks that open a new tab move the driver to that tab. JS dialogs are dismissed (Playwright default).
With a login (profile, stay_on: DESIGN_PREDICTIVE §11) the run may only use that one website. A link, form or address
that leads elsewhere is refused before anything is sent; a page that gets there by itself is left again and never shown.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlsplit

from ..logins import belongs
from .base import Driver, DriverError

MAX_ITEMS = 50       # same-role siblings kept in the snapshot before "… N more" (15 hid a 50-category sidebar)
MAX_TEXT = 160       # characters of a text / name kept in the snapshot
# Texts (not names) may be longer as long as the whole snapshot stays small (BENCH_WEB §8.5: on a page of 1300 characters
# the one long text lost the number that was asked for)
SMALL_PAGE = 8000
LONG_TEXTS = (4000, 1000, 400)
ACT_TIMEOUT_MS = 5000
OPTION_WAIT_S = 1.5  # for an option that is not in the select yet (a skill with an old choice lost 10 s here, BENCH_WEB §8.10)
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

# ---------------- clickable areas ----------------
# A <div> with a click handler has no role, so the accessibility tree does not show it (BENCH_WEB §8.5: a coffee shop where
# you click a cup). An area counts if it listens for clicks itself (React sets an empty onclick) or has the hand cursor of
# its own. Only plain elements: no real control, none inside it or around it. Of nested areas only the innermost.
_LISTEN_JS = """(() => { const add = EventTarget.prototype.addEventListener, seen = window.__rxClick = new WeakSet();
  EventTarget.prototype.addEventListener = function (type) {
    if (type === 'click' && this instanceof Element) seen.add(this);
    return add.apply(this, arguments); }; })();"""
_AREAS_JS = r"""(() => {
  const PLAIN = 'div, span, p, a:not([href]), i, b, em, strong, small, svg, section, article, figure, img[alt=""], img:not([alt])';
  const REAL = 'a[href], area[href], button, input, select, textarea, label, summary, option, audio, video, iframe, ' +
    '[contenteditable=""], [contenteditable=true], ' + ['button', 'link', 'checkbox', 'radio', 'switch', 'tab', 'menuitem',
    'menuitemcheckbox', 'menuitemradio', 'option', 'combobox', 'listbox', 'textbox', 'searchbox', 'slider', 'spinbutton',
    'treeitem', 'gridcell'].map(r => `[role=${r}]`).join(', ');
  const name = e => (e.getAttribute('aria-label') || e.getAttribute('title') || e.innerText ||
    e.querySelector('img[alt]:not([alt=""])')?.alt || e.querySelector('title')?.textContent || '').replace(/\s+/g, ' ').trim();
  const hand = e => getComputedStyle(e).cursor === 'pointer';
  const big = e => { const r = e.getBoundingClientRect(); return r.width >= 8 && r.height >= 8; };
  const is = e => e.matches(PLAIN) && !e.hasAttribute('role') && (window.__rxClick?.has(e) || e.onclick ||
    (hand(e) && !(e.parentElement && hand(e.parentElement)))) && !e.closest(REAL + ', [aria-hidden=true]') &&
    !e.querySelector(REAL) && big(e) && e.checkVisibility({visibilityProperty: true}) && name(e).length <= 300;
  const all = root => { const a = [...root.querySelectorAll(PLAIN)].filter(is);
    return a.filter((e, i) => !(a[i + 1] && e.contains(a[i + 1]))); };  // document order: what is inside comes next
  return {name, all};
})()"""
_AREA_ENGINE = f"""{{
  queryAll(root, want) {{ const {{name, all}} = {_AREAS_JS}, re = want && new RegExp(want);
    return all(root).filter(e => !re || re.test(name(e))); }},
  query(root, want) {{ return this.queryAll(root, want)[0]; }} }}"""

# ---------------- fields without a name ----------------
# A box whose label is only a text next to it has no name, so the model sees which one it wants but cannot say so (BENCH_WEB
# §8.9: 4 of 8 forms). Such a field goes by the nearest text before it in the document that is also next to it on the
# screen: on its left, or right above. A checkbox or radio: the text right after it. Not a name: text without letters, of a button,
# of another field's label, a unit that follows another field ("[ ] kg"), more than 80 characters. Several fields of one
# kind behind one text (a phone number in three boxes): "Phone", "Phone (2)". A name that another field really has is not
# given. The same name from two texts (a card each) stays twice; the driver then asks for `within`.
_FIELD_ROLES = {"textbox", "searchbox", "combobox", "listbox", "spinbutton", "slider", "checkbox", "radio", "switch"}
_FIELDS_JS = r"""(() => {
  const FIELD = 'input:not([type=hidden], [type=submit], [type=button], [type=reset], [type=image], [type=file]), textarea, select, ' +
    '[contenteditable=""], [contenteditable=true], [role=textbox], [role=searchbox], [role=combobox], [role=spinbutton], [role=slider]';
  const SKIP = 'script, style, noscript, select, textarea, button, [role=button], [role=combobox], [role=listbox], [contenteditable=""], [contenteditable=true]';
  const clean = s => (s ?? '').replace(/[\s\ue000-\uf8ff\u200b\ufeff]+/g, ' ').trim();
  const shown = e => e.checkVisibility({visibilityProperty: true});
  const texts = root => { const out = [], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) if (/\p{L}/u.test(w.currentNode.data) && !w.currentNode.parentElement?.closest(SKIP)) out.push(w.currentNode);
    return out; };
  const own = e => clean((e.getAttribute('aria-labelledby') ?? '').split(/\s+/).map(i => i && document.getElementById(i)?.textContent).join(' ')) ||
    clean(e.getAttribute('aria-label')) || clean([...(e.labels ?? [])].flatMap(texts).map(t => t.data).join(' ')) ||
    clean(e.title) || clean(e.getAttribute('placeholder') ?? e.getAttribute('aria-placeholder'));
  const toggle = e => ['checkbox', 'radio'].includes(e.type);
  const kind = e => toggle(e) ? e.type : e.matches('select, [role=combobox], [list]') ? 'select' :
    ['number', 'range', 'search'].includes(e.type) ? e.type : e.getAttribute('role') ?? 'text';
  const line = (a, b) => Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) >= Math.min(a.height, b.height) / 2;
  // the whole label around a piece of text: "<a>First Ball</a><b>*</b>:"
  const label = t => { let best = t;
    for (let e = t.parentElement; e && e !== document.body; e = e.parentElement) {
      if (e.querySelector(FIELD + ', button, [role=button], [role=switch]') || clean(e.innerText).length > 80) break;
      best = e;
      if (!getComputedStyle(e).display.startsWith('inline')) break; }
    return best; };
  return () => {                                                                    // -> Map(field -> name)
    const names = new Map(), all = [...document.querySelectorAll(FIELD)].filter(e => {
      const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 && shown(e); });
    const bare = all.filter(e => !own(e));
    if (!bare.length) return names;
    const list = texts(document.body), memo = new Map(), before = (a, b) => a.compareDocumentPosition(b) & 4;
    const box = t => { if (!memo.has(t)) { const g = document.createRange(); g.selectNodeContents(t);
      const b = g.getBoundingClientRect(); memo.set(t, b.width > 0 && b.height > 0 && shown(t.parentElement) ? b : null); }
      return memo.get(t); };
    const taken = new Set(all.map(e => kind(e) + '|' + own(e))), count = new Map();
    for (const e of bare) {
      const f = e.getBoundingClientRect();
      let lo = 0, hi = list.length;                                                 // list[lo] = the first text after e
      while (lo < hi) { const m = (lo + hi) >> 1; if (before(list[m], e)) lo = m + 1; else hi = m; }
      const fits = t => { const b = box(t), l = t.parentElement.closest('label');
        return b && clean(t.data).length <= 80 && !(l?.control && l.control !== e) && b; };
      const after = t => { const b = fits(t); return b && line(b, f) && b.left >= f.left && b.left - f.right <= 40; };
      let closed = false;                                                           // a unit on the left: what is before it is not e's
      const unit = (b, gap) => all.some(o => { if (o === e) return false;
        const q = o.getBoundingClientRect(), d = b.left - q.right; return line(q, b) && d > -4 && d <= 16 && d < gap - 4; });
      const next = t => { const b = fits(t); if (!b) return false;
        if (!line(b, f)) return !toggle(e) && b.bottom <= f.top + 6 && f.top - b.bottom <= 48 && b.left < f.right &&
          b.right > f.left && !unit(b, 99);
        const gap = f.left - b.right;
        if (closed || gap < -4 || gap > 400) return false;
        closed = unit(b, gap);
        return !closed; };
      const t = (toggle(e) && list.slice(lo, lo + 1).find(after)) || list.slice(Math.max(0, lo - 25), lo).reverse().find(next);
      if (!t) continue;
      const src = label(t), name = clean(src.innerText ?? src.data).replace(/[\s:*]+$/, '');
      if (!name || taken.has(kind(e) + '|' + name)) continue;
      if (!count.has(src)) count.set(src, {});
      const c = count.get(src), n = c[kind(e)] = (c[kind(e)] ?? 0) + 1;
      names.set(e, n > 1 ? `${name} (${n})` : name); }
    return names; };
})()"""
_FIELD_ENGINE = f"""{{
  queryAll(root, want) {{ const re = new RegExp(want);
    return [...{_FIELDS_JS}()].filter(([e, n]) => root.contains(e) && re.test(n)).map(([e]) => e); }},
  query(root, want) {{ return this.queryAll(root, want)[0]; }} }}"""

# For the moment of the snapshot areas are buttons with a marked name, and nameless fields have their name; _AREA_OFF puts
# the page back as it was.
_AREA_MARK = "rx-area:"
_AREA_ON = f"""() => {{ const {{name, all}} = {_AREAS_JS}, fields = {_FIELDS_JS}();
  const areas = all(document).map(e => [e, '{_AREA_MARK}' + name(e), true]);
  window.__rxArea = [...areas, ...fields].map(([e, n, area]) => [e, n, area, e.getAttribute('aria-label')]);
  for (const [e, n, area] of window.__rxArea) {{ if (area) e.setAttribute('role', 'button'); e.setAttribute('aria-label', n); }}
  return window.__rxArea.length; }}"""
_AREA_OFF = """() => { for (const [e, , area, label] of window.__rxArea ?? []) { if (area) e.removeAttribute('role');
  if (label === null) e.removeAttribute('aria-label'); else e.setAttribute('aria-label', label); }
  delete window.__rxArea; }"""

# ---------------- names and texts ----------------
# Icon fonts draw private-use characters, and those are part of a button's name ("\uf07a Add to cart"). The model leaves
# them out, so the snapshot does too, and they match like a space (BENCH_WEB §8.2: a shop where no button could be clicked).
_ICONS = re.compile("[\ue000-\uf8ff\u200b\ufeff\U000f0000-\U0010fffd]+")
# one space or icon, for the browser's regex engine: above U+FFFF two code units
_GAP = r"(?:[\s\ue000-\uf8ff\u200b\ufeff]|[\udb80-\udbff][\udc00-\udfff])"


def _clean(s: str) -> str:
    return " ".join(_ICONS.sub(" ", s).split())


def _pattern(s: str, gap: str) -> str:
    """s as a regex: gap between its words, "…" = anything. ASCII signs go as \\xNN: none can end Playwright's selector."""
    word = lambda w: "".join(c if c.isalnum() or ord(c) > 127 else f"\\x{ord(c):02x}" for c in w)
    return r"[\s\S]*".join(gap.join(map(word, _clean(p).split())) for p in s.split("…"))


# Which of the elements share a box with the text (within role "card"). For each one: its nearest ancestor that holds the
# text (spaces do not count); the innermost of these boxes win. Two in one box, or two such boxes, are both returned, and
# the driver refuses. No guessing when the text's own card has no such button: a box that reaches across cards does not count.
_CARD_JS = r"""(els, want) => {
  const squash = s => (s ?? '').replace(/[\s\ue000-\uf8ff\u200b\ufeff]|[\udb80-\udbff][\udc00-\udfff]/g, '').toLowerCase();
  const memo = new Map(), w = squash(want);
  const text = e => memo.get(e) ?? (memo.set(e, squash(e.innerText)), memo.get(e));
  const alike = (a, b) => a.tagName === b.tagName &&
    ([...a.classList].some(c => b.classList.contains(c)) || (!a.classList.length && !b.classList.length));
  if (!w) return [];
  const box = els.map(e => { while (e && !text(e).includes(w)) e = e.parentElement; return e; });
  const PAGE = 'body, html, main, [role=main]', PART = 'main, nav, aside, footer, dialog, [role=main], [role=dialog]';
  return els.map((_, i) => i).filter(i => {
    const e = els[i], b = box[i];
    if (!b || box.some(o => o && o !== b && b.contains(o))) return false;
    if (b === e) return true;
    if (b.matches(PAGE) || b.querySelector('main, [role=main]') || text(b).length > MAX) return false;
    let c = e;                                    // the box's child that holds the element
    for (; c.parentElement !== b; c = c.parentElement) if (c.matches(PART)) return false;
    if (c.matches(PART)) return false;
    const kids = [...b.children], t = kids.find(k => text(k).includes(w));
    if (!t) return true;
    if (alike(t, c) && text(c) !== text(e)) return false;                       // another card of the same list
    const [lo, hi] = [kids.indexOf(t), kids.indexOf(c)].sort((x, y) => x - y);  // a list without cards: the next heading
    return !(t.matches('h1, h2, h3, h4, h5, h6, dt') && kids.slice(lo + 1, hi).some(k => k.tagName === t.tagName));
  });
}""".replace("MAX", "2000")

# A checkbox / radio without any size whose label is on the screen: the tree shows it and people click its label, so it
# counts as visible (BENCH_WEB §8.9: "Non-metric" was in the tree and never found).
_LABELED_ENGINE = """{
  queryAll(root) { const size = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    const on = e => e.checkVisibility({visibilityProperty: true});
    return [...root.querySelectorAll('input[type=checkbox], input[type=radio]')].filter(e =>
      !size(e) && on(e) && [...e.labels].some(l => size(l) && on(l))); },
  query(root) { return this.queryAll(root)[0]; } }"""

# A checkbox / radio that is not what a click there would hit (drawn over by its own label, or hidden next to it): the
# point of its label to click instead, as a person would. null = click it as usual, also when something else covers both.
_TOGGLE_JS = """e => {
  const labels = [...(e.labels ?? [])];
  if (!labels.length) return null;
  labels[0].scrollIntoView({block: 'nearest', behavior: 'instant'});
  const hit = r => { const x = r.x + r.width / 2, y = r.y + r.height / 2; return [x, y, document.elementFromPoint(x, y)]; };
  const me = hit(e.getBoundingClientRect());
  if (me[2] === e) return null;
  const at = [me, ...labels.flatMap(l => [l, ...l.querySelectorAll('*')].flatMap(x => [...x.getClientRects()].map(hit)))]
    .find(([, , t]) => t && labels.some(l => l.contains(t)) && !t.closest('a, button'));
  return at ? at.slice(0, 2) : null;
}"""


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


def _cut(line: str, n: int, text: int | None = None) -> str:
    """Cut a long name (n) or trailing text (text, default n) in the middle: a price often comes last. Icon characters go."""
    mid = lambda s, n=n: s if len(s) <= n else s[: n - 1 - n // 3] + "…" + s[-(n // 3):]
    m = _LINE.match(line)
    if not m:
        return line
    head, name, rest = m.group(1), m.group(3), m.group(4)
    area = head == "- button" and name is not None and name.startswith(_AREA_MARK)
    if area:
        head, name = "- clickable", name[len(_AREA_MARK):]
    i = rest.find(": ")
    if area and i >= 0 and "".join(rest[i + 2:].strip('"').split()).lower() == "".join(name.split()).lower():
        rest, i = "", -1  # the text is the name
    if name is not None:
        name = mid(_clean(name))
    if i >= 0:
        rest = rest[: i + 2] + mid(_clean(rest[i + 2:]) if _ICONS.search(rest) else rest[i + 2:], text or n)
    return head + (f' "{name}"' if name is not None else "") + rest


def compress_aria(text: str, max_items: int = MAX_ITEMS, max_text: int = MAX_TEXT, long_text: int | None = None) -> str:
    """long_text: limit for texts that are not names (default max_text)."""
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
            out.append("  " * depth + _cut(nd.line, max_text, long_text))
            emit(nd.children, depth + 1)
        for role, k in skipped.items():
            out.append("  " * depth + f"- … {k} more {role}")

    emit(_parse(text), 0)
    return "\n".join(out)


def page_tree(text: str) -> str:
    """compress_aria with texts as long as a small page allows."""
    for n in LONG_TEXTS:
        out = compress_aria(text, long_text=n)
        if len(out) <= SMALL_PAGE:
            return out
    return compress_aria(text)


# ---------------- driver ----------------
# A page that asks to log in: a password box, or a login address with a box for the name (the password comes next).
_LOGIN_JS = r"""() => {
  const seen = q => [...document.querySelectorAll(q)].some(e => {
    const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility({visibilityProperty: true, opacityProperty: true}); });
  return seen('input[type=password]') || (
    /(^|[\/._-])(log-?_?in|log-?_?on|sign-?_?in|sign-?_?on|sso|identifier)([\/._-]|$)/i.test(location.pathname) &&
    seen('input[type=email], input[autocomplete*=username], input[autocomplete*=email], input[name*=user i], ' +
         'input[name*=email i], input[name*=login i], input[name=identifier]')); }"""
# Where a click on this element / Enter in this box would lead by itself: a link's address, or a form's
_LEADS_JS = """e => { const a = e.closest('a[href], area[href]'); if (a) return a.href;
  const b = e.closest('button, input'); const f = b && b.form; if (!f) return null;
  if (b.tagName === 'BUTTON' ? b.type !== 'submit' : !KEY && !['submit', 'image'].includes(b.type)) return null;
  return b.hasAttribute('formaction') ? b.formAction : new URL(f.getAttribute('action') || '', document.baseURI).href; }"""


class LoginPage(Exception):
    """The page asks to log in, or the site sent the browser to another one to do so. Only with stay_on."""


class PasswordBox(Exception):
    """A step would type into a password box. Only with passwords=False."""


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
                  "{\"role\": ..., \"label\": ...} or {\"role\": \"listitem\", \"text\": \"text it contains\"}. "
                  "If the tree shows no container around them (product cards are often plain boxes): "
                  "{\"role\": \"card\", \"text\": \"Blue Shirt\"} = the smallest box that holds this text and the target",
    }
    DEFAULT_TIMEOUT_S = 5.0

    def __init__(self, url: str | None = None, headless: bool = True, viewport: tuple[int, int] = (1280, 800),
                 slow_mo_ms: int = 0, channel: str | None = None, profile: Path | None = None,
                 stay_on: str | None = None, passwords: bool = True) -> None:
        """channel: an installed browser ("chrome", "msedge") instead of Playwright's. profile: run in this browser
        profile (a login, logins.py). stay_on: only this website and its subdomains; everything else is refused.
        passwords=False: raise PasswordBox instead of typing into a password box."""
        from playwright.sync_api import sync_playwright

        self.stay_on, self.passwords = stay_on, passwords
        self._pw = sync_playwright().start()
        try:
            self._pw.selectors.register("rxarea", _AREA_ENGINE)
            self._pw.selectors.register("rxfield", _FIELD_ENGINE)
            self._pw.selectors.register("rxlabeled", _LABELED_ENGINE)
            view = {"width": viewport[0], "height": viewport[1]}
            if profile:
                self.context = self._pw.chromium.launch_persistent_context(
                    str(profile), channel=channel, headless=headless, slow_mo=slow_mo_ms, viewport=view)
            else:
                self.context = self._pw.chromium.launch(channel=channel, headless=headless,
                                                        slow_mo=slow_mo_ms).new_context(viewport=view)
            self._browser = self.context.browser
            self.context.set_default_timeout(ACT_TIMEOUT_MS)
            self.context.add_init_script(_MUTATION_JS)
            self.context.add_init_script(_LISTEN_JS)
            self._inflight: dict[Any, float] = {}
            # plain functions, not bound methods: Playwright tags its handlers
            self.context.on("request", lambda r: self._inflight.__setitem__(r, time.monotonic())
                            if r.resource_type in _SETTLE_TYPES else None)
            self.context.on("requestfinished", lambda r: self._inflight.pop(r, None))
            self.context.on("requestfailed", lambda r: self._inflight.pop(r, None))
            for old in self.context.pages[1:]:  # a profile that opens last time's tabs
                old.close()
            self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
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
        if within.get("text"):  # the tree puts spaces where the page has none ("1960 Rome" + "details"): they do not count
            loc = loc.filter(has_text=re.compile(_pattern(within["text"], _GAP + "*"), re.IGNORECASE))
        return loc

    @staticmethod
    def _by_role(scope: Any, role: str, label: str | None) -> Any:
        if role == "text":
            if not label:
                raise DriverError('role "text" needs a label (the text to find)')
            label = label.rstrip("…")
            # cut in the tree: often the texts of several elements, with spaces the page does not have
            return scope.get_by_text(re.compile(_pattern(label, _GAP + "*"), re.IGNORECASE) if "…" in label else label)
        if role == "clickable":
            return scope.locator("rxarea=" + ("" if label is None else f"^{_GAP}*{_pattern(label, _GAP + '+')}{_GAP}*$"))
        if label is None:
            return scope.get_by_role(role)
        name = f"^{_GAP}*{_pattern(label, _GAP + '+')}{_GAP}*$"
        loc = scope.get_by_role(role, name=re.compile(name))
        if role in _FIELD_ROLES and label.strip():
            loc = loc.or_(scope.get_by_role(role).and_(scope.locator("rxfield=" + name)))
        return loc

    def _seen(self, loc: Any, role: str) -> Any:
        seen = loc.filter(visible=True)
        return seen.or_(loc.and_(self.page.locator("rxlabeled=x"))) if role in _TOGGLES else seen

    def _locator(self, target: dict[str, Any]) -> Any:
        if not isinstance(target, dict) or not isinstance(target.get("role"), str):
            raise DriverError(f"bad target {target!r}")
        within = target.get("within")
        if not isinstance(within, dict) or within.get("role") != "card":
            return self._seen(self._by_role(self._scope(within), target["role"], target.get("label")), target["role"])
        if not (within.get("text") or "").strip():
            raise DriverError('within role "card" needs a text')
        hits = self._seen(self._by_role(self.page, target["role"], target.get("label")), target["role"])
        loc = None
        for i in hits.evaluate_all(_CARD_JS, within["text"]):
            loc = hits.nth(i) if loc is None else loc.or_(hits.nth(i))
        return loc or hits.filter(has_text=re.compile("(?!)"))  # none

    def _one(self, target: dict[str, Any]) -> Any:
        loc = self._locator(target)
        n = loc.count()
        if n > 1 and target["role"] == "text" and target.get("label") and not target.get("within"):
            exact = self.page.get_by_text(target["label"], exact=True).filter(visible=True)
            if exact.count() == 1:  # "L" is also in "XL" and "Blue"
                return exact
        if n == 1:  # a card's button was found by position: hold on to the element itself
            return loc.element_handle() if (target.get("within") or {}).get("role") == "card" else loc
        what = f"{target['role']} {target.get('label')!r}"
        if n == 0:
            raise DriverError(f"no visible {what}")
        raise DriverError(f"{n} visible matches for {what}; " + (
            'give "within" more text of the right one' if target.get("within") else 'add "within" to say which one'))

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

    # ---- one website only (stay_on) ----
    def _outside(self, url: str) -> str:
        """The host if url is not on the website this run may use, else ''."""
        u = urlsplit(url)
        if not self.stay_on or u.scheme in ("about", "javascript") or \
                (u.scheme in ("http", "https") and belongs(u.hostname, self.stay_on)):
            return ""
        return u.hostname or u.scheme or "?"

    def _refuse(self, url: str | None) -> None:
        host = self._outside(url) if url else ""
        if host:
            raise DriverError(f"not done: it leads to {host}, and this run may only use {self.stay_on}")

    def _come_back(self, before: Any) -> None:
        """An action's own address was fine, but the page ended up elsewhere (a script, a redirect): leave that page."""
        from playwright.sync_api import Error as PwError

        host = self._outside(self.page.url)
        if not host:
            return
        try:
            if self.page is not before and not before.is_closed():
                self.page.close()
                self.page = before
            else:
                self.page.go_back(wait_until="domcontentloaded")
        except PwError:
            pass  # still there: the next look() raises LoginPage
        raise DriverError(f"it led to {host}, and this run may only use {self.stay_on}. That page was left again")

    def look(self) -> None:
        """Settle; with stay_on, raise LoginPage if the page asks to log in or is not on the website."""
        from playwright.sync_api import Error as PwError

        if not self._after_action():  # a read skips this: on a page that never goes quiet each would cost 3 s
            self._settle()
        if not self.stay_on:
            return
        host = self._outside(self.page.url)
        if host:
            raise LoginPage(f"{self.stay_on} sent the browser to {host}")
        try:
            asks = self.page.evaluate(_LOGIN_JS)
        except PwError:  # navigating right now
            self._settle()
            asks = self.page.evaluate(_LOGIN_JS)
        if asks:
            raise LoginPage(f"{urlsplit(self.page.url)._replace(query='', fragment='').geturl()} asks to log in")

    def snapshot(self) -> str:
        from playwright.sync_api import Error as PwError

        self.look()
        for attempt in (0, 1):
            try:
                self.page.wait_for_load_state("domcontentloaded")
                areas = self.page.evaluate(_AREA_ON)
                try:
                    tree = self.page.locator("body").aria_snapshot()
                finally:
                    if areas:
                        self.page.evaluate(_AREA_OFF)
                return f"url: {self.page.url}\ntitle: {self.page.title()}\n{page_tree(tree)}"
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
        before = self.page
        out = self._act(step)
        self._acted = time.monotonic()
        self._settle()
        if self.stay_on:
            self._come_back(before)
        return out

    def _act(self, step: dict[str, Any]) -> str | None:
        from playwright.sync_api import Error as PwError

        a = step["action"]
        self._sync_page()
        try:
            if a == "goto":
                if self.stay_on and urlsplit(step["value"]).scheme not in ("http", "https"):
                    raise DriverError("not done: only http(s) addresses can be opened")
                self._refuse(step["value"])
                self.page.goto(step["value"], wait_until="domcontentloaded")
                return None
            if a == "key":
                if self.stay_on and step["value"].lower().rsplit("+", 1)[-1] in ("enter", "return", "space", " "):
                    self._refuse(self.page.evaluate(
                        "() => document.activeElement && (" + _LEADS_JS.replace("KEY", "true")
                        + ")(document.activeElement)"))
                self.page.keyboard.press(step["value"])
                return None
            loc = self._one(step["target"])
            if a == "click":
                if self.stay_on:
                    self._refuse(loc.evaluate(_LEADS_JS.replace("KEY", "false")))
                if not self._click_label(loc, step["target"]["role"]):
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

    def _click_label(self, loc: Any, role: str) -> bool:
        """Click a hidden checkbox / radio by its label; False = not such a case, nothing clicked."""
        at = loc.evaluate(_TOGGLE_JS) if role in _TOGGLES else None
        if at:
            self.page.mouse.click(*at)
        return bool(at)

    def _set(self, loc: Any, role: str, value: str) -> None:
        if role in _TOGGLES:
            want = value.strip().lower() in _TRUE
            if loc.is_checked() == want:
                return
            if not self._click_label(loc, role):
                loc.set_checked(want)
            elif loc.is_checked() != want:  # no second click: the page may only be slow
                raise DriverError("clicked the label, but the box did not change")
        elif loc.evaluate("e => e.tagName") == "SELECT":
            has = r"(e, v) => [...e.options].some(o => o.label.replace(/\s+/g, ' ').trim() === v.replace(/\s+/g, ' ').trim() || o.value === v)"
            for _ in range(int(OPTION_WAIT_S / 0.1)):  # options that load late
                if loc.evaluate(has, value):
                    break
                self._pause(100)
            else:
                names = loc.evaluate("e => [...e.options].map(o => o.label.trim())")
                raise DriverError(f"no option {value!r}; there are {len(names)}: " + ", ".join(map(repr, names))[:400])
            try:
                loc.select_option(label=value, timeout=1000)
            except Exception:  # noqa: BLE001 - not an option label: try it as an option value
                loc.select_option(value=value)
        else:
            if not self.passwords and loc.evaluate("e => e.type === 'password'"):
                raise PasswordBox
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
            self.context.close()
            if self._browser:  # may be None with a profile
                self._browser.close()
        finally:
            self._pw.stop()
