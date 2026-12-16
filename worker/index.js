// place2mc online: the rooms where people walk a place together, their notes, races and tag, and the list of places
// people asked for. A Cloudflare Worker with one Durable Object per place (the way the Stanford Simulator runs its
// rooms; ideas only, no code from it). The walk-through pages on the public site connect here over a WebSocket.
//
// Kept cheap enough for Cloudflare's free plan: no timers (a room sleeps between messages, "hibernation"), moves are
// passed straight on (outgoing messages are free), building is kept 24 hours and limited per player, and every
// limit below stops one person from using up the day.
//
// Messages (JSON): to the room  hi {n, c, k}  p {v: [x, y, z, yaw, pitch, flags]}  say {x}  b {e: [x, y, z, block]}
//   name {n}  note {x, at: [x, y, z]}  unnote {id}  report {id}  race {to, ms, dist}  board {to}  tag {}  tagged {id}
// from the room  welcome {id, players, edits, notes, tag}  join  bye  s {p}  say  b  name  note  unnote  board
//   tag {it, left, ids}  tagged {by, it}  tagend {results}  full  err {x}
import { DurableObject } from "cloudflare:workers";

const MAX_IN_ROOM = 32, PER_IP = 3, MAX_MESSAGE = 4096, PER_SECOND = 40, STRIKES = 200;
const EDITS_PER_SECOND = 5, EDITS_PER_DAY = 5000, EDIT_HOURS = 24;
const NOTE_LEN = 140, NOTES_PER_DAY = 10, MAX_NOTES = 300, HIDE_AT = 3;
const TAG_MS = 180000, TAG_REACH = 3, TAG_COOLDOWN = 3000;
const SPRINT = 5.7;                               // blocks a second: the fastest on foot (the game's 5.612)
const REQUESTS_PER_IP = 3, REQUESTS_PER_DAY = 25, REQUEST_DAYS = 7;
const COLOURS = ["#d9483b", "#3a7bd5", "#3fa34d", "#e0a83a", "#8e5bd0", "#2bb3b1", "#e0679f", "#7a7f87"];

// words nobody should see on a public site: names and notes with them are refused, chat has them masked
const RUDE = new RegExp(["n+[i1!|]+gg+(?:a|ah|er|uh|az|ers?)", "f+[a@]+gg?(?:ot|it|s)?\\b", "k+[i1]+k+e+s?\\b",
  "ch+[i1]+n+k+s?\\b", "sp+[i1]+c+s?\\b", "tr+[a@]+nn+(?:y|ies)\\b", "r+e+t+[a@]+r+d+s?\\b", "w+e+t+b+[a@]+c+k+",
  "\\bh+e+i+l+\\s+h+i+t+l+e+r", "\\bnazis?\\b", "\\bkkk\\b", "\\b1488\\b", "\\bkys\\b", "kill\\s+yo(?:u|ur)\\s*sel(?:f|ves)"]
  .join("|"), "i");
const tidy = (t, most) => typeof t === "string" ? t.replace(/[\u0000-\u001f\u007f]/g, " ").split(/\s+/).join(" ").trim().slice(0, most) : "";
const rude = t => RUDE.test(t) || RUDE.test(t.replace(/[\s._-]+/g, ""));   // as written, and with s.p.a.c.e.s squashed
const mask = t => rude(t) ? t.split(" ").map(w => rude(w) ? "*".repeat(w.length) : w).join(" ") : t;
const num = v => typeof v === "number" && Number.isFinite(v) && Math.abs(v) < 1e6;
const int = (v, lo, hi) => Number.isInteger(v) && v >= lo && v < hi;
async function hash(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].slice(0, 8).map(b => b.toString(16).padStart(2, "0")).join("");
}
const today = () => new Date().toISOString().slice(0, 10);

