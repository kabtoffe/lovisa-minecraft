"""Work through a batch of survey photos.
usage: survey.py fetch DIR               copy the inbox from the server into DIR (a scratchpad folder)
       survey.py list DIR                number, position, heading, note
       survey.py sheets DIR              numbered contact sheets, DIR/../sheetN.png
       survey.py match DIR               which mapped buildings each photo is looking at
       survey.py map DIR X0 Z0 X1 Z1     aerial photo with outlines, standing points and view lines
       survey.py done DIR N [N ...]      mark those numbers processed on the server
Numbers refer to the photos that were "new" when DIR was fetched."""
import glob, json, math, os, subprocess, sys
sys.dont_write_bytecode = True
from PIL import Image, ImageDraw
from blueprint import CONFIG, HOST, inside, osm, path, points, world

INBOX = CONFIG.get("inbox", "survey/data/inbox")            # on the server, relative to the home folder
MOSAIC = path("aerial")                                     # optional north-up image of the whole world
SCALE = CONFIG.get("aerial_px_per_block", 2)
DECLINATION = CONFIG.get("declination", 0)                  # true minus magnetic north, degrees

def items(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "*.json"))):
        s = json.load(open(f))
        if s["status"] == "new": out.append((os.path.basename(f)[:-5], s))
    return out

def where(s):
    """(x, z, true heading) of the photographer, or None."""
    if s.get("lat") is None or s.get("heading") is None: return None
    return *world(s["lat"], s["lon"]), (s["heading"]+DECLINATION) % 360

def label(n, s):
    w = where(s)
    if not w: return f"#{n} (no position or heading)"
    return f"#{n} x{w[0]:.0f} z{w[1]:.0f} hdg {w[2]:.0f} ±{s.get('accuracy_m') or 0:.0f}m {s.get('heading_trust')}"

def sheets(d):
    every = items(d)
    for page in range(0, len(every), 9):
        sheet = Image.new("RGB", (1500, 2070), "black"); draw = ImageDraw.Draw(sheet)
        for k, (i, s) in enumerate(every[page:page+9]):
            im = Image.open(os.path.join(d, i + ".jpg")).convert("RGB"); im.thumbnail((495, 660))
            x, y = (k % 3)*500, (k//3)*690
            sheet.paste(im, (x, y+30)); draw.text((x+8, y+8), label(page+k+1, s), fill="white")
        path = os.path.join(os.path.dirname(os.path.abspath(d)), f"sheet{page//9+1}.png")
        sheet.save(path); print(path)

def buildings():
    return {e["id"]: points(e)[:-1] for e in osm()[0]
            if e["type"] == "way" and e.get("tags", {}).get("building") and len(points(e)) > 3}

def match(d):
    shapes = buildings()
    for n, (_, s) in enumerate(items(d), 1):
        w = where(s)
        if not w: continue
        x, z, h = w
        near = {i: p for i, p in shapes.items() if math.dist(p[0], (x, z)) < 220}
        seen = {}
        for off in range(-22, 23, 4):                # a portrait frame is about 45 degrees wide
            a = math.radians(h+off)
            for t in range(3, 140):
                q = (x+math.sin(a)*t, z-math.cos(a)*t)
                hit = next((i for i, p in near.items() if inside(q, p)), None)
                if hit: seen.setdefault(hit, []).append(t); break
        print(n, " ".join(f"{i}({len(v)} rays, {min(v)}m)" for i, v in sorted(seen.items(), key=lambda kv: -len(kv[1]))[:4]))

def draw_map(d, x0, z0, x1, z1, K=5):
    if not MOSAIC: sys.exit('no "aerial" image in the config')
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(MOSAIC).crop((x0*SCALE, z0*SCALE, x1*SCALE, z1*SCALE)).resize(((x1-x0)*K, (z1-z0)*K), Image.LANCZOS)
    draw = ImageDraw.Draw(im); T = lambda q: ((q[0]-x0)*K, (q[1]-z0)*K)
    for i, p in buildings().items():
        cx, cz = (sum(v)/len(p) for v in zip(*p))
        if x0 < cx < x1 and z0 < cz < z1:
            draw.polygon([T(q) for q in p], outline=(255, 0, 255)); draw.text(T((cx-6, cz-2)), str(i), fill=(255, 255, 0))
    for n, (_, s) in enumerate(items(d), 1):
        w = where(s)
        if not w or not (x0 < w[0] < x1 and z0 < w[1] < z1): continue
        x, z, h = w; a = T((x, z)); e = T((x+14*math.sin(math.radians(h)), z-14*math.cos(math.radians(h))))
        draw.line([a, e], fill=(0, 255, 255), width=2); draw.text((a[0]+4, a[1]-4), str(n), fill=(0, 255, 255))
    path = os.path.join(os.path.dirname(os.path.abspath(d)), f"map-{x0}-{z0}.png")
    im.save(path); print(path)

def done(d, numbers):
    every = items(d)
    ids = [every[n-1][0] for n in numbers]
    script = f"""import json, os, sys
for i in sys.argv[1:]:
    p = os.path.expanduser("~/{INBOX}/" + i + ".json"); s = json.load(open(p)); s["status"] = "processed"; json.dump(s, open(p, "w"))
print("marked", len(sys.argv)-1)
"""
    subprocess.run(["ssh", HOST, "python3", "-", *ids], input=script, text=True, check=True)

if __name__ == "__main__":
    cmd, d, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    if cmd == "fetch":
        os.makedirs(d, exist_ok=True)
        subprocess.run(["rsync", "-a", f"{HOST}:{INBOX}/", d + "/"], check=True)
        print(len(items(d)), "new photos")
    elif cmd == "list":
        for n, (i, s) in enumerate(items(d), 1): print(label(n, s), i, repr(s.get("note") or ""))
    elif cmd == "sheets": sheets(d)
    elif cmd == "match": match(d)
    elif cmd == "map": draw_map(d, *map(int, rest))
    elif cmd == "done": done(d, [int(a) for a in rest])
