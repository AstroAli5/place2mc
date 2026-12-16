"""place2mc worlds in the real game: Mojang's own Minecraft Java server opens each world and runs its /function go.

Checks, per world: the server starts with the world and no data pack errors; the go pack is on; for every place a
test armour stand runs /function go:<place> and the game itself reports it where the function says (position and
facing), standing on something solid; /function go:start brings it back. Run by .github/workflows/game.yml for the
oldest version the worlds are for (1.21.4) and the newest release.

    python tests/game_server.py fetch VERSION DIR        the official server for VERSION ("latest": the newest release)
                                                         into DIR/server.jar, checked against Mojang's SHA-1; prints
                                                         java=<major> and version=<id> (for $GITHUB_OUTPUT)
    python tests/game_server.py check DIR WORLD... --accept-eula
                                                         run the server once per world folder

The server only runs with --accept-eula, which writes eula=true: the repository owner accepted the Minecraft EULA
(https://aka.ms/MinecraftEULA) for this test server. Nothing from the game is kept in the repository."""
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
TAG = "gotest"
STAND = f"@e[type=minecraft:armor_stand,tag={TAG},limit=1]"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "place2mc-game-test"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch(version, out):
    manifest = json.loads(get(MANIFEST))
    vid = manifest["latest"]["release"] if version == "latest" else version
    entry = next(v for v in manifest["versions"] if v["id"] == vid)
    meta = json.loads(get(entry["url"]))
    server = meta["downloads"]["server"]
    jar = get(server["url"])
    if hashlib.sha1(jar).hexdigest() != server["sha1"]:
        sys.exit(f"server.jar for {vid}: SHA-1 does not match Mojang's")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "server.jar").write_bytes(jar)
    (out / "version.txt").write_text(vid)
    print(f"java={meta.get('javaVersion', {}).get('majorVersion', 21)}")
    print(f"version={vid}")


