#!/usr/bin/env python3
"""The public place2mc site: a globe of places (app/globe.html), a walk-through page for each place connected to the
online rooms (worker/), and places.json. GitHub Actions runs this (.github/workflows/site.yml); it also works by hand.

    python make_site.py add PLACES "Monaco" 43.7384,7.4246          make one place (needs internet)
    python make_site.py requests PLACES https://ROOMS [--most 4]    make the places people asked for with + on the globe
    python make_site.py site PLACES OUT [--rooms https://ROOMS]     write the site from the places into OUT

A place is a folder in PLACES: its walk-through page (place2mc.py --walk-only), the preview picture, and place.json
(id, name, full name, lat, lon, radius, when it was made)."""
import argparse
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RADIUS = 400                                   # metres: 800 x 800 blocks, as /go in the app


def place_id(name, lat, lon):
    """A short name for web addresses that stays the same: monaco-43.7384n-7.4246e."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "place"
    return f"{s}-{abs(lat):.4f}{'n' if lat >= 0 else 's'}-{abs(lon):.4f}{'e' if lon >= 0 else 'w'}"


def inside(a, p):
    """Point a is well inside place p (the same test as the online rooms and the app)."""
    dy = (a["lat"] - p["lat"]) * 111320
    dx = (a["lon"] - p["lon"]) * 111320 * math.cos(math.radians(a["lat"]))
    return max(abs(dx), abs(dy)) < p.get("radius", RADIUS) - 60


def add(places, name, lat, lon, full="", radius=RADIUS):
    """Make one place with place2mc (its walk-through only) and describe it in place.json. Returns the folder."""
    folder = Path(places) / place_id(name, lat, lon)
    if (folder / "place.json").is_file():
        return folder
    print(f"Making {name} ({lat:.5f}, {lon:.5f})…", flush=True)
    extra = os.environ.get("PLACE2MC_EXTRA", "").split()             # tests: a saved map instead of downloading
    run = subprocess.run([sys.executable, str(HERE / "place2mc.py"), f"--center={lat:.6f},{lon:.6f}", "--radius", str(radius),
                          "--new-world", name, "--walk-only", str(folder)] + extra, text=True, capture_output=True)
    if run.returncode or not list(folder.glob("Walk around *.html")):
        print(run.stdout[-1500:], run.stderr[-1500:], sep="\n")
        raise RuntimeError(f"could not make {name}")
    meta = {"id": folder.name, "name": name, "full": full or name, "lat": round(lat, 6), "lon": round(lon, 6),
            "radius": radius, "made": int(time.time())}
    (folder / "place.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return folder


def requests(places, rooms, most=4):
    """The places people asked for (the online rooms keep the list), a few at a time; one that cannot be made is
    remembered so it is not tried again."""
    places = Path(places)
    places.mkdir(parents=True, exist_ok=True)
    failed_file = places / "failed.json"
    failed = set(json.loads(failed_file.read_text())) if failed_file.is_file() else set()
    req = urllib.request.Request(rooms.rstrip("/") + "/api/requests", headers={"User-Agent": "place2mc-site"})
    with urllib.request.urlopen(req, timeout=30) as r:
        asked = json.loads(r.read().decode("utf-8"))
    have = [json.loads(p.read_text(encoding="utf-8")) for p in places.glob("*/place.json")]
    made = 0
    for a in asked:
        key = f"{a['lat']:.4f},{a['lon']:.4f}"
        if made >= most or key in failed:
            continue
        if any(inside(a, h) for h in have):
            continue                                                       # already made, the list has not caught up
        try:
            add(places, a["name"], a["lat"], a["lon"], a.get("full", ""))
            made += 1
        except RuntimeError as exc:
            print(exc)
            failed.add(key)
            shutil.rmtree(places / place_id(a["name"], a["lat"], a["lon"]), ignore_errors=True)
    failed_file.write_text(json.dumps(sorted(failed)))
    print(f"Made {made} place(s) people asked for.")
    return made


def in_todays_viewer(page):
    """A kept place page with its world moved into today's walk-through (app/walk.html), so every fix to the viewer
    reaches every place without making the place again. A page with no world to take out is returned as it is."""
    start = page.find("<script>window.WALK_DATA = ")
    end = page.find(";</script>\n", start) if start >= 0 else -1      # the world's JSON never holds "</" (walkdata.py)
    viewer = (HERE / "app" / "walk.html").read_text(encoding="utf-8")
    marker = '<script>\n"use strict";'
    if end < 0 or viewer.count(marker) != 1:
        return page
    world = page[start:end + len(";</script>\n")]
    new = viewer.replace(marker, world + marker, 1)
    title = re.search(r"<title>(.*?)</title>", page, re.S)
    if title:
        new = new.replace("<title>place2mc walk-through</title>", f"<title>{title.group(1)}</title>", 1)
    return new


def climate_at(lat, lon):
    """The Köppen code at a place (place2mc.py's climate map), or "" if it cannot be read."""
    try:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        import place2mc
        return place2mc.koppen_at(lat, lon)
    except Exception as exc:                                               # no climate is no reason to stop the site
        print(f"(no climate for {lat}, {lon}: {exc})")
        return ""


def site(places, out, rooms=""):
    """Write the site: index.html (the globe), places.json, and p/<id>/ (the walk-through, joined to the online rooms,
    and a small preview picture)."""
    places, out = Path(places), Path(out)
    if out.exists():
        shutil.rmtree(out)
    (out / "p").mkdir(parents=True)
    listed = []
    for meta_file in sorted(places.glob("*/place.json")):
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        folder, pages = meta_file.parent, sorted(meta_file.parent.glob("Walk around *.html"))
        if not pages or meta.get("id") != folder.name:
            continue
        target = out / "p" / folder.name
        target.mkdir()
        page = in_todays_viewer(pages[0].read_text(encoding="utf-8"))
        config = json.dumps({"site": "../../", "rooms": rooms, "id": folder.name,
                             "climate": climate_at(meta["lat"], meta["lon"])}).replace("</", "<\\/")
        if "</title>" not in page:
            continue
        (target / "index.html").write_text(page.replace("</title>", f"</title>\n<script>window.PLACE2MC = {config};</script>", 1),
                                           encoding="utf-8")
        preview = folder / "place2mc_preview.png"
        if preview.is_file():
            try:
                from PIL import Image
                im = Image.open(preview).convert("RGB")
                im.thumbnail((480, 480))
                im.save(target / "preview.jpg", quality=82)
            except Exception as exc:                                       # no picture is no reason to stop
                print(f"(no preview for {meta['name']}: {exc})")
        listed.append({k: meta[k] for k in ("id", "name", "full", "lat", "lon", "radius", "made") if k in meta})
    listed.sort(key=lambda p: -p.get("made", 0))
    (out / "places.json").write_text(json.dumps(listed, ensure_ascii=False), encoding="utf-8")
    front = (HERE / "app" / "globe.html").read_text(encoding="utf-8")
    config = json.dumps({"rooms": rooms}).replace("</", "<\\/")
    (out / "index.html").write_text(front.replace("</title>", f"</title>\n<script>window.PLACE2MC_SITE = {config};</script>", 1),
                                    encoding="utf-8")
    (out / ".nojekyll").write_text("")
    print(f"Site: {len(listed)} place(s) in {out}" + (f", rooms at {html.escape(rooms)}" if rooms else ", no online rooms"))
    return listed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    a = sub.add_parser("add")
    a.add_argument("places"); a.add_argument("name"); a.add_argument("center", help="LAT,LON")
    a.add_argument("--radius", type=int, default=RADIUS)
    r = sub.add_parser("requests")
    r.add_argument("places"); r.add_argument("rooms"); r.add_argument("--most", type=int, default=4)
    s = sub.add_parser("site")
    s.add_argument("places"); s.add_argument("out"); s.add_argument("--rooms", default="")
    args = ap.parse_args()
    if args.what == "add":
        lat, lon = (float(v) for v in args.center.split(","))
        add(args.places, args.name, lat, lon, radius=args.radius)
    elif args.what == "requests":
        requests(args.places, args.rooms, args.most)
    else:
        site(args.places, args.out, args.rooms)


if __name__ == "__main__":
    main()
