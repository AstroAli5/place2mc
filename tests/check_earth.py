"""place2mc Earth, without a game: the Earth grid (earthgrid.py) and the structure files earth.py places.

Checks: UTM against PROJ (reference points worked out with pyproj 3.8 / PROJ 9.8, so PROJ is not needed here);
Minecraft coordinates and back; every zone inside the world border with no cell across two zones; and a Monaco
build written as structure files (place2mc.py --structures) is, block for block and sign for sign, the same as the
same build written as a Java world.

    python tests/check_earth.py OSM_FILE"""
import gzip
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import nbtlib
import numpy as np

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import earthgrid as g  # noqa: E402

fails = []


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)


# ------------------------------------------------------------------ the grid
PROJ = [   # lat, lon, zone, easting, signed northing (pyproj: EPSG:326xx / 327xx, southern northings less 10,000 km)
    (48.8584, 2.2945, 31, 448252.001, 5411954.910),       # Eiffel Tower
    (30.0444, 31.2357, 36, 329899.643, 3325016.736),      # Tahrir Square
    (40.758, -73.9855, 18, 585632.974, 4512388.313),      # Times Square
    (-33.8568, 151.2153, 56, 334900.570, -3747711.247),   # Sydney Opera House
    (-0.1807, -78.4678, 17, 781861.457, -19992.433),      # Quito
    (78.2232, 15.6267, 33, 514278.715, 8683355.469),      # Longyearbyen
    (10.0, -176.9999, 1, 500010.960, 1105412.491),        # 3 degrees from a zone's middle
]
worst = max(math.hypot(g.utm(la, lo)[0] - e, g.utm(la, lo)[1] - n) for la, lo, _, e, n in PROJ)
check(worst < 0.001 and all(g.utm(la, lo)[2] == z for la, lo, z, _, _ in PROJ),
      f"UTM matches PROJ at 7 places round the world (worst {worst * 1000:.3f} mm)")
random.seed(11)
pts = [(random.uniform(-80, 84), random.uniform(-180, 180)) for _ in range(5000)]
back = max(max(abs(a - la), abs(((b - lo + 180) % 360) - 180)) for la, lo in pts for a, b in [g.from_mc(*g.to_mc(la, lo))])
check(back < 1e-9, f"to Minecraft and back, 5000 places: worst {back:.1e} degrees")
check(all(abs(v) < 29_999_984 for la, lo in pts for v in g.to_mc(la, lo)), "all of UTM fits inside the world border")
check(all(int(math.floor(g.to_mc(la, lo)[0] / g.ZONE_WIDTH)) + 31 == g.zone_of(lo) for la, lo in pts),
      "each zone has its own million blocks of X")
check(g.ZONE_WIDTH % g.CELL == 0 and 30_000_000 % g.CELL == 0 and g.CELL % 16 == 0,
      "cells line up with chunks and never cross into the next zone")
x, z = g.to_mc(48.8584, 2.2945)
cell = g.cell_of(x, z)
cx, cz = g.cell_origin(cell)
check(cx <= x < cx + g.CELL and cz <= z < cz + g.CELL and g.cell_id(cell) == "c560_m6765",
      f"the Eiffel Tower is in cell {g.cell_id(cell)}, X {x:.0f}, Z {z:.0f}")
la, lo = g.cell_centre(cell)
check(abs(g.to_mc(la, lo)[0] - (cx + 400)) < 1e-3 and abs(g.to_mc(la, lo)[1] - (cz + 400)) < 1e-3,
      f"a cell's middle is ({la:.5f}, {lo:.5f})")
try:
    g.to_mc(85, 0)
    check(False, "the poles are refused")
except ValueError:
    check(True, "the poles are refused (UTM stops at 84 N and 80 S)")


# ------------------------------------------------------------------ what earth.py hears in the console
import earth  # noqa: E402

def heard(line):
    m = earth.CHAT.search(line) or earth.SAID.search(line)
    return (m.group(1), m.group(2), m.group(3).strip(), "chat" if m.re is earth.CHAT else "say") if m else None

