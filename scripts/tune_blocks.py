"""Compares block-packing settings over the same wall time on the whole machine.

Config syntax  PxW@T[d]  = P sparrow processes x W worker threads, block sizes chosen around T pieces;
                           with "d", P/2 sizes are each run twice with different seeds.
Metric per instance: the best mm per set over all block sizes, shown as "fractional sets" that fit
the fabric, (L + gap) / (best mm per set), plus the whole number of sets the knapsack assembles.

Usage: python scripts/tune_blocks.py --sets set_000000 set_000150 --time 45 --configs 5x4@60 10x2@60d
"""
import argparse
import csv
import math
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nest import blocks as bk            # noqa: E402
from nest import sparrow_bridge as sb    # noqa: E402
from nest.checker import check           # noqa: E402
from nest.geometry import load_instance  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def run_config(inst, cfg, seconds, seed):
    mt = re.fullmatch(r"(\d+)x(\d+)@(\d+)(d?)", cfg)
    procs, workers, target, dup = int(mt[1]), int(mt[2]), int(mt[3]), bool(mt[4])
    cap = int(math.floor(inst.L * inst.W / inst.set_area + 1e-9))
    sep = sb.separation()
    sizes = bk.pick_block_sizes(inst, procs // 2 if dup else procs, cap, target=target, max_pieces=4 * target)
    runs = sizes * 2 if dup else sizes
    jobs = {}
    for i, m in enumerate(runs):
        ext = sb.to_ext(inst, m, sep, name=f"b{m}")
        jobs[sb.SparrowJob(ext, seconds, workers, seed + i)] = m
    block = {}
    while jobs:
        time.sleep(0.2)
        for job in [j for j in jobs if j.done()]:
            m = jobs.pop(job)
            sol = job.result()
            if sol and (m not in block or sol["strip_width"] < block[m][0]):
                block[m] = (sol["strip_width"], sol)
    widths = {m: w for m, (w, _) in block.items()}
    n, counts = bk.best_combination(widths, inst.L, sep)
    valid = check(inst, bk.assemble(inst, {m: s for m, (_, s) in block.items()}, counts, sep))["valid"]
    mmps = min((w + sep) / m for m, w in widths.items())
    return n, (inst.L + sep) / mmps, valid, sizes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", required=True)
    ap.add_argument("--configs", nargs="+", default=["5x4@60", "10x2@60", "10x2@60d", "5x4@30", "5x4@120"])
    ap.add_argument("--time", type=int, default=45)
    ap.add_argument("--tag", default="tune_blocks")
    a = ap.parse_args()
    outdir = os.path.join(ROOT, "out", a.tag)
    os.makedirs(outdir, exist_ok=True)
    rows = []
    for name in a.sets:
        inst = load_instance(os.path.join(ROOT, "dataset", "train", name + ".json"))
        for cfg in a.configs:
            n, frac, valid, sizes = run_config(inst, cfg, a.time, seed=31)
            rows.append({"set": name, "config": cfg, "n": n, "fractional_sets": round(frac, 3),
                         "valid": valid, "sizes": " ".join(map(str, sizes))})
            print(f"{name} ({inst.pieces_per_set:2d} pcs/set) {cfg:9s} n={n:3d}  fractional={frac:7.3f}  "
                  f"sizes={sizes} {'ok' if valid else 'INVALID'}", flush=True)
    with open(os.path.join(outdir, "tune.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("\nper config: total n, mean fractional sets relative to the best config on each set")
    best = {s: max(r["fractional_sets"] for r in rows if r["set"] == s) for s in a.sets}
    for cfg in a.configs:
        rs = [r for r in rows if r["config"] == cfg]
        rel = sum(r["fractional_sets"] / best[r["set"]] for r in rs) / len(rs)
        print(f"  {cfg:9s} total n={sum(r['n'] for r in rs):4d}   fractional vs best={rel:7.3%}")


if __name__ == "__main__":
    main()
