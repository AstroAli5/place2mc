"""place2mc Earth on Mojang's Bedrock Dedicated Server: the same Earth as earth.py's Java server (UTM grid, 800 x 800
block cells, the map growing ahead of everyone, the water joined between places), for Bedrock players on any device.

A Bedrock server cannot load structure files while it runs, so the place2mc Earth pack (bedrock_earth/) does the
building: its script registers /place2mc:go, /place2mc:where and /place2mc:help, writes what players ask for to the
server's console, and fills in the parts of a place that this program sends it as /scriptevent messages (boxes of
blocks in Bedrock's own names, from place2mc.py --bedrock-jobs). See bedrock_earth/scripts/main.js.

    python earth.py setup FOLDER --edition bedrock     download the server (you accept the Minecraft EULA) and the pack
    python earth.py run FOLDER                         start it; join from Minecraft Bedrock at this computer's address
"""
import base64
import json
import re
import shutil
import time
from pathlib import Path

import earth
import earthgrid
import mcserver

HERE = Path(__file__).resolve().parent
PACK_DIR = HERE / "bedrock_earth"
PACK_UUID = json.loads((PACK_DIR / "manifest.json").read_text(encoding="utf-8"))["header"]["uuid"]
SAID = re.compile(r"place2mc (ask|where|placed|failed|joined|pong|block|moved|ready) (.*)$")
PIECE = 1800                    # characters of a part's JSON in one /scriptevent message (at most 2048 are allowed)
AHEAD = 3                       # parts in the game at once: the next ones load and arrive while one is being filled
PROPERTIES = {"server-name": "place2mc Earth", "gamemode": "creative", "difficulty": "peaceful", "allow-cheats": "true",
              "level-name": earth.WORLD, "level-type": "FLAT", "content-log-console-output-enabled": "true",
              "player-idle-timeout": "0", "default-player-permission-level": "member"}


def encode(text):
    """Text as base64url of its UTF-8, without padding: only letters, digits, - and _, which a /scriptevent message
    takes as they are (it reads [, @ and others as command syntax)."""
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def pieces(text, limit=PIECE):
    """text in pieces of at most limit bytes of UTF-8, never cut next to a space (the game trims a message's ends)."""
    out, start = [], 0
    while start < len(text):
        end, size = start, 0
        while end < len(text) and size + len(text[end].encode("utf-8")) <= limit:
            size += len(text[end].encode("utf-8"))
            end += 1
        while end < len(text) and end > start + 1 and (text[end - 1].isspace() or text[end].isspace()):
            end -= 1
        out.append(text[start:end])
        start = end
    return out


