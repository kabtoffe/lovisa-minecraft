---
name: photo-build
description: Turn photos of real places into buildings in a Minecraft Bedrock world modelled on a real town, and add them to the build queue. Use whenever the user sends a photo of a building, landmark, bridge, monument, boat, park feature or street to build in that world, asks to redo or fix a building there, asks to go through survey photos, or asks about the build queue.
---

# Photo to Minecraft building

The world is an Arnis-generated copy of a real town at 1 block = 1 metre, on a Bedrock server. A queue worker
builds blueprints one at a time, so the job here is: look at the photo, find the place, design it, preview it,
push it, and move on. Don't wait for the build.

Settings (area, server, map data) are in `~/.config/photo-build/config.json`; see `README.md` next to this file.
Helpers: `scripts/blueprint.py` and `scripts/survey.py`, usage at the top of each. Keep design files and
previews together in one folder that is under version control.

## Steps

1. **Read the photo.** Note storeys, wall and roof colours, window rhythm, roof shape, and the two or
   three features that make the place recognisable. Those features matter more than exact windows.
2. **Find it on the map.** `blueprint.py find <name or street, in any local language>`, then
   `blueprint.py near X Z`. Use the mapped outline for position and direction. Work out which way the
   camera faced (x grows east, z grows south). If two buildings fit, ask.
3. **Check what is already there.** Other design files in the design folder may cover the same spot;
   extend or replace that design so one build doesn't silently undo another.
4. **Write the design** (template below).
5. **Preview** with `blueprint.py preview design.py <side the photo was taken from>`, then look at the
   picture and compare it with the photo. Fix what is wrong before pushing: missing walls, trim
   drowning the main colour, roofs at the wrong height.
6. **Push** with `blueprint.py push design.py`. Each push is one job; push again to redo a building.
7. **Report briefly:** what and where (x, z), what you simplified, and anything you guessed
   (which way it faces, sides the photo didn't show), so the user can correct it.

`blueprint.py status` shows the queue and `blueprint.py result <NAME>` one job's outcome. Read a result
before saying something was built. `ok: false` lists examples of mismatched blocks.

## Design template

```python
import os, sys
sys.path.insert(0, os.path.expanduser("~/.claude/skills/photo-build/scripts"))
from blueprint import poly, cells, edge, inset, ring

NAME = "my-house"                       # lowercase, digits, dashes

def build():
    p = poly(123456)                    # way id from `find` / `near`
    cs = cells(p); walls = edge(cs)
    blocks, clear = {}, {}
    for c in cs:
        clear[c] = 0                    # air above the ground here, removing the old building
        if c in walls:
            for y in range(1, 8):       # y is height above the ground
                blocks[c[0], y, c[1]] = "gray_stained_glass" if y in (2, 3, 5, 6) and (c[0]+c[1]) % 4 == 0 else "mangrove_planks"
        blocks[c[0], 8 + inset(c, cs) // 2, c[1]] = "deepslate_tiles"
    return [(blocks, clear, ring(p))]   # probes, or an int for a known ground level
```

One part per building, each with its own ground.

## Things that have gone wrong before

- **Ground level.** It is the median of the probes. On a slope the build floats or gets buried: if the
  ground values in the result disagree by more than about 3, survey the spot and rebuild with a fixed y.
  Put probes on open ground, not on roofs, trees or water (unless water level is what you want).
- **Diagonal walls** are stair-stepped. Decide which face a block belongs to from its distance along the
  building's axes, not from which neighbour is empty. One-block trim lines look twice as heavy.
- **Roofs** over parts of different heights need walls between the levels, or you can see inside.
- **Blocks:** plain Bedrock ids only, no states (`brick_block`, not `bricks`). Lanterns, grass and
  carpets need support or pop off. Fences don't join diagonally. An unknown id fails silently in game,
  so take the preview's magenta warning seriously.
- **Scale:** lettering, carving and thin ironwork don't fit. Say so instead of faking it.
- **Rebuild a wider area than the thing itself.** Clearing removes 35 blocks above every `clear` column. Before
  rebuilding, look at what stands in the world several blocks around the spot, not only inside the map outline, and
  clear the old version with a generous margin (about 5 blocks, more for bridges and other long structures).
  Generated roofs overhang by 2 to 4 blocks, and a generated bridge was once left wrapped around its hand-built
  replacement. Leave neighbouring buildings, terrain and other hand-built things out of the margin.
- **Queue order matters.** Jobs run oldest first. A clean-up or clear job computed earlier can cut holes in a
  newer building if the order is changed, so don't jump the queue around one.
- **Scripts that import the queue's `push` directly** need `BUILD_HOST`; importing `blueprint` first sets it.
- **Don't send server commands yourself** while the queue has work: it mixes into the worker's log and
  can unload its areas. Surveys wait until `status` shows nothing queued or working.

## Privacy

The user's photos are reference only. Never publish them (no repo, issue or artifact). Designs of private
homes are personal too: start the job NAME with `private-` and keep those files out of anything public.

**Private houses from photos:** copy whatever detail the photos show (windows, porches, chimneys and so on). When
they show too little for that, still take the colours: paint the walls, roof, trim and plinth and keep the shape the
house already has. Either way it stays in a `private-` job.

## Survey inbox

Photos collected with the survey page (`survey/` in the same repo) carry position and compass heading.

1. `survey.py fetch <scratchpad>/survey` (never into a repo or the design folder), then `list`.
2. A position is where the photographer stood, not the building; allow for the accuracy. Treat heading trust
   `low` / `none` or `capture_method` `file` with suspicion and check against the map.
3. `survey.py done <dir> N ...` marks only the photos you actually used. Leave unplaced ones as new and ask.

## A batch of photos (a walking survey)

Dozens of photos are too many to design one by one. What works:

1. `sheets`, and read every sheet. Then `match`, and `map` (if there is an aerial image) over each stretch of
   the walk to settle which building each photo shows. The ray hit is a suggestion: the nearest outline is
   often only in the way.
2. Tell the user what is in the set and how you plan to build it, and wait for a yes.
3. **Ordinary buildings** from one table of outline id to wall, roof, storeys and window style, fed to one
   generator.
4. **Landmarks** by hand. Look at a larger crop of each photo first.
5. A building in a photo may already be hand-built. Preview the existing design and change only what the new
   photo contradicts.
6. A building seen in photos but missing from the map gets a hand-traced polygon; say the size is approximate.
7. Private homes go in their own `private-` job, separate from the town; at least get their colours right.
