---
name: place2mc
description: Turn any real place into a Minecraft world (Java or Bedrock) or a browser walk-through with place2mc, put places on a place2mc site, or set up someone's own copy of the site with its globe and online rooms. Use when someone wants a real town, campus, street or landmark in Minecraft or to walk around it in the browser.
---

# place2mc: any real place, block by block

place2mc (https://github.com/AstroAli5/place2mc) builds a place from open map data: OpenStreetMap streets and
buildings, Overture buildings where the map has none, Terrain Tiles for hills and sea depth, US laser scans where they
exist. It makes a Java world, a Bedrock `.mcworld`, and a walk-through page that runs in any browser.

## Make one place

Python 3 with numpy and pillow. Internet is needed (map, buildings, heights are downloaded; nothing is stored in the
repository).

```
git clone https://github.com/AstroAli5/place2mc && cd place2mc
pip install numpy pillow
python place2mc.py "Tahrir Square, Cairo"                       # a new Java world, by name
python place2mc.py --center 30.0444,31.2357 --radius 400         # by latitude, longitude; radius in metres
python place2mc.py "Shibuya Crossing" --edition both             # Java and a Bedrock .mcworld
python place2mc.py "Monaco" --walk-only out/monaco               # only the walk-through page (quickest)
```

- The radius is half the side of the square: 400 means 800 × 800 blocks. 300 to 600 is a good size; above 800 it
  gets slow.
- The output says where things went: `WORLD:` (the Java world folder, already in the Minecraft saves list when
  Minecraft is installed), `MCWORLD:` (open it on Windows, phones and tablets to import), `WALK:` (the page).
- `--tags file.json` makes a place look more like itself (building colours, materials, roofs): see
  `examples/ala/ala-tags.json`.
- In the US, `--lidar` with a scan file gives every roof and tree its measured height (see README, "Real heights
  from laser scans").
- If a name finds the wrong place, use `--center` with the coordinates from the map.

The app does the same with a map to click on: `python place2mc_app.py`, or double-click `start-windows.bat` /
`start-mac.command`. Inside a walk-through opened from the app, `/go <any place on Earth>` makes it and goes there.

## Check what was made

Open the walk-through page in a browser and look: streets where the map has them, buildings with doors and rooms,
hills and water. Press `/` for commands (`/go`, `/places`, `/help`) and Tab for the map. The tests in `tests/` check
worlds block by block (`tests/verify_world.py`, `tests/verify_bedrock.py`) and the page in a browser
(`tests/walk_go.py`, `tests/walk_doors.py`).

Never say a world was tested in the game unless someone opened it in Minecraft.

## Play together

- Same Wi-Fi: start the app with `--share` (or `play-together-windows.bat` / `play-together-mac.command`); friends
  open the address it prints.
- Online, for anyone: the public site (below). Everyone in a place sees everyone else, Enter chats, building is
  shared, `/note <words>` leaves a note there for later visitors, `/race <place>` races on foot with a top-10 board,
  `/tag` starts a round of tag.

## A public site of your own

The repository publishes itself: a globe of places at `https://<user>.github.io/<repository>/`, with online rooms.

1. Fork the repository on GitHub.
2. Settings > Pages > Source: **GitHub Actions**.
3. For the online rooms (optional, free), with no token to handle: change `SITE_URL` and `ALLOWED_ORIGINS` in
   `worker/wrangler.jsonc` to the fork's own site; make a Cloudflare account (GitHub sign-in works); Workers &
   Pages > Create > Connect GitHub, only this repository, Advanced settings > Path `/worker`, Preview builds off,
   Deploy; then add the repository variable `ROOMS_URL` = the `https://place2mc.<subdomain>.workers.dev` address it
   shows. Granting the GitHub app and confirming with a passkey are the person's own clicks. (Alternative: the
   secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, which the person types themselves: never ask for a
   token or password in a chat.)
4. Actions > Site > Run workflow. The first run makes the first places (listed in `.github/workflows/site.yml`,
   step "The first places": change them to the places you want) and publishes the site. After that it runs every
   3 hours and makes the places people ask for with + on the globe (at most 25 a day).

To add a place to the site by hand: `python make_site.py add places "Name" LAT,LON` in a copy of the `places`
branch, then push it; or ask for it with + on the globe.

## Limits to tell people

- The map is only as good as OpenStreetMap there: some places have every building, some only roads.
- New places on the site are made in batches, every few hours, not instantly.
- Online, building lasts a day; notes stay until their writer removes them or three people report them.
- Map data © OpenStreetMap contributors (ODbL): worlds and pages made from it must credit it when shared.
