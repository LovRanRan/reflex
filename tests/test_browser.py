"""BrowserDriver against a local mini shop (tests/web/shop) in headless Chromium - no desktop windows touched.
Skipped when Playwright / its Chromium are not installed. compress_aria tests need no browser."""

from __future__ import annotations

import functools
import http.server
import json
import re
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from reflex_replay.drivers.base import DriverError  # noqa: E402
from reflex_replay.drivers import browser  # noqa: E402
from reflex_replay.drivers.browser import compress_aria  # noqa: E402
from reflex_replay.predict.executor import run_segment, run_task  # noqa: E402
from reflex_replay.predict.plan import validate  # noqa: E402
from test_predict import ScriptedPlanner  # noqa: E402

SITE = ROOT / "tests" / "web" / "shop"


# ---------------- compress_aria (pure) ----------------
def test_compress_drops_urls_cuts_texts_and_long_runs():
    tree = "\n".join([
        '- navigation "Main":', '  - link "Home":', '    - /url: index.html',
        "- list:", *[f'  - listitem:\n    - link "Cable {i}"' for i in range(1, 21)],
        "- paragraph: " + "x" * 300,
        '- textbox "Search"', '  - /placeholder: "type here"',
    ])
    out = compress_aria(tree, max_items=5, max_text=40).splitlines()
    assert '- link "Home":' in [x.strip() for x in out] and not any("/url" in x for x in out)
    assert sum("listitem" in x and "more" not in x for x in out) == 5 and "  - … 15 more listitem" in out
    para = next(x for x in out if x.startswith("- paragraph"))
    assert "x…x" in para and len(para) < 60
    assert '  - /placeholder: "type here"' in out


def test_compress_cuts_long_names_with_marker():
    out = compress_aria('- link "' + "A very long product title " * 10 + '"', max_text=30)
    assert out == '- link "A very long product…duct title"'


# ---------------- live browser ----------------
@pytest.fixture(scope="module")
def site():
    handler = functools.partial(_Quiet, directory=str(SITE))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture
def drv(site):
    pytest.importorskip("playwright.sync_api")
    from reflex_replay.drivers.browser import BrowserDriver

    try:
        d = BrowserDriver(url=site + "/index.html")
    except Exception as e:  # noqa: BLE001
        if "Executable doesn't exist" in str(e) or "playwright install" in str(e):
            pytest.skip("Chromium not downloaded (python -m playwright install chromium)")
        raise
    yield d
    d.close()


def seg(*steps, done=False):
    from reflex_replay.drivers.browser import BrowserDriver

    return validate({"steps": list(steps), "done": done}, BrowserDriver).steps


SEARCH = {"role": "textbox", "label": "Search"}


def test_snapshot_is_compact_text(drv):
    snap = drv.snapshot()
    assert snap.splitlines()[:2] == [f"url: {drv.page.url}", "title: Mini Shop"]
    assert 'textbox "Search"' in snap and 'button "Search"' in snap and "/url" not in snap
    drv.act({"action": "goto", "value": drv.page.url.replace("index.html", "results.html?q=")})
    drv.wait([{"exists": {"role": "button", "label": "Add to cart"}}], None, 3)
    snap = drv.snapshot()
    assert "30 results" in snap and 'link "Cable 26"' in snap
    assert "more listitem" not in snap  # 30 rows < MAX_ITEMS: a long sidebar must stay visible


def test_segment_across_pages_with_within_read_and_var(drv):
    r = run_segment(drv, seg(
        {"action": "set_value", "target": SEARCH, "value": "{item}"},
        {"action": "key", "value": "Enter", "expect": [{"url_contains": "q=mouse"}]},
        {"action": "set_value", "target": {"role": "combobox", "label": "Sort by"}, "value": "Price: low to high"},
        {"action": "click", "target": {"role": "button", "label": "Add to cart",
                                       "within": {"role": "listitem", "text": "Cheap Mouse"}},
         "expect": [{"text_visible": "Cheap Mouse added"}, {"exists": {"role": "link", "label": "Cart (1)"}}]},
        {"action": "click", "target": {"role": "link", "label": "Cart (1)"},
         "expect": [{"url_contains": "cart.html"}, {"text_visible": "Total: $9.99"}]},
        {"action": "read", "target": {"role": "text", "label": "Total:"}, "var": "total"},
        {"action": "set_value", "target": {"role": "textbox", "label": "Coupon"}, "value": "{$total}"},
    ), {"item": "mouse"})
    assert r.ok, r.failure
    assert r.values["$total"] == "Total: $9.99"
    assert drv.page.get_by_role("textbox", name="Coupon").input_value() == "Total: $9.99"
    # the select's default expectation compares the chosen option's text
    assert r.executed[2]["step"]["post"] == [{"value_equals": ["@target", "Price: low to high"]}]


