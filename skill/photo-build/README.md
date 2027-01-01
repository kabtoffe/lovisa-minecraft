# photo-build: a Claude Code skill

Turns photos of real places into buildings in a Minecraft Bedrock world modelled on a real town, and sends
them to the [build queue](../../queue/README.md).

## Set up for your town

1. Generate the world with [Arnis](https://github.com/louis-e/arnis) (local projection, 1 block = 1 m) and
   install the queue on your server.
2. Link the skill: `ln -s "$PWD/skill/photo-build" ~/.claude/skills/photo-build`
3. Copy `config.example.json` to `~/.config/photo-build/config.json` and edit it.
4. Get the map data for the same area from [Overpass](https://overpass-turbo.eu/) and save it as the `osm` file:

       [out:json][bbox:SOUTH,WEST,NORTH,EAST];
       (nwr["building"]; way["highway"]; nwr["amenity"]; nwr["man_made"]; nwr["natural"]; nwr["historic"];);
       (._;>;); out body;

5. Previews and contact sheets need Pillow.

## Config

| Key | Meaning |
|---|---|
| `bbox` | `[south, west, north, east]` the world was generated from |
| `size` | `[x, z]` size of the world in blocks over that box. Check one known landmark's position in game |
| `host` | SSH name of the server |
| `osm` | Overpass JSON; relative paths count from the config file's folder |
| `declination` | true minus magnetic north where you are, in degrees (east positive) |
| `inbox` | the [survey page](../../survey/README.md)'s inbox on the server |
| `queue_dir`, `queue_code` | queue folder on the server; local copy of `queue/` if not this repo's |
| `ground_range` | lowest and highest block to search for the ground |
| `aerial`, `aerial_px_per_block` | optional north-up aerial image of the whole world, used by `survey.py map` |

Check the licence of your aerial imagery and map data before publishing anything derived from them.
