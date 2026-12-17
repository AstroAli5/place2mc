// Feed parts of a place (place2mc.py --bedrock-jobs) to the place2mc Earth pack's script, as earth.py does through
// the server console, against the stand-in module; then write every block the script placed, one per line:
// "x,y,z name [wet] [sign:"text"]". Used by tests/check_bedrock_earth.py.
//     node run_parts.mjs SCRIPT OUT PART.json [PART.json ...]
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
parts.forEach((file, i) => {
  const text = Buffer.from(readFileSync(file, "utf-8"), "utf-8").toString("base64url");   // as earth.py sends it
  mc.scriptevent("place2mc:job", `p${i} ${i * 1000} -64 0`);
  for (let k = 0; k < text.length; k += 1800) mc.scriptevent("place2mc:data", "d" + text.slice(k, k + 1800));
  mc.scriptevent("place2mc:run", `p${i}`);
  mc.tick(3);
});
mc.scriptevent("place2mc:ping", "7");
mc.scriptevent("place2mc:go", "Eiffel Tower");
const lines = [];
for (const [k, b] of mc.blocks)
  lines.push(`${k} ${b.name}${b.wet ? " wet" : ""}${b.text !== undefined ? " sign:" + JSON.stringify(b.text) : ""}`);
writeFileSync(out, lines.join("\n"));
process.stdout.write(said.join("\n") + "\n");
process.stdout.write(`commands: ${mc.commands.map((c) => c[0].name).join(" ")}\n`);