LATE_PAGE = ("data:text/html,<title>Late</title><button onclick=\"setTimeout(() => {"
             "document.querySelector('p').textContent = 'two items left'}, 120)\">Filter</button><p>three items</p>")


def test_a_look_after_an_action_waits_for_its_late_effect(drv):
    """The page was quiet long before the click and changes 120 ms after it, with no request in between
    (TodoMVC's filter links re-render ~15 ms after the click): the snapshot and a read must not show the old
    text. Before 2026-12-06 the skill replay of P3 handed the planner the unfiltered list every time."""
    filt = {"role": "button", "label": "Filter"}
    for look in ("snapshot", "read"):
        drv.act({"action": "goto", "value": LATE_PAGE})
        drv.page.wait_for_timeout(400)  # quiet for longer than SETTLE_QUIET_MS before the action
        drv.act({"action": "click", "target": filt})
        if look == "snapshot":
            assert "paragraph: two items left" in drv.snapshot()  # (the data: URL line has both texts)
        else:
            assert drv.act({"action": "read", "target": {"role": "paragraph", "label": None}, "var": "x"}) \
                == "two items left"


def test_a_popup_that_closes_after_the_click_hands_back_the_opener(drv):
    """The wait before a look must survive its tab closing (a popup's Save button; a popup that closes itself)."""
    opener = drv.page.url
    for ms in (0, 60):
        drv.page.evaluate("ms => { const w = window.open('about:blank'); w.document.write("
                          "`<button onclick=\"setTimeout(() => window.close(), ${ms})\">Save</button>`); }", ms)
        drv.act({"action": "click", "target": {"role": "button", "label": "Save"}})
        assert drv.snapshot().startswith(f"url: {opener}") and drv.page.url == opener
    drv.page.evaluate("() => { const w = window.open('about:blank'); setTimeout(() => w.close(), 30); }")
    drv.page.wait_for_timeout(100)
    assert drv.snapshot().startswith(f"url: {opener}")


def test_reads_on_a_page_that_never_goes_quiet_do_not_wait_again(drv):
    import time

    drv.act({"action": "goto", "value": "data:text/html,<p>0</p><script>setInterval(() => {"
                                        "document.querySelector('p').textContent++}, 30)</script>"})
    t = time.perf_counter()  # the goto itself waited SETTLE_CAP_S
    for _ in range(3):
        assert drv.act({"action": "read", "target": {"role": "paragraph", "label": None}, "var": "n"}).isdigit()
    assert time.perf_counter() - t < 1


def test_ambiguous_target_asks_for_within(drv):
    drv.act({"action": "goto", "value": drv.page.url.replace("index.html", "results.html?q=mouse")})
    r = run_segment(drv, seg({"action": "click", "target": {"role": "button", "label": "Add to cart"},
                              "expect": [{"text_visible": "added"}]}), {})
    assert r.failure.phase == "act" and "2 visible matches" in r.failure.detail and "within" in r.failure.detail
    with pytest.raises(DriverError, match="no visible"):
        drv.act({"action": "click", "target": {"role": "button", "label": "Buy now"}})


def test_wrong_expectation_is_a_post_mismatch(drv):
    r = run_segment(drv, seg({"action": "set_value", "target": SEARCH, "value": "mouse"},
                             {"action": "click", "target": {"role": "button", "label": "Search"},
                              "expect": [{"url_contains": "/search?"}], "timeout_s": 0.3}), {})
    f = r.failure
    assert f.phase == "post" and f.pending == [{"url_contains": "/search?"}] and "results.html" in drv.page.url


