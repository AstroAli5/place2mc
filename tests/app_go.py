"""Needs: pip install playwright, and Chrome. /go to anywhere through the place2mc app, without internet: the app runs
with a map file (--extra --osm-file ...), a place already in the library, and a name already looked up. Checks: a clear
name here stays here; /go <lat>, <lon> off this map makes the place, shows progress and opens it where you asked; a
name is looked up and opens the place it is in; going back to a place is instant; /go cancel stops a making; another
website cannot start work; no page errors.

    python tests/app_go.py WALK.html LAT,LON,RADIUS MAP_FILE TILE_CACHE GO_LAT,GO_LON NAME,LAT,LON
e.g. python tests/app_go.py "fm/Walk around F&M.html" 40.04966,-76.31705,768 monaco.osm.gz tiles 43.7384,7.4246 "monte carlo casino,43.7396,7.4279"
"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent.parent
walk, home, osm, tiles, there, named = sys.argv[1:7]
h_lat, h_lon, h_r = (float(v) for v in home.split(","))
g_lat, g_lon = (float(v) for v in there.split(","))
n_name, n_lat, n_lon = named.rsplit(",", 2)
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


lib = Path(tempfile.mkdtemp(prefix="place2mc-lib-"))
first = lib / "Home 1"
first.mkdir()
shutil.copy(walk, first / "Walk around Home.html")
(first / "place.json").write_text(json.dumps({"name": "Home", "lat": h_lat, "lon": h_lon, "radius": h_r, "made": 1}))
(lib / "names.json").write_text(json.dumps({n_name: [float(n_lat), float(n_lon), n_name.title()]}))
port = 8931
app = subprocess.Popen([sys.executable, str(HERE / "place2mc_app.py"), "--no-browser", "--port", str(port),
                        "--library", str(lib), "--extra", "--osm-file", osm, "--tile-cache", tiles],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
base = f"http://127.0.0.1:{port}"
for _ in range(50):
    try:
        urllib.request.urlopen(base + "/api/info", timeout=2)
        break
    except OSError:
        time.sleep(0.2)
try:
    # another website must not start work
    req = urllib.request.Request(base + "/api/go", data=b'{"q": "1, 2"}', method="POST",
                                 headers={"Origin": "https://example.com", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=5)
        code = 200
    except urllib.error.HTTPError as e:
        code = e.code
    check(code == 403, f"a POST from another website is refused ({code})")

    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome",
                               args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = b.new_page(viewport={"width": 1000, "height": 640})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        W = "window.__walk"

        def ready():
            page.wait_for_function("window.__walk && !document.getElementById('go').disabled", timeout=300000)
            page.evaluate(f"{W}.play()")

        def where():
            return page.evaluate(f"[{W}.player.x, {W}.player.z, {W}.world.info.lat, {W}.world.info.lon]")

        page.goto(base + "/p/Home%201")
        ready()
        check(page.evaluate(f"{W}.go.APP") is True, "the page knows the app is behind it")
        # a clear name here stays here
        p0 = page.evaluate(f"{W}.go.GO.find(p => p.kind === 'building')")
        page.evaluate(f"{W}.go.runCommand('/go ' + {json.dumps(p0['name'])})")
        x, z, lat, _ = where()
        check(abs(x - p0["x"] - .5) < .01 and abs(z - p0["z"] - .5) < .01 and "/p/Home" in page.url,
              f"/go {p0['name']} stays on this map")

        # /go <lat>, <lon> off this map: made, with a progress line, then opened where asked
        page.evaluate(f"{W}.go.runCommand('/go {g_lat}, {g_lon}')")
        page.wait_for_timeout(2500)
        line = page.inner_text("#log")
        check("Making" in line, f"a progress line while it is made: {line.splitlines()[-1] if line else ''!r}")
        page.wait_for_url("**/p/**at=*", timeout=600000)
        ready()
        x, z, lat, lon = where()
        bx, bz = page.evaluate(f"{W}.go.toBlocks({g_lat}, {g_lon})")
        check(abs(lat - g_lat) < 1e-4 and abs(lon - g_lon) < 1e-4, f"the new place is centred on {g_lat}, {g_lon} ({lat}, {lon})")
        check(abs(x - bx) < 80 and abs(z - bz) < 80, f"you stand near the point you asked for ({x - bx:.0f}, {z - bz:.0f} blocks off)")
        page.screenshot(path=str(lib / "arrived.png"))
        places = json.loads(urllib.request.urlopen(base + "/api/places").read())
        check(len(places) == 2 and places[0]["radius"] == 400, f"it is in your places now ({[p['name'] for p in places]})")

        # a name: looked up (here from the cache), opens the place it is in, lands near it
        page.evaluate(f"{W}.go.runCommand('/go {n_name}')")
        page.wait_for_url(lambda u: "q=monte" in u, timeout=60000)
        ready()
        x, z, *_ = where()
        bx, bz = page.evaluate(f"{W}.go.toBlocks({n_lat}, {n_lon})")
        check(abs(x - bx) < 60 and abs(z - bz) < 60, f"/go {n_name} lands near it ({x - bx:.0f}, {z - bz:.0f} blocks off)")
        page.screenshot(path=str(lib / "named.png"))

        # back to the first place: no making, straight there
        t = time.time()
        page.evaluate(f"{W}.go.runCommand('/go {h_lat}, {h_lon}')")
        page.wait_for_url("**/p/Home%201?**", timeout=30000)
        ready()
        check(abs(where()[2] - h_lat) < 1e-4 and time.time() - t < 30, f"going back to a place you have is instant ({time.time() - t:.0f} s)")

        # /go cancel stops a making
        page.evaluate(f"{W}.go.runCommand('/go {g_lat + 0.02}, {g_lon}')")
        page.wait_for_timeout(1500)
        page.evaluate(f"{W}.go.runCommand('/go cancel')")
        page.wait_for_function("document.getElementById('log').innerText.includes('Stopped making')", timeout=30000)
        check("/p/Home" in page.url and page.evaluate(f"{W}.go.making()") is None, "/go cancel stops it and you stay")
        # the app's start page: your places in a list and as gold markers; "Walk around it" opens one in a new tab
        home_page = b.new_page(viewport={"width": 1200, "height": 760})
        home_page.on("pageerror", lambda e: errors.append("start page: " + str(e)))
        home_page.goto(base + "/")
        home_page.wait_for_function("document.querySelectorAll('#places a').length >= 2", timeout=20000)
        n_links = home_page.evaluate("document.querySelectorAll('#places a').length")
        n_gold = home_page.evaluate("document.querySelectorAll('path.leaflet-interactive[stroke=\"#ffd479\"]').length")
        check(n_links == 2 and n_gold == 2, f"the start page lists your places ({n_links}) and marks them in gold ({n_gold})")
        home_page.evaluate(f"setCentre({h_lat}, {h_lon})")
        with home_page.context.expect_page(timeout=60000) as new_tab:
            home_page.click("#walkhere")
        tab = new_tab.value
        tab.wait_for_load_state()
        check("/p/Home%201?" in tab.url, f"Walk around it opens the place in a new tab ({tab.url[:60]})")
        home_page.screenshot(path=str(lib / "start_page.png"))
        check(not errors, f"no page errors {errors[:3]}")
        b.close()
finally:
    app.terminate()
    out = app.communicate(timeout=10)[0]
    if fails:
        print(out[-2000:])
print("app_go:", "all OK" if not fails else f"{len(fails)} FAILED", "| library:", lib)
sys.exit(1 if fails else 0)
