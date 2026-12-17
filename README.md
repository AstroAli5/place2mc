<h1 align="center">place2mc</h1>

<p align="center">
  <b>Turn any real place on Earth into Minecraft.</b><br>
  Pick a spot on a map, press Convert, then walk around it, build in it and play it:
  in Minecraft Java, in Bedrock, or right in your browser.
</p>

<p align="center">
  <img alt="Version 2.7" src="https://img.shields.io/badge/version-2.7-ff8a3d">
  <img alt="Java 1.21.4+" src="https://img.shields.io/badge/Minecraft%20Java-1.21.4%2B-62b47a">
  <img alt="Bedrock 1.21.120+" src="https://img.shields.io/badge/Bedrock-1.21.120%2B-3c8527">
  <img alt="Walk-through in any browser" src="https://img.shields.io/badge/walk--through-any%20browser-e8833a">
  <img alt="Moves like the game: 8 of 8 measurements match" src="https://img.shields.io/badge/physics-8%2F8%20match%20the%20game-6aaa48">
  <img alt="Map data OpenStreetMap and Overture" src="https://img.shields.io/badge/map-OpenStreetMap%20%2B%20Overture-7ebc6f">
  <img alt="Python 3" src="https://img.shields.io/badge/Python-3-3776ab">
</p>

<p align="center">
  <img src="docs/timelapse.gif" width="760" alt="A day at African Leadership Academy, from sunrise to night, in Minecraft">
  <br><sub>A day at African Leadership Academy in Johannesburg, 06:00 to 21:00. The sun moves the way it really does over
  the school in November; shadows, sunset and the lit-up windows at night come from place2mc's own renderer.</sub>
</p>

<p align="center">
  <a href="https://raw.githack.com/AstroAli5/place2mc/main/examples/ala/Walk%20around%20ALA.html"><b>▶ Walk around ALA in your browser</b></a> (no install, no Minecraft)
  &nbsp;·&nbsp; <a href="#use-it"><b>Make your own place</b></a>
  &nbsp;·&nbsp; <a href="#controls"><b>Controls</b></a>
  &nbsp;·&nbsp; <a href="#how-it-works"><b>How it works</b></a>
  &nbsp;·&nbsp; <a href="#whats-new"><b>What's new</b></a>
</p>

<table>
<tr>
<td width="33%"><img src="docs/creative-ala.jpg" alt="Building a brick hut in the walk-through"><br><b>Build in it.</b> Creative mode in the browser: break, place, pick.</td>
<td width="33%"><img src="docs/street-sign-ala.jpg" alt="A Printech Avenue street sign"><br><b>Real street names</b> on signs at every crossing, in Java and Bedrock too.</td>
<td width="33%"><img src="docs/bus-stop-monaco.jpg" alt="The Casino bus stop in Monaco"><br><b>Road signs and bus stops</b> where the map has them.</td>
</tr>
<tr>
<td><img src="docs/monaco-night.jpg" alt="Monaco at night"><br><b>The real sun</b> for that place and day; lamps and windows light up at night.</td>
<td><img src="docs/underwater.jpg" alt="Seagrass and kelp in Monaco's harbour"><br><b>Seas at their real depth</b>, with seagrass and kelp. Swim down.</td>
<td><img src="docs/climates.jpg" alt="One town in four climates"><br><b>Any climate on Earth</b>: the grass, trees and ground of that place.</td>
</tr>
</table>

## What's inside

**The world** (Java and Bedrock): streets at their real width with sidewalks, centre lines, zebra crossings and
traffic lights; buildings at their mapped height, colours and materials, with windows, doors, roofs and furnished
rooms on every floor; the real hills and the sea at its real depth; bridges at the right height and tunnels left
out; street names, stop and give-way signs, bus stops and shelters, hydrants, bins and lamps from the map; car parks
with cars; fences, walls, hedges, railways and tram lines; parks, forests and trees of the local climate; seagrass and
kelp under water.

**The walk-through** (any browser, computer or phone): moves exactly like the game (measured), creative mode to
break and place blocks, the real sun with shadows, day and night and "now", water with reflections, swimming,
smooth lighting, readable street signs, touch controls on phones. `/go` to any building, street or park, or through
the app to any place on Earth; a map of the whole place (Tab) and a corner map; play together, on the same Wi-Fi
or online: see each other, chat, build together, leave notes, race, play tag.

**Online**: a public site with a globe of places: click one to walk it with whoever else is there, or press **+** to
ask for any place on Earth. It publishes itself from this repository with GitHub Pages, and its rooms run on
Cloudflare's free plan ([your own public site](#your-own-public-site)).

**Sound and music**: footsteps for each kind of ground, birds, crickets, waves, wind, original piano music, your own
songs from a file or from Spotify.

**The map behind it**: OpenStreetMap, plus Overture Maps for buildings the map lacks, ESA WorldCover land cover,
elevation tiles for hills and sea depth, and a world climate map.

## Walk around it

Every conversion also makes a page you open in any browser, on a computer or a phone, with no Minecraft needed.

<p align="center"><img src="docs/flyover.gif" width="640" alt="Flying round the ALA campus in the browser walk-through"></p>

### Controls

