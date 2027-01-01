"""Helper for the photo-to-Minecraft skill. Needs Pillow only for previews.

    blueprint.py find WORD [WORD ...]        map objects whose tags contain a word
    blueprint.py near X Z [RADIUS]           buildings, streets and water features around a point
    blueprint.py preview DESIGN.py south     picture seen from the south (north, east, west)
    blueprint.py check DESIGN.py             validate, without sending
    blueprint.py push DESIGN.py              send to the build queue
    blueprint.py status | result NAME        queue contents / one job's outcome

A design file imports from this module, sets NAME and defines build(), returning a list of parts:
(blocks {(x, dy, z): block}, clear {(x, z): dy}, probes [(x, z), ...] or a fixed ground y as int).
"""
import json, math, os, runpy, subprocess, sys
from pathlib import Path

CONFIG_FILE = Path(os.environ.get("PHOTO_BUILD_CONFIG", Path.home()/".config/photo-build/config.json")).expanduser()
if not CONFIG_FILE.exists():
    sys.exit(f"no config at {CONFIG_FILE}: copy config.example.json from the photo-build skill and fill it in")
CONFIG = json.loads(CONFIG_FILE.read_text())

def path(key, default=None):
    """A path from the config; relative ones count from the config file's real folder."""
    v = CONFIG.get(key) or default
    return None if v is None else CONFIG_FILE.resolve().parent/os.path.expanduser(str(v))

SOUTH, WEST, NORTH, EAST = CONFIG["bbox"]
WIDTH, DEPTH = CONFIG["size"]
QUEUE = path("queue_code", Path(__file__).resolve().parents[3]/"queue")
HOST = os.environ.setdefault("BUILD_HOST", CONFIG["host"])
QUEUE_DIR = os.environ.setdefault("BUILD_DIR", CONFIG.get("queue_dir", "minecraft-builder/queue"))
LOW, HIGH = CONFIG.get("ground_range", [-52, 20])
sys.dont_write_bytecode = True
sys.path.insert(0, str(QUEUE))
ADJ = ((1, 0), (-1, 0), (0, 1), (0, -1))

def world(lat, lon):                                      # Arnis "local" projection: linear over the bounding box
    return (lon - WEST)/(EAST - WEST)*WIDTH, (NORTH - lat)/(NORTH - SOUTH)*DEPTH

_osm = None
def osm():
    global _osm
    if _osm is None:
        els = json.loads(path("osm").read_text())["elements"]
        _osm = els, {e["id"]: world(e["lat"], e["lon"]) for e in els if e["type"] == "node"}
    return _osm

def points(e):
    nodes = osm()[1]
    return [nodes[n] for n in e.get("nodes", [e["id"]]) if n in nodes]

def poly(way_id):
    """Outline of a mapped way, in block coordinates."""
    return points(next(e for e in osm()[0] if e["type"] == "way" and e["id"] == way_id))[:-1]

def inside(q, p):
    x, z = q; hit = False
    for (ax, az), (bx, bz) in zip(p, p[1:] + p[:1]):
        if (az > z) != (bz > z) and x < ax + (z-az)/(bz-az)*(bx-ax): hit = not hit
    return hit

def cells(p):
    xs, zs = [a for a, _ in p], [b for _, b in p]
    return {(x, z) for x in range(int(min(xs))-1, int(max(xs))+2) for z in range(int(min(zs))-1, int(max(zs))+2)
            if inside((x+.5, z+.5), p)}

def edge(cs):
    return {c for c in cs if any((c[0]+i, c[1]+j) not in cs for i, j in ADJ)}

def inset(c, cs, most=8):
    """How many blocks c is in from the outline: use it for hipped roofs on any footprint."""
    for r in range(1, most+1):
        if any((c[0]+i, c[1]+j) not in cs for i in range(-r, r+1) for j in range(-r, r+1)): return r-1
    return most

