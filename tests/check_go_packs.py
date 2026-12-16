"""/go in the real game (gopack.py): a Java data pack and a Bedrock behaviour pack inside each world, with one
function a named place, so `/function go:old_main` (Java) or `/function go/old_main` (Bedrock) takes you where the
walk-through's /go does.

Checks: compass bearings become Minecraft yaw (0 south, 90 west, 180 north, -90 east); every place gets a short,
unique, valid function name (English map names for names in other scripts); a Monaco build (both editions) has the
packs where each game reads them (Java: datapacks/, enabled in level.dat; Bedrock: behavior_packs/ and
world_behavior_packs.json); every Java command parses in the game's own command trees (1.21.4 to 26.1, from
minecraft-data); every place lands you in open air on solid ground in the world as written; Bedrock goes to the
same spots.

    python tests/check_go_packs.py OSM_FILE MCDATA_DIR
    (MCDATA_DIR: tests/get_mcdata.py OUT 1.20.5 1.21.4 1.21.5 1.21.6 26.1, for commands and collision shapes)"""
import json
import re
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import gopack  # noqa: E402

osm, mcdata = sys.argv[1], Path(sys.argv[2])
TREES = {"1.21.4": "1.20.5", "1.21.5": "1.21.5", "1.21.8": "1.21.6", "26.1": "26.1"}   # version: minecraft-data dir
fails = []


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)


# ------------------------------------------------------------------ the parts, on their own
for bearing, yaw, way in ((0, -180, "north"), (90, -90, "east"), (180, 0, "south"), (270, 90, "west"), (359, 179, "just west of north")):
    check(gopack.mc_yaw(bearing) == yaw, f"facing {way} (bearing {bearing}) is Minecraft yaw {yaw}")

go = [("Old Main", "building", 10, 70, 20, 90), ("Old  Main!", "building", 11, 70, 21, 0),
      ("Café de Paris", "building", 12, 70, 22, 0), ("ميدان التحرير", "area", 13, 70, 23, 0),
      ("شارع طلعت حرب", "street", 14, 70, 24, 0), ("List", "area", 15, 70, 25, 0),
      ("A very long name that goes on and on past any sensible length", "street", 16, 70, 26, 0)]
got = gopack.places(go, size=100, y_min=-64, aliases={"ميدان التحرير": "Tahrir Square"})
names = [p["fn"] for p in got]
check(names == ["old_main", "old_main_2", "cafe_de_paris", "tahrir_square", "place_1", "list_2",
                "a_very_long_name_that_goes_on_and_on"], f"function names {names}")
check(all(re.fullmatch(r"[a-z0-9_]{1,40}", n) for n in names), "names use only a-z, 0-9 and _ (both editions), 40 at most")
check(gopack.aliases_from([{"tags": {"name": "ميدان التحرير", "name:en": "Tahrir Square"}},
                            {"tags": {"name": "Old Main", "name:en": "Old Main Hall"}},
                            {"tags": {"name": "شارع", "int_name": "Shari"}}, {"tags": {"name": "X"}}])
      == {"ميدان التحرير": "Tahrir Square", "شارع": "Shari"},
      "English names come from the map (name:en, then int_name), only for names with no Latin letters")
first = got[0]
check((first["x"], first["y"], first["z"], first["yaw"]) == (10 - 50 + 0.5, 70 - 64, 20 - 50 + 0.5, -90),
      f"a place is in Minecraft coordinates, the middle of its block: {first}")


