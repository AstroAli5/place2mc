// place2mc Earth for Bedrock Dedicated Server: the pack's script.
//
// Players type /place2mc:go <place>, /place2mc:where or /place2mc:help. The script tells earth.py (which runs the
// server and reads its console) with a line "place2mc ask {...}", and earth.py builds the place with place2mc.py.
// It then sends the place here, 80 x 80 blocks at a time, as /scriptevent messages from the server console:
//   place2mc:job <id> <x> <y> <z>   a part begins, its north-west bottom corner at x y z
//   place2mc:data d<text>           the next piece of its JSON, as base64url after a "d" (a message holds at most
//                                   2048 characters, and the game reads [, @ and others in it as command syntax)
//   place2mc:run <id>               all of it is here: fill it in, then say "place2mc placed {...}"
// and also place2mc:tp, place2mc:say, place2mc:join (sea walls between places become water), place2mc:ping and
// place2mc:probe. Every few seconds the script says where everyone is ("place2mc where [...]"), so that earth.py
// can build the place next to anyone who nears the edge of one.
import {
  world,
  system,
  BlockPermutation,
  BlockVolume,
  CommandPermissionLevel,
  CustomCommandParamType,
  CustomCommandStatus,
} from "@minecraft/server";

const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
const DIGIT = {};
for (let i = 0; i < B64.length; i++) DIGIT[B64[i]] = i;
const URL64 = {};
"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".split("").forEach((c, i) => (URL64[c] = i));
const EXPLORER = "place2mc_explorer";

// base64url (no padding) of UTF-8 back to text
function decode(text) {
  const bytes = [];
  let acc = 0,
    bits = 0;
  for (let i = 0; i < text.length; i++) {
    const v = URL64[text[i]];
    if (v === undefined) continue;
    acc = ((acc << 6) | v) & 0xffffff;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((acc >> bits) & 255);
    }
  }
  const out = [];
  for (let i = 0; i < bytes.length; ) {
    const b = bytes[i++];
    let c;
    if (b < 0x80) c = b;
    else if (b < 0xe0) c = ((b & 31) << 6) | (bytes[i++] & 63);
    else if (b < 0xf0) c = ((b & 15) << 12) | ((bytes[i++] & 63) << 6) | (bytes[i++] & 63);
    else c = ((b & 7) << 18) | ((bytes[i++] & 63) << 12) | ((bytes[i++] & 63) << 6) | (bytes[i++] & 63);
    out.push(String.fromCodePoint(c));
  }
  return out.join("");
}
const WORDS = 8; // a place's name: up to this many words after /place2mc:go

function say(kind, data) {
  console.log(`place2mc ${kind} ${JSON.stringify(data)}`);
}

function who(entity) {
  if (!entity) return "c";
  if (entity.typeId === "minecraft:player") return `p:${entity.name}`;
  return `e:${entity.id}`;
}

function find(id) {
  if (id.startsWith("p:")) return world.getPlayers({ name: id.slice(2) })[0];
  if (id.startsWith("e:")) return world.getEntity(id.slice(2));
  return undefined;
}

// ------------------------------------------------------------------------------------------------ commands
system.beforeEvents.startup.subscribe((init) => {
  const registry = init.customCommandRegistry;
  const words = [];
  for (let i = 1; i <= WORDS; i++) words.push({ type: CustomCommandParamType.String, name: `word${i}` });
  registry.registerCommand(
    {
      name: "place2mc:go",
      description: "Build any place on Earth and go there: /place2mc:go Eiffel Tower",
      permissionLevel: CommandPermissionLevel.Any,
      cheatsRequired: false,
      optionalParameters: words,
    },
    (origin, ...parts) => {
      const q = parts.filter((p) => p !== undefined && p !== "").join(" ");
      say("ask", { kind: "go", who: who(origin.sourceEntity), q });
      return { status: CustomCommandStatus.Success, message: q ? `Looking for ${q}...` : "" };
    }
  );
  registry.registerCommand(
    {
      name: "place2mc:where",
      description: "Your latitude and longitude",
      permissionLevel: CommandPermissionLevel.Any,
      cheatsRequired: false,
    },
    (origin) => {
      const e = origin.sourceEntity;
      if (e) say("ask", { kind: "where", who: who(e), x: e.location.x, z: e.location.z });
      return { status: CustomCommandStatus.Success };
    }
  );
  registry.registerCommand(
    {
      name: "place2mc:help",
      description: "How place2mc Earth works",
      permissionLevel: CommandPermissionLevel.Any,
      cheatsRequired: false,
    },
    () => ({
      status: CustomCommandStatus.Success,
      message:
        "place2mc Earth: /place2mc:go and any place on Earth (Eiffel Tower, or 48.8584, 2.2945) builds it where it " +
        "really is and takes you there. Near the edge of a place, the next one is built for you. " +
        "/place2mc:where gives your latitude and longitude.",
    })
  );
});

