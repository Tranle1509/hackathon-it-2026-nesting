"""Checks the checker against the worked example in the problem statement and some broken variants."""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")   # checker messages are Vietnamese

from nest.checker import check            # noqa: E402
from nest.geometry import Instance, PieceType  # noqa: E402

inst = Instance(L=6000, W=1500, pieces=[
    PieceType("R1", 2, vertices=[(0, 0), (60, 0), (60, 80), (0, 80)], area=4800.0),
    PieceType("C1", 1, radius=50.0, area=3.141592653589793 * 2500),
])

one = {"placements": [
    {"set_id": 1, "piece_id": "R1", "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
    {"set_id": 1, "piece_id": "R1", "vertices": [[180, 0], [180, 60], [100, 60], [100, 0]]},
    {"set_id": 1, "piece_id": "C1", "center": [260, 50]},
]}
two = copy.deepcopy(one)
for p in one["placements"]:
    q = copy.deepcopy(p)
    q["set_id"] = 2
    if "vertices" in q:
        q["vertices"] = [[x + 400, y] for x, y in q["vertices"]]
    else:
        q["center"] = [q["center"][0] + 400, q["center"][1]]
    two["placements"].append(q)


def variant(fn):
    s = copy.deepcopy(one)
    fn(s["placements"])
    return s


cases = [
    ("example n=1", one, True, 1),
    ("example n=2", two, True, 2),
    ("empty", {"placements": []}, True, 0),
    ("mirrored R1", variant(lambda p: p[0].update(vertices=[[60, 0], [0, 0], [0, 80], [60, 80]])), False, 0),
    ("scaled R1", variant(lambda p: p[0].update(vertices=[[0, 0], [61, 0], [61, 80], [0, 80]])), False, 0),
    ("gap 0.9 mm", variant(lambda p: p[1].update(vertices=[[140.9, 0], [140.9, 60], [60.9, 60], [60.9, 0]])), False, 0),
    ("gap exactly 1 mm", variant(lambda p: p[1].update(vertices=[[141, 0], [141, 60], [61, 60], [61, 0]])), True, 1),
    ("circle 0.5 mm from R1", variant(lambda p: p[2].update(center=[230.5, 50])), False, 0),
    ("outside fabric", variant(lambda p: p[2].update(center=[260, 1460])), False, 0),
    ("missing piece", variant(lambda p: p.pop()), False, 0),
    ("missing a vertex", variant(lambda p: p[0]["vertices"].pop()), False, 0),
]

ok = True
for name, sol, exp_valid, exp_n in cases:
    r = check(inst, sol)
    good = r["valid"] == exp_valid and r["n"] == exp_n
    ok &= good
    print(f"{'PASS' if good else 'FAIL'}  {name:24s} valid={r['valid']} n={r['n']} {r['errors'][:1]}")
sys.exit(0 if ok else 1)
