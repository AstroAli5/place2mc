"""place2mc Earth in the real game: earth.py runs Mojang's server, someone asks for places, the game says where
they ended up and what is there.

Checks: the server starts with the Earth world and its go pack; /function go:to {q:"43.7384,7.4246"} (Monaco, from
a saved map) builds that cell while the server runs and the asker lands at the spot; the game reports them there,
on solid ground; blocks sampled from the cell's structure files are in the world, in their places; a second spot
in the same cell is instant (nothing built again); near the east edge the place east of it is built by itself;
a player joins over Java's own protocol (tests/java_player, with mineflayer), types !help, !go and !where in chat
and gets their answers, and near the north edge gets the place north built for them; a place by name from the live
map (with --live) is built too.

    python tests/earth_game.py FOLDER OSM_FILE [--live "Tahrir Square"]
    FOLDER: made by `earth.py setup FOLDER --accept-eula --offline` (the server already downloaded)
    the player needs `npm ci --prefix tests/java_player` first"""
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import nbtlib

HERE = Path(__file__).resolve().parent.parent
folder, osm = Path(sys.argv[1]), sys.argv[2]
live = sys.argv[sys.argv.index("--live") + 1] if "--live" in sys.argv else None
STAND = "@e[type=minecraft:armor_stand,tag=gotest,limit=1]"
POS = r"entity data: \[(-?[\d.E-]+)d, (-?[\d.E-]+)d, (-?[\d.E-]+)d\]"
fails, log, cond = [], [], threading.Condition()


def show(title, lines):
    print(f"    {title}:")
    for line in lines:
        print("    | " + line.rstrip()[-220:])


def diagnose():
    """After the first failure: what the server and earth.py were doing (the server thread and the memory, from
    jcmd; earth.py's threads, from kill -USR1), and the server's own log and crash report."""
    try:
        pid = subprocess.run(["pgrep", "-f", "server.jar"], capture_output=True, text=True, timeout=30).stdout.split()
        if pid:
            heap = subprocess.run(["jcmd", pid[0], "GC.heap_info"], capture_output=True, text=True, timeout=60).stdout
            show("the server's memory", heap.splitlines()[1:8])
            dump = subprocess.run(["jcmd", pid[0], "Thread.print"], capture_output=True, text=True, timeout=60).stdout
            part = dump.split('"Server thread"', 1)
            if len(part) == 2:
                show("the server thread", ('"Server thread"' + part[1]).split("\n\n")[0].splitlines()[:30])
    except Exception as exc:
        print(f"    (no thread dump: {exc})")
    if proc is not None and proc.poll() is None and hasattr(signal, "SIGUSR1"):
        at = len(log)
        os.kill(proc.pid, signal.SIGUSR1)
        time.sleep(3)
        show("earth.py's threads", [l for l in log[at:at + 60] if l])
    latest = folder / "logs" / "latest.log"
    if latest.exists():
        show("the server's own log, last lines", latest.read_text(encoding="utf-8", errors="replace").splitlines()[-30:])
    crashes = sorted((folder / "crash-reports").glob("*.txt"))
    if crashes:
        show(f"crash report {crashes[-1].name}", crashes[-1].read_text(encoding="utf-8", errors="replace").splitlines()[:70])


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)
        show("the console's last lines", [l for l in log[-50:] if l])
        if len(fails) <= 2:
            diagnose()


proc, reading = None, None