def setup(folder, accept):
    """Download Bedrock Dedicated Server into folder, set it up for place2mc Earth and add the Earth pack."""
    folder = Path(folder)
    if not accept:
        answer = input(f"Bedrock Dedicated Server comes with the Minecraft EULA ({earth.EULA}) and Privacy Policy "
                       "(https://go.microsoft.com/fwlink/?LinkId=521839). Do you accept them? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            raise SystemExit("Not set up: the server can only be used if you accept them.")
    if (folder / "bedrock_server").exists() or (folder / "bedrock_server.exe").exists():
        version = (folder / "version.txt").read_text().strip() if (folder / "version.txt").exists() else "?"
        print(f"Bedrock Dedicated Server {version} is already here")
    else:
        print("Downloading Bedrock Dedicated Server from minecraft.net ...")
        version = mcserver.fetch_bedrock(folder)
        print(f"Bedrock Dedicated Server {version}")
    props = folder / "server.properties"
    lines = props.read_text(encoding="utf-8").splitlines() if props.exists() else []
    seen = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in PROPERTIES:
            lines[i] = f"{key}={PROPERTIES[key]}"
            seen.add(key)
    lines += [f"{k}={v}" for k, v in PROPERTIES.items() if k not in seen]
    props.write_text("\n".join(lines) + "\n", encoding="utf-8")
    pack = folder / "behavior_packs" / "place2mc_earth"
    shutil.rmtree(pack, ignore_errors=True)
    shutil.copytree(PACK_DIR, pack)
    world = folder / "worlds" / earth.WORLD
    world.mkdir(parents=True, exist_ok=True)
    version_of = json.loads((PACK_DIR / "manifest.json").read_text(encoding="utf-8"))["header"]["version"]
    (world / "world_behavior_packs.json").write_text(json.dumps([{"pack_id": PACK_UUID, "version": version_of}]))
    state = earth.load_state(folder)
    state.update({"edition": "bedrock", "version": version})
    earth.save_state(folder, state)
    print(f"Ready. Start it with: python earth.py run \"{folder}\", then join from Minecraft Bedrock "
          "(Play > Servers > Add Server, this computer's address, port 19132) and type /place2mc:go and a place")


class BedrockEarth(earth.Earth):
    GO = "/place2mc:go"

    def __init__(self, folder):
        self.folder = Path(folder)
        self.target = None
        name = "bedrock_server.exe" if (self.folder / "bedrock_server.exe").exists() else "bedrock_server"
        # the full path: Windows looks for a program in the folder Python runs in, not the one it is started in
        exe = str((self.folder / name).resolve())
        self.server = mcserver.Server(None, self.folder, cmd=[exe], env={"LD_LIBRARY_PATH": "."})
        self._common()
        self.where_at, self.where_time = {}, 0.0

    # ------------------------------------------------------------------- the Bedrock ways of doing things
    def say(self, who, text):
        if who.startswith("p:"):
            self.server.send(f"scriptevent place2mc:say {who} {encode(text)}")

    def teleport(self, who, x, y, z):
        self.server.run(f"scriptevent place2mc:tp {who} {x} {y} {z}", r"place2mc moved ", 30)

    def build_args(self):
        return ["--bedrock-jobs"]

    def release(self):
        pass                                            # the script keeps nothing once a part is in

    def addressee(self, name):
        return name                                     # p:<player> or e:<entity id>, as the script said

    def place(self, cid, work, meta, ox, oz, who, name):
        """Each part to the pack's script, as its JSON in pieces; the script fills it in and checks it. Up to AHEAD
        parts are in the game at once, each with a ticking area of its own, so the next part's ground loads and its
        text arrives while one is being filled."""
        s, tiles = self.server, meta["tiles"]
        t0, sending, load, fill, boxes, ways = time.time(), 0.0, 0, 0, 0, set()
        out = []                                        # parts sent and not yet placed: (index, job, log position, area)

        def send(i):
            nonlocal sending
            t = time.time()
            tl = tiles[i]
            x0, y0, z0 = ox + tl["x"], meta["y_min"], oz + tl["z"]
            area = f"place2mc_p{i % AHEAD}"
            said = s.run(f"tickingarea add {x0} {y0} {z0} {x0 + tl['w'] - 1} {y0 + tl['h'] - 1} {z0 + tl['d'] - 1} "
                         f"{area}", r"(?i)ticking|area", 60)
            if said is not None and re.search(r"(?i)maximum|too many|limit", said.string):
                raise ValueError(f"the world has no room for another ticking area ({said.string[-120:]}); "
                                 "remove some with /tickingarea remove")
            text = (work / "bedrock" / f"{tl['name']}.json").read_text(encoding="utf-8")
            job = f"{cid}.{tl['name']}"
            at = len(s.log)
            s.send(f"scriptevent place2mc:job {job} {x0} {y0} {z0}")
            for piece in pieces(encode(text)):
                s.send(f"scriptevent place2mc:data d{piece}")
            s.send(f"scriptevent place2mc:run {job}")
            out.append((i, job, at, area))
            sending += time.time() - t

        def done():
            nonlocal load, fill, boxes
            i, job, at, area = out.pop(0)
            m = s.wait_for(r'place2mc (placed|failed) (\{"id":"' + re.escape(job) + r'".*\})$', 600, at)
            s.run(f"tickingarea remove {area}", r"(?i)ticking|area|removed", 60)
            report = json.loads(m.group(2)) if m else {}
            if m is None or m.group(1) == "failed" or report.get("ok") != report.get("of") or report.get("unknown"):
                said = [l for l in s.log[at:] if l and re.search(r"(?i)error|unknown|syntax|too long", l)]
                raise ValueError(f"the game did not place part {tiles[i]['name']}: "
                                 + (report.get("error") or report.get("miss") or
                                    (f"unknown blocks {report['unknown']}" if report.get("unknown") else "") or
                                    (said[0][-200:] if said else "no answer")))
            # how long it took, as far as the script could tell (never a reason for a part to fail)
            load += report.get("load") or 0
            fill += report.get("fill") or 0
            boxes += report.get("boxes") or 0
            ways.add(str(report.get("how") or "?")[:120])
            return i

        try:
            ahead = 0
            while ahead < len(tiles) or out:
                while ahead < len(tiles) and len(out) < AHEAD:
                    send(ahead)
                    ahead += 1
                i = done()
                if (i + 1) % 10 == 0 and i + 1 < len(tiles):
                    self.say(who, f"Building {name}: {100 * (i + 1) // len(tiles)}%")
        finally:
            for _, _, _, area in out:                   # after a failure: the parts still out lose their areas
                s.run(f"tickingarea remove {area}", r"(?i)ticking|area|removed", 60)
        self.status(f"placed {cid}: {len(tiles)} parts, {boxes} boxes, by {' and '.join(sorted(ways))}, in "
                    f"{time.time() - t0:.0f} s (sending the parts "
                    f"{sending:.0f} s; in the game, waiting for the ground to load {load / 20:.0f} s and filling "
                    f"{fill / 20:.0f} s, game time)")

    def fill_water(self, x1, z1, x2, z2, top):
        s = self.server
        s.run(f"tickingarea add {x1} -64 {z1} {x2} {top} {z2} place2mc_join", r"(?i)ticking|area", 60)
        at = len(s.log)
        s.send(f"scriptevent place2mc:join {x1} -64 {z1} {x2} {top} {z2} {x1}_{z1}")
        m = s.wait_for(r'place2mc joined (\{"id":"' + re.escape(f"{x1}_{z1}") + r'".*\})$', 120, at)
        s.run("tickingarea remove place2mc_join", r"(?i)ticking|area|removed", 60)
        if m is None:
            return None
        answer = json.loads(m.group(1))
        return None if answer.get("error") else int(answer.get("filled", 0))

    def positions(self):
        if time.time() - self.where_time > 3 * earth.WATCH_SECONDS:
            return None                                 # nothing heard lately: no one is about
        return dict(self.where_at)

    def where(self, who, arg=None):
        x, z = arg if arg else (None, None)
        if x is None:
            return
        lat, lon = earthgrid.from_mc(x, z)
        self.say(who, f"You are at {lat:.5f}, {lon:.5f} (UTM zone {earthgrid.zone_at(x)})")

    def lobby(self):
        pass                                            # newcomers arrive on the flat world's ground at 0, 0

    # ------------------------------------------------------------------- the loop
    def started(self):
        return self.server.wait_for(r"Server started\.", 900)

    def ready_text(self):
        return "ready: join from Minecraft Bedrock and type /place2mc:go and any place"

    def heard(self, line):
        """A line from the server: the script asking for something, or saying where everyone is."""
        m = SAID.search(line)
        if not m:
            return False
        kind, data = m.group(1), m.group(2)
        try:
            data = json.loads(data)
        except ValueError:
            return False
        if kind == "where":
            self.where_at = {who: (x, z) for who, x, _, z in data}
            self.where_time = time.time()
            return True                                 # every few seconds: not shown
        if kind == "ask":
            who = data.get("who", "c")
            if data.get("kind") == "go":
                self.jobs.put(("go", who, data.get("q", "").strip()))
            elif data.get("kind") == "where":
                self.jobs.put(("where", who, (data.get("x"), data.get("z"))))
            if self.jobs.qsize() > 1:
                self.say(who, f"Coming up: {self.jobs.qsize() - 1} place(s) before yours.")
        return False
