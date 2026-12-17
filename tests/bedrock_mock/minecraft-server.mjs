// A stand-in for @minecraft/server (the Bedrock scripting module), for checking the place2mc Earth pack's script
// outside the game (tests/check_bedrock_earth.py): a world that is a map of positions to blocks, a system whose
// runs, intervals and jobs run when tick() is called, and the hooks a test needs (startup, scriptevent, summon).
export const blocks = new Map();
export const log = [];
export const calls = { fills: 0, structures: 0, commands: [] };
const key = (x, y, z) => `${x},${y},${z}`;
export class BlockPermutation {
  constructor(name, states) { this.type = { id: name }; this.states = states || {}; }
  static resolve(name, states) {
    if (!name.startsWith("minecraft:")) throw new Error(`unknown block ${name}`);
    return new BlockPermutation(name, states);
  }
}
export class BlockVolume { constructor(from, to) { this.from = from; this.to = to; } }
class Block {
  constructor(x, y, z) { this.location = { x, y, z }; }
  get typeId() { const b = blocks.get(key(this.location.x, this.location.y, this.location.z)); return b ? b.name : "minecraft:air"; }
  setWaterlogged(v) { const b = blocks.get(key(this.location.x, this.location.y, this.location.z)); if (b) b.wet = v; }
  getComponent(name) {
    if (name !== "minecraft:sign" || !this.typeId.includes("sign")) return undefined;
    const b = blocks.get(key(this.location.x, this.location.y, this.location.z));
    return { setText(t) { b.text = t; } };
  }
}
const dimension = {
  fillBlocks(volume, perm, options) {
    calls.fills++;
    const { from, to } = volume;
    const name = typeof perm === "string" ? perm : perm.type.id;
    let n = 0;
    if ((to.x - from.x + 1) * (to.y - from.y + 1) * (to.z - from.z + 1) > 32768) throw new Error("too big");
    for (let y = Math.min(from.y, to.y); y <= Math.max(from.y, to.y); y++)
      for (let z = Math.min(from.z, to.z); z <= Math.max(from.z, to.z); z++)
        for (let x = Math.min(from.x, to.x); x <= Math.max(from.x, to.x); x++) {
          const k = key(x, y, z), old = blocks.get(k);
          if (options && options.blockFilter && !options.blockFilter.includeTypes.includes(old ? old.name : "minecraft:air")) continue;
          blocks.set(k, { name, states: typeof perm === "string" ? {} : perm.states }); n++;
        }
    return { getCapacity: () => n };
  },
  getBlock({ x, y, z }) { return new Block(x, y, z); },
  runCommand(text) {
    calls.commands.push(text);
    if (/^tickingarea (add|remove) /.test(text)) return { successCount: 1 };
    throw new Error(`the stand-in does not know the command ${text}`);
  },
  getEntities(q) { return [...entities.values()].filter((e) => !q || !q.tags || q.tags.every((t) => e.tags.includes(t))); },
};
export const entities = new Map();
let entityId = 1;
export function summon(x, y, z, tags) {
  const e = { id: String(entityId++), typeId: "minecraft:armor_stand", location: { x, y, z }, tags,
              teleport(loc) { this.location = loc; } };
  entities.set(e.id, e);
  return e;
}
const handlers = { script: [], startup: [] };
// structures in memory, as the game has them: at most 64 x 384 x 64, empty (structure void) where nothing is set
export const structures = new Map();
class Structure {
  constructor(id, size) { this.id = id; this.size = size; this.blocks = new Map(); this.isValid = true; }
  setBlockPermutation(at, perm, waterlogged) {
    if (!this.isValid) throw new Error("the structure was deleted");
    if (at.x < 0 || at.y < 0 || at.z < 0 || at.x >= this.size.x || at.y >= this.size.y || at.z >= this.size.z)
      throw new Error(`${at.x} ${at.y} ${at.z} is outside the structure`);
    if (waterlogged && (!perm || perm.type.id === "minecraft:air")) throw new Error("air cannot be waterlogged");
    this.blocks.set(key(at.x, at.y, at.z), { name: perm.type.id, states: perm.states, wet: !!waterlogged });
  }
}
const structureManager = {
  createEmpty(id, size) {
    if (!/^[a-z0-9_.-]+:[a-z0-9_./-]+$/.test(id)) throw new Error(`bad structure name ${id}`);
    if (structures.has(id)) throw new Error(`a structure ${id} is already there`);
    if (size.x > 64 || size.z > 64 || size.y > 384) throw new Error("the structure bounds exceed the maximum size");
    const st = new Structure(id, size);
    structures.set(id, st);
    calls.structures++;
    return st;
  },
  place(st, dim, at, options) {
    if (!st.isValid) throw new Error("the structure was deleted");
    for (const [k, b] of st.blocks) {
      const [x, y, z] = k.split(",").map(Number);
      blocks.set(key(at.x + x, at.y + y, at.z + z), { ...b });
    }
  },
  delete(st) {
    const id = typeof st === "string" ? st : st.id;
    const found = structures.get(id);
    if (!found) return false;
    found.isValid = false;
    structures.delete(id);
    return true;
  },
};
export const world = {
  getDimension: () => dimension, getPlayers: () => [], getEntity: (id) => entities.get(id),
  afterEvents: { playerSpawn: { subscribe() {} } },
  structureManager,
};
let runs = [], jobs = [], nextId = 1, ticks = 0;
const intervals = new Map();
export const system = {
  beforeEvents: { startup: { subscribe(f) { handlers.startup.push(f); } } },
  afterEvents: { scriptEventReceive: { subscribe(f) { handlers.script.push(f); } } },
  run(f) { runs.push(f); return nextId++; },
  runInterval(f) { const id = nextId++; intervals.set(id, f); return id; },
  clearRun(id) { intervals.delete(id); },
  runJob(gen) { jobs.push(gen); return nextId++; },
  get currentTick() { return ticks; },
};
export const CommandPermissionLevel = { Any: 0 };
export const CustomCommandParamType = { String: "String" };
export const CustomCommandStatus = { Success: 0, Failure: 1 };
export const commands = [];
export function startup() { for (const f of handlers.startup) f({ customCommandRegistry: { registerCommand(c, cb) { commands.push([c, cb]); } } }); }
export function scriptevent(id, message) { for (const f of handlers.script) f({ id, message, sourceType: "Server" }); }
export function tick(n = 1) {
  // one game tick: what was asked to run, every interval, and the jobs, each to its end
  for (let t = 0; t < n; t++) {
    ticks++;
    const now = runs; runs = [];
    now.forEach((f) => f());
    for (const [, f] of [...intervals]) f();
    const js = jobs; jobs = [];
    for (const g of js) { for (const _ of g) {} }
  }
}