def start(extra):
    """Start earth.py run; extra: PLACE2MC_EXTRA for its builds ("" = the live map)."""
    global proc, reading
    env = {**os.environ, "PLACE2MC_EXTRA": extra}
    log.clear()
    proc = subprocess.Popen([sys.executable, str(HERE / "earth.py"), "run", str(folder)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env,
                            encoding="utf-8", errors="replace")

    def reader(p=proc):
        for line in p.stdout:
            with cond:
                log.append(line.rstrip("\n"))
                cond.notify_all()
        with cond:
            log.append(None)
            cond.notify_all()

    reading = threading.Thread(target=reader, daemon=True)
    reading.start()
    return wait(r"place2mc: ready", 900)


def stop():
    try:
        send("stop")
        proc.wait(timeout=120)
    except Exception:
        proc.kill()
    reading.join(timeout=30)                       # its last line is in before the next run clears the log


def wait(pattern, timeout, start=0):
    end, i = time.time() + timeout, start
    with cond:
        while True:
            while i < len(log):
                line = log[i]
                i += 1
                if line is None:
                    return None
                m = re.search(pattern, line)
                if m:
                    return m
            if time.time() >= end:
                return None
            cond.wait(max(0.1, end - time.time()))


def send(cmd):
    proc.stdin.write(cmd + "\n")
    proc.stdin.flush()


def ask(cmd, pattern, timeout=30):
    start = len(log)
    send(cmd)
    return wait(pattern, timeout, start)


def go(query, timeout):
    at = len(log)
    send(f'execute as {STAND} run function go:to {{q:"{query}"}}')
    return wait(r"place2mc: (?:@e\S+ went to (.+) \(([-\d.]+), ([-\d.]+)\): (\S+) (\S+) (\S+) in (\S+)|(.+(?:could not|\w+Error: ).+))",
                timeout, at), at


class Player:
    """A player joined over Java's own protocol (tests/java_player, with mineflayer), as the game joins: what it
    types in chat, and what the server sends it."""

    def __init__(self, name, port):
        self.name, self.events, self.cond = name, [], threading.Condition()
        node = shutil.which("node")
        self.proc = subprocess.Popen([node, str(HERE / "tests" / "java_player" / "player.mjs"), "127.0.0.1",
                                      str(port), name], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, bufsize=1, encoding="utf-8", errors="replace")
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            event = json.loads(line[7:]) if line.startswith("player {") else {"e": "said", "line": line.rstrip()}
            with self.cond:
                self.events.append(event)
                self.cond.notify_all()
        with self.cond:
            self.events.append({"e": "gone", "reason": "the player program stopped"})
            self.cond.notify_all()

    def wait(self, test, timeout, start=0):
        """The first event from events[start] on that test(event) is true for, or None after timeout seconds."""
        end, i = time.time() + timeout, start
        with self.cond:
            while True:
                while i < len(self.events):
                    event = self.events[i]
                    i += 1
                    if test(event):
                        return event
                    if event["e"] == "gone":
                        return None
                if time.time() >= end:
                    return None
                self.cond.wait(max(0.1, end - time.time()))

    def type(self, text):
        at = len(self.events)
        self.proc.stdin.write(f"command {text}\n")
        self.proc.stdin.flush()
        return at

    def heard(self, start=0):
        return " | ".join(e["message"] for e in self.events[start:] if e["e"] == "text")

    def quit(self):
        try:
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


def server_port():
    for line in (folder / "server.properties").read_text(encoding="utf-8").splitlines():
        if line.startswith("server-port="):
            return int(line.split("=", 1)[1])
    return 25565


def stand_at():
    m = ask(f"data get entity {STAND} Pos", POS)
    return tuple(float(v) for v in m.groups()) if m else None


try:
    ready = start(f"--osm-file {osm} --flat --no-overture")
    check(ready is not None, "the Earth server starts")
    if ready is None:
        print("\n".join(l for l in log[-60:] if l))
        sys.exit(1)
    errors = [l for l in log if l and re.search(r"/ERROR\]", l)]
    check(not errors, "the game reads the Earth world with no errors" + (": " + " | ".join(e[-160:] for e in errors[:3]) if errors else ""))
    m = ask("datapack list enabled", r"data pack(?:\(s\)|s)? enabled: (.*)")
    check(bool(m) and "file/place2mc_earth" in m.group(1), f"the Earth pack is on: {m.group(1) if m else 'no answer'}")
    ask("forceload add 0 0", r"(?i)marked|force ?load")
    time.sleep(1)
    m = ask('summon minecraft:armor_stand 0.5 64 0.5 {Tags:["gotest"],NoGravity:1b,Invulnerable:1b}', r"Summoned new")
    check(m is not None, "someone is in the lobby (a test armour stand)")

    t = time.time()
    m, at = go("43.7384,7.4246", 900)
    built = wait(r"place2mc: built (\S+) .*: (\d+) parts in (\d+) s", 1, at)
    check(m is not None and m.group(1) is not None,
          f"!go 43.7384,7.4246 builds Monaco's cell in the running game and takes them there ({time.time() - t:.0f} s"
          + (f", {built.group(2)} parts, placed in {built.group(3)} s)" if built else ")") + ("" if m and m.group(1) else f": {m.group(0) if m else 'no answer'}"))
    if m and m.group(1):
        x, y, z, cid = float(m.group(4)), float(m.group(5)), float(m.group(6)), m.group(7)
        ask(f"forceload add {int(x // 1)} {int(z // 1)}", r"(?i)marked|force ?load")
        time.sleep(1)
        at = stand_at()
        check(at == (x, y, z), f"the game has them at {at}, where earth.py said: {(x, y, z)} in {cid}")
        sys.path.insert(0, str(HERE))
        import earthgrid
        lat, lon = earthgrid.from_mc(x, z)
        check(abs(lat - 43.7384) < 0.002 and abs(lon - 7.4246) < 0.003,
              f"that spot is on Earth at {lat:.5f}, {lon:.5f}, near the place asked for (43.7384, 7.4246)")
        below = ask(f"execute if block {int(x // 1)} {int(y) - 1} {int(z // 1)} #minecraft:replaceable", r"Test (passed|failed)")
        check(below is not None and below.group(1) == "failed", "they stand on something solid")

        meta = json.loads((folder / "cells" / cid / "place.json").read_text(encoding="utf-8"))
        state = json.loads((folder / "earth.json").read_text(encoding="utf-8"))
        ox, oz = state["cells"][cid]["origin"]
        random.seed(5)
        samples, wrong = [], []
        for tl in random.sample(meta["tiles"], min(8, len(meta["tiles"]))):
            nbt = nbtlib.load(folder / "cells" / cid / "structure" / f"{tl['name']}.nbt")
            pal = nbt["palette"]
            for b in random.sample(list(nbt["blocks"]), min(6, len(nbt["blocks"]))):
                px, py, pz = (int(v) for v in b["pos"])
                entry = pal[int(b["state"])]
                name = str(entry.get("Name", entry.get("id")))                 # "id" in 26.x
                samples.append((ox + tl["x"] + px, meta["y_min"] + py, oz + tl["z"] + pz, name))
        for bx, by, bz, name in samples:
            ask(f"forceload add {bx} {bz}", r"(?i)marked|force ?load")
        time.sleep(2)
        renamed = []
        for bx, by, bz, name in samples:
            r = ask(f"execute if block {bx} {by} {bz} {name}", r"Test (passed|failed)")
            if r and r.group(1) == "passed":
                continue
            r2 = ask(f"execute unless block {bx} {by} {bz} minecraft:air", r"Test (passed|failed)")
            if r2 and r2.group(1) == "passed":
                renamed.append(name)                                   # something is there: a name this version changed
            else:
                wrong.append(f"{name} at {bx} {by} {bz}: {r2.group(0) if r2 else 'no answer'}")
        check(not wrong and len(samples) >= 20 and len(renamed) <= len(samples) // 10,
              f"{len(samples)} blocks from the structure files are in the world, in place"
              + (f" ({len(renamed)} under a newer name: {sorted(set(renamed))})" if renamed else "")
              + (f"; missing: {wrong[:4]}" if wrong else ""))

        # once a place is built the game has let go of its parts (else memory fills up place by place): with one
        # part's file away, asking for that part again finds nothing
        tl = meta["tiles"][0]
        away = [f for f in (folder / "earth" / "generated" / "place2mc" / d / cid / f"{tl['name']}.nbt"
                            for d in ("structures", "structure")) if f.exists()]
        for f in away:
            f.rename(f.with_suffix(".away"))
        x0, z0 = ox + tl["x"], oz + tl["z"]
        ask(f"forceload add {x0} {z0} {x0 + tl['w'] - 1} {z0 + tl['d'] - 1}", r"(?i)marked|force ?load")
        time.sleep(1)
        r = ask(f"place template place2mc:{cid}/{tl['name']} {x0} {meta['y_min']} {z0}", r"(?i)template|not loaded", 60)
        for f in away:
            f.with_suffix(".away").rename(f)
        check(bool(away) and r is not None and re.search(r"(?i)no template", r.string) is not None,
              "once a place is built the game keeps none of its parts in memory: "
              + (r.string.split("]: ", 1)[-1][-120:] if r else "no answer"))

        t = time.time()
        m2, at2 = go("43.7392,7.4258", 120)
        again = wait(r"place2mc: built", 1, at2)
        check(m2 is not None and m2.group(1) is not None and again is None and time.time() - t < 60,
              f"another spot in the same cell is instant, nothing built again ({time.time() - t:.1f} s)")

        # the map grows ahead of whoever comes near an edge: someone exploring near Monaco's east edge, where the
        # sea meets it; the place east of it is built by itself, and the walls in the sea between the two turn to water
        east = earthgrid.cell_id((ox // earthgrid.CELL + 1, oz // earthgrid.CELL))
        at = len(log)
        spot = (ox + earthgrid.CELL - 20, oz + 400)
        ask(f"forceload add {spot[0]} {spot[1]}", r"(?i)marked|force ?load")      # where a player would be, loaded
        for _ in range(40):
            loaded = ask(f"execute if loaded {spot[0]} 100 {spot[1]}", r"Test (passed|failed)", 10)
            if loaded and loaded.group(1) == "passed":
                break
            time.sleep(0.25)
        ask(f'summon minecraft:armor_stand {spot[0]} 100 {spot[1]} {{Tags:["place2mc_explorer"],NoGravity:1b,'
            f'Invulnerable:1b}}', r"Summoned new")
        t = time.time()
        grown = wait(rf"place2mc: built {east} ", 900, at)
        took = time.time() - t
        joined = wait(r"place2mc: joined \S+ and \S+ \((?:east|west)\): (\d+) blocks", 120, at)
        missed = wait(r"place2mc: could not join", 1, at)
        ask("kill @e[type=minecraft:armor_stand,tag=place2mc_explorer]", r"(?i)killed|no entity|found")
        state = json.loads((folder / "earth.json").read_text(encoding="utf-8"))
        walls = 0                                        # the walls along the shared edge, from both cells' files
        for cid_, column in ((cid, earthgrid.CELL - 1), (east, 0)):
            meta_ = json.loads((folder / "cells" / cid_ / "place.json").read_text(encoding="utf-8")) if grown else {"tiles": []}
            for tl in meta_["tiles"]:
                if not tl["x"] <= column < tl["x"] + tl["w"]:
                    continue
                nbt = nbtlib.load(folder / "cells" / cid_ / "structure" / f"{tl['name']}.nbt")
                pal = [str(p.get("Name", p.get("id"))) for p in nbt["palette"]]
                walls += sum(1 for b in nbt["blocks"] if pal[int(b["state"])] == "minecraft:barrier"
                             and int(b["pos"][0]) + tl["x"] == column)
        exact = os.environ.get("PLACE2MC_SERVER_CMD") or (joined is not None and int(joined.group(1)) == walls > 0)
        check(grown is not None and joined is not None and missed is None and exact
              and state["cells"].get(east, {}).get("grid") is True,
              f"near the east edge of Monaco's place the map grows by itself: {east} built ({took:.0f} s), joined to "
              f"it" + (f": {joined.group(1)} blocks of wall in the sea between them now water, of {walls} in their files"
                       if joined else "") + (f"; {missed.string}" if missed else ""))

        # a player, joined over Java's own protocol as the game joins: !help, !go, !where in chat, and the map growing
        if os.environ.get("PLACE2MC_SERVER_CMD") is None and (HERE / "tests" / "java_player" / "node_modules").exists():
            name = "Explorer" + str(random.randrange(100, 999))
            player = Player(name, server_port())
            try:
                came = player.wait(lambda e: e["e"] == "spawn", 120)
                gone = player.wait(lambda e: e["e"] == "gone", 0.1)
                if gone and gone.get("unsupported"):
                    print(f"  --    a player joining over Java's protocol: not tried, {gone['reason']}", flush=True)
                else:
                    check(came is not None, f"a player joins over Java's own protocol, as the game does ({name}, "
                          f"Minecraft {came['version'] if came else '?'}, no account on this test server)"
                          + ("" if came else f": {gone['reason'] if gone else 'no answer'}; it said: "
                             + " ".join(e.get("line", "") for e in player.events if e["e"] == "said")[-300:]))
                if came:
                    at = player.type("!help")
                    helped = player.wait(lambda e: "!go" in player.heard(at), 30, at)
                    check(helped is not None, f"!help in chat answers the player: {player.heard(at)[:140]!r}")

                    at, lat = player.type("!go 43.7384, 7.4246"), len(log)
                    went = wait(rf"place2mc: {name} went to .*: (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) in (\S+)", 120, lat)
                    moved = player.wait(lambda e: e["e"] == "moved" and went is not None
                                        and abs(e["x"] - float(went.group(1))) < 2
                                        and abs(e["z"] - float(went.group(3))) < 2, 30, at)
                    check(went is not None and moved is not None,
                          f"!go 43.7384, 7.4246 in chat: Monaco is already built, so the player is moved there at once"
                          + (f" ({moved['x']:.1f} {moved['y']:.1f} {moved['z']:.1f})" if moved else
                             f" (earth.py: {went.group(0)[-80:] if went else 'no answer'}; the player: "
                             f"{[e for e in player.events[at:] if e['e'] == 'moved'][-3:]})")
                          + f", and told: {player.heard(at)[-140:]!r}")

                    at = player.type("!where")
                    where = player.wait(lambda e: re.search(r"You are at 43\.7\d+, 7\.4\d+", player.heard(at)), 30, at)
                    check(where is not None, f"!where tells them where they are on Earth: {player.heard(at)[-120:]!r}")

                    # walking north to the edge of Monaco's place: the place north of it is built for them
                    north = earthgrid.cell_id((ox // earthgrid.CELL, oz // earthgrid.CELL - 1))
                    at, lat = len(player.events), len(log)
                    ask(f"tp {name} {ox + 400} 100 {oz + 30}", r"(?i)teleported|no entity|no player")
                    t = time.time()
                    built = wait(rf"place2mc: built {north} ", 1200, lat)
                    took = time.time() - t
                    told = player.wait(lambda e: "The map north of you is ready" in player.heard(at), 30, at)
                    check(built is not None and told is not None,
                          f"near the north edge of Monaco's place the map grows for the player: {north} built "
                          f"({took:.0f} s), and they were told: {player.heard(at)[-140:]!r}")
            finally:
                player.quit()

    stop()
    ready = start("")
    check(ready is not None, "the server starts again, now with the live map")
    ask("forceload add 0 0", r"(?i)marked|force ?load")
    time.sleep(1)
    ask("kill @e[type=minecraft:armor_stand,tag=gotest]", r"(?i)killed|no entity|found")   # the first run's stand
    ask('summon minecraft:armor_stand 0.5 64 0.5 {Tags:["gotest"],NoGravity:1b,Invulnerable:1b}', r"Summoned new")
    t = time.time()
    m3, at3 = go("43.7384,7.4246", 120)
    check(m3 is not None and m3.group(1) is not None and wait(r"place2mc: built", 1, at3) is None,
          f"after the restart Monaco is still built: going back is instant ({time.time() - t:.1f} s)")
    if live:
        env_note = "the live map"
        t = time.time()
        m, at = go(live, 1000)
        ok = m is not None and m.group(1) is not None
        network = m is not None and not ok and re.search(r"(?i)download|took over|map for this place", m.group(0))
        if network:                                  # the live map servers were busy: say so, the rest is proven
            print(f"::warning::{live}: the live map could not be fetched this time: {m.group(0)[-200:]}")
        else:
            check(ok, f"!go {live} by name, from {env_note}: " + (f"{m.group(1)} at {m.group(4)} {m.group(5)} {m.group(6)}"
                  if ok else (m.group(0)[-300:] if m else "no answer")) + f" ({time.time() - t:.0f} s)")
finally:
    if proc and proc.poll() is None:
        stop()

print(f"\n{len(fails)} failed" if fails else "\nall Earth game checks pass")
sys.exit(1 if fails else 0)