P = "[21:40:01] [Server thread/INFO]: "
for line, want in ((P + "<Ali> !go Eiffel Tower", ("Ali", "go", "Eiffel Tower", "chat")),
                   (P + "[Not Secure] <Ali> !go 48.8584, 2.2945", ("Ali", "go", "48.8584, 2.2945", "chat")),
                   (P + "[Armor Stand] !go Monaco", ("Armor Stand", "go", "Monaco", "say")),
                   (P + "[Not Secure] [Armor Stand] !go 43.7384,7.4246", ("Armor Stand", "go", "43.7384,7.4246", "say")),
                   (P + "System chat: Running function go:to", None),
                   (P + "<Ali> !where", ("Ali", "where", "", "chat")),
                   (P + "<Ali> !gopher", None), (P + "<Ali> going home", None), (P + "<Ali> I said !go Paris", None)):
    check(heard(line) == want, f"heard {line[len(P):]!r} as {heard(line)}")
check(earth.LATLON.match("48.8584, 2.2945") and earth.LATLON.match("-33.85,151.21") and earth.LATLON.match("48.8584 2.2945")
      and not earth.LATLON.match("Paris 2") and not earth.LATLON.match("Tahrir Square, Cairo"),
      "a latitude and longitude is told from a place name (with a comma, or a space as Bedrock players type it)")


# ------------------------------------------------------------------ structure files = the Java world
def read_structures(folder, meta):
    """{(x, y, z) from the build's north-west corner and the bottom layer: (name, props)} and the signs' text."""
    out, signs, sizes = {}, {}, {}
    for t, file in [(t, f) for t in meta["tiles"] for f in (t["name"], t.get("signs")) if f]:
        nbt = nbtlib.load(Path(folder) / "structure" / f"{file}.nbt")
        pal = [(str(p.get("Name", p.get("id"))),                                # "id", "properties" in 26.x
                tuple(sorted((str(k), str(v)) for k, v in p.get("Properties", p.get("properties", {})).items()
                             if str(k) in load_world.KEEP_PROPS)))                  # what the world reader keeps
               for p in nbt["palette"]]
        sx, sy, sz = (int(v) for v in nbt["size"])
        assert (sx, sz, sy) == (t["w"], t["d"], t["h"]), (t, sx, sy, sz)
        sizes[t["name"]] = sizes.get(t["name"], 0) + len(nbt["blocks"])
        for b in nbt["blocks"]:
            x, y, z = (int(v) for v in b["pos"])
            out[(t["x"] + x, y, t["z"] + z)] = pal[int(b["state"])]
            if "nbt" in b:
                signs[(t["x"] + x, y, t["z"] + z)] = [json.loads(str(b["nbt"][f"Text{i}"]))["text"] for i in range(1, 5)]
    for t in meta["tiles"]:
        assert t["n"] == sizes[t["name"]], (t, sizes[t["name"]])           # the count earth.py frees memory by
    return out, signs


import load_world  # noqa: E402

