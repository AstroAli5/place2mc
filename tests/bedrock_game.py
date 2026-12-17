"""place2mc Earth on the real Bedrock server: earth.py runs Mojang's Bedrock Dedicated Server with the Earth pack,
places are asked for, and the game says what is there.

Checks: the server starts with the pack's script (its commands registered, its "ready" heard); asking for Monaco
(/scriptevent place2mc:go, as the pack's /place2mc:go does for a player) builds that cell while the server runs,
every part checked by the script; blocks sampled from the parts' own files are in the world (the game's answer, not
the script's); someone exploring near the east edge, where the sea meets it, gets the place east of it built by
itself, and every wall in the sea between the two turns to water; after a restart Monaco is still there; a place by
name from the live map (with --live) is built too.

    python tests/bedrock_game.py FOLDER OSM_FILE [--live "Tahrir Square, Cairo"]
    FOLDER: made by `earth.py setup FOLDER --edition bedrock --accept-eula`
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


def block_at(x, y, z):
    """What the game has at x y z: ticking area round it, then the script's answer (Block.typeId)."""
    ask(f"tickingarea add {x} {y} {z} {x} {y} {z} place2mc_probe", r"(?i)ticking|area")
    time.sleep(0.5)
    m = None
    for _ in range(20):
        m = ask(f"scriptevent place2mc:probe {x} {y} {z}", r'place2mc block (\{.*\})', 15)
        if m and json.loads(m.group(1)).get("type") is not None:
            break
        time.sleep(0.5)
    ask("tickingarea remove place2mc_probe", r"(?i)ticking|area|removed")
    return json.loads(m.group(1)).get("type") if m else None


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


try:
    ready = start(f"--osm-file {osm} --flat --no-overture")
    check(ready is not None, "the Bedrock server starts with the place2mc Earth pack")
    if ready is None:
        raise SystemExit(1)
    check(wait(r"place2mc ready \{\}", 30, 0) is not None,
          "the pack's script runs (its commands /place2mc:go, :where and :help registered)")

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
              f"says" + (f"; not: {wrong[:3]}" if wrong else ""))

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