def test_checkbox_new_tab_and_irreversible_order(drv, site):
    drv.page.evaluate("localStorage.setItem('cart', JSON.stringify(['Fancy Mouse']))")
    drv.act({"action": "goto", "value": site + "/cart.html"})
    r = run_segment(drv, seg(
        {"action": "set_value", "target": {"role": "checkbox", "label": "Gift wrap"}, "value": "true",
         "expect": [{"exists": "@target"}]},
        {"action": "click", "target": {"role": "link", "label": "Help"},
         "expect": [{"title_contains": "Help"}, {"text_visible": "SAVE10"}]},
    ), {})
    assert r.ok, r.failure
    help_page = drv.page
    assert help_page.url.endswith("help.html")
    help_page.close()  # back to the cart tab
    steps = seg({"action": "set_value", "target": {"role": "textbox", "label": "Coupon"}, "value": "SAVE10"},
                {"action": "click", "target": {"role": "button", "label": "Apply"},
                 "expect": [{"text_visible": "Total: $44.10"}]},
                {"action": "click", "target": {"role": "button", "label": "Place order"},
                 "expect": [{"title_contains": "Order placed"}], "side_effect": "irreversible"})
    r = run_segment(drv, steps, {})
    assert r.failure.phase == "confirm" and "cart.html" in drv.page.url
    r = run_segment(drv, steps, {}, confirm=lambda s: True)
    assert r.ok, r.failure
    order = json.loads(drv.page.evaluate("localStorage.getItem('order')"))
    assert order == {"items": ["Fancy Mouse"], "gift": True, "total": pytest.approx(44.1)}


def test_run_task_two_segments_with_a_replan(drv):
    p = ScriptedPlanner([
        {"steps": [{"action": "set_value", "target": SEARCH, "value": "keyboard"},
                   {"action": "key", "value": "Enter", "expect": [{"url_contains": "q=keyboard"}]}],
         "then": "add the cheapest keyboard"},
        # guessed wrong: no within -> two "Add to cart" buttons -> replan
        {"steps": [{"action": "click", "target": {"role": "button", "label": "Add to cart"},
                    "expect": [{"text_visible": "added"}]}], "done": True},
        {"steps": [{"action": "click", "target": {"role": "button", "label": "Add to cart",
                                                  "within": {"role": "listitem", "text": "Basic Keyboard"}},
                    "expect": [{"text_visible": "Basic Keyboard added"}]}], "done": True},
    ])
    r = run_task(drv, "add the cheapest keyboard to the cart", p)
    assert r.ok and r.model_calls == 3 and r.escalations == 1
    assert "2 visible matches" in p.seen[2]["failure"] and "Basic Keyboard" in p.seen[2]["snapshot"]
    assert json.loads(drv.page.evaluate("localStorage.getItem('cart')")) == ["Basic Keyboard"]


def test_compress_unquotes_yaml_lines():
    out = compress_aria("- main:\n  - 'link \"Example 2: Element rendered\"':\n  - 'paragraph: It''s: x'")
    assert out.splitlines() == ["- main:", '  - link "Example 2: Element rendered":', "  - paragraph: It's: x"]


# ---------------- what unknown websites do (BENCH_WEB §8.2; tests/web/shop/odd.html) ----------------
CARD = lambda text: {"role": "card", "text": text}  # noqa: E731


@pytest.fixture
def odd(drv, site):
    drv.page.goto(site + "/odd.html")
    return drv


def _log(d):
    return d.page.inner_text("#log")


def test_icon_characters_in_names_do_not_matter(odd):
    s = odd.snapshot()
    assert 'button "Put in basket"' in s and 'link "Saved (2)"' in s and "\uf07a" not in s
    odd.act({"action": "click", "target": {"role": "button", "label": "Put in basket"}})
    assert _log(odd) == "clicked icon"
    for label in ("\uf07a Put in basket", " Put in basket"):  # an older skill, a model that kept the space
        assert odd.check({"exists": {"role": "button", "label": label}})
    assert odd.check({"exists": {"role": "link", "label": "Saved (2)"}})
    assert not odd.check({"exists": {"role": "button", "label": "Put in"}})  # still the whole name
    odd.act({"action": "click", "target": {"role": "button", "label": ""}})  # nothing but an icon
    assert _log(odd) == "clicked find"


