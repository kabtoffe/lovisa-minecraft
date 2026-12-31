"""Shared helpers: footprints, ground probing, preview rendering, placing and checking."""
import json, math, re, statistics
import mc, townhall as t, houses as h

osm = json.load(open('../data/outlines.json'))['elements']
N = {e['id']: t.world(e['lat'], e['lon']) for e in osm if e['type'] == 'node'}
def poly(i): return [N[n] for n in next(e for e in osm if e['type'] == 'way' and e['id'] == i)['nodes']][:-1]

def cells(p):
    xs, zs = [a for a, _ in p], [b for _, b in p]
    return [(x, z) for x in range(int(min(xs))-1, int(max(xs))+2) for z in range(int(min(zs))-1, int(max(zs))+2)
            if h.inside((x+.5, z+.5), p)]

def areas(points):
    """Ticking areas (10 x 10 chunks at most) covering the points."""
    tiles = sorted({(int(x) // 144, int(z) // 144) for x, z in points})
    return [(f"lm{n}", a*144, b*144, a*144+159, b*144+159) for n, (a, b) in enumerate(tiles)]

def load(points):
    mc.run(["tickingarea remove_all"], 3)
    a = areas(points)
    assert len(a) <= 10, len(a)
    out = mc.run([f"tickingarea add {x0} 0 {z0} {x1} 0 {z1} {n}" for n, x0, z0, x1, z1 in a], 30)
    assert "ERROR" not in out, out[-500:]

SOFT = re.compile(r"Short Grass|Tall Grass|Leaves|Flower|Fern|Snow|Carpet|Rail|Fence|Wall|Sapling|Light|Log|Wood|Torch|Lantern|Sign|Bush")
def heights(points, lo=-52, hi=8):
    out = mc.run([f"testforblock {x} {y} {z} air" for x, z in points for y in range(lo, hi)], 10)
    col = {}
    for x, y, z, name in re.findall(r"The block at (-?\d+),(-?\d+),(-?\d+) is (.+?) \(", out):
        if not SOFT.search(name): col.setdefault((int(x), int(z)), []).append(int(y))
    return {p: max(v) for p, v in col.items()}

def ring(p, k=6, out=3):
    cx, cz = sum(a for a, _ in p)/len(p), sum(b for _, b in p)/len(p)
    s = sorted(p, key=lambda q: math.atan2(q[1]-cz, q[0]-cx))
    pts = []
    for n in range(min(k, len(s))):
        x, z = s[n*len(s)//min(k, len(s))]; d = math.hypot(x-cx, z-cz) or 1
        pts.append((round(x + out*(x-cx)/d), round(z + out*(z-cz)/d)))
    return pts

def commands(blocks, clear):
    air = {(x, j, z): "air" for (x, z), y in clear.items() for j in range(y+1, y+36)}
    return [f"fill {a} {b} {c} {d} {e} {f} {v}" for src in (air, blocks) for a, b, c, d, e, f, v in h.boxes(src)]

def place(blocks, clear, every=5):
    cmds = commands(blocks, clear)
    out = mc.run(cmds, 10)
    errors = [l for l in out.splitlines() if "Syntax error" in l or "outside of the world" in l]
    items = list(blocks.items())[::every]
    out = mc.run([f"testforblock {x} {y} {z} {b}" for (x, y, z), b in items], 20)
    bad = [l for l in out.splitlines() if "The block at" in l or "Syntax error" in l or "outside of" in l]
    print(f"{len(cmds)} commands, {len(errors)} errors; checked {len(items)}: confirmed {out.count('Successfully found')}, "
          f"problems {len(bad)}", *(errors + bad)[:6], sep="\n", flush=True)

def preview(blocks, centre, path, angle=0.0, S=7):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1200, 900), (135, 185, 235)); d = ImageDraw.Draw(img)
    y0 = min(y for _, y, _ in blocks)
    def proj(x, y, z):
        u = (x-centre[0])*math.cos(angle) + (z-centre[1])*math.sin(angle)
        v = (x-centre[0])*math.sin(angle) - (z-centre[1])*math.cos(angle)
        return 600+u*S, 700-v*S*.45-(y-y0)*S*.95, v*.8-y*.4
    faces = []
    for (x, y, z), b in blocks.items():
        for nb, pts, k in (((0,1,0), [(0,1,0),(1,1,0),(1,1,1),(0,1,1)], 1.1),
                           ((0,0,1), [(0,0,1),(1,0,1),(1,1,1),(0,1,1)], .95), ((0,0,-1), [(0,0,0),(1,0,0),(1,1,0),(0,1,0)], .95),
                           ((1,0,0), [(1,0,0),(1,0,1),(1,1,1),(1,1,0)], .72), ((-1,0,0), [(0,0,0),(0,0,1),(0,1,1),(0,1,0)], .72)):
            if (x+nb[0], y+nb[1], z+nb[2]) in blocks: continue
            if nb[1] == 0 and nb[0]*math.sin(angle) - nb[2]*math.cos(angle) >= 0: continue
            q = [proj(x+i, y+j, z+m) for i, j, m in pts]
            faces.append((sum(p[2] for p in q)/4, [p[:2] for p in q], tuple(min(255, int(c*k)) for c in COLOUR[b])))
    for _, pts, col in sorted(faces, key=lambda f: -f[0]): d.polygon(pts, fill=col)
    img.save(path)

COLOUR = dict(t.COLOUR)
COLOUR.update({"brick_block": (165,82,60), "mangrove_planks": (118,48,48), "stone": (128,128,128), "granite": (155,108,92),
    "andesite": (136,136,138), "cobblestone": (112,112,112), "grass_block": (100,150,70), "smooth_stone": (170,170,170),
    "birch_planks": (205,188,140), "light_gray_concrete": (130,130,125), "polished_andesite": (135,138,138)})
