"""Build queue for a Minecraft Bedrock server running in Docker.

Watches $QUEUE/inbox for blueprint files (JSON: block data only) and builds them one at a time by
typing fill commands into the server console. The only commands it can send are tickingarea, fill
and testforblock, built from validated numbers and block names.
"""
import http.client, json, math, os, re, socket, statistics, sys, time, traceback
from pathlib import Path

MAX_BYTES, MAX_BLOCKS, MAX_PARTS, MAX_AREAS = 20_000_000, 300_000, 32, 10
BLOCK = re.compile(r"[a-z0-9_]{1,64}")
DENIED = {"tnt", "lava", "flowing_lava", "fire", "soul_fire", "command_block", "chain_command_block",
          "repeating_command_block", "structure_block", "jigsaw", "mob_spawner", "end_portal", "portal"}
SOFT = re.compile(r"Short Grass|Tall Grass|Leaves|Flower|Fern|Snow|Carpet|Rail|Fence|Wall|Sapling|Light|Log|Wood|Torch|Lantern|Sign|Bush")
FAILURE = ("Syntax error", "outside of the world")

# ---------------------------------------------------------------- blueprint checks
def number(v, lo, hi, what):
    if type(v) is not int or not lo <= v <= hi: raise ValueError(f"bad {what}: {v!r}")
    return v

def validate(job):
    """Return the parts of a blueprint, or raise ValueError."""
    if not isinstance(job, dict) or job.get("version") != 1: raise ValueError("not a version 1 blueprint")
    parts = job.get("parts")
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS: raise ValueError("bad parts")
    every = number(job.get("every", 5), 1, 1000, "every")
    total = 0
    for p in parts:
        g = p["ground"]
        if "y" in g: number(g["y"], -64, 250, "ground y")
        else:
            if not 1 <= len(g["probes"]) <= 64: raise ValueError("bad probes")
            for x, z in g["probes"]: number(x, -10000, 10000, "probe x"); number(z, -10000, 10000, "probe z")
            lo = number(g.get("lo", -52), -64, 250, "lo")
            number(g.get("hi", 8), lo + 1, min(lo + 128, 320), "hi")
        total += len(p["blocks"]) + len(p.get("clear", []))
        if total > MAX_BLOCKS: raise ValueError("too many blocks")
        for x, dy, z, b in p["blocks"]:
            number(x, -10000, 10000, "x"); number(dy, -64, 128, "dy"); number(z, -10000, 10000, "z")
            if not isinstance(b, str) or not BLOCK.fullmatch(b) or b in DENIED: raise ValueError(f"block not allowed: {b!r}")
        for x, z, dy in p.get("clear", []):
            number(x, -10000, 10000, "clear x"); number(z, -10000, 10000, "clear z"); number(dy, -64, 128, "clear dy")
    return parts, every

