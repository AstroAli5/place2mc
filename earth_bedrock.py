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
import zlib
from pathlib import Path

import numpy as np

import earth
import earthgrid
import mcserver

HERE = Path(__file__).resolve().parent
PACK_DIR = HERE / "bedrock_earth"
PACK_UUID = json.loads((PACK_DIR / "manifest.json").read_text(encoding="utf-8"))["header"]["uuid"]
SAID = re.compile(r"place2mc (ask|where|placed|failed|joined|pong|block|moved|ready) (.*)$")
PIECE = 1900                    # characters of a part in one /scriptevent message (at most 2048 are allowed)
AHEAD = 3                       # parts sent ahead: the next ones arrive while one is being filled
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"   # the digits of the boxes in a job file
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


def payload(job):
    """A part (a job file's JSON, as place2mc.py --bedrock-jobs writes it) as the pack's script takes it: zlib of its
    description (size, palette, signs, checks) as JSON, a newline, and every block's palette index + 1 (0: leave the
    world's block) column by column, x then z then y going up, in one byte each, or two (little-endian) for a palette
    of 255 blocks or more. A part's blocks repeat a lot, so this is many times smaller than its boxes as text, and
    the server takes about one console command a tick."""
    w, h, d = job["size"]
    digits = np.zeros(256, np.uint16)
    digits[np.frombuffer(B64.encode("ascii"), np.uint8)] = np.arange(64)
    raw = digits[np.frombuffer(job["boxes"].encode("ascii"), np.uint8)].reshape(-1, 7, 2)
    boxes = raw[:, :, 0] * 64 + raw[:, :, 1]
    wide = len(job["palette"]) >= 255
    volume = np.zeros((w, d, h), np.uint16 if wide else np.uint8)
    for x, y, z, dx, dy, dz, b in boxes.tolist():
        volume[x:x + dx + 1, z:z + dz + 1, y:y + dy + 1] = b + 1
    head = {"size": [w, h, d], "palette": job["palette"], "signs": job["signs"], "checks": job["checks"],
            "bytes": 2 if wide else 1}
    blocks = volume.astype("<u2").tobytes() if wide else volume.tobytes()
    return zlib.compress(json.dumps(head, ensure_ascii=False).encode("utf-8") + b"\n" + blocks, 9)


def part_messages(part_id, x, y, z, job):
    """The console commands that send a part to the pack's script: the first says which part, where, its size and
    in how many pieces; the rest carry the pieces. Each piece is base64url after a "d" (only letters, digits, - and _,
    which a /scriptevent message takes as they are)."""
    text = base64.urlsafe_b64encode(payload(job)).decode("ascii").rstrip("=")
    chunks = [text[i:i + PIECE] for i in range(0, len(text), PIECE)] or [""]
    w, _, d = job["size"]
    return ([f"scriptevent place2mc:part {part_id} {x} {y} {z} {w} {d} {len(chunks)} d{chunks[0]}"]
            + [f"scriptevent place2mc:data d{c}" for c in chunks[1:]])


def allow_list(folder):
    """Whether only players on the server's allow list can join (allow-list=true in server.properties)."""
    props = Path(folder) / "server.properties"
    for line in props.read_text(encoding="utf-8").splitlines() if props.exists() else []:
        key, _, value = line.partition("=")
        if key.strip() in ("allow-list", "white-list"):
            return value.strip().lower() == "true"
    return False


ALLOW = ("Only players on the server's allow list can join: once it runs, type allowlist add and their gamertag in "
         "its window (or set allow-list=false in server.properties to let anyone who can reach it in)")


def setup(folder, accept, offline=False):
    """Download Bedrock Dedicated Server into folder, set it up for place2mc Earth and add the Earth pack.
    offline: online-mode=false, so players are not signed in with Xbox, and with it allow-list=false (the server
    will not keep an allow list of names no one checks): for test servers no one else can reach."""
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
    want = {**PROPERTIES, **({"online-mode": "false", "allow-list": "false"} if offline else {})}
    lines = props.read_text(encoding="utf-8").splitlines() if props.exists() else []
    seen = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in want:
            lines[i] = f"{key}={want[key]}"
            seen.add(key)
    lines += [f"{k}={v}" for k, v in want.items() if k not in seen]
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
    if allow_list(folder):
        print(ALLOW)


class BedrockEarth(earth.Earth):
    GO = "/place2mc:go"
    COORDS = '"48.8584, 2.2945" (or /place2mc:goto 48.8584 2.2945)'   # Bedrock's commands read numbers as numbers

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
        """Each part to the pack's script (part_messages); the script keeps its ground loaded, puts it in and checks
        it. Up to AHEAD parts are sent ahead, so the next part arrives while one is being filled."""
        s, tiles = self.server, meta["tiles"]
        t0, messages, load, fill, blocks, ways = time.time(), 0, 0, 0, 0, set()
        out = []                                        # parts sent and not yet placed: (index, id, log position)

        def send(i):
            nonlocal messages
            tl = tiles[i]
            job = json.loads((work / "bedrock" / f"{tl['name']}.json").read_text(encoding="utf-8"))
            part = f"{cid}.{tl['name']}"
            at = len(s.log)
            lines = part_messages(part, ox + tl["x"], meta["y_min"], oz + tl["z"], job)
            for line in lines:
                s.send(line)
            out.append((i, part, at))
            messages += len(lines)

        def done():
            nonlocal load, fill, blocks
            i, part, at = out.pop(0)
            m = s.wait_for(r'place2mc (placed|failed) (\{"id":"' + re.escape(part) + r'".*\})$', 600, at)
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
            blocks += report.get("blocks") or 0
            ways.add(str(report.get("how") or "?")[:120])
            return i

        ahead = 0
        while ahead < len(tiles) or out:
            while ahead < len(tiles) and len(out) < AHEAD:
                send(ahead)
                ahead += 1
            i = done()
            if (i + 1) % 10 == 0 and i + 1 < len(tiles):
                self.say(who, f"Building {name}: {100 * (i + 1) // len(tiles)}%")
        self.status(f"placed {cid}: {len(tiles)} parts, {blocks} blocks, by {' and '.join(sorted(ways))}, in "
                    f"{time.time() - t0:.0f} s ({messages} messages; in the game, waiting for the ground to load "
                    f"{load / 20:.0f} s and filling {fill / 20:.0f} s, game time)")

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
        return ("ready: join from Minecraft Bedrock and type /place2mc:go and any place"
                + (f". {ALLOW}" if allow_list(self.folder) else ""))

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
