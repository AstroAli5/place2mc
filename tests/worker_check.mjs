// The online rooms (worker/index.js), run locally in Cloudflare's own runtime (wrangler dev), checked with plain
// WebSocket clients: joining, moves, chat, building (kept for later, limited), names, notes (yours, reports, a day's
// limit), races and the board, tag (a 6-second round here), limits (per player, per address, a full room, big
// messages), other websites refused, and the list of places people ask for (with a small local "site").
//
//   node tests/worker_check.mjs        (needs: cd worker && npm install)
//   node tests/worker_check.mjs app    the same against the place2mc app's rooms (Wi-Fi), which speak the same language;
//                                      the online-only parts (limits per address, the board over HTTP, place requests)
//                                      are left out
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const APP = process.argv[2] === "app";
const PORT = APP ? 8792 : 8790, SITE = 8799, base = `http://127.0.0.1:${PORT}`;
const fails = [];
const check = (ok, what) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) fails.push(what); };

// another server already on the port would answer instead of this code: stop
try { await fetch(base + "/health"); console.log(`FAIL something already answers on port ${PORT}: stop it first`); process.exit(1); } catch (e) {}
// a tiny stand-in for the public site: its places.json lists one place
const site = createServer((req, res) => {
  res.setHeader("Content-Type", "application/json");
  res.end(JSON.stringify(req.url.endsWith("places.json") ? [{ id: "monaco", name: "Monaco", lat: 43.7384, lon: 7.4246, radius: 400 }] : {}));
}).listen(SITE);
const dir = fileURLToPath(new URL("../worker/", import.meta.url));
const dev = APP
  ? spawn("python3", ["../place2mc_app.py", "--no-browser", "--port", String(PORT), "--library", "/tmp/place2mc-app-test-" + process.pid],
          { cwd: dir, stdio: "pipe", env: { ...process.env, PLACE2MC_TAG_SECONDS: "6" } })
  : spawn("npx", ["wrangler", "dev", "--port", String(PORT), "--ip", "127.0.0.1", "--var", "DEV:1", "--var", "TAG_SECONDS:6",
      "--var", `SITE_URL:http://127.0.0.1:${SITE}/`, "--persist-to", "/tmp/place2mc-worker-test-" + process.pid], { cwd: dir, stdio: "pipe" });
let ready = false;
dev.stdout.on("data", d => { if (String(d).includes(APP ? "is running at" : "Ready on")) ready = true; });
for (let i = 0; i < 120 && !ready; i++) await sleep(250);

