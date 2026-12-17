"""place2mc Earth for Bedrock, without the game: the parts place2mc.py writes for a Bedrock server, and the Earth
pack's script that fills them in (run in Node against a stand-in of Bedrock's scripting module).

Checks: Monaco built for Bedrock (--bedrock-jobs) and as Java structure files from the same map; every part's boxes
give back exactly the blocks of the Java files, in Bedrock's names (bedrock_blocks.json), with no box over 32768 blocks
and none overlapping; the script fills parts in exactly (every block, the water in kelp and seagrass, sign text),
checks them itself, and answers a ping and a request; earth_bedrock.pieces cuts a part's text into messages the game
takes (at most 1800 bytes, never next to a space) that join back into it.

    python tests/check_bedrock_earth.py OSM_FILE        (Node 18 or newer for the script)"""
import base64
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import earth_bedrock  # noqa: E402
import nbtlib  # noqa: E402
import numpy as np  # noqa: E402
import place2mc  # noqa: E402

osm = sys.argv[1]
fails = []
TABLE = json.loads((HERE / "bedrock_blocks.json").read_text(encoding="utf-8"))
B64 = place2mc.B64


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        fails.append(what)


def java_blocks(path):
    """A Java structure file's blocks as Bedrock would have them: {(x, y, z): "name [wet] [sign:"text"]"}."""
    nbt = nbtlib.load(path)
    out = {}
    for b in nbt["blocks"]:
        pe = nbt["palette"][int(b["state"])]
        key = str(pe["Name"]) + "[" + ",".join(f"{k}={v}" for k, v in sorted(pe.get("Properties", {}).items())) + "]"
        text = TABLE[key]["name"] + (" wet" if "kelp" in key or "seagrass" in key else "")
        if "nbt" in b:
            lines = "\n".join(json.loads(str(b["nbt"][f"Text{i}"]))["text"] for i in range(1, 5)).rstrip("\n")
            text += " sign:" + json.dumps(lines, ensure_ascii=False)
        out[tuple(int(v) for v in b["pos"])] = text
    return out


def job_blocks(job):
    """A part's boxes as blocks: {(x, y, z): (name, states)}, and the largest box; overlapping boxes raise."""
    got, biggest, text = {}, 0, job["boxes"]
    for i in range(0, len(text), 14):
        v = [B64.index(text[i + 2 * k]) * 64 + B64.index(text[i + 2 * k + 1]) for k in range(7)]
        w, h, d = v[3] + 1, v[4] + 1, v[5] + 1
        biggest = max(biggest, w * h * d)
        name, states, _ = job["palette"][v[6]]
        for y in range(v[1], v[1] + h):
            for z in range(v[2], v[2] + d):
                for x in range(v[0], v[0] + w):
                    if (x, y, z) in got:
                        raise ValueError(f"boxes overlap at {x} {y} {z}")
                    got[(x, y, z)] = (name, json.dumps(states, sort_keys=True))
    return got, biggest


