"""The public site, end to end, on this computer: make_site.py makes two places from a saved map and writes the
site; the online rooms run in Cloudflare's own runtime (wrangler dev); the site is served under /place2mc/ as GitHub
Pages serves it; Chrome opens it. jsdelivr (the globe) and Nominatim (place search) are answered from here.

Checks: the globe lists the places and marks them; a place opens and joins the online room; two players meet; a note
is still there after everyone leaves and comes back; /go goes to another place on the site by name and by latitude
and longitude; /go to a place not on the site asks for it, and the globe shows it being made; + on the globe asks
for a place; make_site.py makes what was asked for, and then it is on the globe, and no longer on the list.

    python tests/site_check.py OSM_FILE TILE_CACHE GLOBE_JS THREE_GLOBE_DIR
    (GLOBE_JS: globe.gl.min.js from the npm package; THREE_GLOBE_DIR: the three-globe package's example/img)"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent.parent
osm, tiles, globe_js, img = sys.argv[1:5]
ROOMS_PORT, SITE_PORT = 8793, 8794
ROOMS = f"http://127.0.0.1:{ROOMS_PORT}"
BASE = f"http://127.0.0.1:{SITE_PORT}/place2mc/"
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


work = Path(tempfile.mkdtemp(prefix="place2mc-site-"))
places, root = work / "places", work / "root"
env = {**os.environ, "PLACE2MC_EXTRA": f"--osm-file {osm} --tile-cache {tiles}"}
t = time.time()
for name, ll in (("Monaco", "43.7384,7.4246"), ("Fontvieille", "43.7303,7.4166")):
    subprocess.run([sys.executable, str(HERE / "make_site.py"), "add", str(places), name, ll, "--radius", "300"], env=env, check=True)
check(len(list(places.glob("*/place.json"))) == 2, f"make_site.py add makes two places ({time.time() - t:.0f} s)")


def write_site():
    subprocess.run([sys.executable, str(HERE / "make_site.py"), "site", str(places), str(root / "place2mc"), "--rooms", ROOMS],
                   check=True, capture_output=True)


write_site()
listed = json.loads((root / "place2mc" / "places.json").read_text())
check([p["name"] for p in listed] == ["Fontvieille", "Monaco"] and all((root / "place2mc" / "p" / p["id"] / "preview.jpg").is_file() for p in listed),
      f"the site lists them, newest first, with pictures ({[p['id'] for p in listed]})")
page0 = (root / "place2mc" / "p" / listed[1]["id"] / "index.html").read_text()
check('window.PLACE2MC = {"site": "../../", "rooms": "' + ROOMS + '", "id": "' + listed[1]["id"] + '", "climate": "Csa"}' in page0,
      "each walk-through knows the site, the online rooms and its climate (Monaco: Csa)")

static = subprocess.Popen([sys.executable, "-m", "http.server", str(SITE_PORT), "--bind", "127.0.0.1", "--directory", str(root)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
dev = subprocess.Popen(["npx", "wrangler", "dev", "--port", str(ROOMS_PORT), "--ip", "127.0.0.1", "--var", "DEV:1",
                        "--var", f"SITE_URL:{BASE}", "--persist-to", str(work / "rooms")],
                       cwd=HERE / "worker", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
for _ in range(120):
    try:
        urllib.request.urlopen(ROOMS + "/health", timeout=1)
        break
    except OSError:
        time.sleep(0.5)
W = "window.__walk"
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome",
                               args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        errors = []

        def context(name):
            ctx = b.new_context(viewport={"width": 1100, "height": 680})
            ctx.add_init_script(f"localStorage.setItem('place2mc-me', {json.dumps(json.dumps({'n': name, 'c': '#3a7bd5'}))})")
            ctx.add_init_script("""window.__lines = []; document.addEventListener('DOMContentLoaded', () => { const l = document.getElementById('log');
                if (l) new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) window.__lines.push(n.textContent); })
                .observe(l, { childList: true }); });""")
            ctx.route("https://cdn.jsdelivr.net/npm/globe.gl@2.46.2/dist/globe.gl.min.js",
                      lambda r: r.fulfill(path=globe_js, content_type="text/javascript"))
            ctx.route("https://cdn.jsdelivr.net/npm/three-globe@2.45.7/example/img/*",
                      lambda r: r.fulfill(path=str(Path(img) / r.request.url.rsplit("/", 1)[1])))
            answers = {"cairo": [{"lat": "30.0444", "lon": "31.2357", "name": "Cairo", "display_name": "Cairo, Egypt"}],
                       "paris": [{"lat": "48.8584", "lon": "2.2945", "name": "Eiffel Tower", "display_name": "Eiffel Tower, Paris, France"}],
                       "larvotto": [{"lat": "43.7445", "lon": "7.4365", "name": "Larvotto", "display_name": "Larvotto, Monaco"}]}
            ctx.route("https://nominatim.openstreetmap.org/**", lambda r: r.fulfill(
                json=answers.get(r.request.url.split("q=")[1].split("&")[0].lower(), []), headers={"Access-Control-Allow-Origin": "*"}))
            return ctx

        def walk(ctx, url):
            p = ctx.new_page()
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.goto(url)
            p.wait_for_function("window.__walk && !document.getElementById('go').disabled", timeout=300000)
            p.evaluate(f"{W}.play()")
            return p

        ali_ctx = context("Ali")
        globe = ali_ctx.new_page()
        globe.on("pageerror", lambda e: errors.append("globe: " + str(e)))
        globe.goto(BASE)
        globe.wait_for_function("window.__globe && window.__globe.places().length === 2", timeout=30000)
        n_links = globe.evaluate("document.querySelectorAll('#list a.place').length")
        drawn = globe.evaluate("window.__globe.globe() ? window.__globe.globe().pointsData().length : -1")
        check(n_links == 2 and drawn == 2, f"the globe lists both places ({n_links}) and marks them ({drawn})")
        globe.wait_for_timeout(2500)
        globe.screenshot(path=str(work / "globe.png"))

        globe.click("#list a.place >> nth=1")                               # Monaco
        globe.wait_for_function("window.__walk && !document.getElementById('go').disabled", timeout=300000)
        ali = globe
        ali.evaluate(f"{W}.play()")
        ali.wait_for_function(f"{W}.net.id() !== null", timeout=20000)
        check(ali.evaluate(f"{W}.net.ROOMS") == ROOMS.replace("http", "ws") and ali.evaluate(f"{W}.net.room").startswith("site:monaco-"),
              f"a place opens from the globe and joins its online room ({ali.evaluate(f'{W}.net.room')})")
        link = ali.evaluate("document.getElementById('globeLink').href")
        check(link == BASE, f"its start screen links back to the globe ({link})")

        sam_ctx = context("Sam")
        sam = walk(sam_ctx, ali.url)
        sam.wait_for_function(f"[...{W}.net.others.values()].some(o => o.name === 'Ali')", timeout=20000)
        check(True, "a second player on the site meets the first online")
        ali.evaluate(f"{W}.go.runCommand('/note Welcome to Monaco!')")
        sam.wait_for_function("window.__lines.some(l => l.includes('Ali left a note: Welcome to Monaco!'))", timeout=10000)
        check(True, "a note left online reaches the other")
        sam_ctx.close()
        url = ali.url
        ali.close()
        time.sleep(1)
        lee = walk(context("Lee"), url)
        lee.wait_for_function(f"{W}.net.id() !== null", timeout=20000)
        check(lee.evaluate(f"[...{W}.net.notes.values()].map(n => n.x)") == ["Welcome to Monaco!"],
              "everyone left; someone new comes: the note is still there")

        lee.evaluate(f"{W}.go.runCommand('/go Fontvieille')")
        lee.wait_for_url("**/p/fontvieille-**", timeout=30000)
        check(True, "/go Fontvieille: to the other place on the site, by name")
        lee.wait_for_function("window.__walk && !document.getElementById('go').disabled", timeout=300000)
        lee.evaluate(f"{W}.play()")
        lee.evaluate(f"{W}.go.runCommand('/go 43.7384, 7.4246')")
        lee.wait_for_url("**/p/monaco-**at=43.738400**", timeout=30000)
        check(True, "/go 43.7384, 7.4246: back to Monaco, by latitude and longitude")
        lee.wait_for_function("window.__walk && !document.getElementById('go').disabled", timeout=300000)
        lee.evaluate(f"{W}.play()")
        lee.wait_for_function(f"{W}.net.id() !== null", timeout=20000)
        lee.evaluate(f"{W}.go.runCommand('/go Cairo')")
        lee.wait_for_function("window.__lines.some(l => l.includes('has been asked for'))", timeout=15000)
        check(True, "/go Cairo, not on the site yet: it is asked for")

        g2 = context("Dee").new_page()
        g2.on("pageerror", lambda e: errors.append("globe: " + str(e)))
        g2.goto(BASE)
        g2.wait_for_function("window.__globe && window.__globe.queue().length === 1", timeout=30000)
        check(g2.evaluate("document.getElementById('queue').innerText").strip() == "⏳ Cairo", "the globe shows Cairo being made")
        g2.fill("#q", "paris")
        g2.press("#q", "Enter")
        g2.wait_for_selector("#found div:not(.msg)", timeout=10000)
        g2.click("#found div >> nth=0")
        g2.wait_for_function("document.getElementById('found').innerText.includes('Asked for Eiffel Tower')", timeout=10000)
        g2.wait_for_function("window.__globe.queue().length === 2", timeout=10000)
        check(True, "+ on the globe: Eiffel Tower is asked for, and shows as being made")
        # the site's builder, when a place cannot be made (here: a map file that is not there): it is remembered
        broken = {**env, "PLACE2MC_EXTRA": f"--osm-file {work}/no-such-map.osm --tile-cache {tiles}"}
        subprocess.run([sys.executable, str(HERE / "make_site.py"), "requests", str(places), ROOMS], env=broken, capture_output=True)
        failed = json.loads((places / "failed.json").read_text())
        check(len(failed) == 2 and len(list(places.glob("*/place.json"))) == 2,
              f"make_site.py requests: Cairo and the Eiffel Tower cannot be made; they are remembered, nothing half-made is left ({failed})")
        g2.fill("#q", "larvotto")
        g2.press("#q", "Enter")
        g2.wait_for_selector("#found div:not(.msg)", timeout=10000)
        g2.click("#found div >> nth=0")
        g2.wait_for_function("document.getElementById('found').innerText.includes('Asked for Larvotto')", timeout=10000)
        g2.screenshot(path=str(work / "globe_asked.png"))

        # the builder again, with a map that works: Larvotto is made; the two that failed are not tried again
        subprocess.run([sys.executable, str(HERE / "make_site.py"), "requests", str(places), ROOMS, "--most", "4"],
                       env=env, capture_output=True, text=True)
        names = sorted(json.loads(p.read_text())["name"] for p in places.glob("*/place.json"))
        check(names == ["Fontvieille", "Larvotto", "Monaco"], f"make_site.py requests makes Larvotto, and does not retry the two that failed ({names})")
        write_site()
        g2.reload()
        g2.wait_for_function("window.__globe && window.__globe.places().length === 3", timeout=30000)
        q = g2.evaluate("window.__globe.queue().map(r => r.name)")
        check("Larvotto" not in q, f"Larvotto is on the globe now, and no longer on the list to make ({q})")
        check(not errors, f"no page errors {errors[:3]}")
        b.close()
finally:
    dev.terminate()
    static.terminate()
    try:
        dev.wait(timeout=10)
    except subprocess.TimeoutExpired:
        dev.kill()
print("site_check:", "all OK" if not fails else f"{len(fails)} FAILED", "| pictures in", work)
sys.exit(1 if fails else 0)
