"""Lovisa town hall (Raatihuone), designed from Wikimedia Commons photos.
usage: townhall.py preview | build
"""
import math, sys

GROUND = -36                       # y of the square's surface
def world(lat, lon):               # the Arnis "local" projection of this world
    return (lon - 26.214) / 0.061 * 3344, (60.467 - lat) / 0.030 * 3335

D = world(60.4572351, 26.2249908)  # front left corner seen from the square
C = world(60.4573841, 26.2255899)  # front right
A = world(60.4573941, 26.2248283)  # back left
W, DEPTH = math.dist(D, C), math.dist(D, A)
U = ((C[0] - D[0]) / W, (C[1] - D[1]) / W)
V = ((A[0] - D[0]) / DEPTH, (A[1] - D[1]) / DEPTH)
MID = W / 2

def uv(x, z):
    dx, dz = x + .5 - D[0], z + .5 - D[1]
    return dx * U[0] + dz * U[1], dx * V[0] + dz * V[1]

def inside(u, v, u0=0, u1=W, v0=0, v1=DEPTH):
    return u0 <= u < u1 and v0 <= v < v1

cells = {(x, z): uv(x, z) for x in range(575, 660) for z in range(1030, 1110)}
blocks = {}                        # (x, h, z) -> block, h = height above ground

def put(x, z, h, b): blocks[x, h, z] = b

def edge(x, z, **box):             # column on the outline of a box
    return any(not inside(*uv(x + i, z + j), **box) for i, j in ((1,0),(-1,0),(0,1),(0,-1)))

def near(a, centres, half=1.0): return any(abs(a - c) < half for c in centres)

C0, C1 = MID - 5.5, MID + 5.5      # the raised centre section
FRONT = [2.5, 6.5, 10.5, MID - 3.5, MID, MID + 3.5, W - 10.5, W - 6.5, W - 2.5]

def facade(u, v, h):
    face = min((v, "front"), (DEPTH - v, "back"), (u, "side"), (W - u, "side"))[1]
    a = v if face == "side" else u
    centres = FRONT if face != "side" else [3, 7.5, 12, 16.5]
    pilaster = face == "front" and (a < 1 or a > W - 1 or abs(a - C0) < .7 or abs(a - C1) < .7)
    if h == 1: return "polished_granite"
    if h in (5, 10) or pilaster: return "smooth_quartz"
    if near(a, centres):
        if h in (2, 3, 6, 7, 8): return "gray_stained_glass"
        if h in (4, 9): return "quartz_block"
    return "cherry_planks"

for (x, z), (u, v) in cells.items():
    if not inside(u, v): continue
    wall = edge(x, z)
    if wall:
        for h in range(1, 11): put(x, z, h, facade(u, v, h))
    else:
        put(x, z, 5, "spruce_planks")
        if int(u) % 6 == 3 and int(v) % 6 == 3:
            put(x, z, 1, "sea_lantern"); put(x, z, 6, "sea_lantern")
    # dark hipped roof
    rise = min(u, W - u, v, DEPTH - v)
    top = 11 + min(int(rise / 1.8), 3)
    for h in range(11, top + 1):
        if h == top or wall: put(x, z, h, "deepslate_tiles")
    # raised centre of the front: small arched windows and a parapet
    if inside(u, v, C0, C1, 0, 3):
        for h in range(11, 14):
            if edge(x, z, u0=C0, u1=C1, v0=0, v1=3):
                b = "cherry_planks"
                if h == 11 and int(u - C0) % 2 == 1: b = "gray_stained_glass"
                if h == 13 or abs(u - C0) < .9 or abs(u - C1) < .9: b = "smooth_quartz"
                put(x, z, h, b)
            else:
                put(x, z, 13, "deepslate_tiles")
        if v < 1 and abs(u - MID) < 1.1: put(x, z, 14, "gold_block")
    # clock tower, set back from the front
    t = dict(u0=MID - 2.7, u1=MID + 2.7, v0=5, v1=10.4)
    if inside(u, v, **t):
        if edge(x, z, **t):
            corner = min(u - t["u0"], t["u1"] - u) < .95 and min(v - 5, 10.4 - v) < .95
            for h in range(12, 21):
                b = "cherry_planks"
                if corner or h in (19, 20): b = "smooth_quartz"
                elif h in (14, 15) and (abs(u - MID) < 1 or abs(v - 7.7) < 1): b = "gray_stained_glass"
                elif h == 17 and (abs(u - MID) < .7 or abs(v - 7.7) < .7): b = "black_concrete"
                elif h in (16, 18) and (abs(u - MID) < 1.5 or abs(v - 7.7) < 1.5): b = "chiseled_quartz_block"
                put(x, z, h, b)
        put(x, z, 21, "smooth_quartz_slab")

