#!/usr/bin/env python3
"""place2mc Earth: a Minecraft Java server where any place on Earth is built when someone asks for it, like
WorldCraft. In the game's chat type

    !go Eiffel Tower          !go 30.0444, 31.2357          !where          !help

and the place is built around that spot, in the running world, at its real place on Earth (earthgrid.py: UTM at one
block a metre, an 800 x 800 cell for each place), and you are taken there. A place someone already went to is
instant. Players with commands on can also use /function go:to {q:"Eiffel Tower"}.

    python earth.py setup FOLDER      Mojang's server (you accept the Minecraft EULA first), the Earth world, settings
    python earth.py run FOLDER        start it: join from Minecraft Java at localhost (friends: your address)

How a place gets in: place2mc.py --structures builds the cell around the spot as structure files; they go into the
world's generated/place2mc/structure folder and /place template puts them in, 80 x 80 blocks at a time, each part
force-loaded while it is placed. The server never has its files written behind its back. The console works as
usual: type server commands there."""
import argparse
import faulthandler
import json
import math
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import earthgrid  # noqa: E402
import mcserver  # noqa: E402

WORLD = "earth"
BUILD_TIMEOUT = 15 * 60                         # seconds a place may take to download and build
MEMORY = "4G"                                   # the server's memory unless setup was given --memory
# The game keeps every structure file it has placed in memory until /reload (a dense city is tens of millions of
# blocks): after this many blocks, and after each place, it is told to let go of them.
RELEASE_BLOCKS = 3_000_000
# The map grows ahead of everyone: whoever comes this close to the edge of a built place gets the place next to it
# built. Players, and entities tagged place2mc_explorer (tests). Checked every WATCH_SECONDS.
NEAR, WATCH_SECONDS, EXPLORER = 128, 5, "place2mc_explorer"
RETRY_SECONDS = 600                             # a place that could not be built is not tried again sooner
SIDES = {"north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0)}
COORD = re.compile(r"\]: (?:System chat: )?(.{1,40}) has the following entity data: (-?[\d.E-]+)d$")
PACK = "place2mc_earth"
EULA = "https://aka.ms/MinecraftEULA"
CHAT = re.compile(r"\]: (?:\[Not Secure\] )?<([^>]{1,40})> !(go|where|help)\b ?(.*)$")
SAID = re.compile(r"\]: (?:\[Not Secure\] )?\[([^\]]{1,40})\] !(go|where|help)\b ?(.*)$")   # /say, as go:to does
JOINED = re.compile(r"\]: ([A-Za-z0-9_]{1,16}) joined the game")
# a latitude and longitude: "48.8584, 2.2945", or "48.8584 2.2945" (Bedrock's commands cannot take a comma unquoted)
LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(?:,|\s)\s*(-?\d+(?:\.\d+)?)\s*$")


_OUT = threading.Lock()


def out(text):
    """One whole line to this window, never broken into by another thread's line."""
    with _OUT:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()


def _link_or_copy(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def say(server, who, text):
    server.send(f"tellraw {who} " + json.dumps(f"[place2mc] {text}", ensure_ascii=False))


# ------------------------------------------------------------------------------------------------ setup

def datapack(world):
    """/function go:to {q:"..."} and go:help: the go:to function tags whoever ran it and says !go <q> in chat, which
    earth.py hears like a chat message (function macros, Java 1.20.2 and newer)."""
    pack = Path(world) / "datapacks" / PACK
    fdir = pack / "data" / "go" / "function"
    fdir.mkdir(parents=True, exist_ok=True)
    meta = {"pack": {"description": "place2mc Earth: /function go:to {q:\"place\"}", "pack_format": 61,
                     "supported_formats": [61, 999], "min_format": 61, "max_format": 999}}
    (pack / "pack.mcmeta").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (fdir / "to.mcfunction").write_text("# /function go:to {q:\"Eiffel Tower\"}: build that place and go there\n"
                                        "tag @s add place2mc_new\n$say !go $(q)\n", encoding="utf-8")
    (fdir / "help.mcfunction").write_text(
        'tellraw @s "[place2mc] Type !go and a place in chat (!go Eiffel Tower, or !go 48.8584, 2.2945): it is built '
        'where it really is on Earth and you go there. !where says where you are."\n', encoding="utf-8")


def read_nbt(raw):
    """An uncompressed NBT file as Python values: compounds as dicts, lists as lists."""
    import struct
    at = 0

    def take(fmt):
        nonlocal at
        v = struct.unpack_from(">" + fmt, raw, at)[0]
        at += struct.calcsize(">" + fmt)
        return v

    def string():
        nonlocal at
        n = take("H")
        at += n
        return raw[at - n:at].decode("utf-8", "replace")

    def payload(t):
        nonlocal at
        if 1 <= t <= 6:
            return take("bhiqfd"[t - 1])
        if t == 8:
            return string()
        if t == 9:
            sub, n = take("b"), take("i")
            return [payload(sub) for _ in range(n)]
        if t == 10:
            out = {}
            while True:
                sub = take("b")
                if sub == 0:
                    return out
                key = string()
                out[key] = payload(sub)
        if t in (7, 11, 12):
            n, size = take("i"), {7: 1, 11: 4, 12: 8}[t]
            at += n * size
            return raw[at - n * size:at]
        raise ValueError(f"NBT tag type {t}")

    kind = take("b")
    string()
    return payload(kind)


def jar_facts(jar):
    """(DataVersion, palette keys) of a server jar: the world_version in its version.json, and the names its own
    structure files give a palette entry's block and properties ("Name", "Properties" up to 1.21; "id",
    "properties" in 26.x), read from the smallest of the structure files it ships."""
    import gzip
    import io
    import zipfile
    outer = zipfile.ZipFile(jar)
    inner = outer
    for name in outer.namelist():                      # the bundler's own jar inside
        if name.startswith("META-INF/versions/") and name.endswith(".jar"):
            inner = zipfile.ZipFile(io.BytesIO(outer.read(name)))
    where = outer if "version.json" in outer.namelist() else inner
    version = int(json.loads(where.read("version.json"))["world_version"])
    files = sorted((i for i in inner.infolist() if i.filename.startswith("data/minecraft/structure")
                    and i.filename.endswith(".nbt")), key=lambda i: i.file_size)
    for info in files[:20]:
        root = read_nbt(gzip.decompress(inner.read(info)))
        for entry in root.get("palette") or []:
            if "id" in entry:
                return version, ["id", "properties"]
            if "Name" in entry:
                return version, ["Name", "Properties"]
    raise ValueError("no structure file in the server jar to read the palette's format from")


def make_target(folder):
    """target.json: the server's DataVersion and every block state it knows, from its own data report (java
    -DbundlerMainClass=net.minecraft.data.Main -jar server.jar --reports). place2mc.py --structures-target then
    writes the structure files as this version saves them and the game loads them as they are; without it the game
    upgrades every block of every file as it loads it, which in Minecraft 26 can stop the server on a dense city."""
    folder = Path(folder)
    out = folder / "report"
    shutil.rmtree(out, ignore_errors=True)
    try:
        print("Reading the server's list of blocks...")
        run = subprocess.run(["java", "-DbundlerMainClass=net.minecraft.data.Main", "-jar", "server.jar", "--reports",
                              "--output", "report"], cwd=folder, capture_output=True, text=True, timeout=900,
                             stdin=subprocess.DEVNULL)
        found = sorted(out.rglob("blocks.json"))
        if not found:
            raise RuntimeError((run.stdout + run.stderr).strip()[-300:] or f"exit code {run.returncode}")
        blocks = json.loads(found[0].read_text(encoding="utf-8"))
        data_version, keys = jar_facts(folder / "server.jar")
        target = {"version": (folder / "version.txt").read_text().strip(), "data_version": data_version,
                  "palette_keys": keys, "blocks": {name: b.get("properties", {}) for name, b in blocks.items()}}
        (folder / "target.json").write_text(json.dumps(target), encoding="utf-8")
        print(f"{len(blocks)} blocks, DataVersion {data_version}, palette entries as {keys[0]} and {keys[1]}: "
              "places are written as this version saves them")
    except Exception as exc:
        (folder / "target.json").unlink(missing_ok=True)
        print(f"Note: could not read the server's list of blocks ({type(exc).__name__}: {exc}); places will be slower "
              "to put in, as the game upgrades them first")
    finally:
        shutil.rmtree(out, ignore_errors=True)


def target_for(folder):
    """target.json if it is for the server here (made again after an update), else None."""
    folder = Path(folder)
    f = folder / "target.json"
    version = (folder / "version.txt").read_text().strip() if (folder / "version.txt").exists() else None
    if not f.exists() or json.loads(f.read_text(encoding="utf-8")).get("version") != version:
        make_target(folder)
    return f if f.exists() else None


def setup(folder, version, accept, offline=False, memory=None):
    folder = Path(folder)
    if not accept:
        print(f"Mojang's Minecraft server only runs if you accept the Minecraft EULA: {EULA}")
        if input("Do you accept it? Type yes: ").strip().lower() != "yes":
            sys.exit("Not set up: the EULA was not accepted.")
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / "server.jar").exists() and (folder / "version.txt").exists() and version in ("latest", (folder / "version.txt").read_text().strip()):
        vid = (folder / "version.txt").read_text().strip()             # already downloaded: keep it
        print(f"Using the Minecraft {vid} server already here")
    else:
        print(f"Downloading Mojang's Minecraft server ({version})...")
        vid, java = mcserver.fetch(version, folder)
        print(f"Minecraft {vid} (needs Java {java} or newer)")
    (folder / "eula.txt").write_text(f"# accepted by the person who set up this server ({EULA})\neula=true\n")
    (folder / "server.properties").write_text(
        f"level-name={WORLD}\nmotd=place2mc Earth: type !go and any place\ngamemode=creative\ndifficulty=peaceful\n"
        f"allow-flight=true\nspawn-protection=0\nenable-command-block=false\nonline-mode={'false' if offline else 'true'}\n"
        # newer servers stop when no one is on (1.21.2+): a place still being built when its asker leaves must finish
        "pause-when-empty-seconds=-1\n")
    world = folder / WORLD
    if not (world / "level.dat").exists():
        import place2mc
        world.mkdir(parents=True, exist_ok=True)
        place2mc.write_level_dat(world, "place2mc Earth", (0, 64, 0), datapacks=("file/" + PACK,))
        datapack(world)
    make_target(folder)
    state = load_state(folder)                     # setting up again keeps the record of the places built
    state.update({"version": vid, "memory": memory or state.get("memory") or MEMORY})
    save_state(folder, state)
    print(f"Ready. Start it with:  python earth.py run \"{folder}\"")


# ------------------------------------------------------------------------------------------------ the cells

def state_file(folder):
    return Path(folder) / "earth.json"


def load_state(folder):
    f = state_file(folder)
    return json.loads(f.read_text()) if f.exists() else {"cells": {}, "lobby": False}


def save_state(folder, state):
    tmp = state_file(folder).with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False))
    tmp.replace(state_file(folder))


