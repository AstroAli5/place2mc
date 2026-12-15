"""Needs: pip install playwright, and Chrome. /go, the map and the corner map in a walk-through, in headless Chrome:
every /go spot is standable (free at the feet and head, something under the feet), typed commands work (Tab
completes, lat/lon, /tp), the map searches and takes you to a clicked name, no page errors. Writes pictures.

    python tests/walk_go.py "OUT/<name>/Walk around <name>.html" OUT_DIR [PLACE_TO_SEARCH]"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

path, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
search = sys.argv[3] if len(sys.argv) > 3 else None
out.mkdir(parents=True, exist_ok=True)
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/google-chrome",
                           args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    page = b.new_page(viewport={"width": 1100, "height": 700})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(path.as_uri())
    page.wait_for_function("!document.getElementById('go').disabled", timeout=300000)
    page.evaluate("window.__walk.play()")
    page.wait_for_timeout(1500)
    W = "window.__walk"

    # every /go spot: feet and head free, solid under the feet
    bad = page.evaluate(f"""() => {{
        const w = {W}, out = [];
        for (const p of w.go.GO) {{
            const x = p.x + 0.5, z = p.z + 0.5;
            if (w.collides(x, p.y, z) || !w.collides(x, p.y - 1, z)) out.push(p.name);
        }}
        return [w.go.GO.length, out];
    }}""")
    check(bad[0] > 0, f"{bad[0]} places to /go to")
    check(not bad[1], f"every /go spot is standable ({len(bad[1])} not: {bad[1][:8]})")

    # the command line, as a player types it
    g = page.evaluate(f"{W}.go.GO.find(p => p.kind === 'building') || {W}.go.GO[0]")
    word = (search or g["name"]).split()[0]
    page.keyboard.press("Slash")
    check(page.evaluate(f"{W}.go.overlay()") == "cmd" and page.is_visible("#cmd"), "/ opens the command line")
    page.keyboard.type(f"go {word.lower()}")
    page.keyboard.press("Tab")
    completed = page.input_value("#cmd")
    target = page.evaluate(f"{W}.go.findPlaces({word!r})[0]")
    check(completed == "/go " + target["name"], f"Tab completes '{word}' to '{completed}'")
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    p = page.evaluate(f"({{x: {W}.player.x, z: {W}.player.z, y: {W}.player.y, yaw: {W}.player.yaw}})")
    check(abs(p["x"] - target["x"] - 0.5) < 0.01 and abs(p["z"] - target["z"] - 0.5) < 0.01,
          f"Enter takes you to {target['name']} ({p['x']:.1f}, {p['z']:.1f})")
    check(page.evaluate(f"{W}.go.overlay()") is None, "the command line closes after Enter")
    check("Teleported to " + target["name"] in page.inner_text("#log"), "the chat says where you went")
    page.wait_for_timeout(6000)
    page.screenshot(path=str(out / "go_arrived.png"))

    # lat/lon and /tp
    ll = page.evaluate(f"[{W}.world.info.lat, {W}.world.info.lon, {W}.world.X, {W}.world.Z]")
    page.evaluate(f"{W}.go.runCommand('/go {ll[0]}, {ll[1]}')")
    p = page.evaluate(f"[{W}.player.x, {W}.player.z]")
    check(abs(p[0] - ll[2] / 2) <= 1.5 and abs(p[1] - ll[3] / 2) <= 1.5, f"/go <lat>, <lon> of the centre lands in the middle {p}")
    page.evaluate(f"{W}.go.runCommand('/tp 10 120 -20')")
    p = page.evaluate(f"[{W}.player.x, {W}.player.y, {W}.player.z]")
    check(abs(p[0] - (10 + ll[2] // 2 + 0.5)) < 0.01 and abs(p[2] - (-20 + ll[3] // 2 + 0.5)) < 0.01, f"/tp 10 120 -20 {p}")
    tree = page.evaluate(f"""() => {{                 // columns with a tree: /go lands under the leaves, not on them
        const w = {W}, W2 = w.world, out = [];
        for (let x = 4; x < W2.X - 4 && out.length < 40; x += 7) for (let z = 4; z < W2.Z - 4 && out.length < 40; z += 7) {{
            const y = w.go.groundAt(x, z), b = W2.get(x, y - 1, z), n = b && w.world.info.blocks[b].name;
            let leafy = false;
            for (let k = y; k < W2.H; k++) {{ const c = W2.get(x, k, z); if (c && /_leaves$/.test(w.world.info.blocks[c].name)) leafy = true; }}
            if (leafy) out.push(n);
        }}
        return out;
    }}""")
    check(len(tree) > 5 and not [n for n in tree if n.endswith(("_leaves", "_log"))],
          f"under {len(tree)} trees, the landing spot is the ground, not the tree ({sorted(set(tree))[:6]})")
    page.evaluate(f"{W}.go.runCommand('/go nowhere-at-all-xyz')")
    check("No place called" in page.inner_text("#log"), "an unknown place says so")

    # the map: Tab, search, Enter; then a click on a name
    page.keyboard.press("Tab")
    check(page.is_visible("#mapview") and page.evaluate(f"{W}.go.overlay()") == "map", "Tab opens the map")
    page.wait_for_timeout(500)
    page.screenshot(path=str(out / "map.png"))
    q = (search or target["name"])[:6]
    page.fill("#mapq", q)
    page.wait_for_timeout(300)
    page.screenshot(path=str(out / "map_search.png"))
    first = page.evaluate(f"{W}.go.findPlaces({q!r})[0]")
    page.press("#mapq", "Enter")
    page.wait_for_timeout(300)
    p = page.evaluate(f"[{W}.player.x, {W}.player.z]")
    check(not page.is_visible("#mapview") and abs(p[0] - first["x"] - 0.5) < 0.01, f"map search + Enter goes to {first['name']}")
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    spot = page.evaluate("""() => { const c = document.getElementById('mapc');
        return [innerWidth / 2 + 40, innerHeight / 2 + 40]; }""")
    page.mouse.click(*spot)
    page.wait_for_timeout(300)
    check(not page.is_visible("#mapview") and "Teleported to" in page.inner_text("#log"), "a click on the map takes you there")
    page.keyboard.press("Tab")
    page.keyboard.press("Escape")
    check(not page.is_visible("#mapview") and page.evaluate(f"{W}.go.overlay()") is None, "Esc closes the map, no pause")
    check(page.is_hidden("#start"), "the pause screen stays closed")
    page.wait_for_timeout(2500)
    check(page.is_visible("#mini"), "the corner map shows while walking")
    page.screenshot(path=str(out / "walking_with_corner_map.png"))
    check(not errors, f"no page errors {errors[:3]}")
    b.close()
print("walk_go:", "all OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