# ------------------------------------------------------------------ Java commands against the game's command trees
def accepts(tree, line):
    """Whether a command line parses in a minecraft-data command tree (the parts of the grammar /go uses)."""
    root = tree["root"]["children"]
    by_name = {c["name"]: c for c in root}
    toks = line.split(" ")

    def number(t):
        return re.fullmatch(r"[~^]?-?(\d+(\.\d+)?|\.\d+)?", t) is not None and t not in ("",)

    def match(node, i):
        if node["type"] == "literal":
            return [i + 1] if i < len(toks) and toks[i] == node["name"] else []
        p = node["parser"]["parser"] if isinstance(node.get("parser"), dict) else node.get("parser")
        rest = " ".join(toks[i:])
        if p == "minecraft:entity":
            return [i + 1] if i < len(toks) and re.fullmatch(r"@[spaenr](\[[^ ]*\])?|[A-Za-z0-9_]{1,16}", toks[i]) else []
        if p == "minecraft:vec3":
            return [i + 3] if i + 3 <= len(toks) and all(number(t) for t in toks[i:i + 3]) else []
        if p == "minecraft:rotation":
            return [i + 2] if i + 2 <= len(toks) and all(number(t) for t in toks[i:i + 2]) else []
        if p == "minecraft:component":
            try:
                value = json.loads(rest)
            except ValueError:
                return []
            return [len(toks)] if isinstance(value, (str, dict, list)) else []
        if p == "minecraft:function":
            return [i + 1] if i < len(toks) and re.fullmatch(r"#?[a-z0-9_.-]+:[a-z0-9_./-]+", toks[i]) else []
        return []

    def walk(children, i):
        for child in children:
            for j in match(child, i):
                if j == len(toks) and child.get("executable"):
                    return True
                nxt = child.get("children", [])
                if child.get("redirects"):
                    nxt = by_name[child["redirects"][0]].get("children", [])
                if j < len(toks) and walk(nxt, j):
                    return True
        return False

    return walk(root, 0)


trees = {v: json.loads((mcdata / "pc" / d / "commands.json").read_text()) for v, d in TREES.items()}
for v, tree in trees.items():
    check(accepts(tree, "tp @s 12.5 -61 -3.5 -90 0"), f"{v}: the validator accepts a known good tp")
    check(not accepts(tree, "tp @s 12.5 -61 -90 0 0 0"), f"{v}: the validator refuses a broken tp")


# ------------------------------------------------------------------ a real build, both editions
def blocks_open(mcdata_dir):
    shapes = json.loads((mcdata_dir / "pc" / "1.21.4" / "blockCollisionShapes.json").read_text())["blocks"]
    def empty(name):
        s = shapes.get(name.split(":")[-1])
        return s == 0 or (isinstance(s, list) and all(v == 0 for v in s))
    def solid(name):
        s = shapes.get(name.split(":")[-1])
        return s not in (None, 0) and not (isinstance(s, list) and all(v == 0 for v in s))
    return empty, solid