// ------------------------------------------------------------------------------------------------ building
let job = null; // { id, origin, parts }
const queue = [];
let busy = false;

function loaded(dim, x0, z0, w, d, y) {
  for (let x = x0; x < x0 + w; x += 16) {
    for (let z = z0; z < z0 + d; z += 16) {
      if (dim.getBlock({ x, y, z }) === undefined) return false;
    }
  }
  return dim.getBlock({ x: x0 + w - 1, y, z: z0 + d - 1 }) !== undefined;
}

// A part's blocks: its palette as the game's block permutations (undefined for a block the game does not know)
function permutations(part, report) {
  return part.data.palette.map(([name, states]) => {
    try {
      return BlockPermutation.resolve(name, states);
    } catch (e) {
      try {
        return BlockPermutation.resolve(name);
      } catch (e2) {
        report.unknown.push(name);
        return undefined;
      }
    }
  });
}

// The boxes of a part, one after the other: [x, y, z, dx, dy, dz, palette index] (7 numbers of 2 digits each)
function* boxes(part) {
  const text = part.data.boxes;
  for (let i = 0; i + 14 <= text.length; i += 14) {
    const v = [];
    for (let k = 0; k < 7; k++) v.push(DIGIT[text[i + 2 * k]] * 64 + DIGIT[text[i + 2 * k + 1]]);
    yield v;
  }
}

// The work runs as a job (system.runJob), which the game gives a slice of each tick, and goes on until it yields.
// Yielding only every SLICE milliseconds keeps the game ticking, and lets a part go in many times faster than
// yielding after every box.
const SLICE = 20;
let since = Date.now();
function due() {
  return Date.now() - since >= SLICE;
}
function* breathe() {
  yield;
  since = Date.now();
}

// Bedrock keeps structures at most 64 blocks across (as /structure does)
const SIDE = 64;

// The quick way: the part's blocks go into structures in memory, which the game then puts into the world whole,
// like /structure load. Water in kelp and seagrass goes in with them.
function* build(dim, part, report) {
  const [x0, y0, z0] = part.origin;
  const [w, h, d] = part.data.size;
  const palette = permutations(part, report);
  const wet = part.data.palette.map((p) => p[2] === 1);
  const nx = Math.ceil(w / SIDE),
    nz = Math.ceil(d / SIDE);
  const sw = Math.ceil(w / nx),
    sd = Math.ceil(d / nz);
  const manager = world.structureManager;
  const pieces = [];
  const name = part.id.toLowerCase().replace(/[^a-z0-9_]/g, "_");
  try {
    for (let j = 0; j < nz; j++)
      for (let i = 0; i < nx; i++) {
        const id = `place2mc:${name}_${i}_${j}`;
        try {
          manager.delete(id); // one left over from a part that failed half way
        } catch (e) {}
        const size = { x: Math.min(sw, w - i * sw), y: h, z: Math.min(sd, d - j * sd) };
        pieces.push({ x: i * sw, z: j * sd, structure: manager.createEmpty(id, size) });
      }
  } catch (e) {
    for (const piece of pieces) {
      try {
        manager.delete(piece.structure);
      } catch (e2) {}
    }
    report.how = `fill (no structures: ${e})`;
    yield* fill(dim, part, report);
    return;
  }
  try {
    for (const v of boxes(part)) {
      const perm = palette[v[6]];
      if (perm === undefined) continue;
      const water = wet[v[6]];
      for (let y = v[1]; y <= v[1] + v[4]; y++)
        for (let z = v[2]; z <= v[2] + v[5]; z++) {
          const row = nx * Math.floor(z / sd);
          for (let x = v[0]; x <= v[0] + v[3]; x++) {
            const piece = pieces[row + Math.floor(x / sw)];
            const at = { x: x - piece.x, y, z: z - piece.z };
            if (!water) piece.structure.setBlockPermutation(at, perm);
            else {
              try {
                piece.structure.setBlockPermutation(at, perm, true);
              } catch (e) {
                piece.structure.setBlockPermutation(at, perm);
              }
            }
          }
        }
      report.boxes++;
      if (due()) yield* breathe();
    }
    for (const piece of pieces) {
      world.structureManager.place(piece.structure, dim, { x: x0 + piece.x, y: y0, z: z0 + piece.z }, {
        includeEntities: false,
      });
      if (due()) yield* breathe();
    }
  } finally {
    for (const piece of pieces) {
      try {
        manager.delete(piece.structure);
      } catch (e) {}
    }
  }
  yield* finish(dim, part, report);
}