def test_names_with_regex_and_selector_characters(odd):
    odd.page.evaluate("""() => { for (const t of ['A/B "x" (1+1) >> [y]', "It's 50% off\\\\now", 'a.b']) {
        const b = document.createElement('button'); b.textContent = t; document.body.append(b); } }""")
    for label in ('A/B "x" (1+1) >> [y]', "It's 50% off\\now", "a.b", 'A/B "x"…[y]'):
        assert odd.check({"count": [{"role": "button", "label": label}, 1]}), label
    assert not odd.check({"exists": {"role": "button", "label": "axb"}})


def test_a_checkbox_behind_its_styled_label(odd):
    for act in ({"action": "click", "target": {"role": "checkbox", "label": "L"}},
                {"action": "set_value", "target": {"role": "checkbox", "label": "ML"}, "value": "true"},
                {"action": "set_value", "target": {"role": "checkbox", "label": "Gift wrap"}, "value": "true"},
                {"action": "set_value", "target": {"role": "checkbox", "label": "ML"}, "value": "true"}):  # stays on
        odd.act(act)
    assert odd.page.inner_text("#sizes") == "ML+L+gift"
    odd.act({"action": "set_value", "target": {"role": "checkbox", "label": "L"}, "value": "false"})
    assert odd.page.inner_text("#sizes") == "ML+gift"


def test_a_hidden_checkbox_that_reverts_is_clicked_once(odd):
    odd.page.evaluate("""() => { window.n = 0; const i = document.querySelector('input[value=L]');
        i.onclick = e => { window.n++; e.preventDefault(); }; }""")
    with pytest.raises(DriverError, match="did not change"):
        odd.act({"action": "set_value", "target": {"role": "checkbox", "label": "L"}, "value": "true"})
    assert odd.page.evaluate("window.n") == 1


def test_a_checkbox_under_a_real_overlay_is_not_clicked(odd):
    odd.context.set_default_timeout(500)
    try:
        odd.page.evaluate("document.getElementById('cover').style.display = 'block'")
        for label in ("L", "Gift wrap", "Large only"):
            with pytest.raises(DriverError):
                odd.act({"action": "set_value", "target": {"role": "checkbox", "label": label}, "value": "true"})
        assert odd.page.inner_text("#sizes") == "none"
    finally:
        odd.context.set_default_timeout(5000)


def test_text_target_prefers_the_exact_text(odd):
    odd.act({"action": "click", "target": {"role": "text", "label": "L"}})  # also in ML, Light Blue, Large only ...
    assert odd.page.inner_text("#sizes") == "L"


def test_card_picks_one_of_several_identical_buttons(odd):
    add = {"role": "button", "label": "Add to cart"}
    with pytest.raises(DriverError, match="3 visible matches"):
        odd.act({"action": "click", "target": add})
    for text, got in (("Wine T-Shirt", "Wine T-Shirt"), ("Light Blue T-Shirt", "Light Blue T-Shirt"),
                      ("Blue T-Shirt $9.00", "Blue T-Shirt")):  # spaces do not count: the page has them in pieces
        odd.act({"action": "click", "target": {**add, "within": CARD(text)}})
        assert _log(odd) == "clicked " + got
    assert odd.check({"exists": {"role": "button", "label": "Join", "within": CARD("Newsletter")}})


def test_card_does_not_guess(odd):
    add = {"role": "button", "label": "Add to cart"}
    for target in ({**add, "within": CARD("Blue T-Shirt")},                                    # two cards have it
                   {**add, "within": CARD("Black Hat")},                                       # sold out, no button
                   {"role": "button", "label": "Reserve", "within": CARD("Green Scarf")},      # the only one: other card
                   {"role": "button", "label": "Subscribe", "within": CARD("Wine T-Shirt")},   # footer
                   {**add, "within": CARD("No such thing")}, {**add, "within": CARD(" ")}):
        with pytest.raises(DriverError):
            odd.act({"action": "click", "target": target})
    assert _log(odd) == "-"
    assert odd.check({"gone": {"role": "button", "label": "Reserve", "within": CARD("Green Scarf")}})


