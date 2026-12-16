"""Needs: pip install playwright, and Chrome. Two players in one place through the place2mc app, each in their own
browser profile: they see each other (a figure and a name tag), moves glide, chat shows in the chat and as a bubble,
building and doors are shared, someone who comes later sees what was built, leaving is told, names change.
Writes pictures from the second player's eyes.

    python tests/walk_together.py WALK.html OUT_DIR"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent.parent
walk, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
PORT = 8961
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


lib = Path(tempfile.mkdtemp(prefix="place2mc-together-"))
(lib / "Home").mkdir()
shutil.copy(walk, lib / "Home" / "Walk around Home.html")
(lib / "Home" / "place.json").write_text(json.dumps({"name": "Home", "lat": 0, "lon": 0, "radius": 400, "made": 1}))
import os
app = subprocess.Popen([sys.executable, str(HERE / "place2mc_app.py"), "--no-browser", "--port", str(PORT),
                        "--library", str(lib)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       env={**os.environ, "PLACE2MC_TAG_SECONDS": "8"})
for _ in range(50):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/info", timeout=2)
        break
    except OSError:
        time.sleep(0.2)
W = "window.__walk"
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome",
                               args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        errors = []

        def player(name, colour):
            ctx = b.new_context(viewport={"width": 960, "height": 600})
            ctx.add_init_script(f"localStorage.setItem('place2mc-me', {json.dumps(json.dumps({'n': name, 'c': colour}))})")
            # every chat line, also the ones that were already gone (they last 10 seconds)
            ctx.add_init_script("""window.__lines = []; document.addEventListener('DOMContentLoaded', () =>
                new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) window.__lines.push(n.textContent); })
                .observe(document.getElementById('log'), { childList: true }));""")
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"{name}: {e}"))
            page.goto(f"http://127.0.0.1:{PORT}/p/Home")
            page.wait_for_function("window.__walk && !document.getElementById('go').disabled", timeout=300000)
            page.evaluate(f"{W}.play()")
            page.wait_for_function(f"{W}.net.id() !== null", timeout=20000)
            return ctx, page

        _, ali = player("Ali", "#3fa34d")
        sam_ctx, sam = player("Sam", "#d9483b")
        sam.wait_for_function(f"[...{W}.net.others.values()].some(o => o.name === 'Ali')", timeout=10000)
        lines = lambda page: page.evaluate("window.__lines")
        check(any("Playing together: Ali is here" in l for l in lines(sam)), f"Sam is told Ali is here ({lines(sam)[-2:]})")
        check("Sam joined" in lines(ali), f"Ali is told Sam joined ({lines(ali)[-2:]})")

        # Sam stands on a street with 8 flat open blocks ahead; Ali comes to stand 5 blocks in front, facing Sam
        import math
        spot = sam.evaluate(f"""(() => {{ const w = {W}, g = w.go;
            for (const p of g.GO) for (const deg of [0, 90, 180, 270]) {{
                const r = deg * Math.PI / 180; let ok = true;
                for (let k = 1; k <= 8 && ok; k++) {{
                    const x = Math.floor(p.x + 0.5 + k * Math.sin(r)), z = Math.floor(p.z + 0.5 - k * Math.cos(r));
                    ok = g.groundAt(x, z) === p.y && !w.collides(x + 0.5, p.y, z + 0.5);
                }}
                if (ok) return [p.x, p.y, p.z, deg];
            }} }})()""")
        sam.evaluate(f"{W}.go.teleport({spot[0]}, {spot[1]}, {spot[2]}, {spot[3]}); {W}.player.pitch = -0.05")
        sx, sz, yaw = sam.evaluate(f"[{W}.player.x, {W}.player.z, {W}.player.yaw]")
        ax, az = math.floor(sx + 5 * math.sin(yaw)), math.floor(sz - 5 * math.cos(yaw))
        ay = ali.evaluate(f"{W}.go.groundAt({ax}, {az})")
        ali.evaluate(f"{W}.go.teleport({ax}, {ay}, {az}, {spot[3]} + 180)")
        try:
            sam.wait_for_function(f"""(() => {{ const o = [...{W}.net.others.values()].find(o => o.name === 'Ali');
                return o && o.v && Math.abs(o.v[0] - {ax + .5}) < 0.05 && Math.abs(o.v[2] - {az + .5}) < 0.05; }})()""", timeout=8000)
            seen = True
        except Exception:
            seen = False
        check(seen, f"Sam sees Ali where Ali stands ({ax + .5}, {az + .5})")
        sam.wait_for_timeout(500)
        check(sam.evaluate(f"{W}.net.figures()") == 7 * 36, f"Ali is drawn as a figure ({sam.evaluate(f'{W}.net.figures()')} corners)")
        tag = sam.evaluate("""(() => { const t = [...document.querySelectorAll('#tags .tag')].find(t => t.innerText.includes('Ali'));
            if (!t || t.style.display === 'none') return null; const r = t.getBoundingClientRect();
            return [r.left + r.width / 2, r.bottom]; })()""")
        check(tag and 300 < tag[0] < 660 and 100 < tag[1] < 420, f"Ali's name tag is over Ali, in the middle of Sam's view ({tag})")
        sam.screenshot(path=str(out / "sam_sees_ali.png"))

        # Ali walks away from Sam for a second: the updates reach Sam
        got0 = sam.evaluate(f"[...{W}.net.others.values()][0].got || 0")
        ali.evaluate(f"{W}.player.yaw = {yaw}")
        ali.evaluate(f"{W}.keys.add('KeyW')")
        sam.wait_for_timeout(1300)
        ali.evaluate(f"{W}.keys.delete('KeyW')")
        sam.screenshot(path=str(out / "sam_sees_ali_walking.png"))
        got = sam.evaluate(f"[...{W}.net.others.values()][0].got || 0") - got0
        check(got >= 3, f"Ali's moves reach Sam while Ali walks ({got} updates)")
        # the smoothing, through the page's own message handler: a second standing still, then walking at 4.3 blocks a
        # second, an update every 100 ms (or later, as they really come). What the screen shows (sampled as the screen
        # does, every 20 ms, 150 ms back) must never go backwards, never run ahead of the latest update, never jump
        # more than the updates themselves, and end exactly where the walker stopped.
        shown, fed = sam.evaluate("""(async () => {
            const net = window.__walk.net, sleep = ms => new Promise(r => setTimeout(r, ms)), fed = [10], shown = [];
            net.feed({ t: "join", id: 999, n: "Test", c: "#ffffff" });
            net.feed({ t: "s", p: [[999, 10, 70, 10, 0, 0, 0]] });
            const look = setInterval(() => { const o = net.others.get(999);
                shown.push([net.stateAt(o, performance.now() - 150)[0], fed[fed.length - 1]]); }, 20);
            await sleep(1000);
            const t0 = performance.now();
            for (let i = 1; i <= 8; i++) {
                await sleep(100);
                fed.push(10 + 4.3 * (performance.now() - t0) / 1000);
                net.feed({ t: "s", p: [[999, fed[fed.length - 1], 70, 10, 0, 0, 0]] });
            }
            await sleep(400);
            clearInterval(look);
            shown.push([net.stateAt(net.others.get(999), performance.now() - 150)[0], fed[fed.length - 1]]);
            net.feed({ t: "bye", id: 999, n: "Test" });
            return [shown, fed];
        })()""")
        xs = [v for v, _ in shown]
        steps = [b2 - a2 for a2, b2 in zip(xs, xs[1:])]
        biggest_fed = max(b2 - a2 for a2, b2 in zip(fed, fed[1:]))
        check(min(steps) >= -1e-9 and all(v <= latest + 1e-9 for v, latest in shown) and max(steps) <= biggest_fed + 1e-9
              and abs(xs[-1] - fed[-1]) < 1e-9 and xs[-1] - xs[0] > 2.5,
              f"what is shown glides: {len(xs)} looks, never back, never ahead, steps up to {max(steps):.3f} "
              f"(updates up to {biggest_fed:.3f}), ends at {xs[-1]:.3f} = {fed[-1]:.3f}")
        # the same at real timing, without a clock: updates every 100 ms (+-15 ms), after standing still; the handler
        # puts the standing spot 100 ms before the first move, as here. Every 20 ms the figure moves 0 to 0.14 blocks.
        fine = sam.evaluate("""(() => { const net = window.__walk.net, stand = [10, 70, 10, 0, 0, 0];
            const b = [{ t: 0, v: stand }, { t: 1000, v: stand }];
            for (let i = 1; i <= 10; i++) { const t = 1000 + 100 * i + ((i % 3) - 1) * 15;
                b.push({ t, v: [10 + 4.3 * (t - 1000) / 1000, 70, 10, 0, 0, 0] }); }
            const o = { buf: b }, out = [];
            for (let t = 0; t <= 2400; t += 20) out.push(net.stateAt(o, t)[0]);
            return [out, b[b.length - 1].v[0]]; })()""")
        fine, last = fine
        st = [b2 - a2 for a2, b2 in zip(fine, fine[1:])]
        check(min(st) >= 0 and max(st) <= 0.14 and abs(fine[-1] - last) < 1e-9,
              f"at real timing every 20 ms the figure moves {min(st):.3f} to {max(st):.3f} blocks (walking: 0.086)")
        sam.wait_for_timeout(800)
        a_end = ali.evaluate(f"[{W}.player.x, {W}.player.z]")
        s_end = sam.evaluate(f"(() => {{ const o = [...{W}.net.others.values()][0]; return o.v; }})()")
        check(abs(a_end[0] - s_end[0]) < 0.02 and abs(a_end[1] - s_end[2]) < 0.02, "and stop exactly where Ali stopped")

        # chat
        ali.keyboard.press("Enter")
        ali.keyboard.type("hello Sam")
        ali.keyboard.press("Enter")
        sam.wait_for_function("document.getElementById('log').innerText.includes('<Ali> hello Sam')", timeout=5000)
        check(True, "Enter, words, Enter: Sam reads <Ali> hello Sam")
        bubble = sam.evaluate("[...document.querySelectorAll('#tags .bubble')].map(b => [b.innerText, b.style.display])")
        check(["hello Sam", "block"] in bubble, f"and sees it in a bubble over Ali ({bubble})")
        check("<Ali> hello Sam" in ali.inner_text("#log"), "Ali sees what Ali said")
        sam.screenshot(path=str(out / "sam_sees_ali_say_hello.png"))

        # building: Ali puts glass right between them; Sam sees it at once
        gx, gz = math.floor(sx + 2 * math.sin(yaw)), math.floor(sz - 2 * math.cos(yaw))
        gy = sam.evaluate(f"{W}.go.groundAt({gx}, {gz})")
        glass = ali.evaluate(f"{W}.world.info.blocks.findIndex(b => b.name === 'glowstone' || b.name === 'gold_block' || b.name === 'bricks')")
        ali.evaluate(f"{W}.setBlock({gx}, {gy}, {gz}, {glass})")
        sam.wait_for_function(f"{W}.world.get({gx}, {gy}, {gz}) === {glass}", timeout=5000)
        check(True, "a block Ali places shows up for Sam")
        ali.evaluate(f"{W}.setBlock({gx}, {gy} + 1, {gz}, {glass})")
        sam.wait_for_timeout(1500)
        sam.screenshot(path=str(out / "sam_sees_alis_blocks.png"))
        ali.evaluate(f"{W}.setBlock({gx}, {gy} + 1, {gz}, 0)")
        sam.wait_for_function(f"{W}.world.get({gx}, {gy} + 1, {gz}) === 0", timeout=5000)
        check(True, "and one Ali breaks goes for Sam too")

        # a note: Ali leaves one where Ali stands; Sam is told and sees it pinned there
        ali.evaluate(f"{W}.go.runCommand('/note Best spot for photos')")
        sam.wait_for_function("window.__lines.some(l => l.includes('Ali left a note: Best spot for photos'))", timeout=5000)
        check(True, "Ali leaves a note: Sam is told")
        sam.wait_for_timeout(1500)
        pins = sam.evaluate("[...document.querySelectorAll('#tags .note')].map(n => [n.textContent, n.style.display])")
        check(any("Best spot for photos" in t and d == "block" for t, d in pins), f"and sees it pinned where Ali stood ({pins})")
        sam.screenshot(path=str(out / "sam_sees_alis_note.png"))

        # someone who comes later sees what was built
        _, lee = player("Lee", "#3a7bd5")
        check(lee.evaluate(f"{W}.world.get({gx}, {gy}, {gz})") == glass, "Lee, who came later, sees Ali's block")
        check(len(lee.evaluate(f"[...{W}.net.others.values()].map(o => o.name)")) == 2, "and both others")
        check(lee.evaluate(f"[...{W}.net.notes.values()].map(n => n.x)") == ["Best spot for photos"], "and Ali's note")
        ali.evaluate(f"{W}.go.runCommand('/note off')")
        sam.wait_for_function(f"{W}.net.notes.size === 0", timeout=5000)
        check(True, "/note off: Ali takes the note down, for everyone")

        # a race: Sam runs to the nearest named place at least 12 m away; the time goes on the board
        target = sam.evaluate(f"""(() => {{ const w = {W}, p = w.player;
            return w.go.GO.map(g => [Math.hypot(g.x + .5 - p.x, g.z + .5 - p.z), g]).filter(([d]) => d > 12 && d < 400)
              .sort((a, b) => a[0] - b[0]).map(([d, g]) => [g.name, g.x, g.y, g.z, d])[0]; }})()""")
        name, tx, ty, tz, dist = target
        sam.evaluate(f"{W}.go.runCommand({json.dumps('/race ' + name)})")
        check(sam.evaluate(f"{W}.net.race() && {W}.net.race().to") == name, f"/race {name}: the race is on ({dist:.0f} m)")
        sam.evaluate(f"{W}.go.runCommand('/tp 0 100 0')")
        check(sam.evaluate(f"{W}.net.race()") is None and any("no teleporting" in l for l in lines(sam)), "teleporting ends a race")
        sam.evaluate(f"{W}.go.teleport({spot[0]}, {spot[1]}, {spot[2]}, 0)")
        sam.evaluate(f"{W}.go.runCommand({json.dumps('/race ' + name)})")
        sam.wait_for_timeout(int(dist / 4.3 * 1000) + 300)                   # as long as walking there takes
        sam.evaluate(f"Object.assign({W}.player, {{ x: {tx} + 0.5, y: {ty}, z: {tz} + 0.5, vx: 0, vy: 0, vz: 0 }})")
        try:
            sam.wait_for_function("window.__lines.some(l => l.startsWith('Fastest to'))", timeout=8000)
        except Exception:
            print("DEBUG race:", sam.evaluate(f"[{W}.net.race(), {W}.player.x, {W}.player.y, {W}.player.z, {W}.player.fly]"),
                  "target:", tx + .5, ty, tz + .5, "lines:", lines(sam)[-5:])
            raise
        fin = [l for l in lines(sam) if l.startswith("You reached") or l.startswith("Fastest to") or "first" in l]
        check(any(l.startswith("You reached") for l in fin) and any("1. Sam" in l for l in fin), f"reaching it: the time is on the board ({fin[-1][:80]})")
        sam.evaluate(f"{W}.go.teleport({spot[0]}, {spot[1]}, {spot[2]}, 0)")
        sam.evaluate(f"{W}.go.runCommand({json.dumps('/race ' + name)})")
        sam.evaluate(f"Object.assign({W}.player, {{ x: {tx} + 0.5, y: {ty}, z: {tz} + 0.5 }})")
        sam.wait_for_function("window.__lines.some(l => l.includes('faster than anyone'))", timeout=8000)
        check(True, "getting there impossibly fast is not counted")

        # tag: the one who is it catches someone by reaching them; after the round, the results
        for p, dx in ((ali, 0), (sam, 1), (lee, 30)):
            p.evaluate(f"{W}.go.teleport({spot[0]} + {dx}, {spot[1]}, {spot[2]}, 0)")
        ali.wait_for_timeout(600)
        ali.evaluate(f"{W}.go.runCommand('/tag')")
        sam.wait_for_function("window.__lines.some(l => l.includes('started tag'))", timeout=5000)
        it = sam.evaluate(f"{W}.net.tag().it")
        check(True, f"/tag: a round starts for everyone (it: {it})")
        hud = sam.evaluate("document.getElementById('hud') ? document.getElementById('hud').innerText : document.body.innerText")
        check("Tag:" in hud, "the time left shows on screen")
        if it == lee.evaluate(f"{W}.net.id()"):                             # Lee is far: bring Lee to the others
            lee.evaluate(f"{W}.go.teleport({spot[0]} + 1, {spot[1]}, {spot[2]} + 1, 0)")
        for p in (ali, sam, lee):
            p.evaluate(f"{W}.player.x += 0.01")                             # a small move: everyone says where they are
        ali.wait_for_function("window.__lines.some(l => l.includes('caught'))", timeout=12000)
        check(True, "it reaches someone: caught, and they are it")
        ali.wait_for_function("window.__lines.some(l => l.startsWith('Tag is over'))", timeout=15000)
        res = [l for l in lines(ali) if l.startswith("Tag is over")][-1]
        check(res.count("it for") == 3, f"the round ends with everyone's time ({res[:90]})")

        # a new name, and leaving
        sam.evaluate(f"{W}.go.runCommand('/name Samir')")
        ali.wait_for_function("window.__lines.includes('Sam is now Samir')", timeout=5000)
        check(True, "/name Samir: the others are told")
        sam_ctx.close()
        ali.wait_for_function("window.__lines.includes('Samir left')", timeout=10000)
        check(ali.evaluate(f"[...{W}.net.others.values()].map(o => o.name)") == ["Lee"], "Samir closes the page: gone for the others")
        check(not errors, f"no page errors {errors[:3]}")
        b.close()
finally:
    app.terminate()
    app.communicate(timeout=10)
print("walk_together:", "all OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
