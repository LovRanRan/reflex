"""Does every task of tasks_new3.json on the live site and compares what the page shows with "expect".

  python truth_new3.py            all tasks, both value sets
  python truth_new3.py H2 H5      only these
  python truth_new3.py -v ...     also shows the text that was read from the page

Every task and set runs in a fresh headless browser context. Nothing is hard-coded but the way to
do it: the values come from "params", the result is read from the page. Exit code 1 if anything differs.
"""
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PAUSE = 2500  # ms between page loads on one site


def norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def missing(facts, text):
    text = norm(text)
    out = []
    for f in facts:
        alts = [f] if isinstance(f, str) else f
        if not any(norm(a) in text for a in alts):
            out.append(alts[0])
    return out


def day(s):
    return datetime.strptime(s, "%B %d, %Y")


def number(s):
    """The number in '3,900 ft' or '62 kg' as it is typed into a field."""
    return re.search(r"-?\d[\d,]*(?:\.\d+)?", s).group(0).replace(",", "")


# ---------------------------------------------------------------- the eight tasks

def h1(page, start, v):
    """HOTEL PLANISPHERE: plan (opens a new tab), reservation form, confirmation page."""
    page.goto(start, wait_until="load")
    page.wait_for_timeout(PAUSE)
    card = page.locator(".card", has=page.get_by_role("heading", name=v["plan"], exact=True))
    with page.context.expect_page() as new:
        card.get_by_role("link", name="Reserve room").click()
    form = new.value
    form.wait_for_load_state("load")
    form.wait_for_timeout(PAUSE)
    form.locator("#date").fill(day(v["checkin"]).strftime("%m/%d/%Y"))
    form.keyboard.press("Tab")
    form.wait_for_timeout(500)
    close = form.locator("#ui-datepicker-div button", has_text="Close")
    if close.count() and close.first.is_visible():
        close.first.click()
    form.locator("#term").fill(v["nights"])
    form.locator("#head-count").fill(v["guests"])
    form.get_by_label(v["extra"], exact=True).check()
    form.locator("#username").fill(v["name"])
    form.locator("#contact").select_option(label="By email")
    form.locator("#email").fill(v["email"])
    form.locator("#comment").fill(v["request"])
    form.get_by_role("button", name="Confirm Reservation").click()
    form.wait_for_url("**/confirm.html")
    form.locator("#total-bill").filter(has_text="$").wait_for()
    return form.locator("body").inner_text()


def h2(page, start, v):
    """Expand Testing WebPark: the cost of the same period in two car parks."""
    page.goto(start, wait_until="domcontentloaded")
    page.wait_for_timeout(PAUSE)
    found = []
    for i, lot in enumerate((v["lot1"], v["lot2"])):
        page.locator("#parkingLot").select_option(label=lot)
        if i == 0:
            for box, value in (("#entryDate", day(v["entry_date"]).strftime("%Y-%m-%d")), ("#entryTime", v["entry_time"]),
                               ("#exitDate", day(v["exit_date"]).strftime("%Y-%m-%d")), ("#exitTime", v["exit_time"])):
                page.locator(box).fill(value)
                page.locator(box).press("Enter")
                page.wait_for_timeout(300)
                assert page.locator(box).input_value() == value, (box, page.locator(box).input_value())
        page.get_by_role("button", name="Calculate Cost").click()
        page.wait_for_timeout(1500)
        text = page.locator("body").inner_text()
        result = re.search(r"Book Now!\s*(\S+€)\s*(\d+ Day[^\n]*)", text)
        found.append(f"{lot}: {result.group(1)} for {result.group(2)}")
    assert found[0].split(" for ")[0].split(": ")[1] != found[1].split(" for ")[0].split(": ")[1]
    return "\n".join(found)