// The other way, if structures cannot be made: each box filled in the world (dimension.fillBlocks)
function* fill(dim, part, report) {
  const [x0, y0, z0] = part.origin;
  const palette = permutations(part, report);
  const wet = part.data.palette.map((p) => p[2] === 1);
  for (const v of boxes(part)) {
    const perm = palette[v[6]];
    if (perm === undefined) continue;
    const from = { x: x0 + v[0], y: y0 + v[1], z: z0 + v[2] };
    const to = { x: from.x + v[3], y: from.y + v[4], z: from.z + v[5] };
    dim.fillBlocks(new BlockVolume(from, to), perm);
    report.boxes++;
    if (wet[v[6]]) {
      for (let y = from.y; y <= to.y; y++)
        for (let z = from.z; z <= to.z; z++)
          for (let x = from.x; x <= to.x; x++) {
            const b = dim.getBlock({ x, y, z });
            if (b) b.setWaterlogged(true);
          }
    }
    if (due()) yield* breathe();
  }
  yield* finish(dim, part, report);
}

// Then the signs' text, and 16 of the part's blocks read back
function* finish(dim, part, report) {
  const [x0, y0, z0] = part.origin;
  for (const [x, y, z, lines] of part.data.signs) {
    const b = dim.getBlock({ x: x0 + x, y: y0 + y, z: z0 + z });
    const sign = b && b.getComponent("minecraft:sign");
    if (sign) {
      sign.setText(lines);
      report.signs++;
    }
    if (due()) yield* breathe();
  }
  for (const [x, y, z, p] of part.data.checks) {
    const b = dim.getBlock({ x: x0 + x, y: y0 + y, z: z0 + z });
    const want = part.data.palette[p][0];
    if (b && b.typeId === want) report.ok++;
    else if (!report.miss) report.miss = `${x0 + x} ${y0 + y} ${z0 + z}: ${want} wanted, ${b ? b.typeId : "not loaded"}`;
    report.of++;
  }
}

function start(part) {
  const dim = world.getDimension("overworld");
  const [x0, y0, z0] = part.origin;
  const [w, , d] = part.data.size;
  let waited = 0;
  const wait = system.runInterval(() => {
    waited++;
    if (!loaded(dim, x0, z0, w, d, y0)) {
      if (waited > 600) {
        system.clearRun(wait);
        say("failed", { id: part.id, error: "the area did not load in 30 s" });
        next();
      }
      return;
    }
    system.clearRun(wait);
    // load: the ticks spent waiting for the ground to load; fill: the ticks the filling took
    const report = { id: part.id, boxes: 0, signs: 0, ok: 0, of: 0, unknown: [], load: waited - 1, fill: 0 };
    const began = system.currentTick;
    report.how = world.structureManager ? "structures" : "fill";
    const steps = report.how === "structures" ? build(dim, part, report) : fill(dim, part, report);
    system.runJob(
      (function* () {
        try {
          yield* steps;
          report.fill = system.currentTick - began;
          say("placed", report);
        } catch (e) {
          say("failed", { id: part.id, error: String(e) });
        }
        next();
      })()
    );
  }, 1);
}