class Server:
    """The server as a child process: lines from its console go to a queue; commands go to its input."""

    def __init__(self, jar, run_dir):
        self.lines, self.log = queue.Queue(), []
        cmd = os.environ.get("PLACE2MC_SERVER_CMD", "").split() or ["java", "-Xmx3G", "-jar", str(jar), "nogui"]
        self.proc = subprocess.Popen(cmd, cwd=run_dir, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                                     encoding="utf-8", errors="replace")
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            line = line.rstrip("\n")
            self.log.append(line)
            self.lines.put(line)
        self.lines.put(None)

    def wait_for(self, pattern, timeout):
        """The first console line matching pattern (a regex), or None after timeout seconds or if the server stops."""
        end = time.time() + timeout
        while time.time() < end:
            try:
                line = self.lines.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                break
            if line is None:
                return None
            m = re.search(pattern, line)
            if m:
                return m
        return None

    def run(self, command, pattern, timeout=30):
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()
        return self.wait_for(pattern, timeout)

    def stop(self):
        try:
            self.proc.stdin.write("stop\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=120)
        except Exception:
            self.proc.kill()


def expected(world):
    """From the world's own go pack: name -> (x, y, z, yaw or None) of its tp line."""
    out = {}
    for f in sorted((Path(world) / "datapacks" / "place2mc_go" / "data" / "go" / "function").glob("*.mcfunction")):
        tp = [l.split() for l in f.read_text(encoding="utf-8").splitlines() if l.startswith("tp @s ")]
        if f.stem != "list" and len(tp) == 1:
            v = tp[0][2:]
            out[f.stem] = (float(v[0]), float(v[1]), float(v[2]), float(v[3]) if len(v) > 3 else None)
    return out


def check(dir_, world, fails):
    dir_, world = Path(dir_), Path(world)
    vid = (dir_ / "version.txt").read_text().strip()
    run_dir = dir_ / ("run-" + re.sub(r"[^A-Za-z0-9]+", "-", world.name))
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True)
    shutil.copytree(world, run_dir / "world")
    (run_dir / "eula.txt").write_text("# accepted by the repository owner for this test server\neula=true\n")
    (run_dir / "server.properties").write_text("level-name=world\nonline-mode=false\nspawn-protection=0\nmax-players=1\n"
                                               "view-distance=4\nsimulation-distance=4\nsync-chunk-writes=false\n")
    want = expected(world)

    def ok(cond, what):
        print(("  ok    " if cond else "  FAIL  ") + f"[{vid}, {world.name}] {what}", flush=True)
        if not cond:
            fails.append(f"[{vid}, {world.name}] {what}")

    server = Server((dir_ / "server.jar").resolve(), run_dir)
    try:
        done = server.wait_for(r"Done \(", 600)
        ok(done is not None, "the server starts with the world")
        if done is None:
            print("\n".join(server.log[-60:]))
            return
        errors = [l.split("]: ", 1)[-1][:160] for l in server.log if re.search(r"/ERROR\]", l)]
        ok(not errors, "the game reads the world with no errors at all" + (": " + " | ".join(errors[:3]) if errors else ""))
        trouble = [l.split("]: ", 1)[-1][:160] for l in server.log
                   if re.search(r"/WARN\]", l) and re.search(r"(?i)place2mc|go:|function", l)]
        warned = [l for l in server.log if re.search(r"/(ERROR|WARN)\]", l)]
        if warned:                                  # for the record: everything the server warned about
            print("  (server warnings: " + " | ".join(w.split("]: ", 1)[-1][:120] for w in warned[:8]) + ")")
        ok(not trouble, "no warnings about the go pack or its functions" + (": " + " | ".join(trouble[:4]) if trouble else ""))
        m = server.run("datapack list enabled", r"data pack(?:\(s\)|s)? enabled: (.*)")
        ok(bool(m) and "file/place2mc_go" in m.group(1), f"the go pack is on: {m.group(1) if m else 'no answer'}")

        sx, sy, sz, _ = want["start"]
        home = (int(sx // 1), int(sz // 1))
        server.run(f"forceload add {home[0]} {home[1]}", r"(?i)force ?load|forceloaded|already")
        time.sleep(0.5)                              # let the chunk load before anything goes into it
        m = server.run(f'summon minecraft:armor_stand {sx} {sy} {sz} {{Tags:["{TAG}"],NoGravity:1b,Invulnerable:1b}}',
                       r"Summoned new")
        ok(m is not None, "a test armour stand is in the world")
        if m is None:
            return
        wrong, prev = [], home
        chunk = lambda p: (p[0] // 16, p[1] // 16)
        for name, (x, y, z, yaw) in want.items():
            if name == "start":
                continue
            here = (int(x // 1), int(z // 1))
            server.run(f"forceload add {here[0]} {here[1]}", r"(?i)force ?load|forceloaded|already")
            time.sleep(0.3)                          # the chunk loads before the stand arrives
            server.proc.stdin.write(f"execute as {STAND} run function go:{name}\n")
            pos = server.run(f"data get entity {STAND} Pos",
                             r"entity data: \[(-?[\d.E-]+)d, (-?[\d.E-]+)d, (-?[\d.E-]+)d\]")
            rot = server.run(f"data get entity {STAND} Rotation", r"entity data: \[(-?[\d.E-]+)f, (-?[\d.E-]+)f\]")
            below = server.run(f"execute if block {int(x // 1)} {int(y) - 1} {int(z // 1)} #minecraft:replaceable",
                               r"Test (passed|failed)")
            got = tuple(float(v) for v in pos.groups()) if pos else None
            turn = float(rot.group(1)) if rot else None
            if got != (x, y, z):
                wrong.append(f"{name}: at {got}, function says {(x, y, z)}")
            elif turn is None or (turn - yaw) % 360 not in (0.0,):
                wrong.append(f"{name}: facing {turn}, function says {yaw}")
            elif not below or below.group(1) != "failed":
                wrong.append(f"{name}: nothing solid underfoot ({below.group(0) if below else 'no answer'})")
            if chunk(prev) not in (chunk(here), chunk(home)):     # the stand has left prev's chunk: free it
                server.run(f"forceload remove {prev[0]} {prev[1]}", r"(?i)force ?load|no longer|not marked|unmarked")
            prev = here                              # the stand's chunk stays loaded until it has left
        ok(not wrong, f"every place: the game puts you where /function go says, facing its way, on solid ground "
                      f"({len(want) - 1} places)" + ("; " + " | ".join(wrong[:5]) if wrong else ""))
        server.proc.stdin.write(f"execute as {STAND} run function go:start\n")
        pos = server.run(f"data get entity {STAND} Pos", r"entity data: \[(-?[\d.E-]+)d, (-?[\d.E-]+)d, (-?[\d.E-]+)d\]")
        ok(pos is not None and tuple(float(v) for v in pos.groups()) == (sx, sy, sz), "/function go:start brings you back")
        errors = [l for l in server.log if re.search(r"Unknown function|Unknown or incomplete command|Incorrect argument", l)]
        ok(not errors, "the game knew every function and command" + (": " + " | ".join(errors[:4]) if errors else ""))
    finally:
        server.stop()


def main():
    if sys.argv[1] == "fetch":
        fetch(sys.argv[2], sys.argv[3])
        return
    if "--accept-eula" not in sys.argv:
        sys.exit("The server only runs with --accept-eula (the repository owner's acceptance of the Minecraft EULA).")
    worlds = [w for w in sys.argv[3:] if not w.startswith("--") and (Path(w) / "level.dat").is_file()]
    fails = []
    if not worlds:
        sys.exit("no worlds to open")
    for w in worlds:
        check(sys.argv[2], w, fails)
    print(f"\n{len(fails)} failed" if fails else f"\nall game checks pass ({len(worlds)} world(s))")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