def h3(page, start, v):
    """QA Labs kata 14: the wizard in the playground tab (an iframe), four steps."""
    page.goto(start, wait_until="load")
    page.wait_for_timeout(PAUSE)
    page.get_by_role("button", name="Playground", exact=True).click()
    page.wait_for_timeout(PAUSE)
    f = page.frame_locator("iframe").first

    def box(label):
        return f.locator(".step.active .form-group", has=page.locator("label", has_text=label)).locator("input, select")

    box("Full Name").fill(v["name"])
    box("Email").fill("applicant@example.com")
    box("Phone").fill(v["phone"])
    f.get_by_role("button", name="Next").click()
    box("Street").fill(v["street"])
    box("City").fill(v["city"])
    box("Country").select_option(label=v["country"])
    box("Postal").fill(v["postcode"])
    f.get_by_role("button", name="Next").click()
    box("Employment Status").select_option(label="Employed")
    box("Employer").fill(v["employer"])
    income = int(number(v["income"]))
    for option in box("Income").locator("option").all():
        text = option.inner_text()
        n = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", text)]
        low, high = {"Und": lambda: (0, n[0]), "Ove": lambda: (n[0], 10 ** 9), "$": lambda: n}.get(
            text[:3] if text[:1] != "$" else "$", lambda: (1, 0))()
        if low < income < high:
            box("Income").select_option(label=text)
            break
    f.get_by_role("button", name="Next").click()
    review = f.locator(".step.active").inner_text()
    f.get_by_role("button", name="Submit Application").click()
    f.locator(".form-status.success").wait_for()
    return review + "\n" + f.locator(".form-status").inner_text()


def h4(page, start, v):
    """GreenKart: three quantities, cart, promo code, totals."""
    page.goto(start, wait_until="load")
    page.locator(".product").first.wait_for()
    for i in "123":
        product = page.locator(".product", has=page.locator("h4.product-name", has_text=re.compile("^" + v["item" + i] + r"\b")))
        assert product.count() == 1, v["item" + i]
        product.locator("input.quantity").fill(v["qty" + i])
        product.get_by_role("button", name="ADD TO CART").click()
        page.wait_for_timeout(400)
    page.get_by_role("img", name="Cart").click()
    page.get_by_role("button", name="PROCEED TO CHECKOUT").click()
    page.get_by_placeholder("Enter promo code").fill("rahulshettyacademy")
    page.get_by_role("button", name="Apply").click()
    page.get_by_text("Code applied").wait_for(timeout=60000)
    text = page.locator("#root").inner_text()
    return text[text.index("No. of Items"):]


def h5(page, start, v):
    """NIST Engineering Metrology Toolbox: elastic compression of two spheres in contact."""
    page.goto(start, wait_until="load")
    page.wait_for_timeout(PAUSE)
    page.get_by_role("link", name="Case 1: Two Spheres in Contact").last.click()
    page.locator("input[name=AppliedForce]").wait_for()

    def choose(name, text):
        options = page.locator(f"select[name={name}] option").all_inner_texts()
        page.locator(f"select[name={name}]").select_option(label=next(o.strip() for o in options if o.strip().startswith(text)))

    for box, key, unit in (("AppliedForce", "force", "Pounds Force"), ("Diameter1", "diameter1", "Inches"), ("Diameter2", "diameter2", "Inches")):
        page.locator(f"input[name={box}]").fill(v[key])
        choose(box + "Scale", unit)
    choose("Material1Scale", v["material1"])
    choose("Material2Scale", v["material2"])
    page.wait_for_timeout(PAUSE)
    page.locator("input[name=ButtonName]").click()
    page.get_by_text("Output").first.wait_for()
    page.wait_for_timeout(1000)
    text = page.locator("body").inner_text()
    return re.search(r"Applied Force:.*?Elastic Compression:.*?Nanometers \[nm\]", text, re.S).group(0)


def h6(page, start, v):
    """FAA CARI: flight data, altitude profile, effective dose."""
    page.goto(start, wait_until="load")
    page.get_by_label("Date of Flight").select_option(label=datetime.strptime(v["month"], "%B %Y").strftime("%m/%Y"))
    page.get_by_label("Origin Code", exact=True).fill(v["origin"])
    page.get_by_label("Destination Code", exact=True).fill(v["destination"])
    page.get_by_label("Number of en route altitudes").fill("1")
    page.get_by_label("Minutes to 1st en route altitude").fill(v["climb"])
    page.wait_for_timeout(PAUSE)
    page.get_by_role("button", name="Continue").click()
    page.get_by_label("Step 1 altitude in feet").fill(number(v["altitude"]))
    page.get_by_label("Step 1 duration in minutes").fill(v["cruise"])
    page.locator("#MinDown").fill(v["descent"])
    page.wait_for_timeout(PAUSE)
    page.get_by_role("button", name="Calculate").click()
    page.wait_for_url("**/Flight/Results")
    text = page.locator("body").inner_text()
    return text[text.index("Flight Summary"):]


