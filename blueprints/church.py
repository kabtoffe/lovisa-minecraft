"""Lovisa church (neo-Gothic red brick, 1865). usage: church.py preview|build"""
import json, math, statistics, sys
import lib

C = (488.5, 1190.0)
E, F = (.894, -.447), (.447, .894)          # towards the chancel (east), and south

def uw(x, z):
    dx, dz = x+.5-C[0], z+.5-C[1]
    return dx*E[0]+dz*E[1], dx*F[0]+dz*F[1] + 1
cells = {(x, z): uw(x, z) for x in range(445, 535) for z in range(1150, 1230)}
PARTS = [(-27, -9, 9, 13), (-9, 10, 16, 14), (10, 19, 9, 13)]     # u0, u1, half width, eaves

def part(u, w):
    for n, (u0, u1, hw, eave) in enumerate(PARTS):
        if u0 <= u < u1 and abs(w) <= hw: return n
def roof(u, w):
    best = 0
    for n, (u0, u1, hw, eave) in enumerate(PARTS):
        if u0 <= u < u1 and abs(w) <= hw:
            across = abs(u-.5) if n == 1 else abs(w)
            half = 9.5 if n == 1 else hw
            best = max(best, eave + 1 + int(max(0, half-across)*.75))
    return best

def make(base):
    blocks, clear = {}, {}
    def put(x, z, y, b): blocks[x, base+y, z] = b
    body = {c for c, (u, w) in cells.items() if part(u, w) is not None}
    for (x, z) in body:
        for a in (-2,-1,0,1,2):
            for b in (-2,-1,0,1,2): clear[x+a, z+b] = base
    N4 = ((1,0),(-1,0),(0,1),(0,-1))
    for x, z in body:
        u, w = cells[x, z]
        n = part(u, w); eave = PARTS[n][3]; top = roof(u, w)
        out = [(a, b) for a, b in N4 if (x+a, z+b) not in body]
        for y in (-3, -2, -1, 0): put(x, z, y, "polished_granite")
        if out:
            a, b = out[0]
            u0, u1, hw = PARTS[n][:3]
            side_w = hw - abs(w) < min(u-u0, u1-u)      # wall runs along u
            s = u if side_w else w
            end = not side_w if n != 1 else side_w      # gable end wall
            wall_top = top if end else eave
            for y in range(1, wall_top+1):
                blk = "brick_block"
                if y <= 1: blk = "polished_granite"
                if y in (eave, wall_top): blk = "smooth_stone" if int(s) % 2 else "brick_block"
                if n == 1 and side_w:                    # transept front: door and rose window
                    r = math.hypot(u-.5, y-12)
                    if abs(u-.5) < 2 and 3 <= y <= 7 - int(abs(u-.5)): blk = "dark_oak_planks"
                    elif abs(u-.5) < 3 and 3 <= y <= 8 - int(abs(u-.5)/1.5): blk = "smooth_stone"
                    elif r < 1.8: blk = "gray_stained_glass"
                    elif r < 2.8: blk = "smooth_stone"
                    elif 5 <= abs(u-.5) < 6.6 and 4 <= y <= 9: blk = "gray_stained_glass"
                else:
                    off = abs((s % 6) - 3)
                    if (off < 1.1 and 4 <= y <= 10) or (off < .5 and y == 11): blk = "gray_stained_glass"
                    elif (off < 1.9 and 4 <= y <= 11) or (off < 1.1 and y == 12): blk = "smooth_stone" if y > 9 else "brick_block"
                put(x, z, y, blk)
            if int(s) % 6 == 0 and not (n == 1 and side_w and abs(u-.5) < 4):   # buttress
                bx, bz = x+a, z+b
                for y in range(-2, eave-1): put(bx, bz, y, "brick_block")
                put(bx, bz, eave-1, "polished_andesite")
            for y in range(wall_top+1, top+1): put(x, z, y, "deepslate_tiles")
        else:
            put(x, z, 1, "polished_andesite"); put(x, z, top, "deepslate_tiles")
            if x % 7 == 0 and z % 7 == 0: put(x, z, 1, "sea_lantern")
    # west tower
    tower = {c for c, (u, w) in cells.items() if -28.5 <= u < -19 and abs(w) <= 4.6}
    for x, z in tower:
        u, w = cells[x, z]
        for a in (-1,0,1):
            for b in (-1,0,1): clear[x+a, z+b] = base
        out = [(a, b) for a, b in N4 if (x+a, z+b) not in tower]
        for y in (-3,-2,-1,0): put(x, z, y, "polished_granite")
        if not out: put(x, z, 31, "deepslate_tiles"); continue
        du, dw = u+23.75, w
        s = du if abs(dw) > abs(du) else dw              # position across the face
        corner = abs(du) > 3.6 and abs(dw) > 3.4
        for y in range(1, 31):
            blk = "brick_block"
            if y in (17, 24, 30): blk = "smooth_stone"
            if not corner:
                if 19 <= y <= 22 and abs(s) < 1.6 or y == 23 and abs(s) < .7: blk = "smooth_stone" if abs(s) < .6 else "gray_stained_glass"
                r = math.hypot(s, y-27)
                if r < .8: blk = "black_concrete"
                elif r < 2: blk = "smooth_quartz"
                if abs(s) < 1.2 and 3 <= y <= 6 and du < -3.6: blk = "dark_oak_planks"
                if abs(s) < .8 and 9 <= y <= 13: blk = "gray_stained_glass"
            put(x, z, y, blk)
        if corner:
            for y in range(31, 35): put(x, z, y, "brick_block" if y < 33 else "deepslate_tiles")
    centre = min(cells, key=lambda c: math.dist(cells[c], (-23.75, 0)))
    for x, z in tower:
        u, w = cells[x, z]; reach = max(abs(u+23.75), abs(w))
        for y in range(31, 49):
            r = 4.0*(1-(y-31)/17)
            if reach <= r and reach > r-1.4: put(x, z, y, "deepslate_tiles")
    for y in range(44, 53): put(*centre, y, "deepslate_tiles" if y < 49 else "iron_bars")
    put(centre[0]+1, centre[1], 51, "iron_bars"); put(centre[0]-1, centre[1], 51, "iron_bars")
    # octagonal chancel tower with lantern
    def octa(u, w, r): a, b = abs(u-14), abs(w); return max(a, b) <= r and a+b <= r*1.42
    for x, z in cells:
        u, w = cells[x, z]
        if octa(u, w, 5):
            clear[x, z] = base
            if not octa(u, w, 3.8):
                for y in range(1, 19):
                    if (x, base+y, z) not in blocks or y > 12:
                        put(x, z, y, "smooth_stone" if y == 18 else "brick_block")
            else: put(x, z, 18, "deepslate_tiles")
        if octa(u, w, 2.2):
            for y in range(19, 23):
                if not octa(u, w, 1.2): put(x, z, y, "gray_stained_glass" if y in (20, 21) and int(u+w) % 2 else "deepslate_tiles")
        for y in range(23, 31):
            if octa(u, w, max(.8, 2.8*(1-(y-23)/8))): put(x, z, y, "deepslate_tiles")
    tip = min(cells, key=lambda c: math.dist(cells[c], (14, 0)))
    for y in range(31, 34): put(*tip, y, "iron_bars")
    return blocks, clear

if __name__ == "__main__":
    if sys.argv[1] == "preview":
        b, _ = make(-30)
        lib.preview(b, C, "church.png", angle=math.atan2(E[1], E[0]), S=10)
        print(len(b))
    else:
        pts = lib.ring(lib.poly(499711960), 8, 6)
        lib.load(pts + [(445, 1150), (535, 1230)])
        hs = lib.heights(pts); base = round(statistics.median(hs.values()))
        print("church ground", base, sorted(hs.values()))
        lib.place(*make(base))
