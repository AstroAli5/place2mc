# place2mc Earth: how it works

place2mc Earth is a Minecraft server where the whole Earth is one world. Anyone can ask for a place, and it is
built where it really is, at one block a metre, while everyone keeps playing. This page explains how. To set one up
and play, see [place2mc Earth in the README](../README.md#place2mc-earth-any-place-built-while-you-play).

## The whole Earth in one world

Every place goes where it is on Earth ([earthgrid.py](../earthgrid.py)). The grid is UTM, the surveyors' grid of 60
zones six degrees wide, each true to scale within 0.1 %. The zones lie side by side along X, a million blocks
apart, inside Minecraft's world border. North is −Z, as in the game, so X runs east and Z runs south. The
formulas are the Krüger series on WGS84. They match PROJ, the reference library, to well under a millimetre.

The Earth is cut into cells 800 by 800 blocks, named by where they lie: `c1716_m6056`, the cell with Monaco's
Casino in it, starts 1,716 cells east of X=0 and 6,056 cells north of Z=0 (`m` for minus), at X=1,372,800,
Z=−4,844,800. Asking for a place builds the cell it is in.

## Building a cell

[earth.py](../earth.py) runs `place2mc.py --structures --grid-origin X,Z` for the cell:

- **On the grid.** Every point of the map is moved to where the grid has it, so a cell lines up with its
  neighbours. Along a border in Monaco, 91 % of the map carries on across it, against 19 % with each place
  simply centred on itself ([tests/check_earth.py](../tests/check_earth.py)).
- **With a margin.** Each cell is built 96 blocks wider on every side, and the margin is cut off. Everything that
  depends on what is nearby comes out the same on both sides of a border: the sea's depth (measured from the
  shore), river levels and banks. Along Monaco's east edge, every sea row steps at most one block across the
  border. Without the margin, 80 % stepped more, up to 7 blocks.
- **Heights that carry on.** Each column's height comes from the same elevation tiles at the same spot, whichever
  cell asks. It is measured from a base that rises and falls gently between the points of a 1.6 km lattice that
  all cells share. At each lattice point, the base is the lowest tenth of the ground within 1.6 km; the sea counts
  as 0, so a coast's base is sea level. Hills stay true to the metre, and a city high up (Denver, Mexico City)
  still fits in the world's height. Everything above 160 m over the base is squeezed.
- **One sea level.** Every cell is lifted the same 12 blocks to make room for the sea, so the sea is at y=−49
  everywhere.
- **Open sea.** Out at sea the map has no coast, streets or buildings to tell sea from land. There, if the
  elevation tiles put most of the cell more than 5 m below sea level, the cell is sea.
- **Nothing that falls.** Sand, gravel and concrete powder with nothing under them (a gravel bridge deck) become
  look-alikes that stay put. The game updates every block it puts in, and those would fall.
- **Less to place.** Stone and dirt more than 6 blocks under the lowest ground around them are left out, but for
  the bedrock floor. No one sees them, and leaving them out makes Monaco's cell 6.4 million blocks to put in
  rather than 8.9.
- **Walls for the water.** Water that reaches a cell's edge is held in by barriers until the cell next to it is
  built.

## Putting it into the running game

**Java** (Mojang's server, 1.21.4 or newer). The cell is written as structure files, 80 by 80 blocks each, in the
world's own `generated` folder. The game's own `/place template` puts them in, part by part, and earth.py checks
each part in the game: the command right after it must answer, and one of the part's blocks must be there. The
files are written the way the server's version saves them. At setup, earth.py reads the server's list of blocks
(its own data report) and the format of the structure files in its jar. So the game loads them as they are,
instead of upgrading every block first, which in Minecraft 26 could stop the server on a dense city. The
palette's keys are `Name` and `Properties` up to 1.21, and `id` and `properties` in 26. Once a place is in,
`/reload` makes the game forget its files, so its memory does not fill up place by place.

**Bedrock** (Bedrock Dedicated Server). A Bedrock server cannot load structure files while it runs. Its scripting
module can make web requests only in a beta, and it has no files. So the place2mc Earth pack
([bedrock_earth](../bedrock_earth/scripts/main.js)) does the building. Its script:

- registers `/place2mc:go`, `/place2mc:goto` (a latitude and longitude: Bedrock's commands read a number as a
  number, never as part of a name), `/place2mc:where` and `/place2mc:help` (custom commands, stable since
  @minecraft/server 2.1.0, Minecraft 1.21.100),
- writes what players ask for to the server's console, where earth.py reads it,
- every few seconds, writes where everyone is,
- and puts in the parts that earth.py sends it through the console.

Each part is first written as boxes of one block each (`place2mc.py --bedrock-jobs`), in the names Bedrock gives
its blocks ([bedrock_blocks.json](../bedrock_blocks.json)). The server runs about one console command a tick, so
how many messages a part takes decides how long a place takes. earth.py sends each part as small as it can: every
block's palette index, column by column, compressed with zlib, then base64url (the game reads `[` and `@` in a
message as command syntax), in `/scriptevent` messages of at most 1,900 characters. Monaco's cell goes in 430
messages; as the boxes' text it took 5,292, and over four minutes longer.

