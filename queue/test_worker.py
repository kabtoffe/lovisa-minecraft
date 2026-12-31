"""Tests with a pretend server console:  python3 -m unittest -v test_worker"""
import json, re, tempfile, unittest
from pathlib import Path
import worker

class FakeConsole:
    """Flat world with grass at y=-50."""
    def __init__(self): self.world, self.sent = {}, []
    def get(self, p): return self.world.get(p, "grass_block" if p[1] == -50 else "air")
    def run(self, commands, pause=0):
        out = []
        for c in commands:
            self.sent.append(c); w = c.split()
            if w[0] == "fill":
                a, b, d, e, f, g = map(int, w[1:7])
                for x in range(a, e+1):
                    for y in range(b, f+1):
                        for z in range(d, g+1): self.world[x, y, z] = w[7]
            elif w[0] == "testforblock":
                x, y, z = map(int, w[1:4]); have = self.get((x, y, z))
                out.append("Successfully found the block" if have == w[4] else
                           f"The block at {x},{y},{z} is {have.replace('_', ' ').title()} (expected: {w[4]}).")
        return "\n".join(out)

def job(blocks=((0, 1, 0, "stone"),), ground=None):
    return {"version": 1, "every": 1, "parts": [{"ground": ground or {"probes": [[5, 5]]},
                                                "blocks": [list(b) for b in blocks], "clear": [[0, 0, 0]]}]}

class Tests(unittest.TestCase):
    def test_builds_on_the_ground_it_finds(self):
        c = FakeConsole(); r = worker.build(job(), c, lambda m: None)
        self.assertTrue(r["ok"], r); self.assertEqual(r["grounds"], [-50]); self.assertEqual(c.get((0, -49, 0)), "stone")

    def test_fixed_ground(self):
        c = FakeConsole(); worker.build(job(ground={"y": -30}), c, lambda m: None)
        self.assertEqual(c.get((0, -29, 0)), "stone")

    def test_only_known_commands_and_own_areas(self):
        c = FakeConsole(); worker.build(job(), c, lambda m: None)
        self.assertEqual({s.split()[0] for s in c.sent}, {"tickingarea", "fill", "testforblock"})
        self.assertFalse([s for s in c.sent if "remove_all" in s])
        self.assertEqual(c.sent[-1], "tickingarea remove bq0")

    def test_rejects_bad_blueprints(self):
        for name in ("tnt", "lava", "stone\nop someone", "stone replace", "Stone", 5):
            with self.assertRaises(ValueError, msg=repr(name)): worker.validate(job([(0, 1, 0, name)]))
        for x in ("0", 1.5, True, 10**9):
            with self.assertRaises(ValueError, msg=repr(x)): worker.validate(job([(x, 1, 0, "stone")]))
        with self.assertRaises(ValueError): worker.validate({"version": 2})
        with self.assertRaises(ValueError): worker.areas([(n * 144, 0) for n in range(11)])

    def test_boxes_cover_every_block_once(self):
        blocks = {(x, y, z): "stone" if y else "dirt" for x in range(25) for y in range(3) for z in range(23)}
        seen = {}
        for a, b, c, d, e, f, v in worker.boxes(blocks):
            for x in range(a, d+1):
                for y in range(b, e+1):
                    for z in range(c, f+1):
                        self.assertNotIn((x, y, z), seen); seen[x, y, z] = v
        self.assertEqual(seen, blocks)

    def test_queue_files_the_result(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for n in ("working", "done", "failed"): (root / n).mkdir()
            for name, body, where in (("good", json.dumps(job()), "done"), ("broken", "{", "failed")):
                path = root / "working" / f"{name}.json"; path.write_text(body)
                worker.process(path, root, FakeConsole())
                self.assertTrue((root / where / f"{name}.json").exists())
                self.assertTrue((root / where / f"{name}.result.json").exists())

if __name__ == "__main__": unittest.main()
