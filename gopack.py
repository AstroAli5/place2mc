"""/go in the real game, like WorldCraft's: a function for every named building, street and area of the place, in a
Java data pack and a Bedrock behaviour pack that live inside the worlds. In Java type `/function go:` and Tab through
the names (`/function go:old_main`); in Bedrock `/function go/old_main`. `go:list` (Bedrock `go/list`) shows them
all, `go:start` goes back to where the world starts. The spots are the walk-through's /go spots (place2mc.go_places):
four steps out of a building's main door facing it, or the free spot nearest the middle of a street or area.

Java: datapacks/place2mc_go (data/go/function/*.mcfunction: the folder is "function" since 1.21), pack format 61
(1.21.4) with supported_formats / min_format / max_format for every newer version, turned on in level.dat. Bedrock:
behavior_packs/place2mc_go (functions/go/*.mcfunction) and world_behavior_packs.json. Both worlds already allow
commands. Nothing here comes from Minecraft itself."""
import json
import re
import unicodedata
import uuid
from pathlib import Path

PACK = "place2mc_go"
RESERVED = {"list", "start"}
MAXLEN = 40
JAVA_FORMAT = 61                                  # data pack format of Java 1.21.4, the oldest version the worlds open in
PER_LINE = 20                                     # names a chat line in go:list


def mc_yaw(bearing):
    """Minecraft yaw (0 south, 90 west, -180 north, -90 east) for a compass bearing (0 north, 90 east)."""
    return int(round(bearing)) % 360 - 180


def slug(text):
    """A function name: lowercase a-z, 0-9 and _ (what both editions take), cut at a word break to 40 at most."""
    s = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    if len(s) > MAXLEN:
        cut = s[:MAXLEN + 1].rfind("_")
        s = (s[:cut] if cut > 0 else s[:MAXLEN]).strip("_")
    return s


def places(go, size, y_min, aliases=None):
    """The /go list (name, kind, x, feet layer, z, bearing; blocks from the north-west corner) with a unique function
    name each and Minecraft coordinates (the middle of the block). A name in another script uses its English name
    from the map (aliases), else place_1, place_2..."""
    out, taken, unnamed = [], set(RESERVED), 0
    for name, kind, x, y, z, bearing in go:
        base = slug((aliases or {}).get(name, "")) or slug(name)
        if not base:
            unnamed += 1
            base = f"place_{unnamed}"
        fn, k = base, 2
        while fn in taken:
            suffix = f"_{k}"
            fn = base[:MAXLEN - len(suffix)].rstrip("_") + suffix
            k += 1
        taken.add(fn)
        out.append({"fn": fn, "name": str(name), "kind": kind, "x": x - size // 2 + 0.5, "y": int(y) + y_min,
                    "z": z - size // 2 + 0.5, "yaw": mc_yaw(bearing)})
    return out


def aliases_from(elements):
    """English names for names in other scripts, from the map's own tags (name:en, then int_name)."""
    out = {}
    for e in elements:
        tags = e.get("tags") or {}
        name, en = tags.get("name"), tags.get("name:en") or tags.get("int_name")
        if name and en and name not in out and slug(en) and not slug(name):
            out[name] = en
    return out


def _num(v):
    return str(int(v)) if float(v).is_integer() else f"{float(v):.1f}"


def _text(s):
    """Text for a chat line: one line, no control characters."""
    return re.sub(r"\s+", " ", str(s)).strip()


def _tp(p):
    return f"tp @s {_num(p['x'])} {p['y']} {_num(p['z'])} {p['yaw']} 0"


def _listing(gp, world, cmd, hint):
    """The chat lines of go:list: a heading, then the names of each kind, 20 a line. cmd: "/function go:" (Java) or
    "/function go/" (Bedrock); hint: how that edition offers the names."""
    lines = [f"{world}: {len(gp)} places. Type {cmd} and a name ({hint}); {cmd}start goes back to the start."]
    for kind, label in (("building", "Buildings"), ("street", "Streets"), ("area", "Areas")):
        mine = [f"{p['fn']} ({_text(p['name'])})" if p["fn"] != slug(p["name"]) else p["fn"] for p in gp if p["kind"] == kind]
        for i in range(0, len(mine), PER_LINE):
            lines.append(f"{label}: " + ", ".join(mine[i:i + PER_LINE]))
    return lines


def _functions(gp, world, spawn, say, cmd, hint):
    """name -> function text, for both editions (say(text) writes a chat line in that edition's syntax)."""
    files = {}
    for p in gp:
        files[p["fn"]] = (f"# /go {_text(p['name'])} ({p['kind']}), place2mc\n" + _tp(p) + "\n"
                          + say(f"{_text(p['name'])}") + "\n")
    files["list"] = f"# every place in {_text(world)}, place2mc\n" + "\n".join(say(l) for l in _listing(gp, _text(world), cmd, hint)) + "\n"
    sx, sy, sz = spawn
    files["start"] = (f"# where {_text(world)} starts, place2mc\n" + f"tp @s {_num(sx + 0.5)} {int(sy)} {_num(sz + 0.5)}\n"
                      + say("Back at the start") + "\n")
    return files


def java_datapack(world_dir, gp, world, spawn):
    """The Java data pack in world_dir/datapacks/place2mc_go. Returns its folder; level.dat must list file/place2mc_go."""
    pack = Path(world_dir) / "datapacks" / PACK
    fdir = pack / "data" / "go" / "function"
    fdir.mkdir(parents=True, exist_ok=True)
    meta = {"pack": {"description": f"/go for {_text(world)}: /function go:<place> (place2mc)",
                     "pack_format": JAVA_FORMAT, "supported_formats": [JAVA_FORMAT, 999],
                     "min_format": JAVA_FORMAT, "max_format": 999}}
    (pack / "pack.mcmeta").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    say = lambda s: "tellraw @s " + json.dumps(s, ensure_ascii=False)          # a text component: a plain string
    for name, text in _functions(gp, world, spawn, say, "/function go:", "Tab lists them").items():
        (fdir / f"{name}.mcfunction").write_text(text, encoding="utf-8")
    return pack


def bedrock_pack(world_dir, gp, world, spawn):
    """The Bedrock behaviour pack in a world folder (before it is zipped to .mcworld): behavior_packs/place2mc_go and
    world_behavior_packs.json, which Bedrock reads to apply it. Returns its folder."""
    world_dir = Path(world_dir)
    pack_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "place2mc-go-" + world))
    module_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "place2mc-go-module-" + world))
    pack = world_dir / "behavior_packs" / PACK
    fdir = pack / "functions" / "go"
    fdir.mkdir(parents=True, exist_ok=True)
    manifest = {"format_version": 2,
                "header": {"name": "/go (place2mc)", "description": f"/function go/<place> for {_text(world)}",
                           "uuid": pack_id, "version": [1, 0, 0], "min_engine_version": [1, 21, 120]},
                "modules": [{"type": "data", "uuid": module_id, "version": [1, 0, 0]}]}
    (pack / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    say = lambda s: "tellraw @s " + json.dumps({"rawtext": [{"text": s}]}, ensure_ascii=False)
    for name, text in _functions(gp, world, spawn, say, "/function go/", "the suggestions list them").items():
        (fdir / f"{name}.mcfunction").write_text(text, encoding="utf-8")
    (world_dir / "world_behavior_packs.json").write_text(json.dumps([{"pack_id": pack_id, "version": [1, 0, 0]}], indent=2))
    return pack
