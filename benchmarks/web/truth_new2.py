"""Does the tasks of tasks_new2.json on the live sites and compares the result with "expect".

truth_new2.py            all tasks, both sets
truth_new2.py M2 M5 -v   only those; -v shows what was found
Exit code 1 if anything differs. Every pick is computed from what the pages show; a tie is an error.
"""
import json, re, sys, time
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

PAUSE = 2500   # ms after each page load, so a site never gets two loads within 2 seconds
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def norm(s):
    return " ".join(str(s).split()).casefold()


def judge(answer, facts):
    """The facts that are missing from the answer."""
    a = norm(answer)
    return [f for f in facts if not any(norm(x) in a for x in ([f] if isinstance(f, str) else f))]


def number(s):
    return float(re.sub(r"[^\d.]", "", s))


def best(items, key, largest):
    """The one item with the largest (smallest) key; a tie is an error."""
    if not items:
        raise ValueError("nothing to choose from")
    top = (max if largest else min)(key(x) for x in items)
    hits = [x for x in items if key(x) == top]
    if len(hits) > 1:
        raise ValueError(f"tie at {top}: {hits}")
    return hits[0]


def opened(pg):
    pg.wait_for_load_state("domcontentloaded")
    pg.wait_for_timeout(PAUSE)


def rows(table):
    """The cell texts of the body rows of a table."""
    out = table.evaluate("t => [...t.rows].map(r => [...r.cells].map(c => c.innerText))")
    return [[" ".join(c.split()) for c in r] for r in out]


def m1(pg, p):
    drinks = []
    for li in pg.locator("li:has(.cup)").all():
        name, price = li.locator("h4").inner_text().split("$")
        drinks.append((name.strip(), float(price), [norm(x) for x in li.locator(".ingredient").all_inner_texts()]))
    pick = best([d for d in drinks if norm(p["ingredient"]) in d[2]], lambda d: d[1], False)

    def add(name):
        pg.locator("li:has(.cup)").filter(has=pg.locator("h4", has_text=re.compile(rf"^\s*{re.escape(name)}\s*\$"))).locator(".cup-body").click()
        pg.wait_for_timeout(400)
        skip = pg.get_by_role("button", name="Nah, I'll skip.")
        if skip.is_visible():
            skip.click()
            pg.wait_for_timeout(300)
    for _ in range(int(p["count"])):
        add(pick[0])
    add(p["extra"])
    pg.get_by_role("link", name="Cart page").click()
    pg.wait_for_timeout(800)
    total = re.search(r"\$([\d.]+)", pg.locator("[data-test=checkout]").inner_text()).group(1)
    lines = [" ".join(x.split()) for x in pg.locator(".list > div > ul > li.list-item").all_inner_texts()]
    return f"{p['count']} x {pick[0]} + {p['extra']}: ${total}  (cart: {lines})"


def m2(pg, p):
    pg.get_by_role("link", name="Git Pocket Guide").wait_for()
    table = rows(pg.locator("table").first)
    titles = [next(c for c in r if c) for r in table if r and norm(r[-1]) == norm(p["publisher"])]
    books = []
    for t in titles:
        pg.get_by_role("link", name=t, exact=True).click()
        pg.get_by_text("Total Pages").first.wait_for()
        pg.wait_for_timeout(PAUSE)
        text = " ".join(pg.inner_text("body").split())
        assert norm(t) in norm(text) and norm("Publisher : " + p["publisher"]) in norm(text), t
        books.append((t, int(re.search(r"Total Pages : (\d+)", text).group(1))))
        pg.get_by_role("button", name="Back To Book Store").click()
        pg.wait_for_timeout(PAUSE)
    t, n = best(books, lambda b: b[1], p["extreme"] == "most")
    return f"{t}: {n} pages  (of {books})"


def m3(pg, p):
    people = []
    pg.locator("#example_next").wait_for()
    while True:
        people += [r for r in rows(pg.locator("#example")) if r[-1].isdigit()]
        nxt = pg.locator("#example_next")
        if "disabled" in nxt.get_attribute("class"):
            break
        nxt.click()
        pg.wait_for_timeout(500)
    total = int(re.search(r"of (\d+) entries", pg.locator("#example_info").inner_text()).group(1))
    assert len(people) == total, f"read {len(people)} of {total}"
    here = [r for r in people if norm(r[2]) == norm(p["office"])]
    r = best(here, lambda r: int(r[3]), p["extreme"] == "oldest")
    return f"{r[0]}, {r[1]}, {r[3]}  (of {len(here)} in {p['office']})"


