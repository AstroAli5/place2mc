#!/usr/bin/env python3
"""
place2mc app: pick any place on a map, press Convert, and get a ready-to-play Minecraft world.

Start it by double-clicking start-windows.bat (Windows) or start-mac.command (Mac), or run:
    python place2mc_app.py

It opens a page in your web browser. Everything runs on your own computer: the page talks only to this
program (at 127.0.0.1), and this program runs place2mc.py to do the converting.
"""
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_DIR = HERE / "app"
sys.path.insert(0, str(HERE))
import place2mc  # noqa: E402  (only for the saves folder and the place search)

STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/leaflet/leaflet.js": ("leaflet/leaflet.js", "text/javascript"),
          "/leaflet/leaflet.css": ("leaflet/leaflet.css", "text/css")}
for _img in ("layers.png", "layers-2x.png", "marker-icon.png", "marker-icon-2x.png", "marker-shadow.png"):
    STATIC[f"/leaflet/images/{_img}"] = (f"leaflet/images/{_img}", "image/png")


class Job:
    """One conversion at a time, run as a separate program so a crash cannot take the app down."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.log = []
        self.done = True
        self.ok = False
        self.world = None
        self.mcworld = None
        self.walk = None
        self.pictures = []
        self.on_ok = None
        self.cancelled = False

    def start(self, args, on_ok=None):
        with self.lock:
            if not self.done:
                return False
            self.log, self.done, self.ok, self.world, self.mcworld, self.pictures = [], False, False, None, None, []
            self.walk, self.on_ok, self.cancelled = None, on_ok, False
        cmd = [sys.executable, "-u", str(HERE / "place2mc.py")] + args
        self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                        encoding="utf-8", errors="replace", cwd=str(HERE))
        threading.Thread(target=self._read, daemon=True).start()
        return True

    def _read(self):
        for line in self.process.stdout:
            line = line.rstrip()
            with self.lock:
                self.log.append(line)
                for key, attr in (("WORLD: ", "world"), ("MCWORLD: ", "mcworld"), ("WALK: ", "walk")):
                    if line.startswith(key):
                        setattr(self, attr, line[len(key):])
                if line.startswith("Picture: ") or line.startswith("Preview picture: "):
                    self.pictures.append(line.split(": ", 1)[1])
        code = self.process.wait()
        if code == 0 and self.on_ok:
            try:
                self.on_ok()
            except Exception as exc:          # the world is made; only the library entry failed
                self.log.append(f"(could not add it to your places: {exc})")
        with self.lock:
            self.done, self.ok = True, code == 0
            if code:
                self.log.append("(stopped)" if self.cancelled else f"(stopped with an error, code {code})")

    def cancel(self):
        with self.lock:
            if self.done or not self.process:
                return False
            self.cancelled = True
            self.process.terminate()
            return True

    def status(self):
        with self.lock:
            return {"running": not self.done, "ok": self.ok, "log": self.log[-400:], "world": self.world,
                    "mcworld": self.mcworld, "walk": "/walk" if self.walk else None,
                    "pictures": [f"/picture?i={i}&t={int(time.time())}" for i in range(len(self.pictures))]}


JOB = Job()
EXTRA_ARGS = []          # for testing without internet, e.g. --osm-file and --tile-cache
LIBRARY = Path.home() / "place2mc places"     # every place you have gone to with /go: going back is instant
GO_RADIUS = 400          # metres around the place: 800 x 800 blocks, about half a minute to make


def places():
    """The places in the library, newest first."""
    out = []
    for meta in LIBRARY.glob("*/place.json"):
        try:
            p = json.loads(meta.read_text(encoding="utf-8"))
            p["id"] = meta.parent.name
            out.append(p)
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda p: -p.get("made", 0))


def place_at(lat, lon):
    """A place in the library that has this point well inside it, the nearest middle first."""
    best = None
    for p in places():
        m_lat, m_lon = place2mc.metres_per_degree(p["lat"])
        dx, dz = (lon - p["lon"]) * m_lon, (p["lat"] - lat) * m_lat
        if max(abs(dx), abs(dz)) < p["radius"] - 60 and (best is None or math.hypot(dx, dz) < best[0]):
            best = (math.hypot(dx, dz), p)
    return best and best[1]


GEOCODE_LOCK = threading.Lock()
_last_lookup = [0.0]


def looked_up(key, ask):
    """Nominatim's rules: at most one request a second, results kept and reused
    (https://operations.osmfoundation.org/policies/nominatim/), so each name or point is only ever looked up once."""
    cache_file = LIBRARY / "names.json"
    with GEOCODE_LOCK:
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cache = {}
        if key in cache:
            return tuple(cache[key]) if cache[key] else None
        time.sleep(max(0.0, 1.1 - (time.time() - _last_lookup[0])))
        try:
            hit = ask()
        finally:
            _last_lookup[0] = time.time()
        cache[key] = hit
        LIBRARY.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
        return tuple(hit) if hit else None


def geocode(query):
    """Place name -> (lat, lon, name), or None."""
    def ask():
        found = search(query)[:1]
        return [found[0]["lat"], found[0]["lon"], found[0]["name"]] if found else None
    return looked_up(" ".join(query.lower().split()), ask)


def name_of(lat, lon):
    """What a point is called (the neighbourhood, town or city), for /go <lat>, <lon>; the numbers if that fails."""
    def ask():
        url = place2mc.NOMINATIM_URL.replace("/search", "/reverse") + "?" + urllib.parse.urlencode(
            {"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "format": "jsonv2", "zoom": 14})
        req = urllib.request.Request(url, headers={"User-Agent": place2mc.USER_AGENT, "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            a = json.loads(resp.read().decode("utf-8")).get("address", {})
        name = next((a[k] for k in ("suburb", "neighbourhood", "quarter", "village", "town", "city", "county", "state")
                     if a.get(k)), None)
        return [lat, lon, ", ".join(dict.fromkeys(v for v in (name, a.get("country")) if v))] if name else None
    try:
        hit = looked_up(f"@{lat:.4f},{lon:.4f}", ask)
    except Exception:                                  # no internet: the numbers will do
        hit = None
    return hit[2] if hit else f"{lat:.4f}, {lon:.4f}"


def place_url(p, lat, lon, q=""):
    return (f"/p/{urllib.parse.quote(p['id'])}?" + urllib.parse.urlencode({"at": f"{lat:.6f},{lon:.6f}", "q": q}))


def go(body):
    """/go from a walk-through: a place in the library, or make it. Returns the answer for the page."""
    q = str(body.get("q", "")).strip()[:200]
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)", q)
    if m:
        lat, lon, q, name = float(m[1]), float(m[2]), "", None
    elif q:
        try:
            hit = geocode(q)
        except Exception as exc:
            reason = str(getattr(exc, "reason", "") or exc) or type(exc).__name__
            return 502, {"error": f"Could not look up \"{q}\" ({reason})."}
        if not hit:
            return 404, {"error": f"No place called \"{q}\" on Earth. Try adding the city or country."}
        lat, lon, name = hit
    else:
        return 400, {"error": "Usage: /go <any place on Earth>"}
    if not (-85 < lat < 85 and -180 <= lon <= 180):
        return 400, {"error": "That point is off the map of the world."}
    have = place_at(lat, lon)
    if have:
        return 200, {"url": place_url(have, lat, lon, q), "name": have["name"]}
    name = name or name_of(lat, lon)                   # a point: what it is called, looked up only to make it
    short = name if m and re.fullmatch(r"[-\d., ]+", name) else (name.split(",")[0].strip() or name)
    folder = LIBRARY / place2mc.safe_folder_name(f"{short} {lat:.4f} {lon:.4f}")
    meta = {"name": short, "full": name, "lat": lat, "lon": lon, "radius": GO_RADIUS}

    def keep():
        meta["made"] = time.time()
        (folder / "place.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    args = [f"--center={lat:.6f},{lon:.6f}", "--radius", str(GO_RADIUS), "--new-world", short, "--walk-only", str(folder)]
    if not JOB.start(args + EXTRA_ARGS, on_ok=keep):
        return 409, {"error": "Already making a place. Wait for it, or /go cancel."}
    return 200, {"making": short, "url": place_url({"id": folder.name}, lat, lon, q)}


def search(query):
    url = place2mc.NOMINATIM_URL + "?" + urllib.parse.urlencode({"q": query, "format": "jsonv2", "limit": 6})
    req = urllib.request.Request(url, headers={"User-Agent": place2mc.USER_AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        results = json.loads(resp.read().decode("utf-8"))
    return [{"name": r.get("display_name", ""), "lat": float(r["lat"]), "lon": float(r["lon"])} for r in results]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):          # keep the console quiet
        pass

    def send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        if url.path in STATIC:
            name, kind = STATIC[url.path]
            return self.send(200, (APP_DIR / name).read_bytes(), kind)
        if url.path == "/api/status":
            return self.send(200, JOB.status())
        if url.path == "/api/info":
            saves = place2mc.saves_folder()
            return self.send(200, {"saves": str(saves) if saves else None, "offline_test": bool(EXTRA_ARGS)})
        if url.path == "/api/search":
            try:
                return self.send(200, search(query.get("q", [""])[0][:200]))
            except Exception as exc:
                reason = str(getattr(exc, "reason", "") or exc) or type(exc).__name__
                return self.send(502, {"error": f"Search failed ({reason})"})
        if url.path == "/api/places":
            return self.send(200, [dict(p, url=place_url(p, p["lat"], p["lon"])) for p in places()])
        if url.path.startswith("/p/"):               # a walk-through from the library
            folder = (LIBRARY / urllib.parse.unquote(url.path[3:])).resolve()
            pages = sorted(folder.glob("Walk around *.html")) if folder.parent == LIBRARY.resolve() else []
            if not pages:
                return self.send(404, {"error": "No such place. /go there again to make it."})
            return self.send(200, pages[0].read_bytes(), "text/html; charset=utf-8")
        if url.path == "/walk":                     # the walk-through page of the last world made
            path = Path(JOB.walk) if JOB.walk else None
            if not path or path.suffix != ".html" or not path.is_file():
                return self.send(404, {"error": "No walk-through yet. Convert a place first."})
            return self.send(200, path.read_bytes(), "text/html; charset=utf-8")
        if url.path == "/picture":
            try:
                path = Path(JOB.pictures[int(query.get("i", ["-1"])[0])])
            except (ValueError, IndexError):
                return self.send(404, {"error": "no such picture"})
            if path.suffix.lower() != ".png" or not path.is_file():
                return self.send(404, {"error": "no such picture"})
            return self.send(200, path.read_bytes(), "image/png")
        return self.send(404, {"error": "not found"})

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        # only this app's own pages may start work: not another website open in the browser (its Origin differs),
        # and not a site that points its own name at 127.0.0.1 (its Host differs)
        here = f"127.0.0.1:{self.server.server_address[1]}", f"localhost:{self.server.server_address[1]}"
        origin = self.headers.get("Origin")
        if self.headers.get("Host") not in here or (origin and urllib.parse.urlparse(origin).netloc not in here):
            return self.send(403, {"error": "forbidden"})
        length = min(int(self.headers.get("Content-Length", 0)), 100_000)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self.send(400, {"error": "bad request"})
        if url.path == "/api/convert":
            try:
                lat, lon = float(body["lat"]), float(body["lon"])
                radius = int(body.get("radius", 300))
            except (KeyError, TypeError, ValueError):
                return self.send(400, {"error": "Pick a place on the map first."})
            if not (-85 < lat < 85 and -180 <= lon <= 180 and 50 <= radius <= place2mc.MAX_RADIUS):
                return self.send(400, {"error": "That place or size is out of range."})
            name = re.sub(r"[^\w ,.\-']", " ", str(body.get("name", "")), flags=re.UNICODE).strip()[:60]
            edition = body.get("edition", "java")
            if edition not in ("java", "bedrock", "both"):
                return self.send(400, {"error": "Unknown edition."})
            args = [f"--center={lat:.6f},{lon:.6f}", "--radius", str(radius),
                    "--new-world", name or f"place2mc {lat:.4f}, {lon:.4f}", "--edition", edition]
            if not body.get("hills", True):
                args.append("--flat")
            if body.get("pictures", True):
                args.append("--screenshots")
            if not JOB.start(args + EXTRA_ARGS):
                return self.send(409, {"error": "A conversion is already running."})
            return self.send(200, {"started": True})
        if url.path == "/api/go":
            return self.send(*go(body))
        if url.path == "/api/cancel":
            return self.send(200, {"stopped": JOB.cancel()})
        if url.path == "/api/add-to-bedrock":
            mcworld = JOB.mcworld
            if not mcworld or not Path(mcworld).exists():
                return self.send(404, {"error": "No Bedrock world yet."})
            if sys.platform.startswith("win"):
                try:
                    os.startfile(mcworld)      # noqa: S606 (Windows hands a .mcworld to Minecraft, which imports it)
                    return self.send(200, {"imported": True})
                except OSError:                # Minecraft Bedrock is not installed on this PC
                    pass
            return self.send(200, {"imported": False, "opened": open_folder(Path(mcworld).parent)})
        if url.path == "/api/open-folder":
            folder = JOB.world if body.get("which") == "world" else str(place2mc.saves_folder() or "")
            if folder and Path(folder).exists():
                target = Path(folder) if Path(folder).is_dir() else Path(folder).parent
                if open_folder(target):
                    return self.send(200, {"opened": str(target)})
                return self.send(500, {"error": f"Could not open the folder. It is here: {target}"})
            return self.send(404, {"error": "Folder not found."})
        return self.send(404, {"error": "not found"})


def open_folder(folder):
    """Show a folder in Explorer, Finder or the Linux file manager. Returns False if that is not possible."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(folder))                     # noqa: S606 (our own folder)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
        return True
    except OSError:
        return False


def main():
    global EXTRA_ARGS, LIBRARY
    import argparse
    ap = argparse.ArgumentParser(description="The place2mc app: pick a place on a map and convert it.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--library", help=f"folder for the places made with /go (default: {LIBRARY})")
    ap.add_argument("--extra", nargs=argparse.REMAINDER, default=[],
                    help="extra arguments passed to place2mc.py (for testing, e.g. --osm-file map.osm)")
    args = ap.parse_args()
    EXTRA_ARGS = args.extra
    if args.library:
        LIBRARY = Path(args.library)
    server = None
    for port in range(args.port, args.port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        sys.exit("Could not start the app: no free port.")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"place2mc is running at {url}  (close this window to stop it)", flush=True)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
