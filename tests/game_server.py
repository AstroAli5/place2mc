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
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mcserver  # noqa: E402

TAG = "gotest"
STAND = f"@e[type=minecraft:armor_stand,tag={TAG},limit=1]"


def fetch(version, out):
    vid, java = mcserver.fetch(version, out)
    print(f"java={java}")
    print(f"version={vid}")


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

    server = mcserver.Server((dir_ / "server.jar").resolve(), run_dir)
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
            for _ in range(40):                      # the chunk loads before the stand arrives (a busy server is slow)
                loaded = server.run(f"execute if loaded {here[0]} {int(y)} {here[1]}", r"Test (passed|failed)", 10)
                if loaded and loaded.group(1) == "passed":
                    break
                time.sleep(0.25)
            server.send(f"execute as {STAND} run function go:{name}")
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
        server.send(f"execute as {STAND} run function go:start")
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