def test_a_long_text_keeps_its_end(odd, monkeypatch):
    monkeypatch.setattr(browser, "SMALL_PAGE", 0)
    line = next(x for x in odd.snapshot().splitlines() if "These boots" in x)
    assert "…" in line and "89.99" in line and len(line) < 190


def test_row_text_as_the_tree_shows_it(odd):
    row = {"role": "row", "text": "1960 Rome details Viktor Tsybulenko"}  # the page has no space before "details"
    odd.act({"action": "click", "target": {"role": "link", "label": "details", "within": row}})
    assert odd.page.url.endswith("#1960")


# ---------------- clickable areas without a role, long texts (BENCH_WEB §8.5; tests/web/shop/areas.html) ----------------
def AREA(label, **kw):  # noqa: N802
    return {"role": "clickable", "label": label, **kw}


@pytest.fixture
def areas(drv, site):
    drv.page.goto(site + "/areas.html")
    return drv


def test_clickable_areas_are_in_the_tree_and_can_be_clicked(areas):
    before = areas.page.inner_html("body")
    s = areas.snapshot()
    assert areas.page.inner_html("body") == before  # the page is left as it was
    assert '    - clickable "Mocha": espresso whipped cream' in s and 'heading "Mocha $8"' in s
    for name in ("Remove", "More offers", "Pay now", "Show all", "Like"):
        assert f'- clickable "{name}"' in s.splitlines(), name
    assert s.count("- clickable") == 8  # nothing hidden, no real button or link, and not the box around them
    assert 'button "Order here"' in s and 'button "Real button"' in s and 'link "Real link"' in s
    for target, want in ((AREA("Mocha"), "cup Mocha"), (AREA(None, within={"role": "listitem", "text": "Latte"}), "cup Latte"),
                         (AREA("Remove", within=CARD("Red mug")), "removed Red mug"), (AREA("More offers"), "more"),
                         (AREA("Pay now"), "paid"), (AREA("Show all"), "nolink"), (AREA("Like"), "liked")):
        areas.act({"action": "click", "target": target})
        assert _log(areas) == want
    with pytest.raises(DriverError, match="2 visible matches"):
        areas.act({"action": "click", "target": AREA("Remove")})
    assert areas.check({"exists": AREA("Pay now")}) and areas.check({"gone": AREA("Pay")})
    assert areas.check({"gone": AREA("Hidden")}) and areas.check({"count": [AREA(None), 8]})


def test_paying_by_a_clickable_area_is_asked_about():
    from reflex_replay.marks import certain

    assert certain({"action": "click", "target": AREA("Pay now")})


def test_long_texts_are_whole_on_small_pages_and_can_be_read_on_big_ones(areas):
    assert "Pages :234 The long story" in areas.snapshot()
    areas.page.evaluate("() => { for (let i = 0; i < 300; i++) document.body.append(Object.assign("
                        "document.createElement('button'), {textContent: 'One more button ' + i})) }")
    areas.page.evaluate("() => { for (let i = 0; i < 300; i++) { const d = document.createElement('p');"
                        "d.textContent = 'Paragraph number ' + i; document.body.append(d, document.createElement('hr')) } }")
    (line,) = [x for x in areas.snapshot().splitlines() if "ISBN" in x]
    assert len(line) < 200 and "…" in line
    text = line.split(": ", 1)[1].strip('"')
    got = areas.act({"action": "read", "target": {"role": "text", "label": text}, "var": "x"})
    assert "Pages :234" in got and got.endswith("Last word")


# ---------------- fields without a name (BENCH_WEB §8.9; tests/web/shop/fields.html) ----------------
@pytest.fixture
def fields(drv, site):
    drv.page.goto(site + "/fields.html")
    return drv


