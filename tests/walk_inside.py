"""Needs: pip install playwright, and Chrome. Stand inside buildings of a walk-through and take pictures: for each block
name given (a carpet, say), the longest views along a floor with that block, under a roof, 25+ blocks apart.
Set SPOTS=file.json to save the spots found, or to reuse them in another walk-through (before/after pictures).

    python tests/walk_inside.py "OUT/<name>/Walk around <name>.html" OUT_DIR [gray_carpet,blue_carpet,...]"""
import sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright

path, out = sys.argv[1], Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
FIND = r"""(want) => {
  const w = window.__walk, W = w.world, B = W.info.blocks, p = w.player;
  const x0 = Math.floor(p.x), z0 = Math.floor(p.z);
  const solid = b => { const i = B[b]; return i && i.name !== 'air' && !i.name.includes('carpet') && !i.name.includes('door') && i.name !== 'lantern'; };
  const open = b => { const i = B[b]; return !i || i.name === 'air' || i.name.includes('carpet') || i.name === 'lantern'; };
  const cands = [];
  for (let r = 3; r < 330 && cands.length < 4000; r++) for (let dz = -r; dz <= r; dz++) for (let dx = -r; dx <= r; dx++) {
    if (Math.max(Math.abs(dx), Math.abs(dz)) !== r) continue;
    const x = x0 + dx, z = z0 + dz;
    for (let y = 2; y < W.H - 3; y++) {
      const i = B[W.get(x, y, z)];
      if (!i || i.name !== want || !open(W.get(x, y + 1, z)) || !open(W.get(x, y + 2, z))) continue;
      let roof = false; for (let k = 3; k < 8; k++) if (solid(W.get(x, y + k, z))) { roof = true; break; }
      if (!roof) continue;
      for (const [ddx, ddz] of [[1,0],[-1,0],[0,1],[0,-1]]) {
        let n = 0;
        while (n < 30 && open(W.get(x + ddx * (n + 1), y, z + ddz * (n + 1))) && open(W.get(x + ddx * (n + 1), y + 1, z + ddz * (n + 1)))
               && solid(W.get(x + ddx * (n + 1), y - 1, z + ddz * (n + 1)))) n++;
        cands.push([n, x, y, z, ddx, ddz]);
      }
    }
  }
  cands.sort((a, b) => b[0] - a[0]);
  const res = [];
  for (const [n, x, y, z, ddx, ddz] of cands) {
    if (n < 5 || res.length >= 3) break;
    if (res.some(r => Math.abs(r[0] - x) + Math.abs(r[2] - z) < 25)) continue;
    res.push([x + 0.5 - ddx * 0.3, y, z + 0.5 - ddz * 0.3, Math.atan2(ddx, -ddz), n]);
  }
  return res;
}"""
wants = sys.argv[3].split(",") if len(sys.argv) > 3 else ["red_bed", "black_concrete", "polished_andesite", "bookshelf", "spruce_door"]
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/google-chrome",
                           args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    page = b.new_page(viewport={"width": 960, "height": 540})
    logs = []
    page.on("pageerror", lambda e: logs.append("PAGE ERROR " + str(e)))
    page.goto("file://" + str(Path(path).resolve()))
    page.wait_for_function("!document.getElementById('go').disabled", timeout=300000)
    page.evaluate("window.__walk.play()")
    page.wait_for_timeout(3000)
    import os
    fixed = json.load(open(os.environ["SPOTS"])) if os.path.exists(os.environ.get("SPOTS", "")) else None
    found = {}
    for want in wants:
        spots = fixed[want] if fixed else page.evaluate(FIND, want)
        found[want] = spots
        print(want, spots)
        for n, (x, y, z, yaw, *_) in enumerate(spots[:3]):
            page.evaluate(f"""() => {{ const p = window.__walk.player; p.x={x}; p.y={y}; p.z={z}; p.vx=p.vy=p.vz=0;
                p.fly=true; p.yaw={yaw}; p.pitch=0.12; window.__walk.setTime(1); }}""")
            page.wait_for_timeout(7000)
            f = out / f"{want}_{n}.png"
            page.screenshot(path=str(f))
            print("  ", f, page.inner_text("#place") if page.query_selector("#place") else "")
    if not fixed and os.environ.get("SPOTS"): json.dump(found, open(os.environ["SPOTS"], "w"))
    print("errors:", logs[:5] or "none")
    b.close()
