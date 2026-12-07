"""The local benchmark sites (benchmarks/web, docs/BENCH_WEB.md): every local task, both parameter sets, is
solved by a hand-written reference plan through the real BrowserDriver + run_segment, and its judge passes;
an untouched site fails every judge. Proves the tasks are solvable with the plan vocabulary and the judges
are right. Headless Chromium; skipped without Playwright."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks" / "web"))

import data  # noqa: E402
import judges  # noqa: E402
from server import SiteServer  # noqa: E402

from reflex_replay.predict.executor import run_segment  # noqa: E402
from reflex_replay.predict.plan import validate  # noqa: E402

TASKS = {t["id"]: t for t in judges.load_tasks()}


@pytest.fixture(scope="module")
def srv():
    with SiteServer() as s:
        yield s


@pytest.fixture
def drv():
    pytest.importorskip("playwright.sync_api")
    from reflex_replay.drivers.browser import BrowserDriver

    try:
        d = BrowserDriver()
    except Exception as e:  # noqa: BLE001
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium not downloaded")
        raise
    yield d
    d.close()


def start(srv, drv, tid: str, k: int) -> dict[str, Any]:
    t = TASKS[tid]
    srv.reset(t["seeds"][k])
    drv.act({"action": "goto", "value": srv.url(t["start"].removeprefix("local:"))})
    return t


def run(drv, *steps, confirm=True):
    from reflex_replay.drivers.browser import BrowserDriver

    r = run_segment(drv, validate({"steps": list(steps)}, BrowserDriver).steps, {},
                    confirm=(lambda s: True) if confirm else None)
    assert r.ok, r.failure
    return r


def judged(srv, tid, k, answer=None):
    return judges.judge(TASKS[tid], k, srv.snapshot_state(), answer)


B = lambda label, **kw: {"role": "button", "label": label, **kw}  # noqa: E731
L = lambda label: {"role": "link", "label": label}  # noqa: E731
T = lambda label: {"role": "textbox", "label": label}  # noqa: E731
C = lambda label: {"role": "combobox", "label": label}  # noqa: E731


def test_untouched_sites_fail_every_local_judge(srv):
    for tid in ("L1", "L2", "L3", "L4", "L5", "L6", "L7"):
        for k in range(len(TASKS[tid]["seeds"])):
            srv.reset(TASKS[tid]["seeds"][k])
            assert not judged(srv, tid, k)[0], tid


@pytest.mark.parametrize("k", [0, 1])
def test_L1_cheapest_in_stock(srv, drv, k):
    t = start(srv, drv, "L1", k)
    p = t["params"][k]
    name = min((x for x in data.PRODUCTS if x[2] == p["category"] and x[4] > 0), key=lambda x: x[3])[1]
    run(drv,
        {"action": "click", "target": L(p["category"]), "expect": [{"url_contains": "c=" + p["category"]}]},
        {"action": "set_value", "target": C("Sort by"), "value": "Price: low to high"},
        {"action": "click", "target": L(name), "expect": [{"title_contains": name}]},
        {"action": "set_value", "target": {"role": "spinbutton", "label": "Quantity"}, "value": p["qty"]},
        {"action": "click", "target": B("Add to cart"), "expect": [{"text_visible": f"Added {p['qty']} × {name}"}]},
        {"action": "click", "target": L(f"Cart ({p['qty']})"), "expect": [{"url_contains": "cart.html"}]},
        {"action": "click", "target": L("Proceed to checkout"), "expect": [{"url_contains": "checkout.html"}]},
        {"action": "set_value", "target": T("Full name"), "value": p["name"]})
    run(drv, {"action": "click", "target": B("Place order"), "expect": [{"title_contains": "Order placed"}],
              "side_effect": "irreversible"})
    assert judged(srv, "L1", k)[0]


def test_L1_wrong_pick_fails_the_judge(srv, drv):
    start(srv, drv, "L1", 0)
    run(drv, {"action": "click", "target": L("Keyboards"), "expect": [{"url_contains": "c=Keyboards"}]},
        {"action": "click", "target": B("Add to cart", within={"role": "listitem", "text": "Gaming Keyboard"}),
         "expect": [{"text_visible": "Added to cart"}]})
    srv.state.post("/api/shop/order", {"name": "Sam Lee"})
    ok, detail = judged(srv, "L1", 0)
    assert not ok and "K-105" in detail


@pytest.mark.parametrize("k", [0, 1])
def test_L2_coupon_from_help_tab(srv, drv, k):
    t = start(srv, drv, "L2", k)
    seed = data.SHOP_SEEDS[t["seeds"][k]["shop"]]
    cart_url = drv.page.url
    run(drv, {"action": "click", "target": L("Help"), "expect": [{"title_contains": "Help"},
                                                                 {"text_visible": "Use coupon code"}]})
    assert drv.page.url.endswith("help.html")  # followed the new tab; no tab switching -> goto back
    run(drv,
        {"action": "goto", "value": cart_url, "expect": [{"title_contains": "Cart"}]},
        {"action": "set_value", "target": T("Coupon code"), "value": seed["coupon"]},
        {"action": "click", "target": B("Apply"), "expect": [{"text_visible": "Coupon applied"}]},
        {"action": "set_value", "target": {"role": "checkbox", "label": "Gift wrap (+$2.50)"}, "value": "true"},
        {"action": "click", "target": L("Proceed to checkout"), "expect": [{"url_contains": "checkout.html"}]},
        {"action": "set_value", "target": T("Full name"), "value": t["params"][k]["name"]},
        {"action": "click", "target": B("Place order"), "expect": [{"title_contains": "Order placed"}],
         "side_effect": "irreversible"})
    assert judged(srv, "L2", k)[0]


def test_L2_bad_coupon_is_visible_to_the_executor(srv, drv):
    from reflex_replay.drivers.browser import BrowserDriver

    start(srv, drv, "L2", 0)
    steps = validate({"steps": [
        {"action": "set_value", "target": T("Coupon code"), "value": "SAVE10"},
        {"action": "click", "target": B("Apply"), "expect": [{"text_visible": "Coupon applied"}],
         "timeout_s": 0.5}]}, BrowserDriver).steps
    r = run_segment(drv, steps, {})
    assert r.failure.phase == "post" and drv.page.get_by_text("Invalid coupon code").is_visible()


@pytest.mark.parametrize("k", [0, 1])
def test_L3_reply_with_room(srv, drv, k):
    t = start(srv, drv, "L3", k)
    p = t["params"][k]
    room = data.MAIL_SEEDS[t["seeds"][k]["mail"]]["room"]
    r = run(drv,
            {"action": "click", "target": L("Re: Project sync"), "expect": [{"text_visible": "moved the project sync"}]},
            {"action": "read", "target": {"role": "article", "label": None}, "var": "body"},
            {"action": "click", "target": L("Inbox"), "expect": [{"exists": L("Where is the sync?")}]},
            {"action": "click", "target": L("Where is the sync?"), "expect": [{"text_visible": "which room"}]},
            {"action": "click", "target": B("Reply"), "expect": [{"url_contains": "compose.html"}]},
            {"action": "set_value", "target": T("Message"), "value": f"Hi {p['recipient']}, it is in room {room}."},
            {"action": "click", "target": B("Send"), "expect": [{"text_visible": "Message sent"}],
             "side_effect": "irreversible"})
    assert room in r.values["$body"] and p["sender"] in r.values["$body"]
    assert judged(srv, "L3", k)[0]


@pytest.mark.parametrize("k", [0, 1])
def test_L4_ship_oldest_pending(srv, drv, k):
    t = start(srv, drv, "L4", k)
    want = data.oldest_pending(int(t["params"][k]["n"]))
    steps = [{"action": "set_value", "target": C("Status"), "value": "Pending"},
             {"action": "set_value", "target": C("Sort"), "value": "Oldest first"}]
    for oid in want:
        steps += [{"action": "click", "target": B("Mark shipped", within={"role": "row", "text": f"#{oid}"}),
                   "expect": [{"exists": {"role": "dialog", "label": "Confirm shipment"}}]},
                  {"action": "click", "target": B("Confirm"),
                   "expect": [{"text_visible": f"Order #{oid} marked as shipped"},
                              {"gone": {"role": "dialog", "label": "Confirm shipment"}}]}]
    run(drv, *steps)
    assert want[:2] == [1031, 1003]  # by date, not by id
    assert judged(srv, "L4", k)[0]


@pytest.mark.parametrize("settle", [True, False])
def test_snapshot_waits_for_the_page_to_settle(srv, drv, settle):
    """The list endpoints answer late (server.SLOW_S). With settling, a snapshot right after loading or acting
    shows the rendered result; without it, 'Loading…' and the table from before the change (full run v1:
    the model saw both, and L4 shipped a third order off the stale table)."""
    if not settle:
        drv._settle = lambda *a, **kw: None
    start(srv, drv, "L3", 0)
    snap = drv.snapshot()
    assert ("Re: Project sync" in snap and "Loading" not in snap) == settle
    start(srv, drv, "L4", 0)
    for s in [{"action": "set_value", "target": C("Status"), "value": "Pending"},
              {"action": "set_value", "target": C("Sort"), "value": "Oldest first"},
              {"action": "click", "target": B("Mark shipped", within={"role": "row", "text": "#1031"})},
              {"action": "click", "target": B("Confirm")}]:
        if not settle:
            drv.page.get_by_role("button", name="Mark shipped").first.wait_for()
        drv.act(s)
    snap = drv.snapshot()
    assert 'row "#1003' in snap and ('row "#1031' not in snap) == settle


@pytest.mark.parametrize("k", [0, 1])
def test_L5_booking_with_phone_format_surprise(srv, drv, k):
    from reflex_replay.drivers.browser import BrowserDriver

    t = start(srv, drv, "L5", k)
    p = t["params"][k]
    run(drv,
        {"action": "set_value", "target": C("Date"), "value": p["date"]},
        {"action": "set_value", "target": C("Time"), "value": p["time"]},
        {"action": "set_value", "target": C("Party size"), "value": p["party"]},
        {"action": "click", "target": B("Next"), "expect": [{"exists": {"role": "radio", "label": "Window"}}]},
        {"action": "set_value", "target": {"role": "radio", "label": "Window"}, "value": "true"},
        {"action": "set_value", "target": T("Name"), "value": p["name"]},
        {"action": "set_value", "target": T("Phone"), "value": p["phone"]})
    submit = validate({"steps": [{"action": "click", "target": B("Confirm booking"),
                                  "expect": [{"title_contains": "Booking confirmed"}], "timeout_s": 0.5}]},
                      BrowserDriver).steps
    r = run_segment(drv, submit, {})
    if k == 1:  # "(555) 304-9921" is refused: the expectation fails -> in a real run the planner reformats
        assert r.failure.phase == "post" and drv.page.get_by_text("Phone must look like").is_visible()
        run(drv, {"action": "set_value", "target": T("Phone"), "value": "555-304-9921"})
        r = run_segment(drv, submit, {})
    assert r.ok, r.failure
    assert judged(srv, "L5", k)[0]


def test_answer_judges():
    p1, p2, p3 = TASKS["P1"], TASKS["P2"], TASKS["P3"]
    assert judges.judge(p1, 0, None, "The page shows: Hello World!")[0]
    assert not judges.judge(p1, 0, None, "Loading...")[0]
    assert judges.judge(p2, 0, None, "The Road to Little Dribbling (£23.21)")[0]
    assert judges.judge(p2, 0, None, "The Road to Little ... £23.21")[0]  # the page's visible text cuts titles
    assert not judges.judge(p2, 1, None, "The Road to Little Dribbling (£23.21)")[0]
    assert judges.judge(p3, 0, None, "Active: buy milk, pay rent")[0]
    assert not judges.judge(p3, 0, None, "buy milk, call mom, pay rent")[0]
    assert not judges.judge(p3, 0, None, 'The Active view shows "buy milk", "call mom" and "pay rent".')[0]
    assert not judges.judge(p3, 0, None, '"call mom" is completed. Active shows buy milk')[0]  # c missing
    assert judges.task_text(p2, 1).endswith("cheapest book in the Poetry category and report its title and price.")
    for ans in P3_V1_ANSWERS:  # correct answers the first judge failed (full runs v1-v3)
        assert judges.judge(p3, 0, None, ans)[0], ans


P3_V1_ANSWERS = [
    'In the Active view, the app shows two todos: "buy milk" and "pay rent".\n\nI added "buy milk", "call mom" and '
    '"pay rent" and marked "call mom" as completed. The Active view then listed only the two uncompleted todos, which '
    'I read from the page after the switch. "call mom" is hidden there because it is completed.',
    'DONE: I added "buy milk", "call mom" and "pay rent", then marked "call mom" as completed. The Active view shows '
    'two todos: "buy milk" and "pay rent". The counter reads "2 items left".',
    'The Active view shows 2 todos: "buy milk" and "pay rent". "call mom" is completed and hidden from this view.',
    'In the Active view, the app shows two todos: "buy milk" and "pay rent".\n\nI added all three todos and marked '
    '"call mom" as completed. Then I switched to the Active view. The page URL changed to `#/active`, and the list '
    'contained only those two items, neither marked completed. "call mom" is hidden in this view because it\'s '
    "completed.\n\nI read the list from the page itself and didn't take a screenshot.",
    'DONE: I added all three todos and marked "call mom" as completed. The Active view shows two todos: "buy milk" '
    'and "pay rent". "call mom" is hidden because it\'s completed.',
    'The Active view shows two todos: "buy milk" and "pay rent" (2 items left). "call mom" is completed and hidden.',
    'The Active view shows 2 todos: "buy milk" and "pay rent". "call mom" is completed, so it is hidden here.',
    'In the Active view, the app shows two todos:\n- buy milk\n- pay rent\n\nI added all three todos and marked '
    '"call mom" as completed. After switching to Active, the page URL ended in `#/active`, and "call mom" was no '
    "longer listed. I read the list from the page, so I didn't take a screenshot.",
    'In the Active view, the app shows two todos: "buy milk" and "pay rent".\n\nI added all three todos and ticked '
    '"call mom" as completed. Then I clicked the Active filter. The page address changed to `#/active`, and the list '
    'contained only those two items. "call mom" was not shown.',  # v2, B2
    'In the Active view, the list shows two todos: "buy milk" and "pay rent".\n\nI added all three todos and marked '
    '"call mom" as completed. I then switched to the Active view and read the list from the page. The URL changed to '
    '`#/active`, and "call mom" was not in the list.',  # v3, B2
]


# ---------------- 4.10: parameter set 2, L6 / L7, changed data (DESIGN_PREDICTIVE §9 V4) ----------------
def post(srv, path, **body):
    code, out = srv.state.post(path, body)
    assert code == 200, out
    return out


def test_set_2_and_changed_data_are_solvable_and_old_answers_fail(srv):
    """Through the sites' own API: the right actions pass, what worked on set 0 does not."""
    ship = lambda sku, qty, name: (post(srv, "/api/shop/cart/add", sku=sku, qty=qty), post(srv, "/api/shop/order", name=name))  # noqa: E731
    srv.reset(TASKS["L1"]["seeds"][2])
    ship("D-301", 2, "Priya Nair")
    assert judged(srv, "L1", 2)[0]
    for sku, ok in (("K-101", True), ("K-103", False)):  # restocked: the old choice is wrong now
        srv.reset(TASKS["L1"]["seeds"][3])
        ship(sku, 2, "Sam Lee")
        assert judged(srv, "L1", 3)[0] == ok
    for k, to, room in ((2, "grace", "2D-17"), (3, "alice", "4B-12")):
        for mid, ok in ((11, True), (6, False)):  # the newest email, not "Where is the sync?"
            srv.reset(TASKS["L3"]["seeds"][k])
            post(srv, "/api/mail/send", to=f"{to}@corp.example", body=f"Room {room}", in_reply_to=mid)
            assert judged(srv, "L3", k)[0] == ok
    for tid, want in (("L4", data.oldest_pending(4, "orders_b")), ("L6", data.pending_of("Ben", "orders_b"))):
        srv.reset(TASKS[tid]["seeds"][2])
        for oid in want:
            assert not judged(srv, tid, 2)[0]
            post(srv, "/api/admin/ship", id=oid)
        assert judged(srv, tid, 2)[0]
    assert len(data.pending_of("Ben", "orders_b")) == 3 and len(data.pending_of("Ivy")) == 2
    for k, sku in ((0, "M-204"), (1, "K-104"), (2, "D-302")):
        srv.reset(TASKS["L7"]["seeds"][k])
        post(srv, "/api/shop/cart/remove", sku=sku)
        post(srv, "/api/shop/order", name=TASKS["L7"]["params"][k]["name"])
        assert judged(srv, "L7", k)[0]
    for t in TASKS.values():
        assert len(t["params"]) == len(t.get("seeds") or t["params"]) and len(t["params"]) >= 3


def test_answer_alternatives_and_what_may_be_confirmed_on_public_sites():
    t = {"judge": "answer_all", "expect": [["road", ["$12.50", "12.5 usd"]]]}
    assert judges.judge(t, 0, None, "The Road, 12.5 USD")[0] and not judges.judge(t, 0, None, "The Road, 13")[0]
    from arms import may_do

    step = {"action": "click", "target": {"role": "button", "label": "Place Order"}}
    assert may_do("http://127.0.0.1:80/shop")(step) and not may_do("https://x.example/")(step)
    assert may_do("https://x.example/")({"action": "click", "target": {"role": "button", "label": "Add to cart"}})
