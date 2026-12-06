"""Local benchmark sites (docs/BENCH_WEB.md §1): static pages from sites/ + a JSON API with server-side state.

  POST /__reset   body {"shop": "coupon_a", "mail": "room_b"}  -> fresh state from data.initial_state
  GET  /__state   -> the whole state (judges read this, whatever browser the arm used)
  /api/...        -> what the pages call (fetch); every page works without our driver

Run:  python benchmarks/web/server.py [port]       (default 8765, sites at http://127.0.0.1:8765/shop/ ...)
"""

from __future__ import annotations

import functools
import http.server
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import data  # noqa: E402

SITES = Path(__file__).resolve().parent / "sites"
SLOW_S = 0.4  # list endpoints answer late, like a real search


def _cart_view(st: dict[str, Any]) -> dict[str, Any]:
    shop = st["shop"]
    by = {p[0]: p for p in data.PRODUCTS}
    items = [{"sku": i["sku"], "name": by[i["sku"]][1], "price": by[i["sku"]][3], "qty": i["qty"]}
             for i in shop["cart"]["items"]]
    sub = round(sum(i["price"] * i["qty"] for i in items), 2)
    pct = shop["coupon_pct"] if shop["cart"]["coupon"] else 0
    return {"items": items, "subtotal": sub, "coupon": shop["cart"]["coupon"], "discount_pct": pct,
            "gift": shop["cart"]["gift"], "total": round(sub * (1 - pct / 100) + (2.5 if shop["cart"]["gift"] else 0), 2)}


class State:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.st = data.initial_state()

    def reset(self, seeds: dict[str, str]) -> None:
        with self.lock:
            self.st = data.initial_state(seeds)

    # ---- API: returns (status, json) ----
    def get(self, path: str, q: dict[str, str]) -> tuple[int, Any]:
        st = self.st
        if path == "/__state":
            return 200, st
        if path == "/api/shop/products":
            time.sleep(SLOW_S)
            rows = [dict(zip(("sku", "name", "category", "price", "stock"), p)) for p in data.products(st)]
            if q.get("c"):
                rows = [r for r in rows if r["category"] == q["c"]]
            if q.get("q"):
                rows = [r for r in rows if q["q"].lower() in r["name"].lower()]
            return 200, rows
        if path == "/api/shop/product":
            p = next((p for p in data.products(st) if p[0] == q.get("sku")), None)
            return (404, {"error": "no such product"}) if p is None else \
                (200, dict(zip(("sku", "name", "category", "price", "stock"), p)))
        if path == "/api/shop/cart":
            return 200, _cart_view(st)
        if path == "/api/shop/help":
            return 200, {"coupon": st["shop"]["coupon"], "pct": st["shop"]["coupon_pct"]}
        if path == "/api/mail/messages":
            time.sleep(SLOW_S / 2)
            folder = q.get("folder", "inbox")
            msgs = st["mail"]["sent"] if folder == "sent" else [m for m in st["mail"]["messages"] if m["folder"] == folder]
            return 200, sorted(msgs, key=lambda m: m["date"], reverse=True)
        if path == "/api/mail/message":
            m = next((m for m in st["mail"]["messages"] + st["mail"]["sent"] if str(m["id"]) == q.get("id")), None)
            if m is None:
                return 404, {"error": "no such message"}
            m["read"] = True
            return 200, m
        if path == "/api/admin/orders":
            time.sleep(SLOW_S / 2)
            return 200, st["admin"]["orders"]
        if path == "/api/booking/options":
            return 200, {"dates": data.BOOKING_DATES, "times": data.BOOKING_TIMES}
        return 404, {"error": f"no route {path}"}

    def post(self, path: str, body: dict[str, Any]) -> tuple[int, Any]:
        st = self.st
        shop = st["shop"]
        if path == "/api/shop/cart/add":
            p = next((p for p in data.products(st) if p[0] == body.get("sku")), None)
            qty = int(body.get("qty", 1))
            if p is None:
                return 404, {"error": "no such product"}
            have = sum(i["qty"] for i in shop["cart"]["items"] if i["sku"] == p[0])
            if p[4] == 0:
                return 400, {"error": "Out of stock"}
            if qty < 1 or have + qty > p[4]:
                return 400, {"error": f"Only {p[4]} in stock"}
            for i in shop["cart"]["items"]:
                if i["sku"] == p[0]:
                    i["qty"] += qty
                    break
            else:
                shop["cart"]["items"].append({"sku": p[0], "qty": qty})
            return 200, _cart_view(st)
        if path == "/api/shop/cart/remove":
            shop["cart"]["items"] = [i for i in shop["cart"]["items"] if i["sku"] != body.get("sku")]
            return 200, _cart_view(st)
        if path == "/api/shop/cart/coupon":
            if (body.get("code") or "").strip().upper() != shop["coupon"]:
                return 400, {"error": "Invalid coupon code"}
            shop["cart"]["coupon"] = shop["coupon"]
            return 200, _cart_view(st)
        if path == "/api/shop/cart/gift":
            shop["cart"]["gift"] = bool(body.get("gift"))
            return 200, _cart_view(st)
        if path == "/api/shop/order":
            view = _cart_view(st)
            if not view["items"]:
                return 400, {"error": "Your cart is empty"}
            if not (body.get("name") or "").strip():
                return 400, {"error": "Full name is required"}
            order = {"id": 5001 + len(shop["orders"]), **view, "name": body["name"].strip(),
                     "shipping": body.get("shipping", "Standard")}
            shop["orders"].append(order)
            shop["cart"] = {"items": [], "coupon": None, "gift": False}
            return 200, order
        if path == "/api/mail/send":
            if not body.get("to") or not (body.get("body") or "").strip():
                return 400, {"error": "To and message are required"}
            m = {"id": 900 + len(st["mail"]["sent"]), "to": body["to"], "subject": body.get("subject", ""),
                 "body": body["body"], "in_reply_to": body.get("in_reply_to"), "date": "2027-01-04 14:00",
                 "folder": "sent", "from_name": "Me", "from": "me@corp.example"}
            st["mail"]["sent"].append(m)
            return 200, m
        if path == "/api/admin/ship":
            o = next((o for o in st["admin"]["orders"] if o["id"] == body.get("id")), None)
            if o is None or o["status"] != "Pending":
                return 400, {"error": "Only pending orders can be shipped"}
            o["status"] = "Shipped"
            st["admin"]["log"].append(o["id"])
            return 200, o
        if path == "/api/booking/submit":
            b = {k: str(body.get(k, "")).strip() for k in ("date", "time", "party", "seating", "name", "phone", "notes")}
            import re

            if not re.fullmatch(r"\d{3}-\d{3}-\d{4}", b["phone"]):
                return 400, {"error": "Phone must look like 555-123-4567"}
            if not b["name"] or b["date"] not in data.BOOKING_DATES or b["time"] not in data.BOOKING_TIMES:
                return 400, {"error": "Please complete all fields"}
            b["id"] = 7001 + len(st["booking"]["bookings"])
            st["booking"]["bookings"].append(b)
            return 200, b
        return 404, {"error": f"no route {path}"}