with tempfile.TemporaryDirectory(prefix="place2mc-go-") as tmp:
    saves = Path(tmp)
    run = subprocess.run([sys.executable, str(HERE / "place2mc.py"), "--osm-file", osm, "--center=43.7384,7.4246",
                          "--radius", "250", "--flat", "--no-overture", "--edition", "both", "--saves", str(saves),
                          "--new-world", "Go Test"], text=True, capture_output=True)
    world = saves / "Go Test"
    check(run.returncode == 0, "Monaco builds in both editions" + ("" if run.returncode == 0 else run.stderr[-800:]))
    pack = world / "datapacks" / "place2mc_go"
    meta = json.loads((pack / "pack.mcmeta").read_text()) if (pack / "pack.mcmeta").is_file() else {}
    m = meta.get("pack", {})
    check(m.get("pack_format") == 61 and m.get("supported_formats") == [61, 999] and m.get("min_format") == 61
          and m.get("max_format") == 999, f"pack.mcmeta reads in 1.21.4 (61) and every newer version: {m}")
    functions = {p.stem: p.read_text(encoding="utf-8") for p in (pack / "data" / "go" / "function").glob("*.mcfunction")}
    places_java = {k: v for k, v in functions.items() if k not in ("list", "start")}
    check(len(places_java) >= 20 and "list" in functions and "start" in functions,
          f"a function for every named place ({len(places_java)}), plus go:list and go:start")
    level = __import__("gzip").open(world / "level.dat").read()
    check(b"file/place2mc_go" in level and b"vanilla" in level, "level.dat turns the pack on (file/place2mc_go)")

    lines = [(name, line) for name, text in functions.items() for line in text.splitlines()
             if line.strip() and not line.startswith("#")]
    check(all(not line.startswith("/") for _, line in lines), "no command starts with / (functions do not take it)")
    for v, tree in trees.items():
        bad = [f"{n}: {line}" for n, line in lines if not accepts(tree, line)]
        check(not bad, f"Java {v}: all {len(lines)} commands parse in the game's command tree" + (f"; not: {bad[:3]}" if bad else ""))

    import load_world
    bnames, vol, (x0, y0, z0) = load_world.load(world)
    empty, solid = blocks_open(mcdata)
    spots, bad = {}, []
    for name, text in places_java.items():
        tp = [l for l in text.splitlines() if l.startswith("tp @s ")]
        if len(tp) != 1:
            bad.append(f"{name}: {len(tp)} tp lines")
            continue
        x, y, z, yaw, pitch = (float(v) for v in tp[0].split()[2:7])
        spots[name] = (x, y, z, yaw)
        bx, by, bz = int(x // 1) - x0, int(y) - y0, int(z // 1) - z0
        feet, head, below = (bnames[vol[by + d, bz, bx]][0] for d in (0, 1, -1))
        if not (empty(feet) and empty(head) and solid(below)):
            bad.append(f"{name}: feet {feet}, head {head}, below {below}")
        if not (-180 <= yaw < 180 and pitch == 0 and x % 1 == 0.5 and z % 1 == 0.5):
            bad.append(f"{name}: rotation {yaw} {pitch} or not centred {x} {z}")
    check(not bad, f"every place lands in open air on solid ground, centred, facing a valid way ({len(spots)})"
          + (f"; not: {bad[:4]}" if bad else ""))

    mcworld = world / "Go Test.mcworld"
    z = zipfile.ZipFile(mcworld)
    zn = set(z.namelist())
    man = json.loads(z.read("behavior_packs/place2mc_go/manifest.json"))
    hdr, mods = man["header"], man["modules"]
    check(man["format_version"] == 2 and uuid.UUID(hdr["uuid"]) and hdr["version"] == [1, 0, 0]
          and hdr["min_engine_version"] == [1, 21, 120] and len(mods) == 1 and mods[0]["type"] == "data"
          and uuid.UUID(mods[0]["uuid"]) and mods[0]["uuid"] != hdr["uuid"], f"Bedrock behaviour pack manifest: {hdr}")
    wbp = json.loads(z.read("world_behavior_packs.json"))
    check(wbp == [{"pack_id": hdr["uuid"], "version": [1, 0, 0]}], f"world_behavior_packs.json applies it: {wbp}")
    bfun = {Path(n).stem: z.read(n).decode("utf-8") for n in zn
            if n.startswith("behavior_packs/place2mc_go/functions/go/") and n.endswith(".mcfunction")}
    check(set(bfun) == set(functions), f"Bedrock has the same {len(bfun)} functions as Java")
    bad = []
    for name, text in bfun.items():
        for line in text.splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            if line.startswith("tp @s "):
                if not re.fullmatch(r"tp @s -?\d+(\.\d+)? -?\d+ -?\d+(\.\d+)?( -?\d+(\.\d+)? 0)?", line):
                    bad.append(f"{name}: {line}")
                elif name in spots and tuple(float(v) for v in line.split()[2:6]) != spots[name]:
                    bad.append(f"{name}: Bedrock {line} but Java {spots[name]}")
            elif line.startswith("tellraw @s "):
                try:
                    raw = json.loads(line[len("tellraw @s "):])
                    assert isinstance(raw["rawtext"], list) and all(isinstance(r["text"], str) for r in raw["rawtext"])
                except Exception:
                    bad.append(f"{name}: {line}")
            else:
                bad.append(f"{name}: {line}")
    check(not bad, "every Bedrock command is a tp to the Java spot or a tellraw with rawtext" + (f"; not: {bad[:3]}" if bad else ""))

print(f"\n{len(fails)} failed" if fails else "\nall /go pack checks pass")
sys.exit(1 if fails else 0)