export class Room extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS edits (x INTEGER, y INTEGER, z INTEGER, k TEXT, at INTEGER, PRIMARY KEY (x, y, z))`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, x REAL, y REAL, z REAL, text TEXT,
      name TEXT, kh TEXT, ip TEXT, at INTEGER, reports TEXT DEFAULT '[]')`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS times (dest TEXT, kh TEXT, name TEXT, ms INTEGER, at INTEGER, PRIMARY KEY (dest, kh))`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS counts (what TEXT, who TEXT, day TEXT, n INTEGER, PRIMARY KEY (what, who, day))`);
    // after sleeping, the players are still connected: their ids come back from what each socket carries
    this.nextId = 1;
    for (const ws of ctx.getWebSockets()) { const a = ws.deserializeAttachment(); if (a?.id >= this.nextId) this.nextId = a.id + 1; }
  }

  players() { return this.ctx.getWebSockets().map(ws => [ws, ws.deserializeAttachment()]).filter(([, a]) => a?.joined); }
  send(ws, obj) { try { ws.send(JSON.stringify(obj)); } catch (e) { /* gone */ } }
  tell(obj, but) { const s = JSON.stringify(obj); for (const [ws] of this.players()) if (ws !== but) try { ws.send(s); } catch (e) {} }
  count(what, who, most) {                          // one more today; false if that is over the limit
    const day = today(), row = this.sql.exec("SELECT n FROM counts WHERE what = ? AND who = ? AND day = ?", what, who, day).toArray()[0];
    if ((row?.n ?? 0) >= most) return false;
    this.sql.exec("INSERT INTO counts VALUES (?, ?, ?, 1) ON CONFLICT (what, who, day) DO UPDATE SET n = n + 1", what, who, day);
    this.sql.exec("DELETE FROM counts WHERE day < ?", day);
    return true;
  }
  notes(kh) {
    return this.sql.exec("SELECT id, x, y, z, text, name, kh, reports FROM notes ORDER BY id").toArray()
      .filter(r => JSON.parse(r.reports).length < HIDE_AT)
      .map(r => ({ id: r.id, at: [r.x, r.y, r.z], x: r.text, n: r.name, mine: !!kh && r.kh === kh }));
  }
  board(dest) {
    return this.sql.exec("SELECT name, ms FROM times WHERE dest = ? ORDER BY ms, at LIMIT 10", dest).toArray().map(r => [r.name, r.ms]);
  }

  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/board") return Response.json(this.board(tidy(url.searchParams.get("to") ?? "", 80)));
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") return new Response("a WebSocket", { status: 426 });
    // every open connection counts, joined or not, so many opened at the same moment cannot slip past the limits
    const ip = request.headers.get("X-Player-IP") || "local";
    const room = this.ctx.getWebSockets().map(w => w.deserializeAttachment()).filter(a => a && !a.gone && !a.turned);
    const [client, server] = Object.values(new WebSocketPair());
    this.ctx.acceptWebSocket(server);
    if (room.length >= MAX_IN_ROOM || room.filter(a => a.ip === ip).length >= PER_IP) {
      server.serializeAttachment({ ip, turned: true });
      this.send(server, { t: "full", x: room.length >= MAX_IN_ROOM ? `This place is full (${MAX_IN_ROOM} players). Try again later.`
                                                                 : "Too many players from one network here. Try again later." });
      server.close(4001, "full");
    } else server.serializeAttachment({ ip, joined: false, sec: 0, cnt: 0, strikes: 0, esec: 0, ecnt: 0 });
    return new Response(null, { status: 101, webSocket: client });
  }

  async webSocketMessage(ws, msg) {
    if (typeof msg !== "string" || msg.length > MAX_MESSAGE) return ws.close(1009, "too big");
    const a = ws.deserializeAttachment();
    if (!a) return;
    if (a.turned) return ws.close(4001, "full");                // turned away: whatever it says, it goes
    const sec = Math.floor(Date.now() / 1000);
    if (sec !== a.sec) { a.sec = sec; a.cnt = 0; }
    if (++a.cnt > PER_SECOND) {
      if (++a.strikes > STRIKES) return ws.close(1008, "too many messages");
      return ws.serializeAttachment(a);
    }
    let m;
    try { m = JSON.parse(msg); } catch (e) { return; }
    if (!m || typeof m.t !== "string") return;
    if (m.t === "hi" && !a.joined) {
      const n = tidy(m.n, 24);
      a.n = n && !rude(n) ? n : "Player";
      a.c = /^#[0-9a-f]{6}$/i.test(m.c ?? "") ? m.c : COLOURS[this.nextId % COLOURS.length];
      a.kh = typeof m.k === "string" && /^[0-9a-f]{16,64}$/.test(m.k) ? await hash("key:" + m.k) : null;
      a.id = this.nextId++;
      a.joined = true;
      ws.serializeAttachment(a);
      const others = this.players().filter(([w]) => w !== ws).map(([, o]) => [o.id, o.n, o.c]);
      const edits = this.sql.exec("SELECT x, y, z, k FROM edits WHERE at > ? ORDER BY at", Date.now() - EDIT_HOURS * 3600000)
        .toArray().map(r => [r.x, r.y, r.z, r.k]);
      this.send(ws, { t: "welcome", id: a.id, players: others, edits, notes: this.notes(a.kh), tag: await this.tagState() });
      return this.tell({ t: "join", id: a.id, n: a.n, c: a.c }, ws);   // the others answer with where they are
    }
    if (!a.joined) return;
    switch (m.t) {
      case "p": {                                    // straight on to the others: no timer, so the room can sleep
        if (!Array.isArray(m.v) || m.v.length !== 6 || !m.v.every(num)) return;
        a.v = m.v.map(x => Math.round(x * 1000) / 1000);
        ws.serializeAttachment(a);
        return this.tell({ t: "s", p: [[a.id, ...a.v]] }, ws);
      }
      case "say": {
        const x = mask(tidy(m.x, 200));
        if (x) this.tell({ t: "say", id: a.id, n: a.n, x }, ws);
        return ws.serializeAttachment(a);
      }
      case "b": {
        const e = m.e;
        if (!Array.isArray(e) || e.length !== 4 || !int(e[0], 0, 100000) || !int(e[1], 0, 4096) || !int(e[2], 0, 100000)
            || typeof e[3] !== "string" || e[3].length > 300) return;
        if (sec !== a.esec) { a.esec = sec; a.ecnt = 0; }
        if (++a.ecnt > EDITS_PER_SECOND) return ws.serializeAttachment(a);
        ws.serializeAttachment(a);
        this.tell({ t: "b", id: a.id, e }, ws);
        if (this.count("edit", "room", EDITS_PER_DAY))  // kept for whoever comes later (a day, and so many a day)
          this.sql.exec("INSERT OR REPLACE INTO edits VALUES (?, ?, ?, ?, ?)", e[0], e[1], e[2], e[3], Date.now());
        return;
      }
      case "name": {
        const n = tidy(m.n, 24);
        if (!n || rude(n)) return this.send(ws, { t: "err", x: "Pick another name." });
        const was = a.n;
        a.n = n;
        ws.serializeAttachment(a);
        return this.tell({ t: "name", id: a.id, n, was });
      }
      case "note": {                                 // a note left at a spot, for everyone who comes later
        const x = tidy(m.x, NOTE_LEN), at = m.at;
        if (!x || !Array.isArray(at) || at.length !== 3 || !at.every(num)) return;
        if (rude(x)) return this.send(ws, { t: "err", x: "That note was not posted." });
        if (!this.count("note", a.kh || a.ip, NOTES_PER_DAY)) return this.send(ws, { t: "err", x: `${NOTES_PER_DAY} notes a day here, at most.` });
        const id = this.sql.exec("INSERT INTO notes (x, y, z, text, name, kh, ip, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
          ...at.map(v => Math.round(v * 10) / 10), x, a.n, a.kh, a.ip, Date.now()).one().id;
        this.sql.exec("DELETE FROM notes WHERE id NOT IN (SELECT id FROM notes ORDER BY id DESC LIMIT ?)", MAX_NOTES);
        const note = { id, at: at.map(v => Math.round(v * 10) / 10), x, n: a.n };
        for (const [w, o] of this.players()) this.send(w, { t: "note", note: { ...note, mine: o.kh === a.kh && !!a.kh } });
        return;
      }
      case "unnote": {                               // take your own note away
        if (!int(m.id, 1, 1e12) || !a.kh) return;
        if (this.sql.exec("DELETE FROM notes WHERE id = ? AND kh = ? RETURNING id", m.id, a.kh).toArray().length)
          this.tell({ t: "unnote", id: m.id });
        return;
      }
      case "report": {                               // three people say a note is bad: it goes
        if (!int(m.id, 1, 1e12)) return;
        const row = this.sql.exec("SELECT reports FROM notes WHERE id = ?", m.id).toArray()[0];
        if (!row) return;
        const by = new Set(JSON.parse(row.reports));
        by.add(a.kh || a.ip);
        this.sql.exec("UPDATE notes SET reports = ? WHERE id = ?", JSON.stringify([...by]), m.id);
        if (by.size >= HIDE_AT) this.tell({ t: "unnote", id: m.id });
        return this.send(ws, { t: "err", x: "Thanks: the note was reported." });
      }
      case "race": {                                 // a race to a named place: the fastest ten, on foot
        const to = tidy(m.to, 80), ms = m.ms, dist = m.dist;
        if (!to || !int(ms, 1, 3600000) || !num(dist) || dist < 10 || !a.kh) return;
        if (ms < dist / SPRINT * 1000) return this.send(ws, { t: "err", x: "That was faster than anyone can run: not counted." });
        const old = this.sql.exec("SELECT ms FROM times WHERE dest = ? AND kh = ?", to, a.kh).toArray()[0];
        if (!old || ms < old.ms)
          this.sql.exec("INSERT OR REPLACE INTO times VALUES (?, ?, ?, ?, ?)", to, a.kh, a.n, ms, Date.now());
        this.sql.exec("DELETE FROM times WHERE dest = ? AND kh NOT IN (SELECT kh FROM times WHERE dest = ? ORDER BY ms, at LIMIT 100)", to, to);
        const top = this.board(to), best = this.sql.exec("SELECT ms FROM times WHERE dest = ? AND kh = ?", to, a.kh).one().ms;
        const rank = this.sql.exec("SELECT COUNT(*) AS n FROM times WHERE dest = ? AND ms < ?", to, best).one().n + 1;
        return this.send(ws, { t: "board", to, top, rank, best, ms });
      }
      case "board": return this.send(ws, { t: "board", to: tidy(m.to, 80), top: this.board(tidy(m.to, 80)) });
      case "tag": return this.tagStart(a);
      case "tagged": return this.tagged(a, m.id);
    }
  }

  async webSocketClose(ws) { await this.left(ws); }
  async webSocketError(ws) { await this.left(ws); }
  async left(ws) {
    const a = ws.deserializeAttachment();
    if (!a || a.gone) return;
    a.gone = true;
    const was = a.joined;
    a.joined = false;
    ws.serializeAttachment(a);
    if (!was) return;
    this.tell({ t: "bye", id: a.id, n: a.n }, ws);
    const g = await this.ctx.storage.get("tag");
    if (!g) return;
    const rest = this.players().filter(([w]) => w !== ws).map(([, o]) => o.id);
    g.names[a.id] = a.n;
    if (rest.length < 2) { await this.ctx.storage.put("tag", g); return this.tagEnd(); }   // tag needs two
    if (g.it === a.id) {                             // "it" left: someone else is it
      g.time[a.id] = (g.time[a.id] || 0) + Date.now() - g.since;
      g.it = rest[Math.floor(Math.random() * rest.length)];
      g.since = Date.now();
      this.tell({ t: "tagged", by: null, it: g.it });
    }
    await this.ctx.storage.put("tag", g);
  }

  // tag: one player is "it" and passes it on by catching someone; after three minutes, who was "it" least wins
  async tagState() {
    const g = await this.ctx.storage.get("tag");
    return g ? { it: g.it, left: Math.max(0, g.ends - Date.now()) } : null;
  }
  async tagStart(a) {
    if (await this.ctx.storage.get("tag")) return;
    const ids = this.players().map(([, o]) => o.id);
    if (ids.length < 2) return this.tell({ t: "err", x: "Tag needs two players or more." });
    const ms = this.env.DEV === "1" && +this.env.TAG_SECONDS > 0 ? +this.env.TAG_SECONDS * 1000 : TAG_MS;   // short rounds in tests
    const g = { it: ids[Math.floor(Math.random() * ids.length)], since: Date.now(), ends: Date.now() + ms, time: {}, names: {} };
    await this.ctx.storage.put("tag", g);
    await this.ctx.storage.setAlarm(g.ends);
    this.tell({ t: "tag", it: g.it, left: ms, by: a.n });
  }
  async tagged(a, id) {
    const g = await this.ctx.storage.get("tag");
    if (!g || g.it !== a.id || !int(id, 1, 1e12) || Date.now() - g.since < TAG_COOLDOWN) return;
    const target = this.players().find(([, o]) => o.id === id)?.[1];
    if (!target?.v || !a.v || Math.hypot(target.v[0] - a.v[0], target.v[1] - a.v[1], target.v[2] - a.v[2]) > TAG_REACH) return;
    g.time[a.id] = (g.time[a.id] || 0) + Date.now() - g.since;
    g.names[a.id] = a.n;
    g.it = id;
    g.since = Date.now();
    await this.ctx.storage.put("tag", g);
    this.tell({ t: "tagged", by: a.id, it: id });
  }
  async alarm() { await this.tagEnd(); }
  async tagEnd() {
    const g = await this.ctx.storage.get("tag");
    if (!g) return;
    await this.ctx.storage.delete("tag");
    await this.ctx.storage.deleteAlarm();
    g.time[g.it] = (g.time[g.it] || 0) + Date.now() - g.since;
    const here = this.players().map(([, o]) => o);
    for (const o of here) g.time[o.id] = g.time[o.id] || 0;
    const name = id => here.find(o => o.id === +id)?.n || g.names[id] || "someone";
    const results = Object.entries(g.time).map(([id, ms]) => [name(id), ms]).sort((x, y) => x[1] - y[1]);
    this.tell({ t: "tagend", results });
  }
}

