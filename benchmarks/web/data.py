"""Seed data for the local benchmark sites (docs/BENCH_WEB.md §1). Deterministic: a seed dict picks the
hidden values a task depends on (coupon code, room number, ...), so each task's 2 parameter sets differ."""

from __future__ import annotations

import copy
from typing import Any

# ---------------- shop ----------------
# (sku, name, category, price, stock). "Featured" order = list order: the cheapest in-stock keyboard is on page 2.
PRODUCTS = [
    ("K-105", "Gaming Keyboard", "Keyboards", 89.00, 4),
    ("K-101", "Basic Keyboard", "Keyboards", 19.50, 0),
    ("K-104", "Mechanical Keyboard", "Keyboards", 79.00, 6),
    ("K-106", "Wireless Keyboard", "Keyboards", 39.90, 8),
    ("K-107", "Ergonomic Keyboard", "Keyboards", 59.00, 2),
    ("K-108", "Silent Keyboard", "Keyboards", 34.50, 5),
    ("K-102", "Office Keyboard", "Keyboards", 24.00, 5),
    ("K-103", "Compact Keyboard", "Keyboards", 22.75, 3),
    ("M-204", "Gaming Mouse", "Mice", 49.00, 7),
    ("M-202", "Cheap Mouse", "Mice", 7.49, 0),
    ("M-205", "Vertical Mouse", "Mice", 29.00, 3),
    ("M-203", "Office Mouse", "Mice", 12.00, 9),
    ("M-206", "Wireless Mouse", "Mice", 15.50, 4),
    ("M-201", "Travel Mouse", "Mice", 8.99, 2),
    ("M-207", "Trackball Mouse", "Mice", 39.00, 1),
    ("D-301", "24-inch Monitor", "Monitors", 149.00, 3),
    ("D-302", "27-inch Monitor", "Monitors", 229.00, 2),
    ("D-303", "Portable Monitor", "Monitors", 119.00, 0),
    *[(f"C-4{i:02d}", f"USB Cable {i}", "Cables", 3.0 + i, 20) for i in range(1, 13)],
]
SHOP_SEEDS = {
    "default": {"coupon": "SAVE10", "coupon_pct": 10, "cart": []},
    "coupon_a": {"coupon": "WINTER15", "coupon_pct": 15, "cart": [["K-104", 1]]},
    "coupon_b": {"coupon": "THANKS20", "coupon_pct": 20, "cart": [["M-204", 1], ["C-403", 2]]},
    # 4.10 (DESIGN_PREDICTIVE §9 V4), written before the code it tests
    "coupon_c": {"coupon": "SPRING25", "coupon_pct": 25, "cart": [["D-301", 1], ["K-102", 1], ["C-405", 1]]},
    "restock": {"coupon": "SAVE10", "coupon_pct": 10, "cart": [], "stock": {"K-101": 5}},  # a cheaper one is back
    "remove_a": {"coupon": "SAVE10", "coupon_pct": 10, "cart": [["K-102", 1], ["M-204", 1], ["C-403", 1]]},
    "remove_b": {"coupon": "SAVE10", "coupon_pct": 10, "cart": [["K-104", 1], ["M-201", 1]]},
    "remove_c": {"coupon": "SAVE10", "coupon_pct": 10, "cart": [["M-203", 1], ["D-302", 1], ["K-106", 2], ["C-405", 1]]},
}


def products(state: dict[str, Any] | None = None) -> list[tuple[str, str, str, float, int]]:
    """PRODUCTS with the seed's stock changes."""
    stock = (state or {}).get("shop", {}).get("stock", {})
    return [(sku, name, cat, price, stock.get(sku, n)) for sku, name, cat, price, n in PRODUCTS]