| Keyboard and mouse | | Phone and tablet | |
|---|---|---|---|
| W A S D, mouse | walk, look around | left stick, drag | walk, look around |
| Space | jump (twice: fly) | ▲ / ▼ | jump or fly up / go down |
| Ctrl or W W | sprint | fly | fly on / off |
| Shift | sneak (flying: go down) | ×1 | speed ×1, ×2, ×4, ×8 |
| F | fly on / off | ⛏ / ▣ | break / place the block in the middle |
| Right click a door | open / shut it (Shift: place a block on it) | ▣ on a door | open / shut it |
| Left / right / middle click | break / place / pick a block | ♪ | music on / off |
| 1 … 9, mouse wheel | choose a block in the hotbar | | |
| - and = | speed: normal, ×2, ×4, ×8 | | |
| T | time: morning, midday, afternoon, sunset, night, now | | |
| G | shaders: sun and shadows, sun only, plain Minecraft | | |
| M / N | music on / off / play your own music file | | |
| V / J | view bobbing / auto-jump on or off | | |
| [ and ] | see less / farther | | |
| / | command line: `/go`, `/tp`, `/places`, `/name`, `/who`, `/help` | 🗺 | the map |
| Enter | chat with the others in this place | 💬 | chat |
| Tab | the map: search, drag, zoom, click to go there | | |
| R / Esc | back to the start / pause | | |

### Go anywhere: /go