// the places people asked for with + on the globe: the site's builder makes them, a few a day
export class Requests extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY AUTOINCREMENT, lat REAL, lon REAL, name TEXT,
      full TEXT, ip TEXT, at INTEGER)`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS counts (who TEXT, day TEXT, n INTEGER, PRIMARY KEY (who, day))`);
  }
  async published() {                                // the places already on the site (checked every 10 minutes)
    if (this.cache && Date.now() - this.cache.at < (this.env.DEV === "1" ? 0 : 600000)) return this.cache.places;
    let places = [];
    try {
      const r = await fetch(new URL("places.json", this.env.SITE_URL).href, { cf: { cacheTtl: 300 } });
      if (r.ok) places = await r.json();
    } catch (e) { places = this.cache?.places ?? []; }
    this.cache = { at: Date.now(), places: Array.isArray(places) ? places : [] };
    return this.cache.places;
  }
  near(a, b, metres) {
    const dy = (a.lat - b.lat) * 111320, dx = (a.lon - b.lon) * 111320 * Math.cos(a.lat * Math.PI / 180);
    return Math.hypot(dx, dy) < metres;
  }
  async pending() {
    const have = await this.published(), old = Date.now() - REQUEST_DAYS * 86400000;
    this.sql.exec("DELETE FROM requests WHERE at < ?", old);
    return this.sql.exec("SELECT id, lat, lon, name, full, at FROM requests ORDER BY id").toArray()
      .filter(r => !have.some(p => this.near(r, p, Math.max(100, (p.radius || 400) - 100))));
  }
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method === "GET") return Response.json(await this.pending());
    let b;
    try { b = await request.json(); } catch (e) { return Response.json({ error: "JSON please" }, { status: 400 }); }
    const lat = b?.lat, lon = b?.lon, name = tidy(b?.name, 80), full = tidy(b?.full, 200);
    if (!num(lat) || !num(lon) || Math.abs(lat) > 85 || Math.abs(lon) > 180 || !name)
      return Response.json({ error: "A place with a name, a latitude and a longitude." }, { status: 400 });
    if (rude(name) || rude(full)) return Response.json({ error: "Pick another place." }, { status: 400 });
    const want = { lat, lon };
    const have = (await this.published()).find(p => this.near(want, p, Math.max(100, (p.radius || 400) - 100)));
    if (have) return Response.json({ have });
    const waiting = (await this.pending()).find(r => this.near(want, r, 300));
    if (waiting) return Response.json({ waiting });
    const ip = request.headers.get("X-Player-IP") || "local", day = today();
    const n = who => this.sql.exec("SELECT n FROM counts WHERE who = ? AND day = ?", who, day).toArray()[0]?.n ?? 0;
    if (n(ip) >= REQUESTS_PER_IP) return Response.json({ error: `${REQUESTS_PER_IP} new places a day from one place: try tomorrow.` }, { status: 429 });
    if (n("all") >= REQUESTS_PER_DAY) return Response.json({ error: "Enough new places for today: try tomorrow." }, { status: 429 });
    for (const who of [ip, "all"])
      this.sql.exec("INSERT INTO counts VALUES (?, ?, 1) ON CONFLICT (who, day) DO UPDATE SET n = n + 1", who, day);
    this.sql.exec("DELETE FROM counts WHERE day < ?", day);
    const id = this.sql.exec("INSERT INTO requests (lat, lon, name, full, ip, at) VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
      Math.round(lat * 1e6) / 1e6, Math.round(lon * 1e6) / 1e6, name, full, ip, Date.now()).one().id;
    return Response.json({ asked: { id, lat, lon, name } });
  }
}

