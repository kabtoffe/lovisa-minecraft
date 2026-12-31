"""The buildings around Lovisa market square, styled from Wikimedia Commons photos.
usage: houses.py preview | build | verify
"""
import json, math, statistics, sys
import townhall as th
from ground import polys

ground = {int(k): v for k, v in json.load(open('ground.json')).items()}
SQ = (636, 1103)

STYLE = {  # floors, storey height, wall, roof, plinth
    227697355: dict(name="orange pharmacy", floors=2, step=5, wall="acacia_planks", roof="deepslate_tiles", arched=True, chimneys=True),
    838988222: dict(name="beige gabled house", floors=3, step=4, wall="birch_planks", roof="polished_andesite", gables=True, plinth="brown_terracotta"),
    499711992: dict(name="1960s block (guess)", floors=3, step=4, wall="smooth_stone", roof="polished_blackstone", modern=True),
    880301196: dict(name="bank pavilion", floors=1, step=4, wall="black_concrete", roof="polished_blackstone", pavilion=True),
    227697298: dict(name="north pavilion", floors=1, step=4, wall="black_concrete", roof="polished_blackstone", pavilion=True),
    499711993: dict(name="cream and yellow houses", floors=2, step=5, wall="smooth_sandstone", wall2="bamboo_planks", split_x=659, door_x=674,
                    roof="deepslate_tiles", arched=True, chimneys=True, balcony=True, plinth="polished_andesite"),
    499683892: dict(name="yellow house", floors=2, step=5, wall="bamboo_planks", roof="deepslate_tiles", chimneys=True),
    227697316: dict(name="pink house", floors=2, step=5, wall="cherry_planks", roof="light_gray_concrete", chimneys=True),
    227697299: dict(name="pink corner house", floors=2, step=5, wall="cherry_planks", roof="light_gray_concrete", chimneys=True),
}

def inside(p, poly):
    x, y = p; hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1): hit = not hit
    return hit

def nearest_edge(p, edges):
    def d(e):
        (ax, az), (bx, bz) = e
        dx, dz = bx - ax, bz - az
        k = max(0, min(1, ((p[0]-ax)*dx + (p[1]-az)*dz) / (dx*dx + dz*dz or 1)))
        return math.hypot(p[0]-ax-k*dx, p[1]-az-k*dz), k * math.hypot(dx, dz)
    best = min(range(len(edges)), key=lambda i: d(edges[i])[0])
    return (best, *d(edges[best]))

def level(i):
    hs = sorted(ground[i]); low = hs[0]
    return round(statistics.median([h for h in hs if h <= low + 4])), low

blocks, clear = {}, {}            # (x,y,z) -> block ; (x,z) -> y to clear from