function next() {
  busy = false;
  if (queue.length) {
    busy = true;
    start(queue.shift());
  }
}

function join(args) {
  // barriers (the walls that keep each place's water in) between x1 y1 z1 and x2 y2 z2 become water
  const [x1, y1, z1, x2, y2, z2] = args.slice(0, 6).map(Number);
  const id = args[6] || "";
  const dim = world.getDimension("overworld");
  let waited = 0;
  const wait = system.runInterval(() => {
    waited++;
    if (!loaded(dim, Math.min(x1, x2), Math.min(z1, z2), Math.abs(x2 - x1) + 1, Math.abs(z2 - z1) + 1, y1)) {
      if (waited > 600) {
        system.clearRun(wait);
        say("joined", { id, filled: 0, error: "not loaded" });
      }
      return;
    }
    system.clearRun(wait);
    try {
      const done = dim.fillBlocks(new BlockVolume({ x: x1, y: y1, z: z1 }, { x: x2, y: y2, z: z2 }), "minecraft:water", {
        blockFilter: { includeTypes: ["minecraft:barrier"] },
      });
      say("joined", { id, filled: done.getCapacity() });
    } catch (e) {
      say("joined", { id, filled: 0, error: String(e) });
    }
  }, 1);
}

system.afterEvents.scriptEventReceive.subscribe((ev) => {
  const [space, what] = ev.id.split(":");
  if (space !== "place2mc") return;
  const msg = ev.message || "";
  const args = msg.split(" ");
  try {
    if (what === "job") {
      job = { id: args[0], origin: args.slice(1, 4).map(Number), parts: [] };
    } else if (what === "data") {
      if (job) job.parts.push(msg.slice(1));
    } else if (what === "run") {
      if (!job || job.id !== args[0]) {
        say("failed", { id: args[0], error: "no such part" });
        return;
      }
      const part = { id: job.id, origin: job.origin, data: JSON.parse(decode(job.parts.join(""))) };
      job = null;
      queue.push(part);
      if (!busy) next();
    } else if (what === "go") {
      say("ask", { kind: "go", who: who(ev.sourceEntity), q: msg });
    } else if (what === "tp") {
      const e = find(args[0]);
      if (e) {
        const rotation = args[4] !== undefined ? { x: 0, y: Number(args[4]) } : undefined;
        e.teleport({ x: Number(args[1]), y: Number(args[2]), z: Number(args[3]) }, rotation ? { rotation } : undefined);
      }
      say("moved", { who: args[0], ok: !!e });
    } else if (what === "say") {
      const e = find(args[0]);
      const text = decode(args[1] || "");
      if (e && e.typeId === "minecraft:player") e.sendMessage(text);
    } else if (what === "join") {
      join(args);
    } else if (what === "ping") {
      say("pong", { n: args[0] });
    } else if (what === "probe") {
      const [x, y, z] = args.map(Number);
      const b = world.getDimension("overworld").getBlock({ x, y, z });
      say("block", { x, y, z, type: b ? b.typeId : null });
    }
  } catch (e) {
    say("failed", { id: what, error: String(e) });
  }
});

// ------------------------------------------------------------------------------------------------ who is where
system.runInterval(() => {
  const at = [];
  for (const p of world.getPlayers()) at.push([`p:${p.name}`, p.location.x, p.location.y, p.location.z]);
  for (const e of world.getDimension("overworld").getEntities({ tags: [EXPLORER] }))
    at.push([`e:${e.id}`, e.location.x, e.location.y, e.location.z]);
  if (at.length) say("where", at);
}, 100);

world.afterEvents.playerSpawn.subscribe((ev) => {
  if (ev.initialSpawn)
    ev.player.sendMessage(
      "Welcome to place2mc Earth. Type /place2mc:go and any place on Earth, e.g. /place2mc:go Eiffel Tower"
    );
});

system.run(() => say("ready", {}));
