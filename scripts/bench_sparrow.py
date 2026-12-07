"""Benchmark the sparrow-based solver on the same training sample as scripts/bench.py.

Usage: python scripts/bench_sparrow.py [--count 20] [--time 110] [--parallel-sets 1] [--tag sparrow]
                                      [--only set_000000 ...] [--set PHASE_B_CHUNK=30 ...]
"""
import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from nest import solve_sparrow             # noqa: E402
from nest.checker import check             # noqa: E402
from nest.geometry import load_instance    # noqa: E402
from nest.render import render_svg         # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--time", type=int, default=110, help="total seconds per set")
    ap.add_argument("--threads", type=int, default=None, help="CPU threads per set (default: all but 2)")
    ap.add_argument("--parallel-sets", type=int, default=1, help="sets solved at once (1 = like the contest)")
    ap.add_argument("--tag", default="sparrow")
    ap.add_argument("--only", nargs="*", help="solve only these set names (e.g. set_000000)")
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE",
                    help="override solve_sparrow constants, e.g. PHASE_B_CHUNK=30")
    a = ap.parse_args()
    for kv in a.set:
        name, value = kv.split("=")
        old = getattr(solve_sparrow, name)
        setattr(solve_sparrow, name, type(old)(value))

    train = os.path.join(ROOT, "dataset", "train")
    files = sorted(os.listdir(train))
    step = max(1, len(files) // a.count)
    files = [os.path.join(train, f) for f in files[::step][:a.count]]
    if a.only:
        files = [f for f in files if os.path.splitext(os.path.basename(f))[0] in a.only]
    outdir = os.path.join(ROOT, "out", a.tag)
    os.makedirs(outdir, exist_ok=True)

    def one(path):
        t0 = time.time()
        inst = load_instance(path)
        threads = a.threads or max(4, solve_sparrow.threads_available() // a.parallel_sets)
        lines = []
        sol, _ = solve_sparrow.solve(inst, a.time, threads, log=lines.append)
        secs = time.time() - t0
        res = check(inst, sol)
        name = os.path.splitext(os.path.basename(path))[0]
        with open(os.path.join(outdir, name + ".log"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        with open(os.path.join(outdir, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(sol, f)
        with open(os.path.join(outdir, name + ".svg"), "w", encoding="utf-8") as f:
            f.write(render_svg(inst, sol, f"{name}  n={res['n']}  utilization={res['utilization']:.2%}"))
        row = {"file": name, "area_bound": round(inst.L * inst.W / inst.set_area, 2), "n": res["n"],
               "valid": res["valid"], "utilization": round(res["utilization"], 4), "seconds": round(secs, 1)}
        print(f"{name}  n={row['n']:3d} / bound {row['area_bound']:6.2f}  util={row['utilization']:.2%}  "
              f"{row['seconds']:5.1f}s  {'ok' if row['valid'] else 'INVALID'}", flush=True)
        return row

    with ThreadPoolExecutor(a.parallel_sets) as ex:
        rows = list(ex.map(one, files))

    with open(os.path.join(outdir, "results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    util = sum(r["utilization"] for r in rows) / len(rows)
    print(f"\n{a.tag}: {len(rows)} sets, all valid={all(r['valid'] for r in rows)}, mean utilization={util:.2%}, "
          f"total n={sum(r['n'] for r in rows)}, max time={max(r['seconds'] for r in rows):.1f}s")


if __name__ == "__main__":
    main()