class Handler(http.server.SimpleHTTPRequestHandler):
    state: State

    def log_message(self, *a: Any) -> None:
        pass

    def _json(self, code: int, obj: Any) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        if u.path.startswith(("/api/", "/__state")):
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            with self.state.lock:
                code, obj = self.state.get(u.path, q)
                obj = json.loads(json.dumps(obj))  # copy under the lock
            self._json(code, obj)
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "bad JSON"})
            return
        if u.path == "/__reset":
            self.state.reset(body)
            self._json(200, {"ok": True})
            return
        with self.state.lock:
            code, obj = self.state.post(u.path, body)
            obj = json.loads(json.dumps(obj))
        self._json(code, obj)

    def end_headers(self) -> None:
        if not self.path.startswith(("/api/", "/__")):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()


class SiteServer:
    """In-process server for tests and the benchmark runner: `with SiteServer() as s: s.url("shop/")`."""

    def __init__(self, port: int = 0) -> None:
        self.state = State()
        handler = functools.partial(type("H", (Handler,), {"state": self.state}), directory=str(SITES))
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
        self.port = self.httpd.server_address[1]
        self._t = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def url(self, path: str = "") -> str:
        return f"http://127.0.0.1:{self.port}/{path.lstrip('/')}"

    def reset(self, seeds: dict[str, str] | None = None) -> None:
        self.state.reset(seeds or {})

    def snapshot_state(self) -> dict[str, Any]:
        with self.state.lock:
            return json.loads(json.dumps(self.state.st))

    def __enter__(self) -> SiteServer:
        self._t.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    with SiteServer(port) as s:
        print(f"sites at {s.url()}  (shop/ mail/ admin/ booking/)  Ctrl+C to stop")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