def build(i):
    s, poly = STYLE[i], polys[i]
    base, low = level(i)
    edges = list(zip(poly, poly[1:] + poly[:1]))
    xs, zs = [p[0] for p in poly], [p[1] for p in poly]
    cells = [(x, z) for x in range(int(min(xs))-1, int(max(xs))+2) for z in range(int(min(zs))-1, int(max(zs))+2)
             if inside((x+.5, z+.5), poly)]
    mine = set(cells)
    for x, z in cells:
        for a in (-1, 0, 1):
            for b in (-1, 0, 1): clear[x+a, z+b] = min(base, clear.get((x+a, z+b), base))
    # the longest edge that faces the square gets the entrance
    def facing(e):
        (ax, az), (bx, bz) = e
        mx, mz = (ax+bx)/2, (az+bz)/2
        nx, nz = bz-az, ax-bx
        if inside((mx + nx/math.hypot(nx, nz), mz + nz/math.hypot(nx, nz)), poly): nx, nz = -nx, -nz
        return ((SQ[0]-mx)*nx + (SQ[1]-mz)*nz) / (math.hypot(nx, nz) * math.hypot(SQ[0]-mx, SQ[1]-mz)), nx, nz
    lengths = [math.dist(*e) for e in edges]
    front = max(range(len(edges)), key=lambda k: lengths[k] * max(0.05, facing(edges[k])[0]))
    step, n = s["step"], s["floors"]
    eave = step * n + 1
    plinth = s.get("plinth", "polished_granite")
    def put(x, z, h, b): blocks[x, base+h, z] = b
    (ax, az), (bx, bz) = edges[front]
    door = (s["door_x"] - ax) / (bx - ax) if "door_x" in s else .5
    for x, z in cells:
        wall = any((x+a, z+b) not in mine for a, b in ((1,0),(-1,0),(0,1),(0,-1)))
        k, dist, along = nearest_edge((x+.5, z+.5), edges)
        L = lengths[k]
        colour = s["wall2"] if "wall2" in s and x + .5 < s["split_x"] else s["wall"]
        if wall:
            bay = 3 if s.get("modern") else 4
            count = max(1, round(L / bay)); width = L / count
            off = abs(along % width - width / 2)
            window = L >= 3 and off < 1.0
            for h in range(low - base, 1): put(x, z, h, plinth)
            for h in range(1, eave + 1):
                j = (h - 2) % step + 1          # position inside a storey
                if s.get("pavilion"):
                    b = colour if h == eave or int(along) % 3 == 0 else "black_stained_glass"
                elif s.get("modern"):
                    b = "gray_stained_glass" if h > 1 and j in (2, 3) and h < eave else colour
                elif h == 1: b = plinth
                elif h == eave or (j == step and n > 1): b = "smooth_quartz"
                elif window and j <= step - 3 + (step == 4): b = "gray_stained_glass"
                elif window and j == step - 2 + (step == 4): b = "quartz_block" if (off < .5 or not s.get("arched") or h > step) else colour
                else: b = colour
                put(x, z, h, b)
            if k == front and abs(along - L*door) < 1.1:
                for h in (1, 2, 3): put(x, z, h, "dark_oak_planks")
                put(x, z, 4, "quartz_block")
        else:
            put(x, z, 0, "spruce_planks")
            for f in range(1, n): put(x, z, f*step + 1, "spruce_planks")
            if x % 6 == 0 and z % 6 == 0: put(x, z, 0, "sea_lantern")
        if s.get("pavilion") or s.get("modern"):
            put(x, z, eave + 1, s["roof"])
        else:
            top = eave + 1 + min(int(dist / 1.8), 3)
            for h in range(eave + 1, top + 1):
                if h == top or wall: put(x, z, h, s["roof"])
            if s.get("chimneys") and x % 9 == 4 and z % 9 == 4 and dist > 2.5:
                for h in range(top + 1, eave + 7): put(x, z, h, "brick_block")
        if s.get("gables") and wall and lengths[k] > 9:
            off = abs(along - L/2)
            if off < 4.5:
                peak = eave + int((4.5 - off) * 1.2) + 1
                for h in range(eave + 1, peak + 1):
                    put(x, z, h, "smooth_quartz" if h == peak else
                        "gray_stained_glass" if off < 1.2 and h in (eave+2, eave+3) else colour)
    if s.get("balcony"):                        # outside the cream house's door
        (ax, az), (bx, bz) = edges[front]
        _, nx, nz = facing(edges[front]); m = math.hypot(nx, nz)
        for t in (-2, -1, 0, 1, 2):
            cx, cz = ax + (bx-ax)*door + (bx-ax)/lengths[front]*t, az + (bz-az)*door + (bz-az)/lengths[front]*t
            x, z = int(cx + nx/m*.9), int(cz + nz/m*.9)
            if (x, z) not in mine:
                put(x, z, step + 1, "polished_blackstone"); put(x, z, step + 2, "iron_bars")

for i in STYLE: build(i)
th_cells = {(x, z) for (x, h, z) in th.blocks}
assert not th_cells & set(clear), "would overwrite the town hall"

th.COLOUR.update({"acacia_planks": (190,105,65), "birch_planks": (205,188,140), "smooth_sandstone": (228,218,180),
    "bamboo_planks": (214,180,90), "cherry_planks": (232,185,178), "black_concrete": (25,25,28),
    "black_stained_glass": (45,55,65), "smooth_stone": (170,170,170), "polished_andesite": (135,138,138),
    "brown_terracotta": (90,62,48), "light_gray_concrete": (130,130,125), "brick_block": (150,85,70)})

