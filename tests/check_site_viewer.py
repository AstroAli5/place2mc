"""The site always serves its places in the current walk-through (app/walk.html), however long ago a place was made:
make_site.py takes the world out of each kept page and puts it into today's viewer, so fixes to the viewer reach every
place without rebuilding it. Each place page also gets its climate (Köppen code at its centre), which older worlds do
not carry, so the viewer can tell whether its trees turn in autumn. No internet, no browser.

    python tests/check_site_viewer.py"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import make_site  # noqa: E402

fails = []


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)


VIEWER = (HERE / "app" / "walk.html").read_text(encoding="utf-8")
MARKER = '<script>\n"use strict";'
DATA = '<script>window.WALK_DATA = {"info":{"name":"Tahrir Square","lat":30.0444,"lon":31.2357},"bin":"AAAA","atlas":"BBBB"};</script>\n'


def kept_page(viewer, name):
    """A place page as walkdata.py writes it, from a given viewer."""
    page = viewer.replace(MARKER, DATA + MARKER, 1)
    return page.replace("<title>place2mc walk-through</title>", f"<title>{name} – walk around</title>")


def place(places, name, lat, lon, page):
    folder = places / make_site.place_id(name, lat, lon)
    folder.mkdir(parents=True)
    (folder / f"Walk around {name}.html").write_text(page, encoding="utf-8")
    meta = {"id": folder.name, "name": name, "full": name, "lat": lat, "lon": lon, "radius": 400, "made": 1}
    (folder / "place.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder.name


check(VIEWER.count(MARKER) == 1, "app/walk.html has one place for the world")
old_viewer = VIEWER.replace("autumn", "autumn-OLD-VIEWER")            # stands in for the viewer of an earlier day
with tempfile.TemporaryDirectory(prefix="place2mc-site-viewer-") as tmp:
    tmp = Path(tmp)
    places, out = tmp / "places", tmp / "site"
    tahrir = place(places, "Tahrir Square", 30.0444, 31.2357, kept_page(old_viewer, "Tahrir Square"))
    times = place(places, "Times Square", 40.758, -73.9855, kept_page(old_viewer, "Times Square"))
    odd = place(places, "Odd Page", 43.7384, 7.4246, "<html><head><title>Odd – walk around</title></head><body>no world</body></html>")
    make_site.site(places, out, rooms="https://rooms.example")

    served = (out / "p" / tahrir / "index.html").read_text(encoding="utf-8")
    check("OLD-VIEWER" not in served, "Tahrir Square is served in today's viewer, not the one it was made with")
    want = kept_page(VIEWER, "Tahrir Square")
    config = {"site": "../../", "rooms": "https://rooms.example", "id": tahrir, "climate": "BWh"}
    want = want.replace("</title>", f"</title>\n<script>window.PLACE2MC = {json.dumps(config)};</script>", 1)
    check(served == want, "the page is exactly today's viewer, the same world, its title and the site's settings")
    check(served.count("window.WALK_DATA = ") == 1, "the world is in the page once")
    check('"climate": "BWh"' in served, "Tahrir Square (Cairo) gets its climate: BWh, hot desert")
    check('"climate": "Cfa"' in (out / "p" / times / "index.html").read_text(encoding="utf-8"),
          "Times Square gets its climate: Cfa, humid subtropical")
    odd_served = (out / "p" / odd / "index.html").read_text(encoding="utf-8")
    check("no world" in odd_served and "window.PLACE2MC" in odd_served,
          "a page with no world to take out is served as it was kept, with the site's settings")

print(f"\n{len(fails)} failed" if fails else "\nall site viewer checks pass")
sys.exit(1 if fails else 0)
