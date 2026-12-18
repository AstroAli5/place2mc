// A player for testing place2mc Earth on Java: joins the server over Java's own protocol (as the game does), with
// mineflayer, then types what it is given and says what the server sent back. The server must have
// online-mode=false (no Minecraft account), as `earth.py setup FOLDER --offline` sets it.
//     node player.mjs HOST PORT NAME
// Takes lines on stdin: "command !go Monaco" (typed in chat, as a player types it), or "quit". Writes one JSON line
// per event, after "player ": spawn (it is in the world), text (a message to the player), moved (the server moved
// it) and gone (it was disconnected, and why; "unsupported" when mineflayer cannot speak the server's version yet).
import readline from "node:readline";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const mineflayer = require("mineflayer");
const mc = require("minecraft-protocol");

const [host, port, username] = process.argv.slice(2);
const tell = (e) => process.stdout.write(`player ${JSON.stringify(e)}\n`);
const at = (p) => ({ x: p.x, y: p.y, z: p.z });

// the server's version first: mineflayer joins only versions it knows
let version;
try {
  const pong = await mc.ping({ host, port: Number(port) });
  version = pong.version && pong.version.name;
} catch (err) {
  tell({ e: "gone", reason: `no answer to a ping: ${err.message || err}` });
  process.exit(0);
}
if (!mc.supportedVersions.includes(version)) {
  tell({ e: "gone", unsupported: true, version, reason: `mineflayer speaks up to ${mc.supportedVersions.at(-1)}, not ${version}` });
  process.exit(0);
}

const bot = mineflayer.createBot({ host, port: Number(port), username, auth: "offline", version });
let spawned = false;
bot.on("spawn", () => {
  if (!spawned) tell({ e: "spawn", ...at(bot.entity.position), version });
  spawned = true;
});
bot.on("forcedMove", () => tell({ e: "moved", ...at(bot.entity.position) }));
bot.on("messagestr", (message, position) => tell({ e: "text", type: position, message }));
bot.on("kicked", (reason) => tell({ e: "gone", reason: `kicked: ${typeof reason === "string" ? reason : JSON.stringify(reason)}` }));
bot.on("error", (err) => tell({ e: "gone", reason: String(err) }));
bot.on("end", (reason) => {
  tell({ e: "gone", reason: `the connection ended: ${reason}` });
  process.exit(0);
});

readline.createInterface({ input: process.stdin }).on("line", (line) => {
  if (line === "quit") {
    bot.quit();
    setTimeout(() => process.exit(0), 1000);
  } else if (line.startsWith("command ")) {
    if (!spawned) return tell({ e: "gone", reason: "not in the world yet" });
    bot.chat(line.slice(8));
  }
});