# ---------------- mail ----------------
def _mail(room: str, people: dict[str, str], variant: str = "") -> list[dict[str, Any]]:
    """variant "new_mail": the recipient wrote again after "Where is the sync?". "other": also, the room is in an
    email with another subject, and "Re: Project sync" is somebody else asking about the old room."""
    a, b = people["recipient"], people["sender"]
    al, bl = a.lower(), b.lower()
    rows = [
        (1, "Newsletter", "news@shop.example", "Weekly deals", "2027-01-04 08:00", "This week's deals inside."),
        (2, a, f"{al}@corp.example", "Lunch on Friday?", "2027-01-04 09:10", "Want to grab lunch on Friday?"),
        (3, "IT Support", "it@corp.example", "Password policy", "2027-01-04 10:30", "Passwords now expire every 90 days."),
        (4, b, f"{bl}@corp.example", "Re: Project sync",
         "2027-01-04 11:45", f"Hi all, we moved the project sync to room {room} at 3pm. See you there, {b}"),
        (5, "Carol", "carol@corp.example", "Slides", "2027-01-04 12:05", "Here are the slides from Monday."),
        (6, a, f"{al}@corp.example", "Where is the sync?", "2027-01-04 13:20",
         "Hi, which room is the project sync in today? Thanks!"),
        (7, "Calendar", "calendar@corp.example", "Reminder: Project sync", "2027-01-04 13:30",
         "Project sync today at 3pm (location: see thread)."),
        (8, b, f"{bl}@corp.example", "Budget numbers", "2027-01-03 16:00", "Budget numbers for Q1 attached."),
        (9, "Dan", "dan@corp.example", "Offsite", "2027-01-03 15:00", "Offsite is planned for March, room TBD."),
        (10, a, f"{al}@corp.example", "Old meeting notes", "2027-01-02 17:00", "Notes from the room 2A-01 meeting."),
    ]
    if variant:
        rows.append((11, a, f"{al}@corp.example", "Quick question", "2027-01-04 13:50",
                     "Me again: can you send me the room for the project sync?"))
    if variant == "other":
        rows[3] = (4, b, f"{bl}@corp.example", "Room change for today", "2027-01-04 11:45", rows[3][5])
        rows[4] = (5, "Carol", "carol@corp.example", "Re: Project sync", "2027-01-04 12:05",
                   "Is the project sync still in room 4B-12?")
    return [{"id": i, "from_name": n, "from": e, "subject": s, "date": d, "body": body, "folder": "inbox",
             "read": False} for i, n, e, s, d, body in rows]


MAIL_SEEDS = {
    "default": {"room": "4B-12", "people": {"sender": "Bob", "recipient": "Alice"}},
    "room_a": {"room": "4B-12", "people": {"sender": "Bob", "recipient": "Alice"}},
    "room_b": {"room": "7C-03", "people": {"sender": "Dana", "recipient": "Erin"}},
    "room_c": {"room": "2D-17", "people": {"sender": "Frank", "recipient": "Grace"}, "variant": "other"},
    "room_a_new_mail": {"room": "4B-12", "people": {"sender": "Bob", "recipient": "Alice"}, "variant": "new_mail"},
}

# ---------------- admin ----------------
_CUSTOMERS = ["Ann", "Ben", "Cho", "Dev", "Eli", "Fay", "Gus", "Hal", "Ivy", "Jo"]
_PENDING = {1003, 1007, 1012, 1015, 1019, 1024, 1028, 1031, 1036, 1039}
_CANCELLED = {1005, 1021, 1033}
ADMIN_SEEDS = {"default": _PENDING, "orders_b": {1002, 1009, 1014, 1017, 1022, 1026, 1030, 1032, 1035, 1040}}


def _orders(seed: str = "default") -> list[dict[str, Any]]:
    out = []
    for k, oid in enumerate(range(1001, 1041)):
        status = "Pending" if oid in ADMIN_SEEDS[seed] else "Cancelled" if oid in _CANCELLED else "Shipped"
        out.append({"id": oid, "customer": _CUSTOMERS[k % 10], "date": f"2026-12-{1 + k % 28:02d} {8 + k % 10:02d}:00",
                    "status": status, "total": round(20 + (k * 37) % 180 + 0.99, 2)})
    return out


def oldest_pending(n: int, seed: str = "default") -> list[int]:
    pend = sorted((o for o in _orders(seed) if o["status"] == "Pending"), key=lambda o: (o["date"], o["id"]))
    return [o["id"] for o in pend[:n]]


def pending_of(customer: str, seed: str = "default") -> list[int]:
    return [o["id"] for o in _orders(seed) if o["status"] == "Pending" and o["customer"] == customer]


# ---------------- booking ----------------
BOOKING_DATES = [f"2027-01-{d:02d}" for d in range(10, 24)]
BOOKING_TIMES = ["17:30", "18:00", "18:30", "19:00", "19:30", "20:00", "20:30"]


def initial_state(seeds: dict[str, str] | None = None) -> dict[str, Any]:
    seeds = seeds or {}
    shop = copy.deepcopy(SHOP_SEEDS[seeds.get("shop", "default")])
    mail = MAIL_SEEDS[seeds.get("mail", "default")]
    return {
        "seeds": dict(seeds),
        "shop": {"coupon": shop["coupon"], "coupon_pct": shop["coupon_pct"], "stock": shop.get("stock", {}),
                 "cart": {"items": [{"sku": s, "qty": q} for s, q in shop["cart"]], "coupon": None, "gift": False},
                 "orders": []},
        "mail": {"messages": _mail(mail["room"], mail["people"], mail.get("variant", "")), "sent": [], "room": mail["room"],
                 "people": mail["people"]},
        "admin": {"orders": _orders(seeds.get("admin", "default")), "log": []},
        "booking": {"bookings": []},
    }