class Player {
  constructor(room = "/p/test", ip = "1.1.1.1", origin) {
    this.inbox = [];
    this.ws = new WebSocket(`ws://127.0.0.1:${PORT}/ws?room=${encodeURIComponent(room)}&devip=${ip}`, origin ? { headers: { Origin: origin } } : undefined);
    this.ws.onmessage = e => this.inbox.push(JSON.parse(e.data));
    this.shut = new Promise(r => this.ws.onclose = e => r(e.code));
    this.open = new Promise((r, j) => { this.ws.onopen = r; this.ws.onerror = j; });
    this.open.catch(() => {});                          // a refused connection is checked by its close
  }
  get closed() { return Promise.race([this.shut, sleep(5000).then(() => "still open after 5 s")]); }   // 5 s from now
  send(obj) { this.ws.send(typeof obj === "string" ? obj : JSON.stringify(obj)); }
  async hi(n, k) { await this.open; this.send({ t: "hi", n, c: "#3fa34d", k }); return this.wait("welcome"); }
  async wait(t, test = () => true, ms = 3000) {
    for (let i = 0; i < ms / 20; i++) {
      const m = this.inbox.find(m => m.t === t && test(m));
      if (m) { this.inbox.splice(this.inbox.indexOf(m), 1); return m; }
      await sleep(20);
    }
    return null;
  }
  take(t) { const out = this.inbox.filter(m => m.t === t); this.inbox = this.inbox.filter(m => m.t !== t); return out; }
}
const KEY_A = "a".repeat(32), KEY_B = "b".repeat(32), KEY_C = "c".repeat(32);
try {
  check(ready, APP ? "the app's rooms start" : "the rooms start in Cloudflare's runtime (wrangler dev)");
  if (!APP) {
    check((await (await fetch(base + "/health")).text()).includes("ok"), "the server answers");
    check((await fetch(base + "/health", { headers: { Origin: "https://evil.example" } })).status === 403, "a page from another website is refused");
  }

  const A = new Player(), wa = await A.hi("Ali", KEY_A);
  check(wa && wa.players.length === 0 && wa.edits.length === 0 && wa.notes.length === 0 && wa.tag === null, "the first one in gets an empty room");
  const B = new Player("/p/test", "2.2.2.2"), wb = await B.hi("Sam", KEY_B);
  check(wb && wb.players.length === 1 && wb.players[0][1] === "Ali", "the next one sees who is there");
  check(!!await A.wait("join", m => m.n === "Sam"), "and the first is told (to send where they are)");

  A.send({ t: "p", v: [10.5, 70, 20.25, 1.5, -0.2, 1] });
  const s = await B.wait("s");
  check(s && s.p[0][0] === wa.id && s.p[0][3] === 20.25, "a move is passed straight on");
  check(!(await A.wait("s", () => true, 300)), "not back to the one who moved");
  A.send({ t: "p", v: [1, 2, "x", 0, 0, 0] });
  check(!(await B.wait("s", () => true, 300)), "a move that is not numbers is dropped");

  A.send({ t: "say", x: "hi  there\nyou nazi" });
  const said = await B.wait("say");
  check(said && said.x === "hi there you ****", `chat arrives, tidied and with the ugly word masked (${said && said.x})`);

  for (let i = 0; i < 3; i++) A.send({ t: "b", e: [100 + i, 70, 100, "stone{}"] });
  await sleep(300);
  check(B.take("b").length === 3, "building is passed on");
  A.send({ t: "b", e: [-1, 70, 100, "stone{}"] });
  await sleep(200);
  check(B.take("b").length === 0, "a block off the map is dropped");
  await sleep(1000);
  for (let i = 0; i < 20; i++) A.send({ t: "b", e: [200 + i, 70, 100, "dirt{}"] });
  await sleep(400);
  const got = B.take("b").length;
  check(got === 5, `at most 5 blocks a second from one player (${got} of 20)`);

  B.send({ t: "name", n: "n1gger" });
  check(!!await B.wait("err"), "an ugly name is refused");
  B.send({ t: "name", n: "Samir" });
  check(!!await A.wait("name", m => m.n === "Samir" && m.was === "Sam"), "a new name is told to everyone");

  A.send({ t: "note", x: "Best view of the harbour", at: [12.3, 70, 21.7] });
  const na = await A.wait("note"), nb = await B.wait("note");
  check(na && na.note.mine && nb && !nb.note.mine && nb.note.x === "Best view of the harbour", "a note shows for everyone (yours marked yours)");
  A.send({ t: "note", x: "kys", at: [1, 1, 1] });
  check(!!await A.wait("err"), "an ugly note is refused");
  const C = new Player("/p/test", "3.3.3.3"), wc = await C.hi("Lee", KEY_C);
  check(wc && wc.edits.length >= 8 && wc.notes.length === 1, `someone who comes later sees the building and the note (${wc && wc.edits.length} blocks)`);
  B.send({ t: "unnote", id: na.note.id });
  await sleep(300);
  check(A.take("unnote").length === 0, "you cannot take someone else's note away");
  B.send({ t: "report", id: na.note.id }); C.send({ t: "report", id: na.note.id });
  await sleep(300);
  check(A.take("unnote").length === 0, "two reports do not hide a note");
  const D = new Player("/p/test", "4.4.4.4"); await D.hi("Dee", "d".repeat(32));
  D.send({ t: "report", id: na.note.id });
  check(!!await A.wait("unnote", m => m.id === na.note.id), "three reports hide it");
  const E = new Player("/p/test", "5.5.5.5"), we = await E.hi("Eve", "e".repeat(32));
  check(we && we.notes.length === 0, "and it stays hidden for newcomers");
  A.send({ t: "note", x: "mine", at: [2, 70, 2] });
  const mine = await A.wait("note");
  A.send({ t: "unnote", id: mine.note.id });
  check(!!await B.wait("unnote", m => m.id === mine.note.id), "you can take your own note away");
  let refused = false;
  for (let i = 0; i < 9; i++) { A.send({ t: "note", x: `n${i}`, at: [3, 70, 3] }); }
  refused = !!await A.wait("err", m => /a day/.test(m.x));
  check(refused, "10 notes a day from one player, then no more");

  A.send({ t: "race", to: "Casino", ms: 5000, dist: 300 });
  check(!!await A.wait("err", m => /faster than anyone/.test(m.x)), "an impossible race time is not counted");
  A.send({ t: "race", to: "Casino", ms: 90000, dist: 300 });
  const ra = await A.wait("board");
  check(ra && ra.rank === 1 && ra.top[0][0] === "Ali", "a race time goes on the board");
  B.send({ t: "race", to: "Casino", ms: 70000, dist: 300 });
  const rb = await B.wait("board");
  check(rb && rb.rank === 1 && rb.top.map(t => t[0]).join() === "Samir,Ali", "a faster one goes above it");
  A.send({ t: "race", to: "Casino", ms: 95000, dist: 300 });
  const ra2 = await A.wait("board");
  check(ra2 && ra2.best === 90000 && ra2.top.length === 2, "a slower try keeps your best");
  if (!APP) {
    const board = await (await fetch(base + "/api/board?room=/p/test&to=Casino")).json();
    check(JSON.stringify(board) === JSON.stringify([["Samir", 70000], ["Ali", 90000]]), "the board can be read by anyone");
  }
  B.send({ t: "board", to: "Casino" });
  const shown = await B.wait("board");
  check(shown && shown.top.length === 2 && shown.top[0][0] === "Samir", "/board shows the fastest");

  // tag
  for (const p of [C, D, E]) p.ws.close();
  await sleep(400);
  A.inbox = []; B.inbox = [];
  A.send({ t: "tag" });
  const tg = await A.wait("tag"), tgb = await B.wait("tag");
  check(tg && tgb && [wa.id, wb.id].includes(tg.it) && tg.left === 6000, "tag starts: someone is it");
  const [it, other, itP, otherP] = tg.it === wa.id ? [A, B, wa, wb] : [B, A, wb, wa];
  it.send({ t: "p", v: [0, 70, 0, 0, 0, 0] }); other.send({ t: "p", v: [10, 70, 0, 0, 0, 0] });
  await sleep(3200);
  other.send({ t: "tagged", id: itP.id });
  it.send({ t: "tagged", id: otherP.id });
  await sleep(300);
  check(A.take("tagged").length === 0, "too far away, or not it: no catch");
  other.send({ t: "p", v: [1.5, 70, 0.5, 0, 0, 0] });
  await sleep(100);
  it.send({ t: "tagged", id: otherP.id });
  const caught = await A.wait("tagged");
  check(caught && caught.it === otherP.id, "it catches someone close: they are it");
  it.send({ t: "p", v: [1.5, 70, 1, 0, 0, 0] });
  other.send({ t: "tagged", id: itP.id });
  await sleep(300);
  check(A.take("tagged").length === 0, "no catching back at once");
  const end = await A.wait("tagend", () => true, 6000);
  check(end && end.results.length === 2 && end.results[0][1] <= end.results[1][1], `after the round, who was it least comes first (${JSON.stringify(end && end.results)})`);

  // limits
  if (!APP) {
  const same = [1, 2, 3].map(() => new Player("/p/limits", "9.9.9.9"));
  await Promise.all(same.map((p, i) => p.hi("x" + i)));
  same.push(new Player("/p/limits", "9.9.9.9"));                // three are in: now one more, saying hello like a page
  await same[3].open;
  same[3].send({ t: "hi", n: "fourth" });
  const turned = await same[3].wait("full", m => /Too many/.test(m.x)), shutCode = await same[3].closed;
  check(!!turned && shutCode === 4001, `a 4th player from one address is turned away (told: ${!!turned}, closed: ${shutCode}, got: ${JSON.stringify(same[3].inbox).slice(0, 120)})`);
  }
  const crowd = [];
  for (let i = 0; i < 32; i++) crowd.push(new Player("/p/crowd", `10.0.${i}.1`));
  await Promise.all(crowd.map((p, i) => p.hi("p" + i)));
  crowd.push(new Player("/p/crowd", "10.0.99.1"));               // 32 are in: now one more
  await crowd[32].open;
  crowd[32].send({ t: "hi", n: "33rd" });
  check(!!await crowd[32].wait("full", m => /full/.test(m.x)) && await crowd[32].closed === 4001, "the 33rd player in a place is told it is full, and let go");
  crowd[0].ws.close();
  await sleep(300);
  const late = new Player("/p/crowd", "10.0.98.1");
  check(!!await late.hi("late"), "when someone leaves, there is room again");
  for (const p of crowd) p.ws.close();
  const F = new Player("/p/flood", "7.7.7.7"), G = new Player("/p/flood", "8.8.8.8");
  await F.hi("F"); await G.hi("G");
  await sleep(1100);
  for (let i = 0; i < 300; i++) F.send({ t: "say", x: "spam" });
  await sleep(1500);
  const spam = G.take("say").length;
  check(spam > 0 && spam <= 80, `300 messages at once: at most 40 a second get through (${spam})`);
  const floodClose = await F.closed;
  check(floodClose === 1008, `and someone who keeps flooding is cut off (${floodClose})`);
  const H = new Player("/p/flood", "7.7.7.8"); await H.hi("H");
  H.send("x".repeat(5000));
  check(await H.closed === 1009, "a message over 4 KB ends the connection");
  // a browser page on another website sends its Origin (Node's own WebSocket cannot, so this is a raw request)
  const { request } = await import("node:http");
  const status = await new Promise(r => request({ host: "127.0.0.1", port: PORT, path: "/ws?room=/p/test", headers: {
    Connection: "Upgrade", Upgrade: "websocket", "Sec-WebSocket-Version": "13", "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ==",
    Origin: "https://evil.example" } }).on("response", res => r(res.statusCode)).on("upgrade", () => r(101)).on("error", e => r(String(e))).end());
  check(status === 403, `a page from another website cannot join a room (${status})`);

  // places people ask for (online only)
  if (APP) throw "done";
  const ask = (body, ip = "20.0.0.1") => fetch(`${base}/api/requests?devip=${ip}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(async r => [r.status, await r.json()]);
  let [code, ans] = await ask({ lat: 43.7390, lon: 7.4250, name: "Monte Carlo" });
  check(code === 200 && ans.have && ans.have.id === "monaco", "asking for a place already on the site points to it");
  [code, ans] = await ask({ lat: 30.0444, lon: 31.2357, name: "Cairo" });
  check(code === 200 && ans.asked && ans.asked.name === "Cairo", "a new place is put on the list");
  [code, ans] = await ask({ lat: 30.0450, lon: 31.2360, name: "Tahrir Square" }, "20.0.0.2");
  check(code === 200 && ans.waiting && ans.waiting.name === "Cairo", "one just next to a waiting one joins it");
  for (const [lat, n] of [[48.85, "Paris"], [51.5, "London"]]) await ask({ lat, lon: 2, name: n });
  [code, ans] = await ask({ lat: 40.7, lon: -74, name: "New York" });
  check(code === 429, "3 new places a day from one address");
  [code, ans] = await ask({ lat: 1, lon: 2, name: "Nazi base" }, "20.0.0.3");
  check(code === 400, "an ugly name is refused");
  [code, ans] = await ask({ lat: 100, lon: 2, name: "x" }, "20.0.0.3");
  check(code === 400, "a point off the globe is refused");
  const list = await (await fetch(base + "/api/requests")).json();
  check(list.map(r => r.name).join() === "Cairo,Paris,London", `the list for the site's builder: ${list.map(r => r.name).join(", ")}`);
  const pre = await fetch(base + "/api/requests", { method: "OPTIONS", headers: { Origin: "http://127.0.0.1:8000", "Access-Control-Request-Method": "POST" } });
  check(pre.status === 204 && pre.headers.get("Access-Control-Allow-Origin") === "http://127.0.0.1:8000", "the site's pages may ask (CORS)");
} catch (e) {
  if (e !== "done") check(false, "crashed: " + (e.stack || e));
} finally {
  dev.kill("SIGINT");
  site.close();
}
console.log("worker_check:", fails.length ? `${fails.length} FAILED` : "all OK");
process.exit(fails.length ? 1 : 0);
