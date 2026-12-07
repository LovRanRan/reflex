"""Work out the expected facts of tasks_new.json from the live sites and compare.

Every task is done the way a person would do it (clicks in a fresh browser
context), and every pick is computed from what the page shows. Prints one line
per task and set; exit code 1 if anything changed or could not be read.
`truth_new.py N2 N6` runs only those tasks; -v also shows what was found.
"""
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

TASKS = json.loads((Path(__file__).parent / "tasks_new.json").read_text(encoding="utf-8"))["tasks"]
PAUSE = 2000  # ms between page loads


def norm(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def matches(answer, expect):
    a = norm(answer)
    return all(any(norm(alt) in a for alt in (e if isinstance(e, list) else [e])) for e in expect)


def money(s):
    return float(re.search(r"\d[\d,]*(?:\.\d+)?", s).group().replace(",", ""))


def pick(items, best=max):
    """items: [(price, name, ...)]. The one with the best price; a tie between different names is an error."""
    if not items:
        raise ValueError("empty list")
    top = best(i[0] for i in items)
    hits = [i for i in items if i[0] == top]
    if len({i[1] for i in hits}) > 1:
        raise ValueError(f"tie at {top}: {[i[1] for i in hits]}")
    return hits[0]


def n1(pg, p):
    pg.wait_for_selector("a.card")
    pg.get_by_role("button", name="Categories").click()
    pg.get_by_role("link", name=p["category"], exact=True).first.click()
    pg.wait_for_url("**/category/**")
    pg.wait_for_selector("a.card")
    pg.wait_for_timeout(PAUSE)
    pg.get_by_label(p["brand"]).check()
    pg.wait_for_timeout(PAUSE)
    pg.locator("select").first.select_option(label="Price (High - Low)")
    pg.wait_for_timeout(PAUSE + 1000)
    cards = pg.locator("a.card")
    items = [(money(c.locator("[data-test=product-price]").inner_text()),
              c.locator("[data-test=product-name]").inner_text().strip(), i) for i, c in enumerate(cards.all())]
    price, name, i = pick(items)
    cards.nth(i).click()
    pg.wait_for_url("**/product/**")
    pg.wait_for_selector("text=Specifications")
    pg.wait_for_timeout(1000)
    body = pg.inner_text("body")
    if p["brand"] not in body:
        raise ValueError(f"{name} is not by {p['brand']}")
    weight = re.search(r"\nWeight\s+(\S+)", body).group(1)
    return f"{name}, {weight} (${price})"


def n2(pg, p):
    pg.set_default_timeout(60000)
    pg.on("dialog", lambda d: d.accept())

    def add(category, best):
        pg.wait_for_selector("#tbodyid .card")
        with pg.expect_response(lambda r: r.url.endswith("/bycat") and r.request.method == "POST"):
            pg.locator("a#itemc", has_text=category).click()
        pg.wait_for_timeout(PAUSE)
        items = [(money(c.locator("h5").inner_text()), c.locator("h4").inner_text().strip())
                 for c in pg.locator("#tbodyid .card").all()]
        price, name = pick(items, best)
        pg.locator("#tbodyid .card h4 a", has_text=re.compile("^" + re.escape(name) + "$")).click()
        pg.wait_for_selector("a:text-is('Add to cart')")
        pg.wait_for_timeout(PAUSE)
        with pg.expect_event("dialog"):
            pg.click("a:text-is('Add to cart')")
        return price, name

    a = add(p["category_1"], max)
    pg.wait_for_timeout(PAUSE)
    pg.locator("a.nav-link", has_text="Home").click()
    b = add(p["category_2"], min)
    pg.wait_for_timeout(PAUSE)
    pg.click("#cartur")
    pg.wait_for_function("document.querySelectorAll('#tbodyid tr').length == 2", timeout=60000)
    pg.wait_for_timeout(1500)
    total = pg.inner_text("#totalp").strip()
    if money(total) != a[0] + b[0]:
        raise ValueError(f"cart total {total} is not {a} + {b}")
    return f"{total} ({a[1]} + {b[1]})"


def n3(pg, p):
    pg.locator(".filters a", has_text="apparel").click()
    items = []
    while True:
        pg.wait_for_timeout(PAUSE)
        for r in pg.locator(".product").all():
            a = r.locator("h3 a")
            items.append((money(r.locator(".price").inner_text()), a.inner_text().strip(), pg.url, a.get_attribute("href")))
        here, last = map(int, re.search(r"page (\d+) of .* in (\d+) pages", pg.inner_text(".paging-meta")).groups())
        if here >= last:
            break
        pg.locator(".paging a", has_text=">").last.click()
    price, name, list_url, href = pick([i for i in items if i[0] < float(p["limit"])])
    if pg.url != list_url:
        pg.goto(list_url, wait_until="domcontentloaded")
        pg.wait_for_timeout(PAUSE)
    pg.locator(f".product h3 a[href='{href}']").click()
    pg.wait_for_selector("#reviews")
    pg.wait_for_timeout(PAUSE)
    more = pg.locator("#load-more-reviews")
    for _ in range(20):
        if not (more.count() and more.is_visible()):
            break
        more.click()
        pg.wait_for_timeout(PAUSE)
    dates = re.findall(r"\d{4}-\d\d-\d\d", pg.inner_text("#reviews"))
    return f"{name}, {max(dates)} ({price}, {len(dates)} reviews)"


def n4(pg, p):
    pg.fill("#q", p["team"])
    pg.click("input[value='Search']")
    pg.wait_for_url("**q=*")
    pg.wait_for_timeout(1000)
    rows = pg.locator("tr.team").evaluate_all("e => e.map(r => [...r.cells].map(c => c.innerText.trim()))")
    if len(rows) >= 25 or {r[0] for r in rows} != {p["team"]}:
        raise ValueError(f"unexpected rows: {len(rows)}, {({r[0] for r in rows})}")
    wins, year, goals = pick([(int(r[2]), r[1], r[6]) for r in rows])
    return f"{year}, {goals} goals ({wins} wins)"


def n5(pg, p):
    pg.wait_for_selector("button:has-text('Add to cart')")
    pg.wait_for_timeout(1000)
    before = pg.locator("button:has-text('Add to cart')").count()
    pg.get_by_text(p["size"], exact=True).first.click()
    pg.wait_for_timeout(PAUSE)
    buttons = pg.locator("button:has-text('Add to cart')")
    if not 0 < buttons.count() < before:
        raise ValueError(f"the size filter left {buttons.count()} of {before} items")
    items = []
    for i, b in enumerate(buttons.all()):
        lines = [x for x in b.evaluate("e => e.parentElement.innerText").split("\n") if x.strip()]
        k = next(k for k, x in enumerate(lines) if x.startswith("$"))
        items.append((money(lines[k]), lines[k - 1], i))
    low, high = pick(items, min), pick(items, max)
    buttons.nth(low[2]).click()
    pg.wait_for_selector("text=SUBTOTAL")
    for _ in range(int(p["quantity"]) - 1):
        pg.locator("button:text-is('+')").click()
        pg.wait_for_timeout(300)
    pg.locator("button span:text-is('X')").first.click()
    pg.wait_for_timeout(1000)
    buttons.nth(high[2]).click()
    pg.wait_for_timeout(1000)
    total = re.search(r"SUBTOTAL\s*\$\s*([\d.,]+)", pg.inner_text("body"), re.I).group(1)
    if round(low[0] * int(p["quantity"]) + high[0], 2) != money(total):
        raise ValueError(f"subtotal {total} is not {p['quantity']} x {low} + {high}")
    return f"{total} ({p['quantity']} x {low[1]} + {high[1]})"


def close_ad(pg):
    """Automation Exercise: a full-page Google ad can open instead of the link that was clicked."""
    pg.wait_for_timeout(PAUSE + 1000)
    if "google_vignette" not in pg.url:
        return
    for f in pg.frames:
        for b in f.locator("#dismiss-button, [aria-label='Close ad']").all():
            if b.is_visible():
                b.click()
                pg.wait_for_timeout(PAUSE + 1000)
                return


def n6(pg, p):
    pg.wait_for_timeout(1000)
    link = pg.locator(".brands-name a", has_text=p["brand"])
    href = link.evaluate("e => e.href")
    link.click()
    close_ad(pg)
    if "/brand_products/" not in pg.url:
        print("   note: ad not closed, opened the brand page by address", file=sys.stderr)
        pg.goto(href, wait_until="domcontentloaded")
    items = pg.locator(".features_items .product-image-wrapper").evaluate_all(
        "e => e.map(x => [x.querySelector('.productinfo h2').innerText, x.querySelector('.productinfo p').firstChild.textContent,"
        " x.querySelector('a[href^=\"/product_details/\"]').getAttribute('href')])")
    price, name, href = pick([(money(a), b, c) for a, b, c in items])
    pg.locator(f"a[href='{href}']").click()
    close_ad(pg)
    if "/product_details/" not in pg.url:
        print("   note: ad not closed, opened the product by address", file=sys.stderr)
        pg.goto("https://automationexercise.com" + href, wait_until="domcontentloaded")
        pg.wait_for_timeout(PAUSE)
    name = pg.inner_text(".product-information h2").strip()
    pg.fill("#quantity", p["quantity"])
    pg.click("button.cart")
    pg.locator(".modal-content a", has_text="View Cart").click()
    close_ad(pg)
    if "/view_cart" not in pg.url:
        print("   note: ad not closed, opened the cart by address", file=sys.stderr)
        pg.goto("https://automationexercise.com/view_cart", wait_until="domcontentloaded")
    total = pg.locator(".cart_total_price").all_inner_texts()
    if len(total) != 1 or money(total[0]) != price * int(p["quantity"]):
        raise ValueError(f"cart totals {total}, expected {p['quantity']} x {price}")
    return f"{name}, {total[0]}"


def n7(pg, p):
    place = {"fourth": "4", "fifth": "5"}[p["place"]]
    row = pg.locator("table.wikitable").first.locator("tr", has=pg.locator("a", has_text=p["year"]))
    row.locator("a", has_text="details").first.click()
    pg.wait_for_url(f"**{p['year']}_Summer_Olympics*")
    pg.wait_for_timeout(PAUSE)
    final = pg.locator("table.wikitable").filter(has=pg.locator("th", has_text="Rank")).last
    rows = [r for r in final.locator("tr").all() if r.locator("td").count() > 8 and r.locator("td").first.inner_text().strip() == place]
    if len(rows) != 1:
        raise ValueError(f"{len(rows)} rows for place {place}")
    cells = [c.strip() for c in rows[0].locator("td").all_inner_texts()]
    distance = cells[9] if len(cells) > 9 else cells[-1]
    link = rows[0].locator("td").nth(1).locator("a").first
    name = link.inner_text().strip()
    link.click()
    pg.wait_for_url(lambda u: "Summer_Olympics" not in u)
    pg.wait_for_timeout(PAUSE)
    text = pg.inner_text("#mw-content-text")
    years = set(re.findall(r"Born\s[^\n]*?\b(1[89]\d\d)\b", text)) | set(re.findall(r"\((?:born )?\d+ \w+ (1[89]\d\d)\b", text)[:1])
    if len(years) != 1:
        raise ValueError(f"birth years of {name}: {sorted(years)}")
    return f"{name}, {distance} m, born {years.pop()}"


def n8(pg, p):
    pg.locator("main a", has_text="Vehicle tax, MOT and insurance").click()
    pg.wait_for_url("**/vehicle-tax-mot-insurance")
    pg.wait_for_timeout(PAUSE)
    pg.get_by_role("link", name="Vehicle tax rates", exact=True).click()
    pg.wait_for_url("**/vehicle-tax-rate-tables")
    pg.wait_for_timeout(PAUSE)
    new = int(p["year"]) > 2001  # the years used are well clear of the limits of 1 March 2001 and 31 March 2017
    section = "Cars registered between 1 March 2001 and 31 March 2017" if new else \
        "Cars and light goods vehicles registered before 1 March 2001"
    pg.get_by_role("link", name=section, exact=True).first.click()
    pg.wait_for_url("**/vehicle-tax-rate-tables/rates-for-cars-*")
    pg.wait_for_selector("main table")
    value = int(re.search(r"(\d+) (?:g/km|cc)", p["detail"]).group(1))
    table = pg.locator("main table").first.evaluate("t => [...t.rows].map(r => [...r.cells].map(c => c.innerText.trim()))")
    column = table[0].index("Single 6 month payment")

    def covers(band):
        n = [int(x) for x in re.findall(r"\d+", band)]
        if re.search(r"not over|up to", band, re.I):
            return value <= n[0]
        return value > n[0] if "over" in band.lower() else n[0] <= value <= n[1]

    rows = [r for r in table[1:] if covers(r[0])]
    if len(rows) != 1:
        raise ValueError(f"{len(rows)} rows cover {p['detail']}")
    return f"{rows[0][column]} ({rows[0][0]})"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    verbose = "-v" in sys.argv
    only = set(sys.argv[1:]) - {"-v"}
    changed = False
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for t in TASKS:
            if only and t["id"] not in only:
                continue
            for k, label in enumerate("AB"):
                ctx = browser.new_context(viewport={"width": 1280, "height": 900})
                pg = ctx.new_page()
                try:
                    pg.goto(t["start"], wait_until="domcontentloaded", timeout=60000)
                    pg.wait_for_timeout(PAUSE)
                    found = globals()[t["id"].lower()](pg, t["params"][k])
                    ok = matches(found, t["expect"][k]) and not matches(found, t["expect"][1 - k])
                except Exception as e:
                    found, ok = f"error: {type(e).__name__}: {str(e).splitlines()[0]}", False
                changed |= not ok
                print(t["id"], label, "OK" if ok else f"CHANGED {found}", flush=True)
                if verbose and ok:
                    print("    ", found, flush=True)
                ctx.close()
                time.sleep(PAUSE / 1000)
        browser.close()
    sys.exit(1 if changed else 0)


if __name__ == "__main__":
    main()