The script unpacks each part with its own zlib decoder and checks zlib's checksum, so a part changed on the way is
refused rather than put in wrong. It keeps the part's ground loaded with a ticking area of its own, added when the
part's first message arrives. It sets the blocks into structures in memory (at most 64 blocks across, as Bedrock
allows) and has the game put each one in whole, as `/structure load` does; the water in kelp and seagrass goes in
with them. Then it writes the signs' text and reads 16 of the part's blocks back before it says the part is in. If
the game cannot make structures, the script fills each column's runs of one block instead. The work runs in slices
of 25 ms a tick, so the game keeps ticking while a place goes in. On GitHub's computers Monaco takes 50 to 80 s
(on Java 47 to 63 s), and the cell east of it, all under the sea with almost 10 million blocks, two to four minutes.

## The map grows ahead of you

Every few seconds earth.py looks at where everyone is: players, and entities tagged `place2mc_explorer` (the
tests' stand-ins for players). Anyone within 128 blocks of the edge of a built cell gets the cell on the other side
built, without being moved. Once it is in, the barriers along the border between two built cells become water: the
sea, rivers and lakes run on. A cell that could not be built (the map servers busy, say) is not tried again for
ten minutes.

## Asking for a place

Coordinates (`48.8584, 2.2945`; on Bedrock `/place2mc:goto 48.8584 2.2945`, since its commands read a number as a
number and stop at a comma, so a name with either goes in quotes) go straight to the grid. A name goes to
OpenStreetMap's Nominatim, and the first answer is used. For a common name, add the city: just "Tahrir Square" finds
the one in Baghdad first. Nominatim allows at most one request a second, and earth.py asks only when someone asks
for a place. One place is built at a time; the others wait their turn, and the chat says how many are before yours.

## How it is checked

On every change to these files, GitHub's computers run Mojang's own servers
([.github/workflows/game.yml](../.github/workflows/game.yml)): Java 1.21.4 and the newest release, and the newest
Bedrock Dedicated Server.

- [tests/earth_game.py](../tests/earth_game.py) (Java) and [tests/bedrock_game.py](../tests/bedrock_game.py)
  (Bedrock, on Linux and on Windows) start the server with earth.py and ask for Monaco from a saved map. The cell is built and put in
  while the server runs, and the test checks that:
  - blocks sampled from the cell's own files are there, as the game itself reports;
  - something near Monaco's east edge, where the sea meets it, gets the cell east of it built by itself, and every
    barrier between the two in the sea turns to water (the count must match the files);
  - Monaco is still there after a restart;
  - a place asked for by name from the live map (Tahrir Square in Cairo) is built;
  - on Java 1.21.4, a player joins over Java's own protocol ([tests/java_player](../tests/java_player/player.mjs),
    with mineflayer, which cannot speak the newest release yet), types `!help`, `!go` and `!where` in chat, is moved
    and told what the game says, and near the north edge of Monaco gets the place north of it built;
  - on Bedrock, a player joins over NetherNet, Bedrock's network protocol since 1.26, as the game does when given the
    server's address ([tests/bedrock_player](../tests/bedrock_player/main.go), with gophertunnel, no Xbox sign-in on
    the test server). They type `/place2mc:help`, `/place2mc:goto` with a latitude and longitude, `/place2mc:go` with one
    in quotes, and `/place2mc:where`, are moved and told what the game says, and near the north edge of Monaco
    get the place north of it built.
- [tests/check_earth.py](../tests/check_earth.py) checks without the game:
  - the grid against PROJ;
  - the structure files against the same place written as a world, block for block;
  - cells on the grid against cells built without it, along a border: the map, the seabed and, on made-up hills,
    the ground;
  - a cell out at sea.
- [tests/check_bedrock_earth.py](../tests/check_bedrock_earth.py) checks the Bedrock parts against the Java files,
  block for block, and that the compressed messages hold every block of a part and nothing else. It also runs the
  pack's script in Node against a stand-in of Bedrock's scripting module, fed the very commands earth.py sends:
  parts go in exactly both ways (structures and fill), and a part changed on the way is refused.

The servers run with the Minecraft EULA (and for Bedrock, Microsoft's Privacy Policy) accepted by the owner of
this repository, for testing only.

## Not there yet

- One place is built at a time.
- The far north and south (above 84° N, below 80° S) are outside UTM.
- Where nothing is built yet, there is sky on Java and flat ground on Bedrock.
- Two cells on either side of a UTM zone's edge do not meet. Each zone is true to its own middle, and in between
  lies a strip no place maps to.
- Bedrock signs keep their text but not their colour.
- On Bedrock, a cell all under the sea is the slowest to go in (two to four minutes): almost all of its blocks are
  water.