Press **/** and type, like the game's chat:

| | |
|---|---|
| `/go Old Main` | to a building (a few steps out of its main door, facing it), a street or a park. Tab finishes the name |
| `/go Tokyo Tower`, `/go Cairo` | anywhere on Earth, when the page was opened from the app (see below) |
| `/go 40.0497, -76.3171` | to a latitude and longitude |
| `/go cancel` | stop making a place |
| `/tp 10 70 -20` | to Minecraft coordinates |
| `/places`, `/places hall` | the names on this map |
| `/name Ali` | your name for the others (kept in this browser) |
| `/who` | who is here with you |
| `/note Best view!`, `/note` | leave a note where you stand, for everyone who comes later; or list the notes near you (`/note off` takes yours away, `/note report` reports a bad one) |
| `/race Old Main`, `/board Old Main` | race there on foot from where you stand; the fastest ten are kept |
| `/tag` | a round of tag: whoever is it catches someone by reaching them; who was it least wins |

**Tab** opens the map of the whole place from above: search it, drag it, zoom with the wheel, click a name or any
spot to go there. A corner map shows where you are while you walk.

**Anywhere on Earth.** Walk-throughs opened from the app can leave their map. `/go` with a place that is not on it
asks the app, which finds the place, makes an 800 by 800 block walk-through of it (about half a minute; the chat says
how far it has got) and opens it where you asked: at the main door if it is a building. Every place you go to is kept
in **Your places** (a folder `place2mc places` in your home folder) and shown in gold on the app's map, so going back
is instant. The same works from the app: pick a spot and press **Walk around it**.

### place2mc Earth: any place, inside Minecraft

Like WorldCraft: a Minecraft Java server where any place on Earth is built the moment someone asks for it, while
everyone keeps playing. In the game's chat:

| | |
|---|---|
| `!go Eiffel Tower` | build that place (an 800 by 800 block square around it) where it really is on Earth, and go there |
| `!go 30.0444, 31.2357` | the same for a latitude and longitude |
| `!where` | the latitude and longitude where you stand |
| `!help` | how it works |

A place someone has already been to is instant, and the map grows ahead of you: come within 128 blocks of the edge
of a built place, walking or flying, and the place on the other side is built too (about a minute), joined on so
roads, coasts and the sea carry on across. Players with commands on can also type
`/function go:to {q:"Eiffel Tower"}`. For a common name, add the city: `!go Tahrir Square, Cairo` (just
"Tahrir Square" finds the one in Baghdad first). The full address is shown when you arrive.

To run it (Python, and Java 21 or newer; Minecraft 26 needs Java 25):

```
python earth.py setup "place2mc Earth"      # downloads Mojang's server; asks you to accept the Minecraft EULA
python earth.py run "place2mc Earth"        # then join from Minecraft Java at localhost
```

Friends join at your address (port 25565, on the same Wi-Fi or with the port forwarded on your router). The window
that runs it is also the server's console. The server gets 4 GB of memory; for more, set it up again with
`--memory 6G` (the places already built stay).

**How it fits the whole Earth in one world.** Every place goes where it is on Earth, at one block a metre
(`earthgrid.py`): UTM, the surveyors' grid of 60 zones six degrees wide, each true to scale within 0.1 %, side by side
along X inside Minecraft's world border. The Earth is cut into 800 by 800 block cells; asking for a place builds its
cell (`place2mc.py --structures --grid-origin`) as structure files, every point of the map moved to where the grid
has it, so a cell lines up with the ones next to it, and the game's own `/place template` puts them into the running
world, 80 by 80 blocks at a time. Where two cells meet, the invisible walls that held each one's sea in become water.
Heights carry on from cell to cell too: each column's height comes from the same elevation tiles at the same spot
whichever cell asks, measured from a base that rises and falls gently between the points of a 1.6 km lattice all
cells share, so hills stay true to the metre while a city high up (Denver, Mexico City) still fits in the world. The
sea is at y=-49 in every cell. Out at sea, where the map has no coast, streets or buildings, the seabed in the
elevation tiles tells it is sea. Ground deep under the surface, which no one sees, is left out (Monaco's place:
6.4 million blocks to put in rather than 8.9). The server places every block itself (its map files are never edited behind its
back), and every part is checked in the game once it is placed. At setup the server lists the blocks it knows
(its own data report), and the files are written the way that version saves them, so the game loads them as they
are rather than upgrading each block first; once a place is in, the game is told to forget its files (`/reload`), so
its memory does not fill up place by place.

**Not there yet.** A river keeps its invisible walls where two cells meet, and the seabed can step there (each cell
works out the sea's depth from its own shores). Where nothing is built yet there is only sky. One place is built at a time (others wait their turn, about
a minute each, longer when the map servers are busy). The far north and south (above 84 N, below 80 S) are outside
UTM. Bedrock does not have it yet.

### /go in the real game

The Java and Bedrock worlds have `/go` too, like WorldCraft: every named building, street and area of the place is a
function in a pack inside the world, and takes you to the same spot as the walk-through's `/go` (out of a building's
main door, facing it).

| | Java | Bedrock |
|---|---|---|
| go to a place | `/function go:old_main` (type `/function go:` and press Tab to see them all) | `/function go/old_main` (the suggestions list them) |
| list the places | `/function go:list` | `/function go/list` |
| back to the start | `/function go:start` | `/function go/start` |

Names are written the way commands take them: `Café de Paris` is `cafe_de_paris`; a name in another script uses its
English name from the map (`ميدان التحرير` with the English name Tahrir Square is `tahrir_square`), or `place_1`,
`place_2`... if the map has none. The
Java pack (`datapacks/place2mc_go`) is turned on in the world for Java 1.21.4 and newer; the Bedrock one
(`behavior_packs/place2mc_go`) is applied by the world itself. Bedrock turns off achievements in any world with a
behaviour pack, and these worlds have cheats on anyway. Worlds built into an existing world with `--world` (Java 1.18
to 1.21.3) do not get it.

The app looks names up with OpenStreetMap's Nominatim and downloads the map from the Overpass API. Both are free
services run on donated servers with usage rules: Nominatim allows at most one request a second and no
search-as-you-type ([policy](https://operations.osmfoundation.org/policies/nominatim/)); Overpass asks for fewer than
10,000 requests a day ([policy](https://wiki.openstreetmap.org/wiki/Overpass_API)). place2mc looks each name up once,
only when you press Enter, waits a second between lookups, and keeps every place it makes, so normal use stays well
inside them.

### Moves exactly like the game

The walk-through runs the game's movement rules 20 times a second, as Minecraft does: the same push from the keys,
the same friction on the ground and in the air, the same gravity, jump and flying. `tests/walk_physics.py` measures
it against the numbers on the Minecraft Wiki:

| | Walk-through | Minecraft |
|---|---|---|
| Walking | 4.317 blocks a second | 4.317 |
| Sprinting | 5.612 | 5.612 |
| Sneaking | 1.295 | 1.295 |
| Flying | 10.88 | 10.89 |
| Sprint-flying | 21.77 | 21.78 |
| Sprint-jumping (average) | 7.126 | 7.127 |
| Jump height | 1.2522 blocks | 1.2522 |
| Jump, ground to ground | 12 ticks | 12 |

The camera bobs as you walk (V turns it off), widens a little when you sprint or fly, and drops when you sneak.
Auto-jump hops onto one-block steps, like the game's option (J).

### Build in it

Creative mode, right in the browser. The block you aim at gets a thin outline (up to 5 blocks away, the game's
reach). Left click breaks it, right click places the block from your hotbar against the face you look at (never
inside yourself), middle click picks the block you look at. Choose blocks with 1 to 9 or the mouse wheel. What you
build stays in your browser for that world, and **Undo my building** on the pause screen takes it all away.

<p align="center"><img src="docs/creative.gif" width="640" alt="A little brick house going up block by block in the walk-through at ALA"></p>

### Sound and music

Everything is made in the page itself (the Web Audio API), no sound files: footsteps that sound like what you walk
on (grass, stone, wood, sand, gravel, snow, water), a thud when you land, birds in the day, crickets at night, waves
that get louder near the sea, wind when you fly high, everything muffled with your head under water. A calm piano
plays in the background: place2mc's own music, made up fresh as you walk, with long quiet gaps like the game's.

<p align="center"><img src="docs/sound.png" width="760" alt="The sound of a walk at ALA: footsteps, piano notes and birds, then crickets after dark"></p>
<p align="center"><sub>22 seconds of walking at ALA, recorded from the page: footsteps (short vertical lines), piano notes
(the stacked lines), birds (high chirps), then T for night and the crickets. <a href="docs/walk-sound-ala.m4a">Listen</a>.</sub></p>

### Your own music, or Spotify

- **A song file**: press **Play your own music** (or N) and choose a song on your computer or phone. It plays from
  your device and is never uploaded anywhere.
- **Spotify**: press the green **Spotify** button, paste a Spotify link (in Spotify: Share, then Copy link; a song,
  an album or a playlist) and press **Load**. Spotify's own player appears; press play in it, then walk. Esc
  brings it back to pause or change the song, and the piano stops while it is loaded. The link is remembered for
  next time. Logged in to Spotify in the same browser you hear whole songs; otherwise Spotify plays 30-second
  previews (and on phones it often only plays previews).
- **M** turns the piano or your song file on and off.

### The real sun, now

The sun stands where it really does over that place on the day you look at it: east in the morning, north at noon
south of the tropics, low in the south in a London winter. Press T until it says **now** and the sun is where it is
over the place this very minute. Buildings and trees cast shadows, water mirrors the sky, and after dark the street
lamps and the rooms behind the windows light up.

![The same ALA street in the morning, afternoon, at sunset and at night](docs/times-of-day.jpg)

| | |
|---|---|
| ![Sunset over the sea at Monaco](docs/sunset-sea.jpg) | ![Monaco from the sea in the afternoon](docs/monaco-afternoon.jpg) |
| ![ALA's rooftops at sunset](docs/sunset-rooftops.jpg) | ![A car park with parked cars](docs/car-park.jpg) |

### Play together

Start the app with **play-together-windows.bat** or **play-together-mac.command** (or `python place2mc_app.py
--share`). The app shows an address like `http://192.168.1.20:8765/`: friends on the same Wi-Fi open it on their
phone or computer, pick one of your places, and are in it with you.

- Everyone in the same place sees everyone else as a blocky figure in their own colour, with their name over it.
  Moves glide: each one is shown 150 ms late and blended between the last two updates, the way online games do it.
- **Enter** (💬 on phones) chats: the line shows in everyone's chat and as a bubble over your head.
- What anyone builds, breaks, opens or shuts shows for everyone, at once; someone who comes later sees what was
  built while they were away (as long as the app runs).
- Friends can walk, chat, build and `/go` to your places; only your computer can make new places or worlds.
- Up to 32 players in one place. The first time, your computer may ask whether Python can use the network: allow it
  for private networks.

Without `--share`, two tabs or browsers on the same computer can still meet each other in a place.

Notes, races and tag work here too: notes and race times are kept with your places.

## Online: a globe of places, for anyone

The site this repository publishes ([app/globe.html](app/globe.html), written by [make_site.py](make_site.py)) is a
globe with every place on it. Click a gold point to walk the place in your browser with whoever else is there: the
same figures, chat, building, notes, races and tag as on the Wi-Fi, through online rooms
([worker/index.js](worker/index.js)). Inside a place, `/go` goes to the site's other places by name or by latitude
and longitude.

Press **+** on the globe, or `/go` a place that is not there yet, to ask for any place on Earth. Every 3 hours the
site's builder (GitHub Actions) makes the places people asked for, a few at a time, and they appear in gold.

What keeps it free and friendly:

- The rooms are a Cloudflare Worker with one Durable Object per place, made for the free plan: a room sleeps
  between messages, moves are passed straight on, and moves go out 10 times a second only when someone is near
  (none when you are alone), as the Stanford Simulator does.
- Building online lasts a day, 5 blocks a second per player and 5,000 a day per place. Notes stay until their
  writer takes them away or three people report them (10 a day per player). Names and notes with slurs are refused,
  chat has them masked. At most 32 players a place and 3 from one network; floods are cut off.
- At most 25 new places a day, 3 from one network; places next to ones that exist or wait are joined to them.

### Your own public site

1. Fork this repository on GitHub.
2. **Settings > Pages > Source: GitHub Actions**.
3. For the online rooms (optional, free), with no tokens to copy:
   - In [worker/wrangler.jsonc](worker/wrangler.jsonc), change `SITE_URL` and `ALLOWED_ORIGINS` to your own site's
     address (`https://<you>.github.io/<repository>/` and `https://<you>.github.io`).
   - Make a free [Cloudflare](https://dash.cloudflare.com/sign-up) account (signing in with GitHub works).
   - **Workers & Pages > Create > Connect GitHub**; let it see only this repository; under **Advanced settings**
     set **Path** to `/worker`; turn **Preview builds** off; **Deploy**. Cloudflare now puts the rooms online, and
     again on every push. It shows their address: `https://place2mc.<your subdomain>.workers.dev`.
   - In the fork, **Settings > Secrets and variables > Actions > Variables**, add `ROOMS_URL` with that address.

   (Or, instead: a token from the **Edit Cloudflare Workers** template in **My Profile > API Tokens**, saved as the
   secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`; then the site's workflow puts the rooms online.)
4. **Actions > Site > Run workflow**. The first run makes the first places (in
   [.github/workflows/site.yml](.github/workflows/site.yml), step "The first places": change them to yours) and
   publishes the site at `https://<you>.github.io/<repository>/`. The places are kept in the `places` branch.

Without step 3 the site still works: walking, building and `/go` between its places, alone.

The [place2mc skill](skill/place2mc/SKILL.md) teaches an AI assistant (Claude) to do all of this: make any place,
check it, and set up a site.

## Real details from the map

**Street names.** Every crossing gets a sign for each named street there, with the real name, on a post beside the
street and turned to face the crossing. The names are in the Java and the Bedrock world (Bedrock shows them on both
sides) and you can read them in the walk-through.

**Road signs and street furniture.** STOP and GIVE WAY signs (YIELD in North America) stand beside the road, facing
the drivers who must stop, on their side of the road: the left in the UK, South Africa, India, Japan, Australia and
the other left-hand-traffic countries. Bus stops get a pole with their name and, where the map says so, a glass
shelter with a bench. Fire hydrants, litter bins and street lamps stand where the real ones are.

| | | |
|---|---|---|
| ![A street sign in Monaco: Avenue de Roqueville](docs/street-sign-monaco.jpg) | ![A stop sign](docs/stop-sign.jpg) | ![A bus shelter with a bench](docs/bus-shelter.jpg) |

**Everything else that gets built:**

- **Buildings** at their mapped height and in their mapped colours and materials (brick, plaster, concrete, wood,
  green or red metal roofs), with windows, doors, floors, sloped roofs with eaves or flat roofs with rooftop units
- **Rooms** behind the windows: inner walls with doorways, bookshelves, desks, chairs and hanging lanterns on every floor
- **Streets** at their real width, with sidewalks, centre lines, zebra crossings, traffic lights, street lamps and
  half slabs where a street climbs
- **Car parks** with bay lines and parked cars; shelters and covered walkways on pillars
- **Fences, garden walls, face-brick walls and hedges**, railway and tram tracks, benches
- **Bridges** at the right height over rivers, roads and railways, with ramps, walls and pillars; tunnels left out
- **Nature** in the place's own climate: parks, forests, lawns, street trees and mapped trees (oak, birch, spruce,
  acacia, jungle), bushes and flowers by the walls, dead bushes in dry places
- **Water**: rivers and lakes that get deeper away from their banks, the sea at its real depth, seagrass meadows,
  and kelp forests in cool seas

![The fences, brick and garden walls, rails and a house on the test map](docs/fences-walls-rails.jpg)

## Real heights from laser scans (anywhere in the US)

In the US, place2mc can use the government's laser scans of the land (USGS 3DEP LiDAR, public domain): an aircraft
measured the ground, every roof and every tree to a few centimetres. Every 1 m of every roof then sits at its measured
height, with its slopes, gables, towers, cupolas and chimneys; every tree stands where it really is, as tall and as wide
as it really is; buildings the map is missing are added from the scan; and the ground is the scan's bare earth.

1. Make a page for your place: `python tools/make_fetch_page.py LAT LON SIZE EPT_URL "Get my data.html"` (the scan's
   address is in [the USGS scans list](https://github.com/hobuinc/usgs-lidar)), open it in a browser and press Start.
   It saves `place2mc-data.json`: the map and the scan, boiled down (about 1.5 MB for 1.5 km x 1.5 km).
2. `python place2mc.py --osm-file place2mc-data.json --lidar place2mc-data.json --center LAT,LON --radius SIZE/2`

![Old Main at Franklin & Marshall College, from the laser scan](docs/fandm-oldmain.jpg)

Example: [Franklin & Marshall College](examples/fandm), Lancaster, Pennsylvania, from the 2019 scan (11.4 million laser
points); [walk around it](https://raw.githack.com/AstroAli5/place2mc/main/examples/fandm/Walk%20around%20Franklin%20%26%20Marshall%20College.html). On the 86 named buildings, 93.5% of the roof is within 1 m of the scan; Old Main's tower comes out 36 blocks
tall (the scan says 36.0 m, the college archives 121 ft, 36.9 m).

## Any place on Earth

Every place gets the climate it really has, from a world climate map: the biome, the colour of the grass and the
leaves, sand or dry earth where nothing is mapped, and the trees that grow there.

![The same test town in a temperate climate, a hot desert, a rainforest and a boreal forest](docs/climates.jpg)

| | |
|---|---|
| ![A road bridge over a river](docs/bridge-river.jpg) | ![A railway viaduct over a street](docs/viaduct.jpg) |
| ![West Oakland's elevated railway, from the real map](docs/west-oakland-viaduct.jpg) | ![Monaco's harbour, 25 blocks deep](docs/deep-sea.jpg) |
| ![Swimming in Monaco's harbour: seagrass and kelp](docs/underwater.jpg) | ![A diagonal footbridge over a river with seagrass](docs/diagonal-footbridge.jpg) |

## How it works

Everything sits where it is in the real place, at real size: 1 block is 1 metre.

![Left: the map of ALA. Right: the same square in Minecraft, from above](docs/map-to-world.jpg)

```mermaid
flowchart LR
  OSM["OpenStreetMap<br>streets, buildings, water, trees"] --> MAP
  OV["Overture Maps<br>buildings the map lacks, land cover"] --> MAP
  DEM["Elevation tiles<br>real hills"] --> MAP
  TAGS["Your tags (optional)<br>colours, materials, floors"] --> MAP
  MAP["Surface map<br>1 block = 1 m"] --> BLOCKS["Blocks<br>buildings, rooms, roads, lamps, trees"]
  BLOCKS --> JAVA["Java world"]
  BLOCKS --> BED["Bedrock .mcworld"]
  BLOCKS --> WALK["Walk-through page"]
  BLOCKS --> PICS["Pictures with the real sun"]
```

What gets built, besides streets, buildings and hills:

- **Buildings** at their mapped height and in their mapped colours and materials (brick, plaster, concrete, wood,
  green or red metal roofs), with windows, doors, floors, sloped roofs with eaves or flat roofs with rooftop units
- **Rooms** behind the windows: inner walls with doorways, bookshelves, desks, chairs and hanging lanterns on every floor
- **Streets** at their real width, with sidewalks, centre lines, zebra crossings, traffic lights, street lamps and
  half slabs where a street climbs
- **Car parks** with bay lines and parked cars; shelters and covered walkways on pillars
- **Fences, garden walls, face-brick walls and hedges**, railway and tram tracks, benches
- **Bridges** at the right height over rivers, roads and railways, with ramps, walls and pillars; tunnels left out
- **Nature** in the place's own climate: parks, forests, lawns, street trees and mapped trees (oak, birch, spruce,
  acacia, jungle), bushes and flowers by the walls, dead bushes in dry places, rivers, lakes and the sea at its depth

## Use it

1. Install Python 3 from [python.org](https://www.python.org/downloads/) (on Windows, tick "Add python.exe to PATH").
2. Download this repository (green **Code** button, **Download ZIP**) and unzip it.
3. Double-click **start-windows.bat** (Windows) or **start-mac.command** (Mac). A page opens in your browser.
4. Search for a place or click on the map, choose the size and the edition, and press **Convert**. Or press
   **Walk around it** to just walk there in the browser (quicker, no Minecraft files); inside, `/go` takes you
   anywhere else. To play with friends on the same Wi-Fi, start with **play-together-windows.bat** or
   **play-together-mac.command** instead (see [Play together](#play-together)).
5. When it says Done:
   - **Walk around**: press **Walk around** to walk, fly and build right in the browser (see [Controls](#controls)).
     The file `Walk around <name>.html` in the world folder does the same on any computer or phone: just open it.
   - **Java**: open Minecraft, go to Singleplayer, and the new world is in the list. You start on a street in the middle.
   - **Bedrock**: press **Add to Bedrock** (on Windows, Minecraft opens and imports the world), or send the
     `.mcworld` file to your phone or tablet and open it there.

New worlds are Creative, Peaceful, always noon, with no mobs, and empty around the built square.

| Edition | Works with |
|---|---|
| Java | 1.21.4 or newer for new worlds; 1.18 to 1.21.3 with `--world` (build into a Superflat world you made) |
| Bedrock | 1.21.120 or newer on Windows, Android, iPhone and iPad (anything that opens a `.mcworld` file) |

## Command line

```
pip install numpy pillow
python place2mc.py "Needham, Massachusetts"                       # new Java world
python place2mc.py "Needham, Massachusetts" --edition both --screenshots
python place2mc.py --center 51.5007,-0.1246 --radius 500 --edition bedrock
```

To make a place look more like itself, give it the colours and materials the map doesn't have yet:
`--tags file.json` adds building colours, wall and roof materials, roof shapes and floors (see
`examples/ala/ala-tags.json`, made from African Leadership Academy's campus photos). Tags already on
OpenStreetMap (`building:colour`, `building:material`, `roof:colour`, `roof:material`, `roof:shape`,
`building:levels`) are used automatically.

Pictures: `--screenshots` draws the result in the afternoon sun with shadows, plus the rooftops at sunset and a
street at night. `--picture-time morning|midday|afternoon|sunset|night` picks the time, `--plain-pictures` the
game's plain noon light (faster).

Other options: `--osm-file map.osm` (work offline from a saved map), `--flat` (no hills), `--preview-only`,
`--textures PATH` (a game .jar or resource pack for the pictures). `python place2mc.py --help` lists them all.

## Example

[`examples/ala`](examples/ala): African Leadership Academy in Johannesburg, one example among any place you choose.
[Walk around it in your browser](https://raw.githack.com/AstroAli5/place2mc/main/examples/ala/Walk%20around%20ALA.html),
or download `Walk around ALA.html` and open it. Its tag file shows how to make a place look more like itself
(the school's red face-brick walls and dark green metal roofs, from campus photos and Street View).

## What's new

| Version | |
|---|---|
| **2.7** | place2mc Earth's heights carry on from one place to the next (no more dip at every border): the same elevation for each spot whichever place asks, measured from a gently varying base all places share; the sea at one height everywhere; open sea where the map has nothing but the seabed is deep; deep ground no one sees left out. |
| **2.6** | place2mc Earth's map grows ahead of you: near the edge of a built place, the next one is built by itself. Each place is built on the UTM grid, so neighbours line up (along a border in Monaco, 87 % of the map carries on across it, against 19 % before) and their seas join. Sand, gravel and concrete powder with nothing under them (a gravel bridge deck) become look-alikes that stay, as the game made them fall once it put a place in. |
| **2.5** | place2mc Earth, like WorldCraft: a Minecraft server where `!go` and any place builds it where it really is on Earth while everyone plays (UTM at one block a metre, 800 by 800 block cells, the game's `/place template`), `!go` to a place already built is instant, `!where` gives your latitude and longitude; places are written the way the server's version saves them (read from its own block list) and the game forgets each one's files once it is in, so even a dense city like Cairo goes in without stopping the server; `--memory`; checked in Mojang's server for 1.21.4 and the newest release. |
| **2.4.1** | Checked in the real game: Mojang's Minecraft Java server (1.21.4 and the newest release) opens worlds of Monaco and of Tahrir Square in Cairo and runs every `/function go` in them, whenever the converter changes (`.github/workflows/game.yml`); it found a missing part of `level.dat` (the End's dragon fight) that 1.21.4 reported as an error, now written as a new world has it. |
| **2.4** | `/go` in the real game, like WorldCraft: in Java `/function go:` and Tab through every building, street and area of the place (`/function go:old_main`), in Bedrock `/function go/old_main`; `go:list` and `go:start`; the same spots as the walk-through's `/go`, from packs inside the worlds. |
| **2.3.1** | Autumn only where it really happens: leaves turn only in climates with a cold season, so deserts, hot steppes and the tropics (Cairo, Phoenix, Dubai, Singapore) stay green, while New York, Tokyo and Venice still turn; the same rule in the walk-through and the Java and Bedrock worlds. The site now shows every place in the newest walk-through, so fixes reach places made before them. |
| **2.3** | Online, for anyone: a public site with a globe of places (click to walk, + to ask for any place on Earth, made every 3 hours by GitHub Actions), online rooms on Cloudflare's free plan; notes left at places (`/note`), races with a top-10 board (`/race`, `/board`), tag (`/tag`), the same on the Wi-Fi; a skill to make your own |
| **2.2** | Play together: friends on the same Wi-Fi join you in any of your places (`--share`, or the play-together files); everyone sees everyone as a figure with a name, moves glide, Enter chats (bubbles over heads), building and doors are shared and kept for whoever comes later; `/name`, `/who`; friends can walk, chat, build and `/go` to your places, only your computer can make new ones |
| **2.1** | Go anywhere, like WorldCraft: `/go` to any building, street or park (out of its main door, facing it), or through the app to any place on Earth, made in about half a minute and kept in **Your places** (gold on the app's map); `/tp`, `/places`; a map of the whole place (Tab) to search and click, and a corner map; **Walk around it** in the app; fixes: you could not step from a doorway onto a carpet, and Esc on the map paused the game |
| **2.0** | Every kind of building has its own inside: wooden floors, cream walls, blue corridor carpet and a rug in every room in residence halls; white ceilings with light panels and carpet in offices; tiled floors in classroom buildings; green carpet in libraries; a red carpet up the aisle of chapels and theatres; open-plan desks, lab benches or lounges in the middle of big buildings; a light on every floor (top floors were dark); rooms lit in warm white, so they keep their colours (before and after: [F&M](docs/fandm-insides-before-after.jpg), [more](docs/insides-before-after.jpg)); the F&M example rebuilt |
| **1.9** | Real floor plans for every building: rooms with doors off corridors, staircases to every floor (also inside steep roofs), lamps, real beds; doors open in the walk-through (right-click); pitch lines, goals, nets, hoops, stands, statues, bike racks and more from the map; autumn leaves for the game worlds (a Java resource pack, a Bedrock world pack) |
| **1.8** | Real heights from laser scans in the US: every roof, tower and tree as measured; insides built for what each building is (library, chapel, pool, gym, dorm, theatre, dining hall, museum, lab, classroom); name signs at every named building and "where am I" in the walk-through; autumn leaves by date; Franklin & Marshall College as the example |
| **1.7** | The walk-through moves exactly like the game (8 measurements, all match); creative mode to break and place blocks, with a hotbar, kept in your browser; a map of the code made with [graphify](https://github.com/Graphify-Labs/graphify) |
| **1.6** | Spotify in the walk-through; stop and give-way signs on the right side of the road for each country, bus stops with shelters, fire hydrants, bins, street lamps where the real ones are |
| **1.5** | Street-name signs with the real names (Java, Bedrock, walk-through); "now": the real sun this minute |
| **1.4** | Footsteps, birds, crickets, waves, wind, original piano music, your own songs; seagrass and kelp; swimming |
| **1.3** | The real climate everywhere; the sea at its real depth; bridges and tunnels |
| **1.2** | This page: the time-lapse, the fly-over and a live walk-through |
| **1.1** | The real sun and shadows in the pictures too |
| **1.0** | Sun, shadows, lamps at night and water reflections in the walk-through; rooms behind the windows; brick walls |
| **0.9** | Faster walking, furnished rooms, car parks, traffic lights, covered walkways, building heights from floors |
| **0.8** | Overture buildings and ESA land cover where OpenStreetMap is thin |
| **0.7** | Building colours and materials, and tag files to add what the map lacks |
| **0.6** | The walk-through and the Minecraft-style textures |

## Where the map is thin

OpenStreetMap is detailed in many cities but thin in many places (African Leadership Academy has 11 of its
buildings on it). So place2mc also reads **Overture Maps**, a free worldwide map that adds buildings found in
aerial imagery (Microsoft, Google) and Esri's community maps, with heights, floors and roof details where known,
and **ESA WorldCover** land cover (forest, shrubs, crops, bare ground) seen from space. It only adds what
OpenStreetMap does not have, and never replaces it. Turn it off with `--no-overture`.

## Roadmap

[docs/ROADMAP.md](docs/ROADMAP.md): what was wrong and has been fixed, what research found about making this work
for any place in the world, and what comes next. [docs/code-map.md](docs/code-map.md): how the code fits together,
mapped with graphify.

## How it was checked, and what was not

The worlds were read back block by block with independent readers: nbtlib and anvil-parser2 for Java,
and for Bedrock a separate Python reader plus rusty-leveldb (the database library Arnis uses). Every block
name and state was checked against the game's own block lists from PrismarineJS/minecraft-data for Java 1.18,
1.21.4 and Bedrock 1.21.120, and every sign's text and colour was read back from both editions. A made-up test
town checks the details one by one (crossings, walls, rails, bridges, the tunnel, the lake, street names, road signs,
the bus shelter, hydrants, bins, lamps). In a browser, tests measure the movement against the game, count the
footsteps, notes and bird calls, try the building and the Spotify box, and run the whole app from map to world.
`tests/check_go_packs.py` builds both editions and parses every `/function go` command in the game's own command trees (Java 1.21.4, 1.21.5, 1.21.8 and 26.1, from minecraft-data), then checks that each place lands you in open air on solid ground in the world as written, and that Bedrock goes to the same spots. `tests/walk_go.py` checks that every `/go` spot has room to stand and ground underfoot, and tries the command line,
the map and the corner map; `tests/app_go.py` runs the app and goes to a new place, a name, a place already made,
and cancels one, all in a browser; `tests/walk_doors.py` really walks through a door. `tests/room_check.py` talks to
the rooms with a small WebSocket client of its own (handshake, positions, chat, building, late joiners, leaving, and
the limits); `tests/walk_together.py` puts three players in one place in a browser and checks that they see each
other, that moves glide, and that chat, building, notes, races and tag work; `tests/share_check.py` checks what a
friend on the Wi-Fi can and cannot do. `tests/worker_check.mjs` runs the online rooms in Cloudflare's own runtime
(wrangler dev) and checks every message and limit, then the same against the app's rooms; `tests/site_check.py`
makes places with `make_site.py`, serves the site the way GitHub Pages does, and walks it in a browser: the globe,
a note still there after everyone left, `/go` between places, asking for new ones, and the builder making them.

Live downloads were checked on GitHub's own computers: the site's first run made Times Square, Tahrir Square,
Shibuya Crossing, Piazza San Marco and Monaco from the live map, buildings and heights (8 minutes for all five).

In the real game, on GitHub's own computers: Mojang's Minecraft Java server, for 1.21.4 and for the newest release,
opens a Monaco world and a Tahrir Square world made from the live map (`.github/workflows/game.yml`,
`tests/game_server.py`). It must read each world with no errors at all; then a test armour stand runs every
`/function go`, and the game itself reports where it stands, which way it faces and that the ground under it is
solid. That run found that 1.21.4 missed the End's dragon fight in `level.dat`, which is now written as a new world
has it. place2mc Earth gets the same treatment (`tests/earth_game.py`): a test armour stand asks for Monaco, the
cell is built and placed while the server runs, and the game reports where it landed, that the ground under it is
solid, that blocks sampled from the structure files are there, that the game has let go of them, that a second spot
is instant, that the place west of Monaco is built by itself once the stand goes near that edge, and that Monaco is
still there after a restart; then a place by name from the live map. `tests/check_earth.py` compares the grid with
PROJ, the structure files with the same place written as a world, block for block, and Monaco's place with the one
west of it along their border: the map, and on made-up hills the ground; and a place out at sea. The servers run with
Minecraft's EULA accepted by the owner of this repository, for testing only.

Not checked yet: the Bedrock worlds in the real game, walking the Java worlds in the game's own client (the server
opened them, but nobody has played them), two real
computers or phones playing together (the tests ran every player on one computer), the online rooms on Cloudflare
itself (they were run in Cloudflare's own runtime, locally), place-name search against the live Nominatim, the
game's own textures for the pictures, Spotify actually playing, and how the walk-through feels on a real phone or
with a real mouse.

## Credits

- Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL). Worlds built from
  it contain OpenStreetMap data, so credit it if you share them.
- Buildings the map lacks: [Overture Maps Foundation](https://overturemaps.org) (ODbL); land cover from
  [ESA WorldCover](https://esa-worldcover.org) (CC BY 4.0), through Overture's base theme. The way to read them
  (PMTiles over HTTP) follows Arnis.
- Elevation: Terrain Tiles on AWS (Mapzen / Tilezen), from SRTM, USGS, NOAA ETOPO1 (sea depths) and other
  public sources.
- Climate: the Köppen-Geiger map of Rubel, Brugger, Haslinger and Auer (2016), as shipped in
  [kgcpy](https://github.com/cwru-sdle/kgcpy) (BSD-3), reduced to 0.25 degrees in `data/koppen.png`.
- Bridges follow the idea of [OSM2World](https://osm2world.org): heights worked out from the map and the terrain.
- Textures for the pictures and the walk-through when Minecraft is not installed: [Pixel Perfection CE](https://github.com/Athemis/PixelPerfectionCE)
  by XSSheep and contributors, CC BY-SA 4.0 (see `textures/pixel-perfection-ce/CREDITS.md`).
- Map in the app: [Leaflet](https://leafletjs.com) (BSD-2-Clause, licence in `app/leaflet/LICENSE`).
- [Arnis](https://github.com/louis-e/arnis) (Apache-2.0) does the same job in more detail; its Bedrock worlds
  were the reference for the Bedrock file layout and settings used here.
- Block lists for the tests: [PrismarineJS/minecraft-data](https://github.com/PrismarineJS/minecraft-data).
- The game's movement numbers: the Minecraft Wiki (Player, Transportation); Bedrock's sign format: PocketMine-MP.
- Code map: [graphify](https://github.com/Graphify-Labs/graphify) (Apache-2.0).
- The globe: [globe.gl](https://github.com/vasturiano/globe.gl) by Vasco Asturiano (MIT), with the NASA Blue Marble
  Earth from [three-globe](https://github.com/vasturiano/three-globe); place search on the globe:
  [Nominatim](https://nominatim.org) ([usage policy](https://operations.osmfoundation.org/policies/nominatim/)).
- Online rooms: [Cloudflare Workers and Durable Objects](https://developers.cloudflare.com/durable-objects/).
- Going anywhere with `/go` and playing together were inspired by [WorldCraft](https://worldcraft.gg) and the
  [Stanford Simulator](https://stanfordsimulator.com) by Matthew Yu; no code from either is used.
- No Minecraft files are included or copied. Not an official Minecraft product; not approved by or associated
  with Mojang or Microsoft.