def h7(page, start, v):
    """Liberty Mutual: share of men and women who can do a pushing task, metric units, pushes per hour."""
    page.goto(start, wait_until="load")
    page.wait_for_timeout(PAUSE)
    page.locator("a", has_text="Push").first.click()
    page.locator("input#initial-force").wait_for()
    page.get_by_role("button", name="Imperial Units").click()
    page.get_by_text("Metric Units", exact=True).click()
    page.get_by_role("button", name="Pushes / Minute").click()
    page.get_by_text("Pushes / Hour", exact=True).click()
    for box, key in (("frequency", "frequency"), ("initial-force", "initial"), ("sustained-force", "sustained"),
                     ("distance", "distance"), ("hand-height", "height")):
        page.locator("input#" + box).fill(number(v[key]))
    page.get_by_role("button", name="Calculate").click()
    page.wait_for_timeout(1500)
    text = page.locator("body").inner_text()
    return re.search(r"Population Percentage\s+MALE:.*?Sustain:.*?FEMALE:.*?Sustain: *\S+", text, re.S).group(0)


def h8(page, start, v):
    """Vaisala: advanced mode, non-metric units, elevation instead of pressure, gas, one known value."""
    page.goto(start, wait_until="load")
    page.get_by_role("button", name="Manage settings").click()
    page.get_by_role("button", name="Confirm my choices").click()
    page.wait_for_timeout(1000)
    page.get_by_text("Advanced", exact=True).click()
    page.get_by_text("Non-metric", exact=True).click()
    page.get_by_text("Elevation", exact=True).last.click()
    page.wait_for_timeout(500)

    def fill(n, value):
        box = page.locator("input[type=text]:visible").nth(n)
        box.click()
        box.fill(number(value))
        box.press("Tab")
        page.wait_for_timeout(700)

    fill(0, v["temperature"])
    fill(1, v["elevation"])
    page.locator("#rc_select_0").click()
    page.wait_for_timeout(500)
    page.locator("[role=option], [class*=select-item-option], [class*=select-dropdown] *").filter(
        has_text=re.compile("^" + v["gas"])).last.click()
    page.get_by_text({"dew/frost point": "Dew/frost point temp.", "wet-bulb temperature": "Wet-bulb temperature"}[v["known"]],
                     exact=True).first.click()
    page.wait_for_timeout(500)
    fill(2, v["value"])
    text = page.locator("body").inner_text()
    text = re.sub(r"\s*\n\s*", " ", text[text.index("Calculated values"):text.index("Humidity conversion")])
    return text + " | gas: " + page.locator("[class*=selection-item]").first.inner_text()


DO = {"H1": h1, "H2": h2, "H3": h3, "H4": h4, "H5": h5, "H6": h6, "H7": h7, "H8": h8}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    verbose = "-v" in sys.argv
    only = [a.upper() for a in sys.argv[1:] if not a.startswith("-")]
    tasks = json.loads((HERE / "tasks_new3.json").read_text(encoding="utf-8"))["tasks"]
    bad = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for t in tasks:
            if only and t["id"] not in only:
                continue
            for name, params, expect in zip("AB", t["params"], t["expect"]):
                found, why = "", ""
                for attempt in (1, 2):  # a second try only for a page that did not load
                    context = browser.new_context(viewport={"width": 1280, "height": 1000}, locale="en-US")
                    context.set_default_timeout(30000)
                    try:
                        found, why = DO[t["id"]](context.new_page(), t["start"], params), ""
                    except Exception as e:  # noqa: BLE001
                        lines = str(e).splitlines()
                        more = [x.strip() for x in lines if "waiting for" in x or "intercepts" in x or "not visible" in x]
                        found, why = "", f"{type(e).__name__}: {lines[0][:200]} {' / '.join(dict.fromkeys(more))[:500]}"
                    finally:
                        context.close()
                    if not why:
                        break
                    time.sleep(5)
                lost = missing(expect, found) if not why else []
                if why or lost:
                    bad += 1
                    print(f"{t['id']} {name} CHANGED", why or f"not found: {lost}; page: {norm(found)[:300]}", flush=True)
                else:
                    print(f"{t['id']} {name} ok", flush=True)
                if verbose:
                    print("   ", norm(found)[:1200], flush=True)
                time.sleep(PAUSE / 1000)
        browser.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
