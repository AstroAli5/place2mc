"""place2mc Earth for Bedrock, without the game: the parts place2mc.py writes for a Bedrock server, and the Earth
pack's script that fills them in (run in Node against a stand-in of Bedrock's scripting module).

Checks: Monaco built for Bedrock (--bedrock-jobs) and as Java structure files from the same map; every part's boxes
give back exactly the blocks of the Java files, in Bedrock's names (bedrock_blocks.json), with no box over 32768 blocks
and none overlapping; the script fills parts in exactly (every block, the water in kelp and seagrass, sign text),
checks them itself, and answers a ping and a request; earth_bedrock.pieces cuts a part's text into messages the game
takes (at most 1800 bytes, never next to a space) that join back into it.

    python tests/check_bedrock_earth.py OSM_FILE        (Node 18 or newer for the script)"""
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
        files = [str(tmp / "b" / "bedrock" / f"{t['name']}.json") for t in names]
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
                  f"{'box by box (fill)' if way == 'fill' else 'through structures in memory'}: "
                  f"{n:,} blocks ({wet} holding water, {signs} signs with their text), {bad} wrong"
                  + ("" if how == [way] else f", done by {how}") + ("" if run.returncode == 0 else ": " + run.stderr[-400:]))
            check(len(reports) == len(names) and all(r["ok"] == r["of"] > 0 and not r["unknown"] for r in reports),
                  f"and checks each one itself: {[(r['ok'], r['of']) for r in reports]}")
        check(any('place2mc pong {"n":"7"}' in l for l in said)
              and any('place2mc ask {"kind":"go","who":"c","q":"Eiffel Tower"}' in l for l in said)
              and "place2mc:go place2mc:where place2mc:help" in run.stdout,
              "it registers /place2mc:go, :where and :help, answers a ping and passes on a request")

    # a part's text in messages the game takes as they are, and the script reads back exactly
    rng = random.Random(3)
    text = "".join(rng.choice(["A", "b", "9", "+", " ", "é", "ب", '"', "\\", "\n", "@a", "[", "🌍"]) for _ in range(20000))
    sent = earth_bedrock.encode(text)
    parts = earth_bedrock.pieces(sent)
    import base64
    back = base64.urlsafe_b64decode("".join(parts) + "=" * (-len(sent) % 4)).decode("utf-8")
    check(back == text and max(len(p) for p in parts) <= 1800
          and all(set(p) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_") for p in parts),
          f"a part's text goes in {len(parts)} messages of at most 1800 characters, only letters, digits, - and _ "
          "(the game reads [, @ and others as command syntax), that join back into it")
    if node:
        sign = {"size": [1, 1, 1], "palette": [["minecraft:standing_sign", {"ground_sign_direction": 0}, 0]],
                "boxes": place2mc._b64(0, 0, 0, 0, 0, 0, 0), "checks": [],
                "signs": [[0, 0, 0, 'Café @a [x]\nميدان التحرير\n🌍 "quoted" \\ end', "black"]]}
        (tmp / "sign.json").write_text(json.dumps(sign, ensure_ascii=False), encoding="utf-8")
        run = subprocess.run([node, str(HERE / "tests" / "bedrock_mock" / "run_parts.mjs"),
                              str(HERE / "bedrock_earth" / "scripts" / "main.js"), str(tmp / "sign.txt"),
                              str(tmp / "sign.json")], text=True, capture_output=True)
        got = (tmp / "sign.txt").read_text(encoding="utf-8") if run.returncode == 0 else run.stderr[-300:]
        want = "sign:" + json.dumps(sign["signs"][0][3], ensure_ascii=False)
        check(got.endswith(want), f"the script reads text in any script back exactly (a sign with Arabic, an emoji, "
              f"@a, [ and quotes): {got[-80:]!r}")

print(f"\n{len(fails)} failed" if fails else "\nall Bedrock Earth checks pass")
sys.exit(1 if fails else 0)