def m4(pg, p):
    pg.get_by_role("button", name="Currency").click()
    pg.locator("button.currency-select", has_text={"euros": "Euro", "pounds": "Pound"}[p["currency"]]).click()
    opened(pg)
    cat = {"phone": "Phones & PDAs", "laptop": "Laptops & Notebooks"}[p["product"]]
    link = pg.locator("#menu").get_by_role("link", name=cat, exact=True)
    link.hover()
    sub = pg.locator("#menu .see-all", has_text=cat)
    (sub if sub.count() else link).click()
    opened(pg)
    assert pg.locator("#content h2").first.inner_text().strip() == cat
    assert "(1 Pages)" in pg.inner_text("#content")
    goods = []
    for c in pg.locator(".product-thumb").all():
        price = c.locator(".price").inner_text().split("Ex Tax")[0].split()[0]    # the first price is the one to pay
        goods.append((c.locator("h4").inner_text().strip(), price))
    name, price = best(goods, lambda g: number(g[1]), p["extreme"] != "cheapest")
    assert {"euros": "€", "pounds": "£"}[p["currency"]] in price
    return f"{name}: {price}  (of {goods})"


def span(s):
    """'About 1660/1' -> (1660, 1661); 'Probably 1734-42' -> (1734, 1742)"""
    m = re.search(r"(\d{4})(?:\s*[-/–]\s*(\d{1,4}))?", s)
    a, b = m.group(1), m.group(2) or m.group(1)
    return int(a), int(a[:4 - len(b)] + b)


def m5(pg, p):
    no = pg.get_by_role("button", name="Reject all cookies")
    try:
        no.click(timeout=8000)
        pg.wait_for_timeout(800)
    except Exception:
        pass
    box = pg.get_by_label("Search by keyword").first
    box.fill(p["artist"])
    box.press("Enter")
    opened(pg)
    while pg.get_by_role("button", name="See more").count() and pg.get_by_role("button", name="See more").last.is_visible():
        pg.get_by_role("button", name="See more").last.click()
        pg.wait_for_timeout(PAUSE)
    lines = [x.strip() for x in pg.inner_text("main").splitlines() if x.strip()]
    works = [(lines[i - 1], span(lines[i + 1])) for i, x in enumerate(lines)
             if norm(x) == norm("Artist: " + p["artist"]) and lines[i + 1].startswith("Date made:")]
    first = p["order"] == "first"
    w = best(works, lambda w: w[1][1] if first else w[1][0], not first)
    for o in works:     # no other work may overlap in time
        if o != w and not (o[1][0] > w[1][1] if first else o[1][1] < w[1][0]):
            raise ValueError(f"not clear: {w} and {o}")
    pg.get_by_role("link", name=w[0]).first.click()
    opened(pg)
    lines = [x.strip() for x in pg.inner_text("main").splitlines() if x.strip()]
    get = lambda k: lines[lines.index(k) + 1]
    assert norm(get("Artist")) == norm(p["artist"]), get("Artist")
    credit = get("Acquisition credit")
    return f"{get('Full title')}, acquired {re.findall(r'[0-9]{4}', credit)[-1]}  ({get('Date made')}; {credit}; of {works})"


def m6(pg, p):
    a, b = (datetime.strptime(p[k], "%d %B %Y").strftime("%Y-%m-%d") for k in ("start", "end"))
    pg.locator("#minmagnitude").fill("6")
    pg.locator("#starttime").fill(a + " 00:00:00")
    pg.locator("#endtime").fill(b + " 23:59:59")
    pg.get_by_text("Output Options").first.click()
    pg.locator("label[for=orderby-magnitude]").click()
    pg.locator("#fdsn-submit").click()
    pg.get_by_text(re.compile(r"^\s*Showing \d+ earthquakes", re.I)).first.wait_for(timeout=60000)
    pg.wait_for_timeout(PAUSE)
    text = " ".join(pg.inner_text("body").split())
    total = int(re.search(r"Showing (\d+) earthquakes", text).group(1))
    quakes = [(float(m), where.strip(), when, float(km)) for m, where, when, km in re.findall(
        r"(\d\.\d) ((?:(?!\(UTC\)).)+?) (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \(UTC\) (-?[\d.]+) km", text[text.index("Showing"):])]
    assert 0 < total <= len(quakes) and all(a <= q[2][:10] <= b for q in quakes), (total, quakes)
    q = best(quakes, lambda q: q[0], True)
    return f"{q[1]}, depth {q[3]} km  (M {q[0]}, {q[2]}; of {len(quakes)} of magnitude 6 and more)"


