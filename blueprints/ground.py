"""Probe ground height just outside each building footprint."""
import json, math, re, mc, townhall as t
IDS = [227697298, 227697355, 838988222, 499711992, 880301196, 499711993, 499683892, 227697316, 227697299]
osm = json.load(open('../data/outlines.json'))['elements']
n = {e['id']: t.world(e['lat'], e['lon']) for e in osm if e['type'] == 'node'}
polys = {e['id']: [n[i] for i in e['nodes']][:-1] for e in osm if e['type'] == 'way' and e['id'] in IDS}
pts = {}
for i, p in polys.items():
    cx, cz = sum(a for a, _ in p) / len(p), sum(b for _, b in p) / len(p)
    far = sorted(p, key=lambda q: math.atan2(q[1] - cz, q[0] - cx))
    pick = [far[k * len(far) // 4] for k in range(4)]
    pts[i] = [(round(x + 3 * (x - cx) / math.hypot(x - cx, z - cz)), round(z + 3 * (z - cz) / math.hypot(x - cx, z - cz))) for x, z in pick]
if __name__ == "__main__":
    mc.run(["tickingarea add 520 0 1005 660 0 1140 sq_a", "tickingarea add 570 0 1110 780 0 1215 sq_b", "tickingarea add 660 0 1005 780 0 1110 sq_c"], 8)
    out = mc.run([f"testforblock {x} {y} {z} air" for v in pts.values() for x, z in v for y in range(-48, -26)], 8)
    solid = {}
    for x, y, z, name in re.findall(r"The block at (-?\d+),(-?\d+),(-?\d+) is (.+?) \(", out):
        solid.setdefault((int(x), int(z)), {})[int(y)] = name
    soft = re.compile(r"grass$|Short Grass|Leaves|Flower|Fern|Snow|Carpet|Rail|Fence|Wall|Sapling|Light|Log|Torch|Lantern|Sign|Bush")
    res = {}
    for i, v in pts.items():
        hs = []
        for p in v:
            col = solid.get(p, {})
            top = [y for y, name in col.items() if not soft.search(name)]
            y = max(top) if top else None
            if top: hs.append(y)
            print(i, p, y, col.get(y))
        res[i] = hs
    json.dump(res, open('ground.json', 'w'))
    print(res)