// the front door: which pages may use it, and where each request goes
function allowed(origin, env) {
  if (!origin) return true;                          // not a browser page (a script): the limits still apply
  const list = (env.ALLOWED_ORIGINS || "").split(",").map(s => s.trim()).filter(Boolean);
  if (list.includes(origin)) return true;
  return env.DEV === "1" && /^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(origin);
}
function cors(origin, env, response) {
  const r = new Response(response.body, response);
  if (origin && allowed(origin, env)) {
    r.headers.set("Access-Control-Allow-Origin", origin);
    r.headers.set("Vary", "Origin");
  }
  return r;
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url), origin = request.headers.get("Origin");
    if (!allowed(origin, env)) return new Response("This server is for the place2mc site.", { status: 403 });
    if (request.method === "OPTIONS")
      return cors(origin, env, new Response(null, { status: 204, headers: {
        "Access-Control-Allow-Methods": "GET, POST", "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "86400" } }));
    const ip = (env.DEV === "1" && url.searchParams.get("devip")) || request.headers.get("CF-Connecting-IP") || "local";
    const pass = (stub, path) => {
      const headers = new Headers(request.headers);
      headers.set("X-Player-IP", ip);
      return stub.fetch(new Request(new URL(path + url.search, url.origin), { method: request.method, headers, body: request.body }));
    };
    const room = (url.searchParams.get("room") ?? "").slice(0, 200);
    if (url.pathname === "/ws") {
      if (!room) return new Response("which room?", { status: 400 });
      return pass(env.ROOMS.get(env.ROOMS.idFromName(room)), "/ws");
    }
    if (url.pathname === "/api/board" && room) return cors(origin, env, await pass(env.ROOMS.get(env.ROOMS.idFromName(room)), "/board"));
    if (url.pathname === "/api/requests" && (request.method === "GET" || request.method === "POST"))
      return cors(origin, env, await pass(env.REQUESTS.get(env.REQUESTS.idFromName("all")), "/requests"));
    if (url.pathname === "/" || url.pathname === "/health") return cors(origin, env, new Response("place2mc rooms: ok"));
    return cors(origin, env, new Response("not found", { status: 404 }));
  },
};
