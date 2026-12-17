// place2mc Earth for Bedrock Dedicated Server: the pack's script.
//
// Players type /place2mc:go <place>, /place2mc:goto <latitude> <longitude>, /place2mc:where or /place2mc:help. The script tells earth.py (which runs the
// server and reads its console) with a line "place2mc ask {...}", and earth.py builds the place with place2mc.py.
// It then sends the place here, 80 x 80 blocks at a time, as /scriptevent messages from the server console. The
// server runs about one console command a tick, so a part travels as few messages as it can: its blocks as one
// palette index per block, column by column, compressed with zlib, then base64url (a message holds at most 2048
// characters, and the game reads [, @ and others in it as command syntax):
//   place2mc:part <id> <x> <y> <z> <w> <d> <n> d<text>   a part begins, its north-west bottom corner at x y z,
//                                                        w by d blocks, in n pieces; this is the first
//   place2mc:data d<text>                                the next piece; after the n-th, the part goes in and the
//                                                        script says "place2mc placed {...}"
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

// base64url (no padding) to bytes
function bytesOf(text) {
  const out = new Uint8Array(Math.floor((text.length * 3) / 4) + 3);
  let n = 0,
    acc = 0,
    bits = 0;
  for (let i = 0; i < text.length; i++) {
    const v = URL64[text[i]];
    if (v === undefined) continue;
    acc = ((acc << 6) | v) & 0xffffff;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out[n++] = (acc >> bits) & 255;
    }
  }
  return out.subarray(0, n);
}

// UTF-8 bytes to text
function utf8(bytes) {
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

// base64url (no padding) of UTF-8 back to text
function decode(text) {
  return utf8(bytesOf(text));
}

// zlib's format (RFC 1950 around DEFLATE, RFC 1951), as Python's zlib.compress writes it, back to bytes
const LBASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
const LEXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
const DBASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073,
  4097, 6145, 8193, 12289, 16385, 24577];
const DEXTRA = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];
const ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];

// a canonical Huffman code from its code lengths: how many codes of each length, and the symbols in code order
function huffman(lengths, from, n) {
  const count = new Uint16Array(16);
  const symbol = new Uint16Array(n);
  for (let i = 0; i < n; i++) count[lengths[from + i]]++;
  count[0] = 0;
  const offset = new Uint16Array(16);
  for (let len = 1; len < 16; len++) offset[len] = offset[len - 1] + count[len - 1];
  for (let i = 0; i < n; i++) if (lengths[from + i]) symbol[offset[lengths[from + i]]++] = i;
  return { count, symbol };
}

