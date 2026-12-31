"""Send blueprints to the build queue over SSH.

    BUILD_HOST=myserver python3 push.py house.json [more.json ...]
    BUILD_HOST=myserver python3 push.py status

From a design script: push.push("house", [push.part(blocks, clear, probes=[(x, z), ...])])
where blocks is {(x, dy, z): name} and clear is {(x, z): dy}, with dy counted from the ground.
"""
import json, os, re, shlex, subprocess, sys, time

def part(blocks, clear=None, probes=None, y=None, lo=-52, hi=8):
    """One building. Give probes (columns to find the ground from) or a fixed ground level y."""
    ground = {"y": y} if y is not None else {"probes": [list(q) for q in probes], "lo": lo, "hi": hi}
    return {"ground": ground, "blocks": [[x, dy, z, b] for (x, dy, z), b in blocks.items()],
            "clear": [[x, z, dy] for (x, z), dy in (clear or {}).items()]}

def target():
    host = os.environ.get("BUILD_HOST") or sys.exit("set BUILD_HOST to the SSH name of the server")
    return host, os.environ.get("BUILD_DIR", "minecraft-builder/queue")

def send(name, data):
    if not re.fullmatch(r"[a-z0-9-]{1,40}", name): sys.exit(f"name must be lowercase letters, digits and dashes: {name!r}")
    host, root = target()
    file = f"{time.strftime('%Y%m%d-%H%M%S')}-{name}.json"
    tmp, final = shlex.quote(f"{root}/inbox/.{file}"), shlex.quote(f"{root}/inbox/{file}")
    subprocess.run(["ssh", host, f"cat > {tmp} && mv {tmp} {final}"], input=data, text=True, check=True)
    print("queued", file)

def push(name, parts, every=5):
    from worker import validate
    job = {"version": 1, "every": every, "parts": parts}
    validate(job)                                                   # fail here, not on the server
    send(name, json.dumps(job, separators=(",", ":")))

def status():
    host, root = target()
    script = (f"cd {shlex.quote(root)} && for d in inbox working done failed; do echo \"$d:\"; "
              "ls $d | grep -v result | tail -n 15 | sed 's/^/  /'; done")
    subprocess.run(["ssh", host, script], check=True)

if __name__ == "__main__":
    if sys.argv[1:] == ["status"]: status()
    else:
        from worker import validate
        for f in sys.argv[1:] or sys.exit(__doc__):
            data = open(f).read(); validate(json.loads(data))
            send(re.sub(r"[^a-z0-9-]+", "-", os.path.basename(f).removesuffix(".json").lower())[:40], data)