def probe_name(work, tile):
    """The block a part's check looks for (its probe), from its structure file: for messages."""
    import gzip
    try:
        root = read_nbt(gzip.decompress((Path(work) / "structure" / f"{tile['name']}.nbt").read_bytes()))
        for b in root["blocks"]:
            if b["pos"] == tile["probe"]:
                entry = root["palette"][b["state"]]
                return entry.get("Name", entry.get("id", "?"))
    except Exception:
        pass
    return "its highest block"


def resolve(query):
    """(lat, lon, name) for a query: "lat, lon" or a place name (OpenStreetMap's search)."""
    m = LATLON.match(query)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("that is not a latitude and longitude")
        return lat, lon, f"{lat:.4f}, {lon:.4f}"
    import place2mc
    try:
        lat, lon, full = place2mc.geocode(query)
    except SystemExit as exc:                                     # place2mc says why and exits: keep the reason
        raise ValueError(str(exc)) from None
    return lat, lon, full


def spot_in(folder, cid, x, z, reach=96):
    """Where to stand in a built cell nearest Minecraft (x, z): the middle of a free block, or None."""
    import numpy as np
    info = load_state(folder)["cells"][cid]
    stand = np.load(Path(folder) / "cells" / cid / "stand.npy")
    ox, oz = info["origin"]
    lx, lz = int(math.floor(x - ox)), int(math.floor(z - oz))
    z0, z1 = max(0, lz - reach), min(stand.shape[0], lz + reach + 1)
    x0, x1 = max(0, lx - reach), min(stand.shape[1], lx + reach + 1)
    zs, xs = np.nonzero(stand[z0:z1, x0:x1] >= 0)
    if not len(zs):
        return None
    i = int(np.argmin((zs + z0 - lz) ** 2 + (xs + x0 - lx) ** 2))
    bz, bx = int(zs[i] + z0), int(xs[i] + x0)
    return ox + bx + 0.5, info["y_min"] + int(stand[bz, bx]), oz + bz + 0.5


