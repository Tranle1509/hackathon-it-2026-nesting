"""Run the solver on a sample of training sets in parallel and report n, utilisation and time.

Usage: python scripts/bench.py [--count 20] [--time 30] [--angles 4] [--jobs 10] [--tag baseline]
"""
import argparse
import csv
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from nest import blf                      # noqa: E402
from nest.checker import check            # noqa: E402
from nest.geometry import load_instance   # noqa: E402
from nest.render import render_svg        # noqa: E402


def run_one(args):
    path, time_limit, n_angles, outdir = args
    t0 = time.time()
    inst = load_instance(path)
    angles = [2 * math.pi * k / n_angles for k in range(n_angles)]
    sol, _ = blf.solve(inst, time_limit=time_limit, angles=angles)
    secs = time.time() - t0
    res = check(inst, sol)
    name = os.path.splitext(os.path.basename(path))[0]
    with open(os.path.join(outdir, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(sol, f)
    with open(os.path.join(outdir, name + ".svg"), "w", encoding="utf-8") as f:
        f.write(render_svg(inst, sol, f"{name}  n={res['n']}  utilization={res['utilization']:.2%}"))
    ub = inst.L * inst.W / inst.set_area
    return {"file": name, "pieces_per_set": inst.pieces_per_set, "types": len(inst.pieces),
            "area_bound": round(ub, 2), "n": res["n"], "valid": res["valid"],
            "utilization": round(res["utilization"], 4), "seconds": round(secs, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--time", type=float, default=30.0)
    ap.add_argument("--angles", type=int, default=4)
    ap.add_argument("--jobs", type=int, default=10)
    ap.add_argument("--tag", default="baseline")
    a = ap.parse_args()

    train = os.path.join(ROOT, "dataset", "train")
    files = sorted(os.listdir(train))
    step = max(1, len(files) // a.count)
    files = [os.path.join(train, f) for f in files[::step][:a.count]]
    outdir = os.path.join(ROOT, "out", a.tag)
    os.makedirs(outdir, exist_ok=True)

    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        rows = list(ex.map(run_one, [(f, a.time, a.angles, outdir) for f in files]))

    with open(os.path.join(outdir, "results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['file']}  types={r['types']:2d} pcs/set={r['pieces_per_set']:2d}  n={r['n']:3d} / bound {r['area_bound']:6.2f}"
              f"  util={r['utilization']:.2%}  {r['seconds']:5.1f}s  {'ok' if r['valid'] else 'INVALID'}")
    util = sum(r["utilization"] for r in rows) / len(rows)
    print(f"\n{a.tag}: {len(rows)} sets, all valid={all(r['valid'] for r in rows)}, mean utilization={util:.2%}, "
          f"total n={sum(r['n'] for r in rows)}, mean time={sum(r['seconds'] for r in rows) / len(rows):.1f}s")


if __name__ == "__main__":
    main()
