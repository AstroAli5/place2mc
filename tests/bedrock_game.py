"""place2mc Earth on the real Bedrock server: earth.py runs Mojang's Bedrock Dedicated Server with the Earth pack,
places are asked for, and the game says what is there.

Checks: the server starts with the pack's script (its commands registered, its "ready" heard); asking for Monaco
(/scriptevent place2mc:go, as the pack's /place2mc:go does for a player) builds that cell while the server runs,
every part checked by the script; blocks sampled from the parts' own files are in the world (the game's answer, not
the script's); someone exploring near the east edge, where the sea meets it, gets the place east of it built by
itself, and every wall in the sea between the two turns to water; a player joins over Bedrock's own network protocol
(tests/bedrock_player, over NetherNet), types /place2mc:help, /place2mc:go and /place2mc:where and gets their answers, and near the
north edge gets the place north built for them; after a restart Monaco is still there; a place by name from the
live map (with --live) is built too.

    python tests/bedrock_game.py FOLDER OSM_FILE [--live "Tahrir Square, Cairo"]
    FOLDER: made by `earth.py setup FOLDER --edition bedrock --accept-eula --offline` (players without Xbox sign-in)
    the player is built first: in tests/bedrock_player, `go mod tidy` and `go build -o bedrock_player .` (Go 1.25+)
    PLACE2MC_SERVER_CMD: a stand-in server, for trying this without the game"""
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import earthgrid  # noqa: E402
import place2mc  # noqa: E402

B64 = place2mc.B64
folder, osm = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
live = sys.argv[sys.argv.index("--live") + 1] if "--live" in sys.argv else None
fails, log, cond = [], [], threading.Condition()
proc = reading = None


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)
        print("    the console's last lines:")
        for line in [l for l in log[-60:] if l]:
            print("    | " + line[-220:])


def start(extra):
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
    reading.join(timeout=30)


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
    send(f"scriptevent place2mc:go {query}")
    return wait(r"place2mc: (?:c went to (.+) \((-?[\d.]+), (-?[\d.]+)\): (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) in (\S+)|(.+(?:could not|\w+Error: ).+))",
                timeout, at), at


probe_said = ""                               # what the server said to the last probe that got no block


def block_at(x, y, z):
    """What the game has at x y z: ticking area round it, then the script's answer (Block.typeId)."""
    global probe_said
    said = ask(f"tickingarea add {x} {y} {z} {x} {y} {z} place2mc_probe", r"(?i)ticking|area")
    m, t = None, time.time()
    while time.time() - t < 60:                 # a busy server (Windows, after a place went in) can take a while
        m = ask(f"scriptevent place2mc:probe {x} {y} {z}", r'place2mc block (\{.*\})', 15)
        if m and json.loads(m.group(1)).get("type") is not None:
            break
        time.sleep(1)
    ask("tickingarea remove place2mc_probe", r"(?i)ticking|area|removed")
    found = json.loads(m.group(1)).get("type") if m else None
    if found is None:
        probe_said = (said.string[-160:] if said else "no answer to tickingarea add") + f", {time.time() - t:.0f} s"
    return found