def column_at(u, v):
    return min(cells, key=lambda c: math.dist(cells[c], (u, v)))

for x, z in (column_at(MID, 7.7),):            # flagpole
    for h in range(21, 27): put(x, z, h, "iron_bars")

# entrance: dark wooden door with a white arch, balcony above
for (x, z), (u, v) in cells.items():
    if inside(u, v) and edge(x, z) and v < 3 and abs(u - MID) < 1.6:
        if abs(u - MID) < 1:
            for h in (1, 2, 3): put(x, z, h, "dark_oak_planks")
        put(x, z, 4, "quartz_block")
    if -1.4 <= v < 0 and abs(u - MID) < 3.5:
        put(x, z, 5, "polished_blackstone")
        put(x, z, 6, "iron_bars")

COLOUR = {"cherry_planks": (232,185,178), "smooth_quartz": (240,238,232), "quartz_block": (232,228,220),
          "chiseled_quartz_block": (215,210,200), "smooth_quartz_slab": (245,243,238), "gray_stained_glass": (90,110,125),
          "polished_granite": (160,108,90), "deepslate_tiles": (58,58,64), "gold_block": (245,200,50),
          "black_concrete": (15,15,18), "iron_bars": (110,110,115), "polished_blackstone": (48,44,50),
          "dark_oak_planks": (80,52,28), "spruce_planks": (115,85,48), "sea_lantern": (200,230,225)}

def preview(path="townhall.png"):
    from PIL import Image, ImageDraw
    S = 9
    img = Image.new("RGB", (1300, 900), (135, 185, 235))
    d = ImageDraw.Draw(img)
    # view from the square (south-south-east), turned so the front faces the viewer
    def proj(x, y, z):
        u = (x - D[0]) * U[0] + (z - D[1]) * U[1]
        v = (x - D[0]) * V[0] + (z - D[1]) * V[1]
        return 150 + u * S * 2.3 + v * S * .9, 700 - y * S * 2 - v * S * .8, v - u * .35 - y * .2
    faces = []
    for (x, h, z), b in blocks.items():
        c = COLOUR[b]
        for n, pts, k in (((0,1,0), [(0,1,0),(1,1,0),(1,1,1),(0,1,1)], 1.1),
                          ((0,0,1), [(0,0,1),(1,0,1),(1,1,1),(0,1,1)], 1.0),
                          ((1,0,0), [(1,0,0),(1,0,1),(1,1,1),(1,1,0)], .8),
                          ((-1,0,0), [(0,0,0),(0,0,1),(0,1,1),(0,1,0)], .7)):
            if (x+n[0], h+n[1], z+n[2]) in blocks: continue
            if n == (-1,0,0) and U[0] > 0: continue
            q = [proj(x+a, h+b_, z+c_) for a, b_, c_ in pts]
            faces.append((sum(p[2] for p in q) / 4, [p[:2] for p in q], tuple(min(255, int(i*k)) for i in c)))
    for _, pts, col in sorted(faces, key=lambda f: -f[0]):
        d.polygon(pts, fill=col)
    img.save(path)

def commands():
    out = []
    for (x, z), (u, v) in cells.items():          # clear the old building
        if inside(u, v, -1.5, W + 1.5, -1.5, DEPTH + 1.5):
            out.append(f"fill {x} {GROUND+1} {z} {x} {GROUND+30} {z} air")
    cols = {}
    for (x, h, z), b in blocks.items(): cols.setdefault((x, z), {})[h] = b
    for (x, z), col in sorted(cols.items()):
        hs = sorted(col); start = prev = hs[0]
        for h in hs[1:] + [None]:
            if h == prev + 1 and col[h] == col[start]: prev = h; continue
            out.append(f"fill {x} {GROUND+start} {z} {x} {GROUND+prev} {z} {col[start]}")
            if h is not None: start = prev = h
    return out

if __name__ == "__main__":
    print(f"front {W:.1f} m, depth {DEPTH:.1f} m, {len(blocks)} blocks, {len(commands())} commands")
    if sys.argv[1] == "preview": preview()
    else:
        import mc
        out = mc.run(commands(), 8)
        bad = [l for l in out.splitlines() if any(s in l for s in ("Syntax error", "Cannot", "Unknown", "outside", "ERROR"))]
        print(f"{out.count('successfully filled') + out.count('blocks filled')} fills reported, {len(bad)} problems", *bad[:10], sep="\n")
