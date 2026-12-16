"""Autumn in the walk-through follows the same rule as the game worlds (autumn.py): the date, the latitude and the
place's climate. Builds the same square twice from a saved map, once as a hot desert (BWh, like Cairo) and once as a
humid subtropical place (Cfa, like New York), opens each in Chrome on fixed dates, and compares the page's autumn
with autumn.autumn_amount. A third page is an older place page with no climate in its data, as the site keeps them:
the climate then comes from the site's settings (window.PLACE2MC.climate).

    python tests/walk_autumn.py OSM_FILE"""
import datetime as dt
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import autumn  # noqa: E402

osm = sys.argv[1]
LAT, LON = 43.7384, 7.4246                     # Monaco: inside the band where leaves turn, so the climate decides
DATES = [dt.date(2026, 7, 1), dt.date(2026, 10, 10), dt.date(2026, 11, 20), dt.date(2026, 12, 10), dt.date(2026, 12, 16)]
fails = []


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)


def build(folder, code):
    run = subprocess.run([sys.executable, str(HERE / "place2mc.py"), "--osm-file", osm, f"--center={LAT},{LON}",
                          "--radius", "120", "--flat", "--no-overture", "--climate", code,
                          "--new-world", f"Autumn {code}", "--walk-only", str(folder)], text=True, capture_output=True)
    pages = list(Path(folder).glob("Walk around *.html"))
    if run.returncode or not pages:
        print(run.stdout[-2000:], run.stderr[-2000:], sep="\n")
        raise SystemExit(f"could not build the {code} page")
    return pages[0]


FAKE_DATE = """(() => {
  const fixed = new Date(%s).getTime(), Real = Date;
  class Fixed extends Real { constructor(...a) { super(...(a.length ? a : [fixed])); } static now() { return fixed; } }
  window.Date = Fixed;
})();"""


def autumn_on(browser, page_path, day):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(FAKE_DATE % json.dumps(f"{day.isoformat()}T12:00:00"))
    page.goto("file://" + str(page_path))
    page.wait_for_function("window.__walk !== undefined", timeout=300000)
    value = page.evaluate("window.__walk.autumn")
    page.close()
    return value, errors


with tempfile.TemporaryDirectory(prefix="place2mc-autumn-") as tmp:
    tmp = Path(tmp)
    desert, temperate = build(tmp / "bwh", "BWh"), build(tmp / "cfa", "Cfa")
    for path, code in ((desert, "BWh"), (temperate, "Cfa")):
        check(f'"climate":"{code}"' in path.read_text(encoding="utf-8"), f"the {code} page's data names its climate")

    # an older page as the site keeps it: no climate in the data; the site's settings say BWh
    old = temperate.read_text(encoding="utf-8").replace('"climate":"Cfa",', "")
    old = old.replace("</title>", '</title>\n<script>window.PLACE2MC = {"climate": "BWh"};</script>', 1)
    old_path = tmp / "old" / "Walk around Old.html"
    old_path.parent.mkdir()
    old_path.write_text(old, encoding="utf-8")
    check('"climate":"Cfa"' not in old, "the older page has no climate in its data")

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                    args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                                          "--ignore-gpu-blocklist"])
        for day in DATES:
            want_cfa = autumn.autumn_amount(LAT, day, "Cfa")
            got, errors = autumn_on(browser, temperate, day)
            check(abs(got - want_cfa) < 1e-6 and not errors,
                  f"Cfa on {day}: walk-through {got:.3f}, game worlds {want_cfa:.3f}" + (f", errors {errors}" if errors else ""))
            got, errors = autumn_on(browser, desert, day)
            check(got == 0 and not errors, f"BWh on {day}: walk-through {got:.3f}, no autumn" + (f", errors {errors}" if errors else ""))
            got, errors = autumn_on(browser, old_path, day)
            check(got == 0 and not errors, f"older page, BWh from the site, on {day}: {got:.3f}, no autumn")
        browser.close()
    check(autumn.autumn_amount(LAT, dt.date(2026, 11, 20), "Cfa") == 1.0, "the test dates include full autumn for Cfa")

print(f"\n{len(fails)} failed" if fails else "\nall autumn walk-through checks pass")
sys.exit(1 if fails else 0)
