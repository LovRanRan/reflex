"""End-state judges for docs/BENCH_WEB.md tasks. judge(task, k, state, answer) -> (ok, detail).
Local tasks read the server state (benchmarks/web/server.py /__state); public tasks read the arm's final answer.
k = which parameter set (0 / 1; 2 and 3: 4.10, see tasks.json)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import data  # noqa: E402

TASKS_FILE = Path(__file__).resolve().parent / "tasks.json"


def load_tasks(file: Path | str | None = None) -> list[dict[str, Any]]:
    return json.loads(Path(file or TASKS_FILE).read_text(encoding="utf-8"))["tasks"]


def task_text(task: dict[str, Any], k: int) -> str:
    return task["task"].format(**task["params"][k])


def _norm(s: str | None) -> str:
    return " ".join((s or "").lower().split())


def shop_cheapest(task, k, state, answer):
    p = task["params"][k]
    stock = [x for x in data.products(state) if x[2] == p["category"] and x[4] > 0]
    sku = min(stock, key=lambda x: x[3])[0]
    orders = state["shop"]["orders"]
    if len(orders) != 1:
        return False, f"{len(orders)} orders placed (want 1)"
    o = orders[0]
    got = [(i["sku"], i["qty"]) for i in o["items"]]
    want = [(sku, int(p["qty"]))]
    if got != want:
        return False, f"items {got} (want {want})"
    if _norm(o["name"]) != _norm(p["name"]) or o["shipping"] != "Standard":
        return False, f"name/shipping {o['name']!r}/{o['shipping']}"
    return True, f"order {o['id']}: {got}"


def shop_coupon(task, k, state, answer):
    seed = data.SHOP_SEEDS[task["seeds"][k]["shop"]]
    orders = state["shop"]["orders"]
    if len(orders) != 1:
        return False, f"{len(orders)} orders placed (want 1)"
    o = orders[0]
    got = sorted((i["sku"], i["qty"]) for i in o["items"])
    if got != sorted((s, q) for s, q in seed["cart"]):
        return False, f"items {got} changed"
    if o["coupon"] != seed["coupon"] or not o["gift"]:
        return False, f"coupon {o['coupon']!r} gift {o['gift']}"
    if _norm(o["name"]) != _norm(task["params"][k]["name"]) or o["shipping"] != "Standard":
        return False, f"name/shipping {o['name']!r}/{o['shipping']}"
    return True, f"order {o['id']} total {o['total']}"


def mail_room(task, k, state, answer):
    mail = state["mail"]
    rec = task["params"][k]["recipient"].lower()
    latest = max((m for m in mail["messages"] if m["from"].startswith(rec + "@")), key=lambda m: m["date"])
    sent = mail["sent"]
    if len(sent) != 1:
        return False, f"{len(sent)} messages sent (want 1)"
    m = sent[0]
    if m["in_reply_to"] != latest["id"] or m["to"] != latest["from"]:
        return False, f"replied to {m['in_reply_to']} / {m['to']} (want {latest['id']} / {latest['from']})"
    if _norm(mail["room"]) not in _norm(m["body"]):
        return False, f"body lacks room {mail['room']}: {m['body'][:80]!r}"
    return True, "reply sent with the room"


def admin_ship(task, k, state, answer):
    want = data.oldest_pending(int(task["params"][k]["n"]), task["seeds"][k].get("admin", "default"))
    got = state["admin"]["log"]
    return (sorted(got) == sorted(want), f"shipped {got} (want {want})")


def admin_ship_customer(task, k, state, answer):
    want = data.pending_of(task["params"][k]["customer"], task["seeds"][k].get("admin", "default"))
    got = state["admin"]["log"]
    return (sorted(got) == sorted(want), f"shipped {got} (want {want})")


def shop_remove(task, k, state, answer):
    price = {x[0]: x[3] for x in data.PRODUCTS}
    cart = data.SHOP_SEEDS[task["seeds"][k]["shop"]]["cart"]
    top = max(cart, key=lambda x: price[x[0]] * x[1])[0]  # also the highest price per piece in every seed
    orders = state["shop"]["orders"]
    if len(orders) != 1:
        return False, f"{len(orders)} orders placed (want 1)"
    o = orders[0]
    got, want = sorted((i["sku"], i["qty"]) for i in o["items"]), sorted((s, q) for s, q in cart if s != top)
    if got != want:
        return False, f"items {got} (want {want})"
    if _norm(o["name"]) != _norm(task["params"][k]["name"]) or o["shipping"] != "Standard":
        return False, f"name/shipping {o['name']!r}/{o['shipping']}"
    return True, f"order {o['id']}: {got}"


def booking(task, k, state, answer):
    p = task["params"][k]
    bs = state["booking"]["bookings"]
    if len(bs) != 1:
        return False, f"{len(bs)} bookings (want 1)"
    b = bs[0]
    digits = lambda s: re.sub(r"\D", "", s)  # noqa: E731
    bad = [f for f, ok in [("date", b["date"] == p["date"]), ("time", b["time"] == p["time"]),
                           ("party", b["party"] == p["party"]), ("seating", b["seating"] == "Window"),
                           ("name", _norm(b["name"]) == _norm(p["name"])),
                           ("phone", digits(b["phone"]) == digits(p["phone"]))] if not ok]
    return (not bad, f"booking {b['id']}" + (f" wrong: {bad}" if bad else ""))


def answer_all(task, k, state, answer):
    want = task["expect"][k]
    miss = [w for w in want  # a list inside = accepted alternatives
            if not any(_norm(x) in _norm(answer) for x in (w if isinstance(w, list) else [w]))]
    return (not miss, f"answer {answer!r}" + (f" lacks {miss}" if miss else ""))


NOT_SHOWN = re.compile(r"complet|hidden|no longer|marked|\bnot\b|n't")


def answer_todos(task, k, state, answer):
    """a and c named; b not named as shown. A sentence that says b is completed / hidden / no longer listed does
    not count as naming it (full run v1, 2026-12-06: 9 correct answers failed on '"call mom" is hidden';
    full run v2: '"call mom" was not shown'; v3: '... was not in the list': any sentence with a negation counts)."""
    p = task["params"][k]
    a = _norm(answer)
    shown = " ".join(s for s in re.split(r"[.!;\n]", a) if not NOT_SHOWN.search(s))
    ok = _norm(p["a"]) in a and _norm(p["c"]) in a and _norm(p["b"]) not in shown
    return ok, f"answer {answer!r}"


JUDGES = {f.__name__: f for f in (shop_cheapest, shop_coupon, mail_room, admin_ship, admin_ship_customer, shop_remove,
                                  booking, answer_all, answer_todos)}


def judge(task: dict[str, Any], k: int, state: dict[str, Any] | None, answer: str | None) -> tuple[bool, str]:
    return JUDGES[task["judge"]](task, k, state, answer or "")