osm = sys.argv[1]
with tempfile.TemporaryDirectory(prefix="place2mc-earth-") as tmp:
    tmp = Path(tmp)
    common = ["--osm-file", osm, "--center=43.7384,7.4246", "--radius", "200", "--flat", "--no-overture"]
    a = subprocess.run([sys.executable, str(HERE / "place2mc.py"), *common, "--structures", str(tmp / "s"),
                        "--new-world", "Monaco"], text=True, capture_output=True)
    b = subprocess.run([sys.executable, str(HERE / "place2mc.py"), *common, "--edition", "java", "--saves", str(tmp),
                        "--new-world", "Monaco"], text=True, capture_output=True)
    check(a.returncode == 0 and b.returncode == 0, "Monaco builds as structure files and as a Java world"
          + ("" if a.returncode == 0 and b.returncode == 0 else (a.stderr + b.stderr)[-600:]))
    meta = json.loads((tmp / "s" / "place.json").read_text(encoding="utf-8"))
    size = meta["size"][0]
    check(meta["tile"] == 80 and len(meta["tiles"]) == (-(-size // 80)) ** 2 and meta["y_min"] == -64,
          f"place.json: {len(meta['tiles'])} tiles of 80 x 80 for {size} x {size}, spawn {meta['spawn']}")
    stand = np.load(tmp / "s" / "stand.npy")
    check(stand.shape == (size, size) and (stand >= 0).mean() > 0.2, f"stand.npy: room to stand on {(stand >= 0).mean():.0%} of it")
    raw = gzip.decompress((tmp / "s" / "structure" / "t0_0.nbt").read_bytes())
    check(raw[:3] == b"\x0a\x00\x00" and int(nbtlib.load(tmp / "s" / "structure" / "t0_0.nbt")["DataVersion"]) == 2975,
          "a structure file is gzip NBT with DataVersion 2975 (upgraded on load, like the chunks)")
    blocks, signs = read_structures(tmp / "s", meta)

    names, vol, (x0, y0, z0) = load_world.load(tmp / "Monaco")
    origin = (-size // 2, -64, -size // 2)
    nz = np.argwhere(vol != names.index(("minecraft:air", ())))
    world = {(int(x) + x0 - origin[0], int(y) + y0 - origin[1], int(z) + z0 - origin[2]): names[vol[y, z, x]]
             for y, z, x in nz}
    world = {k: v for k, v in world.items() if 0 <= k[0] < size and 0 <= k[2] < size}
    same = sum(1 for k, v in world.items() if blocks.get(k) == v)
    check(len(blocks) == len(world) and same == len(world),
          f"every block is the same as in the Java world: {same:,} of {len(world):,} (structure files: {len(blocks):,})")
    world_text = {}
    for root in load_world.chunks_of(tmp / "Monaco"):
        for be in root.get("block_entities", []):
            if str(be.get("id")) == "minecraft:sign":
                k = (int(be["x"]) - origin[0], int(be["y"]) - origin[1], int(be["z"]) - origin[2])
                world_text[k] = [json.loads(str(be[f"Text{i}"]))["text"] for i in range(1, 5)]
    check(signs == world_text and len(signs) > 0, f"every sign has the same text: {len(signs)} signs")

    # written as a newer version saves them (earth.py's target.json, from the server's own block list): here a
    # version that knows every block these files use, with grass under its newer name
    used = set()
    for t in meta["tiles"]:
        for p in nbtlib.load(tmp / "s" / "structure" / f"{t['name']}.nbt")["palette"]:
            used.add((str(p["Name"]), tuple((str(k), str(v)) for k, v in p.get("Properties", {}).items())))
    known = {}
    for name, props in used:
        name = {"minecraft:grass": "minecraft:short_grass"}.get(name, name)
        for k, v in props:
            known.setdefault(name, {}).setdefault(k, []).append(v)
        known.setdefault(name, {})
    (tmp / "target.json").write_text(json.dumps({"version": "test", "data_version": 5136, "blocks": known,
                                                 "palette_keys": ["id", "properties"]}))       # as 26.x writes them
    t_run = subprocess.run([sys.executable, str(HERE / "place2mc.py"), *common, "--structures", str(tmp / "t"),
                            "--structures-target", str(tmp / "target.json"), "--new-world", "Monaco"],
                           text=True, capture_output=True)
    tmeta = json.loads((tmp / "t" / "place.json").read_text(encoding="utf-8")) if t_run.returncode == 0 else {"tiles": []}
    versions = {int(nbtlib.load(tmp / "t" / "structure" / f"{t['name']}.nbt")["DataVersion"]) for t in tmeta["tiles"]}
    entries = [p for t in tmeta["tiles"] for p in nbtlib.load(tmp / "t" / "structure" / f"{t['name']}.nbt")["palette"]]
    names = {str(p.get("id")) for p in entries}
    check(t_run.returncode == 0 and versions == {5136} and "minecraft:grass" not in names
          and all(set(p) <= {"id", "properties"} for p in entries) and any("properties" in p for p in entries)
          and ("minecraft:short_grass" in names) == any(n == "minecraft:grass" for n, _ in used),
          f"for a newer version: every file in its DataVersion ({sorted(versions)}), its block names and palette keys"
          + ("" if t_run.returncode == 0 else ": " + t_run.stderr[-400:]))
    sign_files = [t["signs"] for t in tmeta["tiles"] if t.get("signs")]
    sign_versions = {int(nbtlib.load(tmp / "t" / "structure" / f"{f}.nbt")["DataVersion"]) for f in sign_files}
    tblocks, tsigns = read_structures(tmp / "t", tmeta)
    renamed = {k: ({"minecraft:grass": "minecraft:short_grass"}.get(v[0], v[0]), v[1]) for k, v in blocks.items()}
    check(sign_versions == {2975} and tsigns == signs and tblocks == renamed,
          f"and the same blocks, the signs in {len(sign_files)} small files of their own (old format, upgraded on load)")

# ------------------------------------------------------------------ cells follow the grid, so neighbours join up
import place2mc  # noqa: E402

cx, cz = g.to_mc(43.7384, 7.4246)
A = g.cell_of(cx, cz)
o = g.cell_origin(A)
clat, clon = g.cell_centre(A)
pts = [{"lat": 43.7384 + d, "lon": 7.4246 - d} for d in np.linspace(-0.004, 0.004, 9)]
want = [g.to_cell(np.array([p["lat"]]), np.array([p["lon"]]), o) for p in pts]
shared = {"type": "way", "geometry": [pts[0], pts[1]]}                         # a point two ways share: moved once
pts[2]["type"] = "node"                                                       # a node is a point itself
place2mc.grid_warp([pts[2], shared, {"type": "way", "geometry": [pts[1]] + pts[3:]}], clat, clon, 800, o)
m_lat, m_lon = place2mc.metres_per_degree(clat)
got = [((p["lon"] - clon) * m_lon + 400, (clat - p["lat"]) * m_lat + 400) for p in pts]
err = max(max(abs(gx - float(w[0][0])), abs(gz - float(w[1][0]))) for (gx, gz), w in zip(got, want))
check(err < 1e-6, f"a cell's map points go where the grid has them (to {err:.1e} blocks), each moved once")


def ground_of(cell, folder, grid):
    co = g.cell_origin(cell)
    la, lo = g.cell_centre(cell)
    run = subprocess.run([sys.executable, str(HERE / "place2mc.py"), "--osm-file", osm, f"--center={la:.7f},{lo:.7f}",
                          "--radius", "400", "--flat", "--no-overture", "--structures", str(folder), "--new-world", "c"]
                         + ([f"--grid-origin={co[0]},{co[1]}"] if grid else []), text=True, capture_output=True)
    return np.load(Path(folder) / "ground.npy") if run.returncode == 0 else None


with tempfile.TemporaryDirectory(prefix="place2mc-cells-") as tmp:
    agree = {}
    for grid in (False, True):
        a, b = ground_of(A, Path(tmp) / f"a{grid}", grid), ground_of((A[0] - 1, A[1]), Path(tmp) / f"b{grid}", grid)
        if a is None or b is None:
            agree[grid] = 0.0
            continue
        ea, eb = a[:, 0], b[:, -1]                    # the two columns either side of the border
        feature = (ea != 0) | (eb != 0)               # 0: nothing mapped
        agree[grid] = float((ea[feature] == eb[feature]).mean()) if feature.any() else 0.0
    check(agree[True] >= 0.8 and agree[True] > agree[False] + 0.3,
          f"Monaco's cell and the one west of it meet: {agree[True]:.0%} of the map along their border carries on "
          f"across it (built without the grid: {agree[False]:.0%})")

    # the sea along Monaco's east edge: its depth is worked out from the shores, which each cell sees past its edge
    east = ground_of((A[0] + 1, A[1]), Path(tmp) / "e", True)
    if east is None:
        check(False, "the cell east of Monaco's builds")
    else:
        ga, ge = np.load(Path(tmp) / "aTrue" / "ground.npy"), east
        ta, te = np.load(Path(tmp) / "aTrue" / "top.npy"), np.load(Path(tmp) / "e" / "top.npy")
        sea = (ga[:, -1] == place2mc.S_SEA) & (ge[:, 0] == place2mc.S_SEA)
        step = np.abs(ta[:, -1].astype(int) - te[:, 0].astype(int))[sea]
        inside = np.abs(ta[:, -1].astype(int) - ta[:, -2].astype(int))[sea]
        check(sea.sum() > 50 and (step <= 1).mean() >= 0.95,
              f"the seabed carries on across Monaco's east edge: {(step <= 1).mean() if sea.any() else 0:.0%} of "
              f"{sea.sum()} sea rows step 1 block or less (one column further in: {(inside <= 1).mean() if sea.any() else 0:.0%})")

# ------------------------------------------------------------------ heights carry on from cell to cell; open sea
from PIL import Image  # noqa: E402


def made_up_tiles(folder, south=43.70):
    """Elevation tiles (the tile cache's z/x/y.png) of a made-up land: smooth hills 20 to 160 m high, and sea 50 m
    deep south of a line. The same land at every zoom, so the cells' base and their hills come from one landscape."""
    for zoom in (place2mc.BASE_ZOOM, place2mc.TILE_ZOOM):
        n = 2 ** zoom
        tx = lambda lon: int((lon + 180) / 360 * n)
        ty = lambda lat: int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n)
        for x in range(tx(7.34), tx(7.50) + 1):
            for y in range(ty(43.80), ty(43.62) + 1):
                gx, gy = np.meshgrid(x * 256 + np.arange(256) + 0.5, y * 256 + np.arange(256) + 0.5)
                lon = gx / (n * 256) * 360 - 180
                lat = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * gy / (n * 256)))))
                h = np.where(lat < south, -50.0, 90 + 40 * np.sin(np.radians(lon) * 600) + 30 * np.cos(np.radians(lat) * 500))
                v = h + 32768
                rgb = np.stack([v // 256, np.floor(v) % 256, np.floor((v % 1) * 256)], -1).astype(np.uint8)
                out = Path(folder) / str(zoom) / str(x) / f"{y}.png"
                out.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(rgb, "RGB").save(out)


def cell_with_hills(cell, folder, tiles):
    co = g.cell_origin(cell)
    la, lo = g.cell_centre(cell)
    run = subprocess.run([sys.executable, str(HERE / "place2mc.py"), "--osm-file", osm, f"--center={la:.7f},{lo:.7f}",
                          "--radius", "400", "--no-overture", "--tile-cache", str(tiles), "--structures", str(folder),
                          "--new-world", "c", f"--grid-origin={co[0]},{co[1]}"], text=True, capture_output=True)
    if run.returncode:
        print(run.stdout[-800:] + run.stderr[-800:])
        return None, None
    return np.load(Path(folder) / "surface.npy"), np.load(Path(folder) / "ground.npy")


with tempfile.TemporaryDirectory(prefix="place2mc-hills-") as tmp:
    tiles = Path(tmp) / "tiles"
    made_up_tiles(tiles)
    (sa, ga), (sw, gw) = cell_with_hills(A, Path(tmp) / "a", tiles), cell_with_hills((A[0] - 1, A[1]), Path(tmp) / "w", tiles)
    if sa is None or sw is None:
        check(False, "the cells with hills build")
    else:
        rows = (ga[:, 0] == gw[:, -1]) & (ga[:, 0] != place2mc.S_SEA)            # the same ground either side
        step = np.abs(sa[:, 0].astype(int) - sw[:, -1].astype(int))[rows]
        inside = np.abs(np.diff(sa[:, :2].astype(int), axis=1))[rows]           # a step inside one cell, for scale
        up = (sa[:, 0][rows] - place2mc.GROUND).mean()
        check(rows.sum() > 200 and (step <= 2).mean() >= 0.9 and up > 10,
              f"with hills, the ground carries on across the border: {(step <= 2).mean():.0%} of {rows.sum()} rows step "
              f"2 blocks or less (inside a cell: {(inside <= 2).mean():.0%}), {up:.0f} blocks up on average, no dip")
    _, gs = cell_with_hills((A[0], A[1] + 7), Path(tmp) / "s", tiles)       # 5.6 km south: out at sea
    check(gs is not None and (gs == place2mc.S_SEA).mean() > 0.99,
          f"out at sea, with nothing on the map, the seabed makes it sea: "
          f"{(gs == place2mc.S_SEA).mean():.0%} of the cell" if gs is not None else "the sea cell builds")

print(f"\n{len(fails)} failed" if fails else "\nall Earth checks pass")
sys.exit(1 if fails else 0)
