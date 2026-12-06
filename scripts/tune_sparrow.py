"""Compares ways of spending the same wall time on the next set count (n + 1).

Metric: the shortest strip (relative to the fabric length L) sparrow reaches for n + 1 sets within
--time seconds using the whole machine; below 100% means n + 1 sets fit. n comes from a previous
benchmark folder (default out/sparrow_v4).

Configs:  cold_PxW = P sparrow processes x W worker threads, each starting from scratch
          inc_PxW  = same, warm-started from the n-set answer plus one extra set beside the fabric

Usage: python scripts/tune_sparrow.py --sets set_000000 set_000400 --time 50 --configs cold_5x4 inc_5x4
"""
import argparse
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nest import sparrow_bridge as sb   # noqa: E402
from nest.geometry import load_instance  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def run_config(inst, sol, n, cfg, seconds, seed):
    kind, shape = cfg.split("_")
    procs, workers = (int(v) for v in shape.split("x"))
    ext = sb.to_ext(inst, n + 1, sb.separation(), name=f"n{n + 1}")
    warm = sb.to_sparrow_solution(inst, sol, extra_sets=1) if kind == "inc" else None
    t0 = time.time()
    jobs = [sb.SparrowJob(ext, seconds, workers, seed + r, warm, inst.L - 0.05) for r in range(procs)]
    best, first_fit = float("inf"), None
    pending = list(jobs)
    while pending:
        time.sleep(0.2)
        for job in [j for j in pending if j.done()]:
            pending.remove(job)
            res = job.result()
            if res is None:
                continue
            best = min(best, res["strip_width"])
            if res["strip_width"] <= inst.L and first_fit is None:
                first_fit = time.time() - t0
                for other in pending:          # n + 1 fits: the race is over
                    other.kill()
                pending = []
    return best / inst.L, first_fit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", required=True)
    ap.add_argument("--configs", nargs="+", default=["cold_5x4", "cold_2x10", "inc_5x4", "inc_2x10", "inc_10x2"])
    ap.add_argument("--time", type=int, default=50)
    ap.add_argument("--from-dir", default=os.path.join(ROOT, "out", "sparrow_v4"))
    ap.add_argument("--tag", default="tune")
    a = ap.parse_args()
    outdir = os.path.join(ROOT, "out", a.tag)
    os.makedirs(outdir, exist_ok=True)
    rows = []
    for name in a.sets:
        inst = load_instance(os.path.join(ROOT, "dataset", "train", name + ".json"))
        with open(os.path.join(a.from_dir, name + ".json"), encoding="utf-8") as f:
            sol = json.load(f)
        n = max(p["set_id"] for p in sol["placements"])
        for cfg in a.configs:
            rel, fit = run_config(inst, sol, n, cfg, a.time, seed=17)
            rows.append({"set": name, "n_plus_1": n + 1, "config": cfg, "strip_vs_L": round(rel, 5),
                         "fits": fit is not None, "seconds_to_fit": round(fit, 1) if fit else ""})
            print(f"{name} n+1={n + 1:3d} {cfg:10s} strip={rel:7.2%}  "
                  f"{'FITS after %.1fs' % fit if fit else ''}", flush=True)
    with open(os.path.join(outdir, "tune.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("\nmean strip vs L per config:")
    for cfg in a.configs:
        vals = [r["strip_vs_L"] for r in rows if r["config"] == cfg]
        fits = sum(r["fits"] for r in rows if r["config"] == cfg)
        print(f"  {cfg:10s} {sum(vals) / len(vals):7.2%}   fits {fits}/{len(vals)}")


if __name__ == "__main__":
    main()