function inflate(src) {
  if (src.length < 6 || (src[0] & 15) !== 8 || ((src[0] << 8) | src[1]) % 31) throw new Error("not zlib data");
  let pos = 2,
    buf = 0,
    have = 0;
  let out = new Uint8Array(Math.max(1 << 16, src.length * 16)),
    n = 0;
  function room(k) {
    if (n + k <= out.length) return;
    const bigger = new Uint8Array(Math.max(out.length * 2, n + k));
    bigger.set(out.subarray(0, n));
    out = bigger;
  }
  function bits(k) {
    while (have < k) {
      if (pos >= src.length) throw new Error("the data ends too soon");
      buf |= src[pos++] << have;
      have += 8;
    }
    const v = buf & ((1 << k) - 1);
    buf >>>= k;
    have -= k;
    return v;
  }
  function symbol(h) {
    let code = 0,
      first = 0,
      index = 0;
    for (let len = 1; len < 16; len++) {
      code |= bits(1);
      const count = h.count[len];
      if (code - count < first) return h.symbol[index + (code - first)];
      index += count;
      first = (first + count) << 1;
      code <<= 1;
    }
    throw new Error("a bad Huffman code");
  }
  const fixed = new Uint8Array(288 + 30);
  for (let i = 0; i < 144; i++) fixed[i] = 8;
  for (let i = 144; i < 256; i++) fixed[i] = 9;
  for (let i = 256; i < 280; i++) fixed[i] = 7;
  for (let i = 280; i < 288; i++) fixed[i] = 8;
  for (let i = 288; i < 318; i++) fixed[i] = 5;
  let last = 0;
  while (!last) {
    last = bits(1);
    const type = bits(2);
    if (type === 0) {
      buf = 0; // a stored block: to the next byte, then its length and the bytes as they are
      have = 0;
      if (pos + 4 > src.length) throw new Error("the data ends too soon");
      const len = src[pos] | (src[pos + 1] << 8);
      pos += 4;
      if (pos + len > src.length) throw new Error("the data ends too soon");
      room(len);
      out.set(src.subarray(pos, pos + len), n);
      n += len;
      pos += len;
      continue;
    }
    let lit, dist;
    if (type === 1) {
      lit = huffman(fixed, 0, 288);
      dist = huffman(fixed, 288, 30);
    } else if (type === 2) {
      const nlen = bits(5) + 257,
        ndist = bits(5) + 1,
        ncode = bits(4) + 4;
      const lengths = new Uint8Array(320);
      for (let i = 0; i < ncode; i++) lengths[ORDER[i]] = bits(3);
      const codes = huffman(lengths, 0, 19);
      const both = new Uint8Array(nlen + ndist);
      for (let i = 0; i < nlen + ndist; ) {
        const sym = symbol(codes);
        if (sym < 16) both[i++] = sym;
        else {
          let len = 0,
            times;
          if (sym === 16) {
            if (i === 0) throw new Error("a repeat with nothing before it");
            len = both[i - 1];
            times = 3 + bits(2);
          } else if (sym === 17) times = 3 + bits(3);
          else times = 11 + bits(7);
          if (i + times > nlen + ndist) throw new Error("too many code lengths");
          while (times--) both[i++] = len;
        }
      }
      lit = huffman(both, 0, nlen);
      dist = huffman(both, nlen, ndist);
    } else throw new Error("a bad block type");
    for (;;) {
      let sym = symbol(lit);
      if (sym < 256) {
        room(1);
        out[n++] = sym;
      } else if (sym === 256) break;
      else {
        sym -= 257;
        if (sym >= 29) throw new Error("a bad length");
        const len = LBASE[sym] + bits(LEXTRA[sym]);
        const ds = symbol(dist);
        if (ds >= 30) throw new Error("a bad distance");
        const back = DBASE[ds] + bits(DEXTRA[ds]);
        if (back > n) throw new Error("a distance too far back");
        room(len);
        if (back === 1) out.fill(out[n - 1], n, n + len);
        else if (back >= len) out.copyWithin(n, n - back, n - back + len);
        else for (let k = 0; k < len; k++) out[n + k] = out[n - back + k];
        n += len;
      }
    }
  }
  // the Adler-32 sum of what came out, after the last block, says nothing was lost or changed on the way
  if (pos + 4 > src.length) throw new Error("the data ends too soon");
  const want = ((src[pos] << 24) | (src[pos + 1] << 16) | (src[pos + 2] << 8) | src[pos + 3]) >>> 0;
  let a = 1,
    b = 0;
  for (let i = 0; i < n; ) {
    const end = Math.min(n, i + 3800);
    for (; i < end; i++) {
      a += out[i];
      b += a;
    }
    a %= 65521;
    b %= 65521;
  }
  if (((b << 16) | a) >>> 0 !== want) throw new Error("the data was changed on the way");
  return out.subarray(0, n);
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
  // Bedrock's commands read a number as a number, never as a word: a latitude and longitude has a command of its own
  registry.registerCommand(
    {
      name: "place2mc:goto",
      description: "Build the place at a latitude and longitude and go there: /place2mc:goto 48.8584 2.2945",
      permissionLevel: CommandPermissionLevel.Any,
      cheatsRequired: false,
      mandatoryParameters: [
        { type: CustomCommandParamType.Float, name: "latitude" },
        { type: CustomCommandParamType.Float, name: "longitude" },
      ],
    },
    (origin, lat, lon) => {
      // the game hands over 32-bit floats (43.7384 comes as 43.738399505615234): 5 decimals are about a metre
      const q = `${Number(lat.toFixed(5))}, ${Number(lon.toFixed(5))}`;
      say("ask", { kind: "go", who: who(origin.sourceEntity), q });
      return { status: CustomCommandStatus.Success, message: `Looking for ${q}...` };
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
        "place2mc Earth: /place2mc:go and any place on Earth (/place2mc:go Eiffel Tower; a name with a comma or a " +
        'number goes in quotes: /place2mc:go "Tahrir Square, Cairo") builds it where it really is and takes you ' +
        "there; /place2mc:goto 48.8584 2.2945 does the same for a latitude and longitude. Near the edge of a place, " +
        "the next one is built for you. /place2mc:where gives your latitude and longitude.",
    })
  );
});

// ------------------------------------------------------------------------------------------------ building
// A part, once all of it is here: { id, origin: [x, y, z], data: { size: [w, h, d], palette, signs, checks, bytes },
// volume, slot }. volume has the palette index + 1 of every block (0: leave what is there), column by column:
// x, then z, then y going up, in data.bytes bytes each (little-endian).
const queue = [];
let busy = false;
let incoming = null; // the part whose pieces are coming in: { id, origin, w, d, n, pieces, slot }

// Each part being sent or filled keeps its ground loaded with a ticking area of its own, which the script adds
// when its first piece comes in: by the time the rest is here, the ground is loaded.
const SLOTS = ["place2mc_part0", "place2mc_part1", "place2mc_part2", "place2mc_part3", "place2mc_part4"];
const free = SLOTS.slice();

function command(text) {
  try {
    return world.getDimension("overworld").runCommand(text).successCount;
  } catch (e) {
    return -1;
  }
}

function hold(x, y, z, w, d) {
  const slot = free.shift();
  if (slot === undefined) return undefined; // no ticking area left: the part waits for its ground to load anyway
  command(`tickingarea remove ${slot}`); // one left from before a restart
  command(`tickingarea add ${x} ${y} ${z} ${x + w - 1} ${y} ${z + d - 1} ${slot}`);
  return slot;
}