class Earth:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.target = target_for(self.folder)          # before the server starts: both unpack its libraries
        self.server = mcserver.Server((self.folder / "server.jar").resolve(), self.folder,
                                      memory=load_state(self.folder).get("memory") or MEMORY)
        self._common()

    def _common(self):
        self.jobs, self.n, self.held = queue.Queue(), 0, 0
        self.growing, self.quiet_until = set(), 0.0       # cells queued to grow; until when watch()'s answers are hidden
        self.failed = {}                                   # cell id -> when it last could not be built
        # go:to tags whoever ran it place2mc_<this run>_<n> for its job, and takes the tag off after: tags stay on
        # players and entities across restarts, so a number used in an earlier run must never come round again
        self.session = format(int(time.time()) % 36 ** 6, "x")
        self.lock = threading.Lock()

    GO = "!go"                                         # how players ask for a place, in messages
    COORDS = "48.8584, 2.2945"                         # a latitude and longitude, as players type it

    def status(self, text):
        out(f"place2mc: {text}")

    # ------------------------------------------------------------------- what differs between Java and Bedrock
    def say(self, who, text):
        say(self.server, who, text)

    def teleport(self, who, x, y, z):
        self.server.send(f"tp {who} {x} {y} {z}")

    def build_args(self):
        """What place2mc.py needs to build a place for this server."""
        return ["--structures-target", str(self.target.resolve())] if self.target else []

    # -------------------------------------------------------------------------------------------- building
    def release(self):
        """/reload: the game forgets the structure files it has loaded (they stay on disk), freeing their memory."""
        if self.held:
            self.server.run("reload", r"(?i)reload", 120)
            self.server.run("time query gametime", r"time is \d+", 600)
            self.held = 0

    def build(self, cell, lat, lon, who, name):
        """Build a cell (place2mc.py --structures) and place it in the world."""
        cid = earthgrid.cell_id(cell)
        ox, oz = earthgrid.cell_origin(cell)
        clat, clon = earthgrid.cell_centre(cell)
        work = self.folder / "cells" / cid
        shutil.rmtree(work, ignore_errors=True)
        self.say(who, f"Building {name}... (about a minute)")
        t = time.time()
        extra = os.environ.get("PLACE2MC_EXTRA", "").split()      # tests: a saved map instead of downloading
        extra += [f"--grid-origin={ox},{oz}"]                       # on the UTM grid, so it joins its neighbours
        extra += self.build_args()
        try:                                     # a map server that never answers must not hold up everyone after
            run = subprocess.run([sys.executable, str(HERE / "place2mc.py"), f"--center={clat:.7f},{clon:.7f}",
                                  "--radius", str(earthgrid.CELL // 2), f"--spawn={lat:.7f},{lon:.7f}",
                                  "--structures", str(work), "--new-world", name[:60]] + extra,
                                 text=True, capture_output=True, timeout=BUILD_TIMEOUT,
                                 # not this window's input: on Windows a program started while another thread waits
                                 # on that pipe for a line stops at its first look at it, until a line comes
                                 stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as exc:
            said = exc.stderr or exc.stdout or ""
            said = said.decode("utf-8", "replace") if isinstance(said, bytes) else said
            self.status(f"place2mc.py was still building {cid} after {BUILD_TIMEOUT // 60} minutes; it last said: "
                        f"{said.strip()[-300:]!r}")
            raise ValueError(f"downloading the map took over {BUILD_TIMEOUT // 60} minutes; try again later") from None
        meta_file = work / "place.json"
        if run.returncode or not meta_file.exists():
            self.status(f"could not build {name}: {(run.stdout + run.stderr)[-600:]}")
            raise ValueError("the map for this place could not be downloaded or built")
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if meta["size"] != [earthgrid.CELL, earthgrid.CELL]:
            raise ValueError(f"built {meta['size']}, not {earthgrid.CELL} x {earthgrid.CELL}")
        self.place(cid, work, meta, ox, oz, who, name)
        with self.lock:
            state = load_state(self.folder)
            state["cells"][cid] = {"name": name, "lat": clat, "lon": clon, "origin": [ox, oz], "y_min": meta["y_min"],
                                   "tiles": len(meta["tiles"]), "built": int(time.time()),
                                   "seconds": round(time.time() - t), "grid": True, "sea_y": meta.get("sea_y", -61),
                                   "water_y": meta.get("water_y")}
            save_state(self.folder, state)
        self.status(f"built {cid} ({name}): {len(meta['tiles'])} parts in {time.time() - t:.0f} s")
        self.join(cell)

    def place(self, cid, work, meta, ox, oz, who, name):
        """Put a built place into the running world: /place template, part by part, each checked."""
        # the world's own structure files: generated/<namespace>/structures/ in 1.21 (MC-272671), structure/ later;
        # both, the second as hard links (no extra room on disk)
        for i, folder_name in enumerate(("structures", "structure")):
            target = self.folder / WORLD / "generated" / "place2mc" / folder_name / cid
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(work / "structure", target, copy_function=shutil.copy2 if i == 0 else _link_or_copy)
        tiles, s = meta["tiles"], self.server
        for i, tl in enumerate(tiles):
            x0, z0 = ox + tl["x"], oz + tl["z"]
            x1, z1 = x0 + tl["w"] - 1, z0 + tl["d"] - 1
            s.run(f"forceload add {x0} {z0} {x1} {z1}", r"(?i)marked|force ?load", 60)
            # the game's own message for /place template differs between versions, so rather than read it: the
            # next command's answer comes once the placing is done, and then one block of the part must be there
            at = len(s.log)
            s.send(f"place template place2mc:{cid}/{tl['name']} {x0} {meta['y_min']} {z0}")
            if tl.get("signs"):                                        # the signs' own small file, on top
                s.send(f"place template place2mc:{cid}/{tl['signs']} {x0} {meta['y_min']} {z0}")
            done = s.run("time query gametime", r"time is \d+", 600)   # "The time is N" (1.21), "The game time is N" (26)
            said = [l for l in s.log[at:] if l and re.search(r"(?i)no template|not loaded|failed|unknown|incorrect|"
                                                                  r"no palette|no block", l)]
            bx, by, bz = tl["probe"]
            there = s.run(f"execute unless block {x0 + bx} {meta['y_min'] + by} {z0 + bz} minecraft:air",
                          r"Test (passed|failed)", 60)
            s.run(f"forceload remove {x0} {z0} {x1} {z1}", r"(?i)unmarked|force ?load|no longer", 60)
            if done is None or said or there is None or there.group(1) != "passed":
                raise ValueError(f"the game did not place part {tl['name']}: "
                                 + (said[0].split("]: ", 1)[-1] if said else "no answer" if done is None else
                                    f"{probe_name(work, tl)} at {x0 + bx} {meta['y_min'] + by} {z0 + bz} is not there"))
            self.held += tl.get("n", 0)
            if self.held >= RELEASE_BLOCKS:
                self.release()
            if (i + 1) % 10 == 0 and i + 1 < len(tiles):
                self.say(who, f"Building {name}: {100 * (i + 1) // len(tiles)}%")
        self.release()

    def join(self, cell):
        """Where a place meets one built before it, the water runs on: the invisible walls that held each one's sea,
        rivers and lakes in along their shared edge become water. (Both sides have the same heights, so the water
        meets water or a bank as high as it.)"""
        built = load_state(self.folder)["cells"]
        ox, oz = earthgrid.cell_origin(cell)
        c, s = earthgrid.CELL, self.server
        here = built[earthgrid.cell_id(cell)]
        for side, (di, dj) in SIDES.items():
            other = (cell[0] + di, cell[1] + dj)
            there = built.get(earthgrid.cell_id(other))
            if there is None:
                continue
            top = max([v for v in (here.get("sea_y"), here.get("water_y"), there.get("sea_y"), there.get("water_y"))
                       if v is not None] or [-61])
            if di:                                     # a north-south edge: the two columns either side of it
                x = ox if di < 0 else ox + c - 1
                strip = (min(x, x + di), max(x, x + di))
            else:
                z = oz if dj < 0 else oz + c - 1
                strip = (min(z, z + dj), max(z, z + dj))
            run = max(1, 32768 // (2 * (top + 65)))          # /fill does at most 32768 blocks at a time
            water, unanswered = 0, 0
            for a in range(0, c, run):
                b = min(c, a + run) - 1
                x1, z1, x2, z2 = (strip[0], oz + a, strip[1], oz + b) if di else (ox + a, strip[0], ox + b, strip[1])
                filled = self.fill_water(x1, z1, x2, z2, top)
                water += filled or 0
                unanswered += filled is None
            if unanswered:
                self.status(f"could not join {earthgrid.cell_id(cell)} and {earthgrid.cell_id(other)} ({side}) "
                            f"everywhere: {unanswered} part(s) of their edge did not answer")
            self.status(f"joined {earthgrid.cell_id(cell)} and {earthgrid.cell_id(other)} ({side}): "
                        f"{water} blocks of wall in the water between them are water now")

    def fill_water(self, x1, z1, x2, z2, top):
        """Barriers from y=-64 to top between x1 z1 and x2 z2 become water: how many, or None with no answer."""
        s = self.server
        s.run(f"forceload add {x1} {z1} {x2} {z2}", r"(?i)marked|force ?load", 60)
        m = s.run(f"fill {x1} -64 {z1} {x2} {top} {z2} minecraft:water replace minecraft:barrier",
                  r"(?i)filled (\d+)|no blocks", 60)
        s.run(f"forceload remove {x1} {z1} {x2} {z2}", r"(?i)unmarked|force ?load|no longer", 60)
        return None if m is None else int(m.group(1)) if m.group(1) else 0

    def grow(self, who, cell, side):
        """Build the place next to one someone is near the edge of (no one is moved)."""
        cid = earthgrid.cell_id(cell)
        try:
            if cid in load_state(self.folder)["cells"]:
                return
            clat, clon = earthgrid.cell_centre(cell)
            self.say(who, f"The map {side} of you is being built...")
            try:
                self.build(cell, clat, clon, who, f"{clat:.4f}, {clon:.4f}")
            except Exception:
                self.failed[cid] = time.time()                 # not asked for again for a while (map servers busy?)
                raise
            self.say(who, f"The map {side} of you is ready.")
        finally:
            self.growing.discard(cid)

    def watch(self):
        """Every few seconds: where everyone is. Someone within NEAR blocks of the edge of a built place gets the
        place on the other side built, so the map grows ahead of them as they walk or fly."""
        s = self.server
        while s.alive():
            time.sleep(WATCH_SECONDS)
            try:
                at = self.positions()
                if at is None:
                    continue
                built = load_state(self.folder)["cells"]
                for name, (x, z) in at.items():
                    cell = earthgrid.cell_of(x, z)
                    if earthgrid.cell_id(cell) not in built:
                        continue                              # the lobby, or nowhere built
                    ox, oz = earthgrid.cell_origin(cell)
                    room = {"west": x - ox, "east": ox + earthgrid.CELL - x, "north": z - oz,
                            "south": oz + earthgrid.CELL - z}
                    for side, (di, dj) in SIDES.items():
                        other = (cell[0] + di, cell[1] + dj)
                        oid = earthgrid.cell_id(other)
                        if (room[side] < NEAR and oid not in built and oid not in self.growing and len(self.growing) < 4
                                and time.time() - self.failed.get(oid, 0) > RETRY_SECONDS):
                            self.growing.add(oid)
                            self.jobs.put(("grow", self.addressee(name), (other, side)))
                            self.status(f"{name} is near the {side} edge of {earthgrid.cell_id(cell)}: building {oid}")
            except Exception as exc:                          # never stop watching
                self.status(f"watching: {type(exc).__name__}: {exc}")

    def positions(self):
        """Where everyone is: {name: (x, z)} for players and entities tagged place2mc_explorer, or None."""
        s = self.server
        at = len(s.log)
        self.quiet_until = time.time() + 3                    # these answers are not shown in this window
        for axis in (0, 2):
            for who in ("@a", f"@e[tag={EXPLORER}]"):
                s.send(f"execute as {who} run data get entity @s Pos[{axis}]")
        if s.run("time query gametime", r"time is \d+", 30) is None:
            return None
        xs, zs = {}, {}
        for line in s.log[at:]:
            m = COORD.search(line or "")
            if m:
                (zs if m.group(1) in xs and m.group(1) not in zs else xs)[m.group(1)] = float(m.group(2))
        return {name: (x, zs[name]) for name, x in xs.items() if name in zs}

    def addressee(self, name):
        """Whom to send messages about a place built for name (an explorer has no name of its own)."""
        return name if re.fullmatch(r"[A-Za-z0-9_]{1,16}", name) else f"@e[tag={EXPLORER},limit=1]"

    def go(self, who, query):
        """Find the place, build its cell if no one has been there yet, and take who there."""
        if not query.strip():
            self.say(who, f"Type {self.GO} and a place: {self.GO} Eiffel Tower, or {self.GO} {self.COORDS}")
            return
        try:
            lat, lon, full = resolve(query)
            x, z = earthgrid.to_mc(lat, lon)
        except ValueError as exc:
            self.say(who, f"Could not go to {query}: {exc}")
            self.status(f"{who}: {query}: {exc}")
            return
        cell = earthgrid.cell_of(x, z)
        cid = earthgrid.cell_id(cell)
        name = full.split(",")[0].strip() or query
        if cid not in load_state(self.folder)["cells"]:
            try:
                self.build(cell, lat, lon, who, name)
            except ValueError as exc:
                self.say(who, f"Could not build {name}: {exc}")
                self.status(f"{who}: could not build {name}: {exc}")
                return
        spot = spot_in(self.folder, cid, x, z)
        if spot is None:
            self.say(who, f"No room to stand near {name}.")
            return
        sx, sy, sz = spot
        self.teleport(who, sx, sy, sz)
        self.say(who, f"Welcome to {full}")
        self.status(f"{who} went to {full} ({lat:.5f}, {lon:.5f}): {sx} {sy} {sz} in {cid}")

    def where(self, who, arg=None):
        m = self.server.run(f"data get entity {who} Pos", r"entity data: \[(-?[\d.E-]+)d, (-?[\d.E-]+)d, (-?[\d.E-]+)d\]")
        if not m:
            return
        x, _, z = (float(v) for v in m.groups())
        try:
            lat, lon = earthgrid.from_mc(x, z)
        except Exception:
            return
        self.say(who, f"You are at {lat:.5f}, {lon:.5f} (UTM zone {int(math.floor(x / earthgrid.ZONE_WIDTH)) + 31})")

    # -------------------------------------------------------------------------------------------- the loop
    def worker(self):
        while True:
            kind, who, arg = self.jobs.get()
            try:
                if kind == "go":
                    self.go(who, arg)
                elif kind == "grow":
                    self.grow(who, *arg)
                elif kind == "where":
                    self.where(who, arg)
                else:
                    self.server.send(f"execute as {who} run function go:help")
            except Exception as exc:                                   # one bad request never stops the server
                self.status(f"{who}: {arg}: {type(exc).__name__}: {exc}")
                self.say(who, "Something went wrong; try again." if kind != "grow" else
                    "The map next to you could not be built this time.")
            try:
                self.release()                                         # also after a place that failed half way
                if who.startswith("@e[tag=place2mc_"):                 # their job is done: the tag goes
                    tag = who[len("@e[tag="):].split(",")[0]
                    self.server.send(f"tag @e[tag={tag}] remove {tag}")
            except Exception:
                pass

    def lobby(self):
        """The first time: a platform at the world's spawn, where newcomers arrive."""
        state = load_state(self.folder)
        if state.get("lobby"):
            return
        s = self.server
        s.run("forceload add 0 0", r"(?i)marked|force ?load")
        time.sleep(1)
        s.run("fill -8 63 -8 8 63 8 minecraft:smooth_stone", r"(?i)filled|no blocks|successfully")
        s.run("fill -8 64 -8 8 64 8 minecraft:air", r"(?i)filled|no blocks|successfully|could not")
        s.run("setworldspawn 0 64 0", r"(?i)spawn")
        s.run("forceload remove 0 0", r"(?i)unmarked|force ?load")
        with self.lock:
            state = load_state(self.folder)
            state["lobby"] = True
            save_state(self.folder, state)

    def run(self):
        if hasattr(signal, "SIGUSR1"):           # kill -USR1 <pid>: what every thread is doing, in this window
            faulthandler.register(signal.SIGUSR1, all_threads=True)
        s = self.server
        if not self.started():
            print("\n".join(l for l in s.log[-40:] if l))
            sys.exit("The Minecraft server did not start.")
        self.lobby()
        threading.Thread(target=self.worker, daemon=True).start()
        threading.Thread(target=self.console, daemon=True).start()
        threading.Thread(target=self.watch, daemon=True).start()
        self.status(self.ready_text())
        i = 0
        while True:
            with s.cond:
                while i >= len(s.log):
                    s.cond.wait(1)
                line = s.log[i]
                i += 1
            if line is None:
                break
            if time.time() < self.quiet_until and (COORD.search(line) or re.search(r"time is \d+", line)):
                continue                                       # where everyone is, asked every few seconds
            if self.heard(line):
                continue
            out(line)
            m = CHAT.search(line) or SAID.search(line)
            if m:
                who, kind, arg = m.group(1), m.group(2), m.group(3).strip()
                if m.re is SAID:
                    if who == "Server":                               # said by the console itself: no one to take
                        continue
                    self.n += 1
                    tag = f"place2mc_{self.session}_{self.n}"         # whoever ran go:to, tagged place2mc_new
                    s.send(f"tag @e[tag=place2mc_new] add {tag}")
                    s.send(f"tag @e[tag={tag}] remove place2mc_new")
                    who = f"@e[tag={tag},limit=1]"
                self.jobs.put((kind, who, arg))
                if self.jobs.qsize() > 1:
                    self.say(who, f"Coming up: {self.jobs.qsize() - 1} place(s) before yours.")
                continue
            j = JOINED.search(line)
            if j:
                self.say(j.group(1), "Welcome to place2mc Earth. Type !go and any place on Earth, e.g. !go Eiffel Tower")

    def started(self):
        return self.server.wait_for(r"Done \(", 900)

    def ready_text(self):
        return "ready: join from Minecraft Java and type !go and any place in chat"

    def heard(self, line):
        """For other servers: a line they handle themselves (True: not shown). Java's chat is read in run()."""
        return False

    def console(self):
        """What is typed in this window goes to the server, as in its own console."""
        for line in sys.stdin:
            if line.strip():
                self.server.send(line.rstrip("\n"))


def main():
    for stream in (sys.stdout, sys.stderr):              # a place's name in any script never stops the server, even
        if hasattr(stream, "reconfigure"):               # when this window's output goes to a file or a pipe on
            stream.reconfigure(errors="replace")         # Windows (written in the system's code page there)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    a = sub.add_parser("setup", help="download the server and make the Earth world")
    a.add_argument("folder")
    a.add_argument("--version", default="latest", help="Minecraft version (default: the newest release; 1.21.4 or newer)")
    a.add_argument("--accept-eula", action="store_true", help=f"you accept the Minecraft EULA ({EULA})")
    a.add_argument("--offline", action="store_true", help="online-mode=false (no Minecraft or Xbox accounts checked, "
                                                          "and on Bedrock no allow list): for test servers only")
    a.add_argument("--memory", help=f"memory for the server, e.g. 6G (default {MEMORY}; a busy server with many "
                                    "players wants more)")
    a.add_argument("--edition", choices=("java", "bedrock"), default="java",
                   help="java (default): Mojang's Java server; bedrock: Bedrock Dedicated Server, for Bedrock players")
    r = sub.add_parser("run", help="start the server")
    r.add_argument("folder")
    args = ap.parse_args()
    if args.what == "setup":
        if args.edition == "bedrock":
            import earth_bedrock
            earth_bedrock.setup(args.folder, args.accept_eula, args.offline)
        else:
            setup(args.folder, args.version, args.accept_eula, args.offline, args.memory)
    else:
        if load_state(args.folder).get("edition") == "bedrock":
            import earth_bedrock
            earth = earth_bedrock.BedrockEarth(args.folder)
        else:
            earth = Earth(args.folder)
        try:
            earth.run()
        except KeyboardInterrupt:
            pass
        finally:
            earth.server.stop()


if __name__ == "__main__":
    main()