def samples(cid, k=24):
    """k blocks from the cell's own part files: (x, y, z, Bedrock name), in world coordinates."""
    meta = json.loads((folder / "cells" / cid / "place.json").read_text(encoding="utf-8"))
    ox, oz = json.loads((folder / "earth.json").read_text(encoding="utf-8"))["cells"][cid]["origin"]
    rng, out = random.Random(1), []
    for tl in rng.sample(meta["tiles"], min(k, len(meta["tiles"]))):
        job = json.loads((folder / "cells" / cid / "bedrock" / f"{tl['name']}.json").read_text(encoding="utf-8"))
        text = job["boxes"]
        i = rng.randrange(len(text) // 14) * 14
        v = [B64.index(text[i + 2 * j]) * 64 + B64.index(text[i + 2 * j + 1]) for j in range(7)]
        name = job["palette"][v[6]][0]
        if any(w in name for w in ("water", "sand", "gravel", "powder", "kelp", "seagrass", "grass", "leaves", "sign")):
            continue                                   # blocks the game may change once they are in
        out.append((ox + tl["x"] + v[0], meta["y_min"] + v[1], oz + tl["z"] + v[2], name))
    return out


def walls(cid, column):
    """Barrier blocks in one column of x (0 or 799) of a cell, from its part files."""
    meta = json.loads((folder / "cells" / cid / "place.json").read_text(encoding="utf-8"))
    n = 0
    for tl in meta["tiles"]:
        if not tl["x"] <= column < tl["x"] + tl["w"]:
            continue
        job = json.loads((folder / "cells" / cid / "bedrock" / f"{tl['name']}.json").read_text(encoding="utf-8"))
        barrier = {i for i, p in enumerate(job["palette"]) if p[0] == "minecraft:barrier"}
        text = job["boxes"]
        for i in range(0, len(text), 14):
            v = [B64.index(text[i + 2 * j]) * 64 + B64.index(text[i + 2 * j + 1]) for j in range(7)]
            if v[6] in barrier and v[0] <= column - tl["x"] <= v[0] + v[3]:
                n += (v[4] + 1) * (v[5] + 1)
    return n


PLAYER = HERE / "tests" / "bedrock_player" / ("bedrock_player.exe" if os.name == "nt" else "bedrock_player")


class Player:
    """A player joined over NetherNet, Bedrock's network protocol since 1.26 (tests/bedrock_player, built with Go),
    as the game on a phone, console or PC joins: what it types, and what the server sends it."""

    def __init__(self, name, port, host="127.0.0.1"):
        self.name, self.events, self.cond = name, [], threading.Condition()
        self.proc = subprocess.Popen([str(PLAYER), host, str(port), name], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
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

    def type(self, command):
        at = len(self.events)
        self.proc.stdin.write(f"command {command}\n")
        self.proc.stdin.flush()
        return at

    def heard(self, start=0):
        """Everything the player was told, as text."""
        out = []
        for event in self.events[start:]:
            if event["e"] == "text":
                out.append(str(event.get("message") or "") + " " + " ".join(event.get("parameters") or []))
            elif event["e"] == "output":
                out += [m["id"] + " " + " ".join(m.get("parameters") or []) for m in event["messages"]]
        return " | ".join(out)

    def quit(self):
        try:
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


def sockets(port):
    """The UDP sockets on this computer at the server's ports, as the system lists them (for when a player can't join)."""
    cmd = ["netstat", "-ano", "-p", "UDP"] if os.name == "nt" else ["ss", "-ulpn"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL).stdout
    except Exception as exc:
        return f"({cmd[0]}: {exc})"
    return "; ".join(" ".join(l.split()) for l in out.splitlines() if f":{port}" in l or f":{port + 1}" in l)


def join(name, port):
    """A player joined from the first address that lets them in: 127.0.0.1, then localhost, then ::1."""
    tried = []
    for host in ("127.0.0.1", "localhost", "::1"):
        player = Player(name, port, host)
        came = player.wait(lambda e: e["e"] == "spawn", 45)
        if came:
            return player, host, tried
        gone = player.wait(lambda e: e["e"] == "gone", 0.1)
        said = " ".join(e.get("line", "") for e in player.events if e["e"] == "said")
        tried.append(f"{host}: {gone['reason'] if gone else 'no answer'} ({said[-160:]})")
        player.quit()
    return None, None, tried


def port_of(folder):
    for line in (folder / "server.properties").read_text(encoding="utf-8").splitlines():
        if line.startswith("server-port="):
            return int(line.split("=", 1)[1])
    return 19132


try:
    ready = start(f"--osm-file {osm} --flat --no-overture")
    check(ready is not None, "the Bedrock server starts with the place2mc Earth pack")
    if ready is None:
        raise SystemExit(1)
    check(wait(r"place2mc ready \{\}", 30, 0) is not None,
          "the pack's script runs (its commands /place2mc:go, :where and :help registered)")
    if os.environ.get("PLACE2MC_SERVER_CMD") is None and not PLAYER.exists():
        check(False, f"the test player is built ({PLAYER})")
    elif os.environ.get("PLACE2MC_SERVER_CMD") is None:
        first, host, tried = join("Visitor" + str(random.randrange(100, 999)), port_of(folder))
        network = [l for l in log if l and re.search(r"(?i)accepting|ipv[46]|listen|raknet|nethernet|signal", l)]
        check(first is not None, f"a player can come into the lobby over the network (from {host})" if first else
              "a player can come into the lobby over the network: " + "; ".join(tried)
              + f". The server said: {' | '.join(network)[-400:]}. Listening: {sockets(port_of(folder))}")
        if first:
            first.quit()

    t = time.time()
    m, at = go("43.7384,7.4246", 1200)
    built = wait(r"place2mc: built (\S+) \(.*\): (\d+) parts in (\d+) s", 1, at)
    placed = wait(r"place2mc: placed \S+: (.*)$", 1, at)
    ok = m is not None and m.group(1) is not None and built is not None
    check(ok, f"/place2mc:go 43.7384,7.4246 builds Monaco's cell in the running game ({time.time() - t:.0f} s"
              + (f", {built.group(2)} parts, every one checked by the script)" if built else ")")
              + ("" if ok else f": {m.group(8) if m else 'no answer'}")
              + (f"; placed: {placed.group(1)}" if placed else ""))
    if ok:
        cid = m.group(7)
        ox, oz = earthgrid.cell_origin(earthgrid.cell_of(float(m.group(4)), float(m.group(6))))
        found = [(x, y, z, want, block_at(x, y, z)) for x, y, z, want in samples(cid)]
        wrong = [f for f in found if f[3] != f[4]]
        check(len(found) >= 10 and not wrong, f"{len(found)} blocks from the parts' files are in the world, as the game "
              f"says" + (f"; not: {wrong[:3]}" if wrong else "")
              + (f" (the last block not read: {probe_said})" if any(f[4] is None for f in found) else ""))

        # someone exploring near the east edge, where the sea meets it: the place east is built by itself
        east = earthgrid.cell_id((ox // earthgrid.CELL + 1, oz // earthgrid.CELL))
        spot = (ox + earthgrid.CELL - 20, oz + 400)
        at = len(log)
        ask(f"tickingarea add {spot[0]} 0 {spot[1]} {spot[0]} 0 {spot[1]} place2mc_explorer", r"(?i)ticking|area")
        time.sleep(2)
        ask(f"summon minecraft:armor_stand {spot[0]} 0 {spot[1]}", r"(?i)spawned|summon|object")
        ask(f"tag @e[type=minecraft:armor_stand,x={spot[0]},y=0,z={spot[1]},r=40] add place2mc_explorer", r"(?i)tag")
        t = time.time()
        grown = wait(rf"place2mc: built {east} ", 1200, at)
        took = time.time() - t
        joined = wait(r"place2mc: joined \S+ and \S+ \((?:east|west)\): (\d+) blocks", 300, at)
        missed = wait(r"place2mc: could not join", 1, at)
        ask("kill @e[type=minecraft:armor_stand]", r"(?i)killed|no targets|found")
        ask("tickingarea remove place2mc_explorer", r"(?i)ticking|area|removed")
        expected = walls(cid, earthgrid.CELL - 1) + walls(east, 0) if grown else 0
        check(grown is not None and joined is not None and missed is None
              and (os.environ.get("PLACE2MC_SERVER_CMD") or int(joined.group(1)) == expected > 0),
              f"near the east edge of Monaco's place the map grows by itself: {east} built ({took:.0f} s), joined "
              f"to it" + (f": {joined.group(1)} blocks of wall in the sea between them now water, of {expected} in "
                          f"their files" if joined else "")
              + (f"; placed: {placed.group(1)}" if (placed := wait(rf"place2mc: placed {east}: (.*)$", 1, at)) else ""))

        # a player, joined over the network as a phone or console joins: the commands, going, and the map growing
        if os.environ.get("PLACE2MC_SERVER_CMD") is None and PLAYER.exists():
            name = "Explorer" + str(random.randrange(100, 999))
            if re.search(r"(?m)^allow-list=true", (folder / "server.properties").read_text(encoding="utf-8")):
                ask(f"allowlist add {name}", r"(?i)allow|list|added")
            player, host, tried = join(name, port_of(folder))
            try:
                came = player is not None
                check(came, f"a player joins over NetherNet, Bedrock's network protocol, as a phone or console does ({name} "
                      f"from {host}, no Xbox sign-in on this test server)" + ("" if came else ": " + "; ".join(tried)))
                if came:
                    at = player.type("/place2mc:help")
                    helped = player.wait(lambda e: "place2mc Earth" in player.heard(at), 30, at)
                    check(helped is not None, f"/place2mc:help, typed by the player, answers it: "
                          f"{player.heard(at)[:160]!r}")

                    # Bedrock's commands read a number as a number: a latitude and longitude has /place2mc:goto
                    at, lat = player.type("/place2mc:goto 43.7384 7.4246"), len(log)
                    went = wait(rf"place2mc: p:{name} went to .*: (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) in (\S+)", 120,
                                lat)
                    moved = player.wait(lambda e: e["e"] == "moved" and went is not None
                                        and abs(e["x"] - float(went.group(1))) < 2
                                        and abs(e["z"] - float(went.group(3))) < 2, 30, at)
                    told = player.wait(lambda e: "Welcome to" in player.heard(at), 10, at)
                    check(went is not None and moved is not None and told is not None,
                          f"/place2mc:goto 43.7384 7.4246, typed by the player: Monaco is already built, so they are moved "
                          f"there at once" + (f" ({moved['x']:.1f} {moved['y']:.1f} {moved['z']:.1f})" if moved else
                                               "") + f", and told: {player.heard(at)[-160:]!r}")

                    at = player.type("/place2mc:where")
                    where = player.wait(lambda e: re.search(r"You are at 43\.7\d+, 7\.4\d+", player.heard(at)), 30, at)
                    check(where is not None, f"/place2mc:where tells them where they are on Earth: "
                          f"{player.heard(at)[-120:]!r}")

                    # with /place2mc:go, in quotes
                    at, lat = player.type('/place2mc:go "43.7384, 7.4246"'), len(log)
                    again = wait(rf"place2mc: p:{name} went to ", 60, lat)
                    check(again is not None, f'/place2mc:go "43.7384, 7.4246" (in quotes) takes them there too: '
                          f"{player.heard(at)[-120:]!r}")

                    # walking north to the edge of Monaco's place: the place north of it is built for them (the
                    # spot /place2mc:go took them to is near its south edge, so the place south may be built first)
                    north = earthgrid.cell_id((ox // earthgrid.CELL, oz // earthgrid.CELL - 1))
                    at, lat = len(player.events), len(log)
                    ask(f'tp "{name}" {ox + 400} 40 {oz + 30}', r"(?i)teleport|tp|moved|no target")
                    t = time.time()
                    built = wait(rf"place2mc: built {north} ", 1200, lat)
                    took = time.time() - t
                    told = player.wait(lambda e: "The map north of you is ready" in player.heard(at), 30, at)
                    check(built is not None and told is not None,
                          f"near the north edge of Monaco's place the map grows for the player: {north} built "
                          f"({took:.0f} s), and they were told: {player.heard(at)[-160:]!r}")
            finally:
                if player is not None:
                    player.quit()

        stop()
        ready = start("")
        check(ready is not None, "the server starts again, now with the live map")
        x, y, z, want = samples(cid)[0]
        got = block_at(x, y, z)
        check(got == want, f"after the restart Monaco is still built ({want} at {x} {y} {z}: {got})")
        if live:
            t = time.time()
            m, at = go(live, 1200)
            okl = m is not None and m.group(1) is not None
            network = m is not None and not okl and re.search(r"(?i)download|took over|map for this place", m.group(0))
            if network:
                print(f"::warning::{live}: the live map could not be fetched this time: {m.group(0)[-200:]}")
            else:
                check(okl, f"/place2mc:go {live} by name, from the live map: "
                      + (f"{m.group(1)} at {m.group(4)} {m.group(5)} {m.group(6)}" if okl else
                         (m.group(0)[-300:] if m else "no answer")) + f" ({time.time() - t:.0f} s)")
finally:
    if proc is not None and proc.poll() is None:
        stop()

print(f"\n{len(fails)} failed" if fails else "\nall Bedrock Earth game checks pass")
sys.exit(1 if fails else 0)
