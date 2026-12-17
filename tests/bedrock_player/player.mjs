// A player for testing place2mc Earth on Bedrock Dedicated Server: joins the server over Bedrock's own network
// protocol (RakNet, as the game on a phone, console or PC does), with bedrock-protocol from PrismarineJS, then types
// what it is given and says what the server sent back. The server must have online-mode=false (no Xbox sign-in).
//     node player.mjs HOST PORT NAME
// Takes lines on stdin: "command /place2mc:go Monaco" (typed as the player types a command), or "quit".
// Writes one JSON line per event, after "player ": spawn (where it came in), output (a command's answer),
// text (a message to the player), moved (the server moved it), and gone (it was disconnected, and why).
import readline from "node:readline";
import { randomUUID } from "node:crypto";
import bedrock from "bedrock-protocol";

const [host, port, username] = process.argv.slice(2);
const tell = (e) => process.stdout.write(`player ${JSON.stringify(e, (k, v) => (typeof v === "bigint" ? String(v) : v))}\n`);
let runtimeId = null,
  spawned = false;

// RakNet, as a player typing the server's address joins (raknet-native, built when installed; jsp-raknet, which the
// library falls back to, got no answer from Bedrock Dedicated Server 1.26.71). Not NetherNet: the server answers
// that too, but it is for LAN and friends joining through Xbox, and needs Xbox's signalling.
const client = bedrock.createClient({ host, port: Number(port), username, offline: true, transport: "raknet" });

client.on("start_game", (p) => {
  runtimeId = String(p.runtime_entity_id);
  tell({ e: "start", x: p.player_position.x, y: p.player_position.y, z: p.player_position.z });
});
client.on("spawn", () => {
  spawned = true;
  tell({ e: "spawn" });
});
client.on("move_player", (p) => {
  if (String(p.runtime_id) === runtimeId)
    tell({ e: "moved", x: p.position.x, y: p.position.y, z: p.position.z, mode: p.mode });
});
client.on("text", (p) => tell({ e: "text", type: p.type, message: p.message, parameters: p.parameters }));
client.on("command_output", (p) =>
  tell({
    e: "output",
    success: p.success_count,
    messages: p.output.map((o) => ({ id: o.message_id, ok: o.success, parameters: o.parameters })),
  })
);
client.on("disconnect", (p) => tell({ e: "gone", reason: p.message || p.reason || "disconnected" }));
client.on("kick", (p) => tell({ e: "gone", reason: p.message || "kicked" }));
client.on("error", (err) => tell({ e: "gone", reason: String(err) }));
client.on("close", () => {
  tell({ e: "gone", reason: "the connection closed" });
  process.exit(0);
});

readline.createInterface({ input: process.stdin }).on("line", (line) => {
  if (line === "quit") {
    client.disconnect();
    setTimeout(() => process.exit(0), 500);
  } else if (line.startsWith("command ")) {
    if (!spawned) return tell({ e: "gone", reason: "not in the game yet" });
    client.queue("command_request", {
      command: line.slice(8),
      // the player's id here is read only for the dev console and tests; the game takes 0 from a player
      origin: { type: "player", uuid: randomUUID(), request_id: "", player_entity_id: 0n },
      internal: false,
      version: "latest",
    });
  }
});
