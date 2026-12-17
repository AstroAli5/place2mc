"""How a Minecraft version saves structure files, read from its own server jar: the game's DataVersion and the tags
of a few of the structure files it ships, which it saves in its current format. For the log of the game checks, and
to compare with what place2mc.py --structures-target writes.

    python tests/structure_format.py server.jar"""
import gzip
import io
import json
import sys
import zipfile

import nbtlib


def inner_jar(path):
    outer = zipfile.ZipFile(path)
    for name in outer.namelist():
        if name.startswith("META-INF/versions/") and name.endswith(".jar"):
            return outer, zipfile.ZipFile(io.BytesIO(outer.read(name)))
    return outer, outer


def kinds(tag, depth=0):
    """A tag's shape: compounds with their keys, lists with their element type, values by type."""
    if isinstance(tag, nbtlib.Compound):
        if depth > 3:
            return "{...}"
        return "{" + ", ".join(f"{k}: {kinds(v, depth + 1)}" for k, v in tag.items()) + "}"
    if isinstance(tag, nbtlib.List):
        return f"List[{tag.subtype.__name__}]({len(tag)})" + (f" of {kinds(tag[0], depth + 1)}" if len(tag) else "")
    return f"{type(tag).__name__}({str(tag)[:40]})"


outer, jar = inner_jar(sys.argv[1])
names = jar.namelist() if jar is not outer else outer.namelist()
version = json.loads((outer if "version.json" in outer.namelist() else jar).read("version.json"))
print(f"server {version['id']}: DataVersion {version['world_version']}")
files = sorted(n for n in names if n.startswith("data/minecraft/structure") and n.endswith(".nbt"))
print(f"{len(files)} structure files in the jar")
shown = 0
for name in files:
    data = nbtlib.File.parse(io.BytesIO(gzip.decompress(jar.read(name))))
    root = data if "blocks" in data else data.get("", data)
    with_nbt = [b for b in root["blocks"] if "nbt" in b]
    if shown and not with_nbt:
        continue
    print(f"--- {name}: DataVersion {int(root.get('DataVersion', 0))}, size {[int(v) for v in root['size']]}")
    print("    root:", ", ".join(f"{k}: {type(v).__name__}" for k, v in root.items()))
    print("    palette[0]:", kinds(root["palette"][0]) if "palette" in root else "(palettes)")
    print("    blocks[0]:", kinds(root["blocks"][0]))
    if with_nbt:
        print("    a block with nbt:", kinds(with_nbt[0])[:600])
    shown += 1
    if shown >= 3:
        break