NAMED = [("textbox", "Applied Force", "force"), ("combobox", "Applied Force", "force-unit"), ("textbox", "First Ball", "ball1"),
         ("combobox", "Second Ball", "ball2-unit"), ("spinbutton", "Initial Force (kg)", "initial"), ("combobox", "Income", "income"),
         ("textbox", "Wet-bulb temperature", "wet"), ("textbox", "Wet-bulb temperature (2)", "wet-by"), ("textbox", "Weight", "weight"),
         ("textbox", "From", "from"), ("textbox", "to", "to"), ("textbox", "Width", "width"), ("textbox", "Height", "height"),
         ("textbox", "Phone", "tel1"), ("textbox", "Phone (2)", "tel2"), ("textbox", "Phone (3)", "tel3"),
         ("spinbutton", "Blue mug", "blue"), ("spinbutton", "Red mug", "red"), ("radio", "Yes, please", "yes"), ("radio", "No, thanks", "no"),
         # these have a name of their own, and it stays
         ("textbox", "Email", "mail"), ("textbox", "City", "city"), ("textbox", "Postcode", "zip"), ("textbox", "Street", "street"),
         ("checkbox", "I agree", "terms")]


def test_fields_without_a_name_get_the_text_next_to_them(fields):
    before = fields.page.inner_html("body")
    s = fields.snapshot()
    assert fields.page.inner_html("body") == before  # the page is left as it was
    for role, name, el in NAMED:
        assert f'- {role} "{name}"' in s, (role, name)
        assert fields._one({"role": role, "label": name}).evaluate("e => e.id") == el
    assert s.count('- textbox "Cups"') == 2 and '- textbox "kg"' not in s and "Secret" not in s
    # no text that is surely theirs (a unit of the box before, a button, a paragraph, nothing near), or a name that is taken
    nameless = [x for x in s.splitlines() if re.match(r"\s*- textbox(?! \")", x)]
    assert len(nameless) == 5, nameless


def test_named_by_the_text_next_to_it_works_like_any_name(fields):
    box = {"role": "textbox", "label": "Second Ball"}
    fields.act({"action": "set_value", "target": box, "value": "2.4"})
    fields.act({"action": "set_value", "target": {"role": "combobox", "label": "Second Ball"}, "value": "Inches"})
    fields.act({"action": "set_value", "target": {"role": "radio", "label": "No, thanks"}, "value": "true"})
    assert fields.check({"value_equals": [box, "2.4"]}) and fields.check({"value_equals": [{"role": "combobox", "label": "Second Ball"}, "Inches"]})
    assert fields.page.locator("#no").is_checked() and fields.check({"gone": {"role": "textbox", "label": "Third Ball"}})
    with pytest.raises(DriverError, match="2 visible matches"):
        fields.act({"action": "set_value", "target": {"role": "textbox", "label": "Cups"}, "value": "3"})
    for label in ("Cups", None):
        fields.act({"action": "set_value", "target": {"role": "textbox", "label": label, "within": CARD("Cocoa")}, "value": "3"})
        assert fields.page.input_value("#cocoa") == "3" and fields.page.input_value("#tea") == ""
        fields.page.fill("#cocoa", "")


def test_a_radio_without_size_is_clicked_by_its_label(fields):
    radio = {"role": "radio", "label": "Non-metric"}
    assert 'radio "Non-metric"' in fields.snapshot() and fields.check({"exists": radio})
    assert fields.check({"gone": {"role": "radio", "label": "Manual"}})
    for step in ({"action": "click"}, {"action": "set_value", "value": "true"}):
        fields.page.get_by_text("Metric", exact=True).click()
        assert fields.check({"value_equals": [radio, "false"]})
        fields.act({**step, "target": radio})
        assert fields.check({"value_equals": [radio, "true"]})


def test_an_option_that_does_not_exist_fails_soon_and_names_the_others(fields):
    unit = {"role": "combobox", "label": "First Ball"}
    t0 = time.perf_counter()
    with pytest.raises(DriverError, match="no option 'Feet'; there are 2: 'Millimeters', 'Inches'"):
        fields.act({"action": "set_value", "target": unit, "value": "Feet"})
    assert time.perf_counter() - t0 < 4
    fields.page.evaluate("() => setTimeout(() => document.querySelector('#ball1-unit').add(new Option('Feet', 'ft')), 500)")
    fields.act({"action": "set_value", "target": unit, "value": "Feet"})  # it came late
    assert fields.check({"value_equals": [unit, "Feet"]})
    fields.act({"action": "set_value", "target": unit, "value": "Inches"})
    fields.act({"action": "set_value", "target": unit, "value": "ft"})  # by its value
    assert fields.check({"value_equals": [unit, "Feet"]})