def ring(p, n=6, out=3):
    """Probe points just outside an outline."""
    cx, cz = sum(a for a, _ in p)/len(p), sum(b for _, b in p)/len(p)
    s = sorted(p, key=lambda q: math.atan2(q[1]-cz, q[0]-cx))
    pts = []
    for k in range(min(n, len(s))):
        x, z = s[k*len(s)//min(n, len(s))]; d = math.hypot(x-cx, z-cz) or 1
        pts.append((round(x + out*(x-cx)/d), round(z + out*(z-cz)/d)))
    return pts

def parts_of(design):
    ns = runpy.run_path(design)
    return ns["NAME"], ns["build"]()

def job_parts(parts):
    import push
    return [push.part(b, c, y=g) if isinstance(g, int) else push.part(b, c, probes=g, lo=LOW, hi=HIGH) for b, c, g in parts]

def preview(parts, side, path, scale=None):
    from PIL import Image, ImageDraw
    palette = json.loads((Path(__file__).parent/"palette.json").read_text())
    blocks = {k: v for b, _, _ in parts for k, v in b.items()}
    unknown = sorted(set(blocks.values()) - set(palette))
    if unknown: print("no preview colour (shown magenta), check these are real Bedrock ids:", ", ".join(unknown))
    angle = {"south": 0, "west": math.pi/2, "north": math.pi, "east": -math.pi/2}[side] + .35
    ca, sa = math.cos(angle), math.sin(angle)
    xs, ys, zs = zip(*blocks)
    cx, cz = (min(xs)+max(xs))/2, (min(zs)+max(zs))/2
    S = scale or max(5, min(28, 900/max(max(xs)-min(xs)+4, max(zs)-min(zs)+4)))
    def proj(x, y, z):
        u, v = (x-cx)*ca + (z-cz)*sa, (x-cx)*sa - (z-cz)*ca
        return 600+u*S, 650 - v*S*.45 - (y-min(ys))*S*.95, v*.8 - y*.4
    faces = []
    for (x, y, z), b in blocks.items():
        for nb, pts, k in (((0,1,0), ((0,1,0),(1,1,0),(1,1,1),(0,1,1)), 1.1),
                           ((0,0,1), ((0,0,1),(1,0,1),(1,1,1),(0,1,1)), .95), ((0,0,-1), ((0,0,0),(1,0,0),(1,1,0),(0,1,0)), .95),
                           ((1,0,0), ((1,0,0),(1,0,1),(1,1,1),(1,1,0)), .72), ((-1,0,0), ((0,0,0),(0,0,1),(0,1,1),(0,1,0)), .72)):
            if (x+nb[0], y+nb[1], z+nb[2]) in blocks or (nb[1] == 0 and nb[0]*sa - nb[2]*ca >= 0): continue
            q = [proj(x+i, y+j, z+m) for i, j, m in pts]
            colour = palette.get(b, (255, 0, 255))
            faces.append((sum(p[2] for p in q)/4, [p[:2] for p in q], tuple(min(255, int(c*k)) for c in colour)))
    img = Image.new("RGB", (1200, 900), (135, 185, 235)); d = ImageDraw.Draw(img)
    for _, pts, col in sorted(faces, key=lambda f: -f[0]): d.polygon(pts, fill=col)
    img.save(path)
    print(f"{len(blocks)} blocks -> {path}")

def show(e):
    p = points(e)
    if not p: return
    centre = (round(sum(a for a, _ in p)/len(p)), round(sum(b for _, b in p)/len(p)))
    print(e["type"], e["id"], "centre", centre, e["tags"])
    if e["type"] == "way": print("   outline", [(round(a), round(b)) for a, b in p][:40])

def main(a):
    cmd, rest = a[0], a[1:]
    if cmd == "find":
        for e in osm()[0]:
            if e.get("tags") and any(w.lower() in str(e["tags"]).lower() for w in rest): show(e)
    elif cmd == "near":
        x, z, r = float(rest[0]), float(rest[1]), float(rest[2]) if len(rest) > 2 else 40
        for e in osm()[0]:
            t = e.get("tags", {})
            if any(k in t for k in ("building", "highway", "amenity", "man_made", "natural", "historic")) and \
               any(math.dist(q, (x, z)) < r for q in points(e)): show(e)
    elif cmd in ("preview", "check", "push"):
        name, parts = parts_of(rest[0])
        if cmd == "preview":
            preview(parts, rest[1] if len(rest) > 1 else "south", str(Path(rest[0]).with_suffix(".png")))
        else:
            import push, worker
            job = job_parts(parts)
            worker.validate({"version": 1, "every": 3, "parts": job})
            if cmd == "push": push.push(name, job, every=3)
            else: print(name, "ok:", len(parts), "part(s)")
    elif cmd == "status":
        import push; push.status()
    elif cmd == "result":
        q = QUEUE_DIR
        if not rest[0].replace("-", "").isalnum(): sys.exit("bad name")
        subprocess.run(["ssh", HOST, f"r=$(cat {q}/done/*-{rest[0]}.result.json {q}/failed/*-{rest[0]}.result.json 2>/dev/null); echo \"${{r:-no result yet}}\""])
    else: sys.exit(__doc__)

if __name__ == "__main__":
    main(sys.argv[1:] or ["help"])