def areas(points):
    """Ticking areas (10 x 10 chunks at most) covering the points."""
    tiles = sorted({(x // 144, z // 144) for x, z in points})
    if len(tiles) > MAX_AREAS: raise ValueError(f"blueprint is too spread out: needs {len(tiles)} ticking areas")
    return [(f"bq{n}", a*144, b*144, a*144+159, b*144+159) for n, (a, b) in enumerate(tiles)]

def boxes(blocks):
    """Merge same-type blocks into boxes of at most 20000 blocks (the fill limit is 32768)."""
    left = dict(blocks)
    for x, y, z in sorted(blocks, key=lambda k: (k[1], k[0], k[2])):
        b = left.get((x, y, z))
        if b is None: continue
        x1, y1, z1 = x, y, z
        while z1 - z < 19 and left.get((x, y, z1+1)) == b: z1 += 1
        while x1 - x < 19 and all(left.get((x1+1, y, k)) == b for k in range(z, z1+1)): x1 += 1
        while y1 - y < 39 and all(left.get((i, y1+1, k)) == b for i in range(x, x1+1) for k in range(z, z1+1)): y1 += 1
        for i in range(x, x1+1):
            for j in range(y, y1+1):
                for k in range(z, z1+1): del left[i, j, k]
        yield x, y, z, x1, y1, z1, b

# ---------------------------------------------------------------- the server console
class UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path): super().__init__("docker", timeout=60); self.path = path
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX); self.sock.settimeout(60); self.sock.connect(self.path)

class Console:
    def __init__(self, container, sock="/var/run/docker.sock"): self.container, self.sock = container, sock

    def run(self, commands, pause=3):
        """Type the commands, wait for the server to work through them, return what it logged."""
        start = int(time.time())
        s = socket.socket(socket.AF_UNIX); s.settimeout(60); s.connect(self.sock)
        with s:
            s.sendall(f"POST /containers/{self.container}/attach?stream=1&stdin=1 HTTP/1.1\r\nHost: docker\r\n"
                      "Connection: Upgrade\r\nUpgrade: tcp\r\n\r\n".encode())
            status = s.recv(200).split(b"\r\n")[0]
            if b" 101 " not in status and b" 200 " not in status:
                raise RuntimeError(f"cannot attach to the server console: {status.decode(errors='replace')}")
            for line in commands:
                s.sendall(line.encode() + b"\n"); time.sleep(0.02)
            time.sleep(1)
        time.sleep(max(pause, len(commands) * 0.055 + 5))          # the server runs one command per tick
        c = UnixHTTP(self.sock)
        c.request("GET", f"/containers/{self.container}/logs?stdout=1&stderr=1&since={start}")
        r = c.getresponse(); out = r.read().decode(errors="replace"); c.close()
        if r.status != 200: raise RuntimeError(f"cannot read the server log: HTTP {r.status}")
        return out

# ---------------------------------------------------------------- building
def build(job, console, say=print):
    parts, every = validate(job)
    points = [(x, z) for p in parts for x, _, z, _ in p["blocks"]]
    points += [(x, z) for p in parts for x, z, _ in p.get("clear", [])]
    points += [tuple(q) for p in parts for q in p["ground"].get("probes", [])]
    wanted = areas(points)
    remove = [f"tickingarea remove {n}" for n, *_ in wanted]
    console.run(remove, 2)                                          # left over from an interrupted job
    out = console.run([f"tickingarea add {x0} 0 {z0} {x1} 0 {z1} {n}" for n, x0, z0, x1, z1 in wanted], 30)
    try:
        if "ERROR" in out: raise RuntimeError("could not load the area: " + out[-400:])
        blocks, air, grounds = {}, {}, []
        for p in parts:
            g = p["ground"]
            if "y" in g: ground = g["y"]
            else:
                probes = [tuple(q) for q in g["probes"]]
                lo, hi = g.get("lo", -52), g.get("hi", 8)
                out = console.run([f"testforblock {x} {y} {z} air" for x, z in probes for y in range(lo, hi)], 10)
                top = {}
                for x, y, z, name in re.findall(r"The block at (-?\d+),(-?\d+),(-?\d+) is (.+?) \(", out):
                    if not SOFT.search(name):
                        k = int(x), int(z); top[k] = max(int(y), top.get(k, -64))
                if not top: raise RuntimeError("found no ground at the probe points")
                ground = round(statistics.median(top.values()))
            grounds.append(ground); say(f"ground {ground}")
            for x, z, dy in p.get("clear", []):
                for y in range(ground+dy+1, min(ground+dy+36, 320)): air[x, y, z] = "air"
            for x, dy, z, b in p["blocks"]:
                if not -64 <= ground+dy < 320: raise ValueError("block outside the world height")
                blocks[x, ground+dy, z] = b
        commands = [f"fill {a} {b} {c} {d} {e} {f} {v}" for src in (air, blocks) for a, b, c, d, e, f, v in boxes(src)]
        say(f"{len(commands)} commands")
        out = console.run(commands, 10)
        errors = [l for l in out.splitlines() if any(f in l for f in FAILURE)]
        sample = list(blocks.items())[::every]
        out = console.run([f"testforblock {x} {y} {z} {b}" for (x, y, z), b in sample], 20)
        bad = [l for l in out.splitlines() if "The block at" in l or any(f in l for f in FAILURE)]
        confirmed = out.count("Successfully found")
        return {"ok": not errors and not bad and confirmed >= len(sample), "grounds": grounds, "commands": len(commands),
                "command_errors": len(errors), "checked": len(sample), "confirmed": confirmed, "problems": len(bad),
                "examples": (errors + bad)[:10]}
    finally:
        console.run(remove, 2)

# ---------------------------------------------------------------- the queue
def process(path, root, console):
    """Build one claimed job and file it under done/ or failed/ with a result next to it."""
    started = time.time()
    try:
        if path.stat().st_size > MAX_BYTES: raise ValueError("file too large")
        result = build(json.loads(path.read_text()), console, lambda m: print(f"{path.name}: {m}", flush=True))
    except Exception as e:
        traceback.print_exc()
        result = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    result["seconds"] = round(time.time() - started)
    # "done" means it was built; "failed" means it was not, or some fill commands were rejected
    dest = root / ("done" if "error" not in result and not result["command_errors"] else "failed")
    path.replace(dest / path.name)
    (dest / (path.stem + ".result.json")).write_text(json.dumps(result, indent=1))
    print(f"{path.name}: {dest.name} {json.dumps({k: v for k, v in result.items() if k != 'examples'})}", flush=True)

def main():
    root = Path(os.environ.get("QUEUE", "/queue"))
    console = Console(os.environ.get("MC_CONTAINER", "minecraft"))
    for d in ("inbox", "working", "done", "failed"): (root / d).mkdir(parents=True, exist_ok=True)
    for p in (root / "working").glob("*.json"): p.replace(root / "inbox" / p.name)    # interrupted: build again
    print("waiting for blueprints", flush=True)
    while True:
        waiting = sorted((root / "inbox").glob("[!.]*.json"))
        if not waiting: time.sleep(5); continue
        job = root / "working" / waiting[0].name
        waiting[0].replace(job)
        process(job, root, console)

if __name__ == "__main__": main()
