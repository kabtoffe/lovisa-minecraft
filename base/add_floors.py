"""Set building:levels in Arnis' saved OSM data from the Ryhti building register.

usage: add_floors.py osm.json ryhti.json out.json
"""
import json
import math
import sys
from collections import Counter

SMALL_M2 = 150   # unmatched buildings below this get one floor
NEAR_M = 8       # a register point this close to an outline still counts

osm = json.load(open(sys.argv[1]))
register = json.load(open(sys.argv[2]))["features"]
els = osm["elements"]
nodes = {e["id"]: (e["lon"], e["lat"]) for e in els if e["type"] == "node"}
ways = {e["id"]: e for e in els if e["type"] == "way"}

KX, KY = 111320 * math.cos(math.radians(60.45)), 111320


def xy(lon, lat):
    return lon * KX, lat * KY


def ring(refs):
    return [xy(*nodes[r]) for r in refs if r in nodes]


def inside(p, poly):
    x, y = p
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def distance(p, poly):
    best = float("inf")
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0, min(1, ((p[0] - x1) * dx + (p[1] - y1) * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, math.hypot(p[0] - x1 - t * dx, p[1] - y1 - t * dy))
    return best


def area(poly):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


buildings = []  # (element, outlines)
for e in els:
    tags = e.get("tags", {})
    if "building" not in tags or tags["building"] == "roof":
        continue
    if e["type"] == "way":
        rings = [ring(e["nodes"])]
    elif e["type"] == "relation":
        rings = [ring(ways[m["ref"]]["nodes"]) for m in e["members"]
                 if m["type"] == "way" and m["role"] != "inner" and m["ref"] in ways]
    else:
        continue
    rings = [r for r in rings if len(r) > 2]
    if rings:
        buildings.append((e, rings))

floors = {}
for f in register:
    n = f["properties"].get("number_of_storeys")
    if not n or not f.get("geometry"):
        continue
    p = xy(*f["geometry"]["coordinates"])
    best, best_d = None, NEAR_M
    for i, (_, rings) in enumerate(buildings):
        if abs(rings[0][0][0] - p[0]) > 300 or abs(rings[0][0][1] - p[1]) > 300:
            continue
        d = 0 if any(inside(p, r) for r in rings) else min(distance(p, r) for r in rings)
        if d < best_d or d == 0:
            best, best_d = i, d
            if d == 0:
                break
    if best is not None:
        floors[best] = max(n, floors.get(best, 0))

stats = Counter()
for i, (e, rings) in enumerate(buildings):
    tags = e["tags"]
    if "building:levels" in tags or "height" in tags:
        stats["kept OSM value"] += 1
    elif i in floors:
        tags["building:levels"] = str(floors[i])
        stats[f"register: {floors[i]} floors"] += 1
    elif sum(map(area, rings)) < SMALL_M2:
        tags["building:levels"] = "1"
        stats["unmatched small: 1 floor"] += 1
    else:
        stats["unmatched large: Arnis guess"] += 1

json.dump(osm, open(sys.argv[3], "w"))
print("buildings:", len(buildings))
for key, count in sorted(stats.items()):
    print(f"  {key}: {count}")