function release(slot) {
  if (slot === undefined) return;
  command(`tickingarea remove ${slot}`);
  free.push(slot);
}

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

// The block at index i of a part's volume: its palette index + 1, or 0
function at(part, i) {
  const v = part.volume;
  return part.data.bytes === 2 ? v[2 * i] | (v[2 * i + 1] << 8) : v[i];
}

// The work runs as a job (system.runJob), which the game gives a slice of each tick, and goes on until it yields.
// Yielding only every SLICE milliseconds keeps the game ticking, and lets a part go in many times faster than
// yielding after every block.
const SLICE = 25;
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
    let i = 0;
    for (let x = 0; x < w; x++) {
      for (let z = 0; z < d; z++) {
        const piece = pieces[nx * Math.floor(z / sd) + Math.floor(x / sw)];
        const px = x - piece.x,
          pz = z - piece.z;
        for (let y = 0; y < h; y++, i++) {
          const v = at(part, i);
          if (v === 0 || palette[v - 1] === undefined) continue;
          const where = { x: px, y, z: pz };
          if (!wet[v - 1]) piece.structure.setBlockPermutation(where, palette[v - 1]);
          else {
            try {
              piece.structure.setBlockPermutation(where, palette[v - 1], true);
            } catch (e) {
              piece.structure.setBlockPermutation(where, palette[v - 1]);
            }
          }
          report.blocks++;
        }
        if (due()) yield* breathe();
      }
    }
    for (const piece of pieces) {
      manager.place(piece.structure, dim, { x: x0 + piece.x, y: y0, z: z0 + piece.z }, { includeEntities: false });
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

// The other way, if structures cannot be made: each column's runs of one block filled in the world (fillBlocks)
function* fill(dim, part, report) {
  const [x0, y0, z0] = part.origin;
  const [w, h, d] = part.data.size;
  const palette = permutations(part, report);
  const wet = part.data.palette.map((p) => p[2] === 1);
  for (let x = 0; x < w; x++) {
    for (let z = 0; z < d; z++) {
      const base = (x * d + z) * h;
      for (let y = 0; y < h; ) {
        const v = at(part, base + y);
        let top = y;
        while (top + 1 < h && at(part, base + top + 1) === v) top++;
        if (v !== 0 && palette[v - 1] !== undefined) {
          const from = { x: x0 + x, y: y0 + y, z: z0 + z };
          const to = { x: x0 + x, y: y0 + top, z: z0 + z };
          dim.fillBlocks(new BlockVolume(from, to), palette[v - 1]);
          if (wet[v - 1])
            for (let k = from.y; k <= to.y; k++) {
              const b = dim.getBlock({ x: from.x, y: k, z: from.z });
              if (b) b.setWaterlogged(true);
            }
          report.blocks += top - y + 1;
        }
        y = top + 1;
      }
      if (due()) yield* breathe();
    }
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
  const done = () => {
    release(part.slot);
    next();
  };
  const wait = system.runInterval(() => {
    waited++;
    if (!loaded(dim, x0, z0, w, d, y0)) {
      if (waited > 600) {
        system.clearRun(wait);
        say("failed", { id: part.id, error: "the area did not load in 30 s" });
        done();
      }
      return;
    }
    system.clearRun(wait);
    // load: the ticks spent waiting for the ground to load; fill: the ticks the filling took
    const report = { id: part.id, blocks: 0, signs: 0, ok: 0, of: 0, unknown: [], load: waited - 1, fill: 0 };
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
        done();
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

// All of a part's pieces are here: unpack it and queue it
function arrived(part) {
  try {
    const bytes = inflate(bytesOf(part.pieces.join("")));
    const cut = bytes.indexOf(10);
    if (cut < 0) throw new Error("no line between the part's description and its blocks");
    const data = JSON.parse(utf8(bytes.subarray(0, cut)));
    const volume = bytes.subarray(cut + 1);
    const [w, h, d] = data.size;
    if (volume.length !== w * h * d * data.bytes)
      throw new Error(`${volume.length} bytes of blocks, not ${w * h * d * data.bytes} for ${w} x ${h} x ${d}`);
    queue.push({ id: part.id, origin: part.origin, data, volume, slot: part.slot });
    if (!busy) next();
  } catch (e) {
    say("failed", { id: part.id, error: String(e) });
    release(part.slot);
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
    if (what === "part") {
      if (incoming) {
        say("failed", { id: incoming.id, error: "another part began before all of this one came" });
        release(incoming.slot);
      }
      const [id, x, y, z, w, d, n] = [args[0], ...args.slice(1, 7).map(Number)];
      incoming = { id, origin: [x, y, z], n, pieces: [(args[7] || "").slice(1)], slot: hold(x, y, z, w, d) };
    } else if (what === "data") {
      if (incoming) incoming.pieces.push(msg.slice(1));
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
    if (incoming && incoming.pieces.length >= incoming.n) {
      const part = incoming;
      incoming = null;
      arrived(part);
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