def boxes(cells):
    """Greedy merge of {(x, y, z): value} into (x0,y0,z0,x1,y1,z1,value) boxes."""
    left = dict(cells)
    for key in sorted(cells):
        if key not in left: continue
        x, y, z = key; v = left[key]; x1, y1, z1 = x, y, z
        while left.get((x, y1+1, z)) == v: y1 += 1
        while z1-z < 30 and all(left.get((x, j, z1+1)) == v for j in range(y, y1+1)): z1 += 1
        while x1-x < 30 and all(left.get((x1+1, j, k)) == v for j in range(y, y1+1) for k in range(z, z1+1)): x1 += 1
        for i in range(x, x1+1):
            for j in range(y, y1+1):
                for k in range(z, z1+1): del left[i, j, k]
        yield x, y, z, x1, y1, z1, v

def commands():
    air = {(x, j, z): "air" for (x, z), y in clear.items() for j in range(y+1, y+35)}
    return [f"fill {a} {b} {c} {d} {e} {f} {v}" for src in (air, blocks) for a, b, c, d, e, f, v in boxes(src)]

def preview():
    from PIL import Image, ImageDraw
    every = dict(blocks); every.update({(x, th.GROUND+h, z): b for (x, h, z), b in th.blocks.items()})
    for name, turn in (("north", 0.0), ("south", math.pi)):
        a = math.atan2(th.U[1], th.U[0]) + turn
        S = 4.6
        img = Image.new("RGB", (1500, 900), (135, 185, 235)); d = ImageDraw.Draw(img)
        def proj(x, y, z):
            u = (x-SQ[0])*math.cos(a) + (z-SQ[1])*math.sin(a)
            v = (x-SQ[0])*math.sin(a) - (z-SQ[1])*math.cos(a)   # distance away from the viewer
            return 750 + u*S, 470 - v*S*.6 - (y+36)*S*.9, v*.8 - y*.3
        faces = []
        for (x, y, z), b in every.items():
            for nb, pts, k in (((0,1,0), [(0,1,0),(1,1,0),(1,1,1),(0,1,1)], 1.1),
                               ((0,0,1), [(0,0,1),(1,0,1),(1,1,1),(0,1,1)], .95),
                               ((0,0,-1), [(0,0,0),(1,0,0),(1,1,0),(0,1,0)], .95),
                               ((1,0,0), [(1,0,0),(1,0,1),(1,1,1),(1,1,0)], .75),
                               ((-1,0,0), [(0,0,0),(0,0,1),(0,1,1),(0,1,0)], .75)):
                if (x+nb[0], y+nb[1], z+nb[2]) in every: continue
                if nb[1] == 0 and nb[0]*math.sin(a) - nb[2]*math.cos(a) >= 0: continue
                q = [proj(x+i, y+j, z+k_) for i, j, k_ in pts]
                faces.append((sum(p[2] for p in q)/4, [p[:2] for p in q], tuple(min(255, int(c*k)) for c in th.COLOUR[b])))
        for _, pts, col in sorted(faces, key=lambda f: -f[0]): d.polygon(pts, fill=col)
        img.save(f"square-{name}.png")

if __name__ == "__main__":
    print(len(blocks), "blocks;", len(commands()), "commands;", {STYLE[i]['name']: level(i)[0] for i in STYLE})
    if sys.argv[1] == "preview": preview()
    elif sys.argv[1] == "build":
        import mc; mc.run(commands(), 10)
    else:
        import mc
        out = mc.run([f"testforblock {x} {y} {z} {b}" for (x, y, z), b in blocks.items()], 15)
        bad = [l for l in out.splitlines() if "The block at" in l]
        print("expected", len(blocks), "confirmed", out.count("Successfully found the block"), "mismatch", len(bad), *bad[:8], sep="\n")