def m7(pg, p):
    pg.get_by_role("link", name="Elections", exact=True).first.click()
    opened(pg)
    link = pg.get_by_role("link", name=re.compile(rf"^{p['year']} - "))
    if not link.count():
        pg.locator("main").get_by_role("link", name=re.compile("^General elections")).first.click()
        opened(pg)
    link.first.click()      # real elections come before the notional ones
    opened(pg)
    title = pg.title()
    assert p["year"] in title and "notional" not in title.lower(), title
    party = {"Liberal Democrats": "Liberal Democrat"}.get(p["party"], p["party"])
    row = pg.locator("table tr").filter(has=pg.get_by_role("link", name=party, exact=True))
    row.get_by_role("link").last.click()
    opened(pg)
    assert "won by " + party in pg.title(), pg.title()
    seats = [r for r in rows(pg.locator("table").first) if re.fullmatch(r"[\d,]+", r[-1])]
    s = best(seats, lambda r: number(r[-1]), False)
    pg.get_by_role("link", name=s[0], exact=True).first.click()
    opened(pg)
    cands = [r for r in rows(pg.locator("table").first) if len(r) > 3 and re.fullmatch(r"[\d,]+", r[2])]
    cands.sort(key=lambda r: -number(r[2]))
    assert number(cands[0][2]) - number(cands[1][2]) == number(s[-1]), cands[:2]
    return f"{s[0]} by {s[-1]} votes; second {cands[1][0]} ({cands[1][1]})  (of {len(seats)} seats)"


def m8(pg, p):
    pg.get_by_role("link", name="Solar Eclipses").first.click()
    opened(pg)
    pg.get_by_role("link", name=re.compile(rf"^\s*{p['from_year']}\s*-\s*{p['to_year']}\s*$")).first.click()
    opened(pg)
    assert f"{p['from_year']} - {p['to_year']}" in pg.title(), pg.title()
    found = {}
    for t in pg.locator("table").all():
        for r in rows(t):
            m = len(r) == 7 and re.fullmatch(r"(\d\d)m(\d\d)s", r[5])
            if m and norm(r[2]) == norm(p["kind"]):
                found[r[0]] = (int(m[1]) * 60 + int(m[2]), r[5])
    d = best(list(found), lambda k: found[k][0], True)
    n = found[d][0]
    return f"{d}: {n // 60}m{n % 60:02}s  (of {len(found)})"


def main(argv):
    verbose = "-v" in argv
    only = {a.upper() for a in argv if not a.startswith("-")}
    tasks = json.loads((Path(__file__).resolve().parent / "tasks_new2.json").read_text(encoding="utf-8"))["tasks"]
    bad = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for t in tasks:
            if only and t["id"] not in only:
                continue
            for s, p, facts in zip("AB", t["params"], t["expect"]):
                ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="en-US")
                ctx.set_default_timeout(30000)
                pg = ctx.new_page()
                try:
                    pg.goto(t["start"], wait_until="domcontentloaded", timeout=60000)
                    pg.wait_for_timeout(PAUSE)
                    found = globals()[t["id"].lower()](pg, p)
                    missing = judge(found.split("  (")[0], facts)
                    line = "ok" if not missing else f"CHANGED found: {found} | missing: {[f if isinstance(f, str) else f[0] for f in missing]}"
                except Exception as e:
                    found, missing = "", ["error"]
                    line = f"CHANGED error: {type(e).__name__}: {' '.join(str(e).split())[:1800]}"
                finally:
                    ctx.close()
                bad += bool(missing)
                print(t["id"], s, line, flush=True)
                if verbose and found:
                    print("     ", found, flush=True)
                time.sleep(2)
        browser.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