with tempfile.TemporaryDirectory(prefix="place2mc-bedrock-") as tmp:
    tmp = Path(tmp)
    common = ["--osm-file", osm, "--center=43.7384,7.4246", "--radius", "200", "--flat", "--no-overture",
              "--new-world", "Monaco"]
    rb = subprocess.run([sys.executable, str(HERE / "place2mc.py"), *common, "--structures", str(tmp / "b"),
                         "--bedrock-jobs"], text=True, capture_output=True)
    rj = subprocess.run([sys.executable, str(HERE / "place2mc.py"), *common, "--structures", str(tmp / "j")],
                        text=True, capture_output=True)
    ok = rb.returncode == 0 and rj.returncode == 0
    check(ok, "Monaco builds for Bedrock (parts as boxes) and as Java structure files"
          + ("" if ok else ": " + (rb.stderr + rj.stderr)[-500:]))
    if not ok:
        sys.exit(1)
    meta = json.loads((tmp / "b" / "place.json").read_text(encoding="utf-8"))

    # every part gives back exactly the Java files' blocks, in Bedrock's names
    total = wrong = boxes = 0
    biggest = 0
    for tl in meta["tiles"]:
        job = json.loads((tmp / "b" / "bedrock" / f"{tl['name']}.json").read_text(encoding="utf-8"))
        got, big = job_blocks(job)
        biggest = max(biggest, big)
        boxes += len(job["boxes"]) // 14
        want = {}
        for pos, text in java_blocks(tmp / "j" / "structure" / f"{tl['name']}.nbt").items():
            want[pos] = text.split(" ")[0]
        total += len(want)
        wrong += sum(1 for p, n in want.items() if got.get(p, ("",))[0] != n) + sum(1 for p in got if p not in want)
        if tl["n"] != len(got):
            wrong += 1
    check(wrong == 0 and total > 1_000_000 and biggest <= 32768,
          f"the parts' boxes give back every block of the Java files in Bedrock's names: {total:,} blocks in {boxes:,} "
          f"boxes, {wrong} wrong, the largest box {biggest:,} blocks (fill allows 32,768)")

    # the pack's script fills parts in exactly
    node = shutil.which("node")
    if node is None:
        check(False, "Node is here to run the pack's script")
    else:
        names = sorted(meta["tiles"], key=lambda t: -t["n"])[:2]                          # the two fullest parts
        jobs = {t["name"]: json.loads((tmp / "b" / "bedrock" / f"{t['name']}.json").read_text(encoding="utf-8"))
                for t in meta["tiles"]}
        names += [t for t in meta["tiles"] if jobs[t["name"]]["signs"]][:2]                # with signs
        names += [t for t in meta["tiles"] if any(p[2] for p in jobs[t["name"]]["palette"])][:2]   # with kelp
        files = []                                     # the console commands earth.py sends for each part
        for i, t in enumerate(names):
            lines = earth_bedrock.part_messages(f"p{i}", i * 1000, -64, 0, jobs[t["name"]])
            (tmp / f"m{i}.txt").write_text("\n".join(lines), encoding="utf-8", newline="\n")
            files.append(str(tmp / f"m{i}.txt"))
        # both ways the script has: structures in memory put into the world whole, and box by box with fill
        for way, env in (("structures", {}), ("fill", {"PLACE2MC_NO_STRUCTURES": "1"})):
            run = subprocess.run([node, str(HERE / "tests" / "bedrock_mock" / "run_parts.mjs"),
                                  str(HERE / "bedrock_earth" / "scripts" / "main.js"), str(tmp / "placed.txt"), *files],
                                 text=True, capture_output=True, env={**os.environ, **env})
            said = run.stdout.splitlines()
            placed = {}
            if run.returncode == 0:
                for line in (tmp / "placed.txt").read_text(encoding="utf-8").splitlines():
                    key, rest = line.split(" ", 1)
                    x, y, z = (int(v) for v in key.split(","))
                    placed[(x, y, z)] = rest
            bad = n = signs = wet = 0
            for i, tl in enumerate(names):
                want = java_blocks(tmp / "j" / "structure" / f"{tl['name']}.nbt")
                got = {(x - i * 1000, y + 64, z): v for (x, y, z), v in placed.items() if i * 1000 <= x < i * 1000 + 80}
                n += len(want)
                signs += sum("sign:" in v for v in want.values())
                wet += sum(v.endswith("wet") for v in want.values())
                bad += sum(1 for p, v in want.items() if got.get(p) != v) + sum(1 for p in got if p not in want)
            reports = [json.loads(l.split("placed ", 1)[1]) for l in said if "place2mc placed" in l]
            how = sorted({r.get("how") for r in reports})
            check(run.returncode == 0 and bad == 0 and n > 100_000 and signs > 0 and wet > 0 and how == [way],
                  f"the pack's script puts {len(names)} parts in exactly, "
                  f"{'column by column with fill' if way == 'fill' else 'through structures in memory'}: "
                  f"{n:,} blocks ({wet} holding water, {signs} signs with their text), {bad} wrong"
                  + ("" if how == [way] else f", done by {how}") + ("" if run.returncode == 0 else ": " + run.stderr[-400:]))
            check(len(reports) == len(names) and all(r["ok"] == r["of"] > 0 and not r["unknown"] for r in reports),
                  f"and checks each one itself: {[(r['ok'], r['of']) for r in reports]}")
        # a part that comes changed is refused, not put in wrong
        lines = (tmp / "m0.txt").read_text(encoding="utf-8").split("\n")
        k = len(lines) // 2
        body = lines[k]
        j = len(body) - 40
        lines[k] = body[:j] + ("A" if body[j] != "A" else "B") + body[j + 1:]
        (tmp / "bad.txt").write_text("\n".join(lines), encoding="utf-8", newline="\n")
        bad_run = subprocess.run([node, str(HERE / "tests" / "bedrock_mock" / "run_parts.mjs"),
                                  str(HERE / "bedrock_earth" / "scripts" / "main.js"), str(tmp / "bad_out.txt"),
                                  str(tmp / "bad.txt")], text=True, capture_output=True)
        refused = [l for l in bad_run.stdout.splitlines() if l.startswith('place2mc failed {"id":"p0"')]
        check(bad_run.returncode == 0 and len(refused) == 1 and "place2mc placed" not in bad_run.stdout
              and (tmp / "bad_out.txt").read_text(encoding="utf-8").strip() == ""
              and "ticking areas: 1 added, 2 removed" in bad_run.stdout,
              "a part that comes changed on the way is refused, its ticking area let go: "
              + (refused[0][:140] if refused else bad_run.stdout[-200:] + bad_run.stderr[-200:]))
        check(any('place2mc pong {"n":"7"}' in l for l in said)
              and any('place2mc ask {"kind":"go","who":"c","q":"Eiffel Tower"}' in l for l in said)
              and all(f" place2mc:{c}" in run.stdout for c in ("go", "goto", "where", "help")),
              "it registers /place2mc:go, :goto, :where and :help, answers a ping and passes on a request")

    # a part in few messages the game takes as they are
    fullest = max(meta["tiles"], key=lambda t: t["n"])["name"]
    job = json.loads((tmp / "b" / "bedrock" / f"{fullest}.json").read_text(encoding="utf-8"))
    lines = earth_bedrock.part_messages("c1_m1.t0_0", 1372800, -64, -4844800, job)
    bodies = [line.split(" ", 2)[2] for line in lines]
    safe = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
    old = -(-len(earth_bedrock.encode(json.dumps(job))) // 1800) + 2       # as its JSON in base64url, before
    check(max(len(b) for b in bodies) <= 2048 and all(set(b.split(" ")[-1][1:]) <= safe for b in bodies)
          and lines[0].startswith("scriptevent place2mc:part ") and len(lines) * 4 < old,
          f"the fullest part goes in {len(lines)} messages (it was {old} as its text), each at most 2048 characters, "
          "the pieces only letters, digits, - and _ (the game reads [, @ and others as command syntax)")
    import zlib
    data = zlib.decompress(base64.urlsafe_b64decode("".join(b.split(" ")[-1][1:] for b in bodies) + "==="))
    head, blocks = data.split(b"\n", 1)
    w, h, d = job["size"]
    vol = np.frombuffer(blocks, np.uint8).reshape(w, d, h)
    digits = {c: i for i, c in enumerate(earth_bedrock.B64)}
    t = job["boxes"]
    same = True
    seen = np.zeros_like(vol)
    for k in range(0, len(t), 14):
        x, y, z, dx, dy, dz, b = (digits[t[k + 2 * j]] * 64 + digits[t[k + 2 * j + 1]] for j in range(7))
        box = vol[x:x + dx + 1, z:z + dz + 1, y:y + dy + 1]
        same &= bool((box == b + 1).all())
        seen[x:x + dx + 1, z:z + dz + 1, y:y + dy + 1] = 1
    same &= bool((vol[seen == 0] == 0).all())
    check(same and json.loads(head)["palette"] == job["palette"],
          f"and they hold every block of its boxes ({w} x {h} x {d}, {int(seen.sum()):,} blocks), nothing else")
    if node:
        sign = {"size": [1, 1, 1], "palette": [["minecraft:standing_sign", {"ground_sign_direction": 0}, 0]],
                "boxes": place2mc._b64(0, 0, 0, 0, 0, 0, 0), "checks": [],
                "signs": [[0, 0, 0, 'Café @a [x]\nميدان التحرير\n🌍 "quoted" \\ end', "black"]]}
        (tmp / "sign.msg").write_text("\n".join(earth_bedrock.part_messages("s", 0, -64, 0, sign)), encoding="utf-8",
                                      newline="\n")
        run = subprocess.run([node, str(HERE / "tests" / "bedrock_mock" / "run_parts.mjs"),
                              str(HERE / "bedrock_earth" / "scripts" / "main.js"), str(tmp / "sign.txt"),
                              str(tmp / "sign.msg")], text=True, capture_output=True)
        got = (tmp / "sign.txt").read_text(encoding="utf-8") if run.returncode == 0 else run.stderr[-300:]
        want = "sign:" + json.dumps(sign["signs"][0][3], ensure_ascii=False)
        check(got.endswith(want), f"the script reads text in any script back exactly (a sign with Arabic, an emoji, "
              f"@a, [ and quotes): {got[-80:]!r}")

print(f"\n{len(fails)} failed" if fails else "\nall Bedrock Earth checks pass")
sys.exit(1 if fails else 0)
