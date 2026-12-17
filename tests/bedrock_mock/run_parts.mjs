// Feed parts of a place to the place2mc Earth pack's script against the stand-in module, as the console commands
// earth.py sends (earth_bedrock.part_messages, one command a line in each file); then write every block the script
// placed, one per line: "x,y,z name [wet] [sign:"text"]". Used by tests/check_bedrock_earth.py.
//     node run_parts.mjs SCRIPT OUT MESSAGES.txt [MESSAGES.txt ...]
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join } from "node:path";
const here = dirname(fileURLToPath(import.meta.url));
const [script, out, ...parts] = process.argv.slice(2);
const mock = pathToFileURL(join(here, "minecraft-server.mjs")).href;
const copy = join(here, "_script.mjs");                          // the script, importing the stand-in instead
writeFileSync(copy, readFileSync(script, "utf-8").replace('from "@minecraft/server"', `from "${mock}"`));
const mc = await import(mock);
if (process.env.PLACE2MC_NO_STRUCTURES) delete mc.world.structureManager;     // the game without structures in memory
const said = [];
console.log = (...a) => said.push(a.join(" "));
await import(pathToFileURL(copy).href);
mc.startup();
mc.tick(2);
for (const file of parts) {
  for (const line of readFileSync(file, "utf-8").split(/\r?\n/)) {
    const m = line.match(/^scriptevent (\S+) ?(.*)$/);
    if (m) mc.scriptevent(m[1], m[2]);
    mc.tick(1);
  }
  mc.tick(3);
}
mc.scriptevent("place2mc:ping", "7");
mc.scriptevent("place2mc:go", "Eiffel Tower");
const lines = [];
for (const [k, b] of mc.blocks)
  lines.push(`${k} ${b.name}${b.wet ? " wet" : ""}${b.text !== undefined ? " sign:" + JSON.stringify(b.text) : ""}`);
writeFileSync(out, lines.join("\n"));
process.stdout.write(said.join("\n") + "\n");
process.stdout.write(`commands: ${mc.commands.map((c) => c[0].name).join(" ")}\n`);
process.stdout.write(`ticking areas: ${mc.calls.commands.filter((c) => c.startsWith("tickingarea add")).length} added, `
  + `${mc.calls.commands.filter((c) => c.startsWith("tickingarea remove")).length} removed\n`);
