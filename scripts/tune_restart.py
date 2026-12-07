"""Phase A restarts: for one block size, is one long cold sparrow run per slot best, or several shorter
cold runs (more seeds), or short cold runs followed by warm runs from the best one?

Every config gets the same wall time on `slots` parallel slots, all on the same block size m; reports
the shortest block width reached (and the spread of the cold runs).

Config syntax: "C<s>" = cold runs of s seconds back to back; "C<s>W" = one round of cold runs of s
seconds, then warm runs from the best block for the rest of the budget.
Usage: python scripts/tune_restart.py --cases set_000000:3 set_000450:4 --budget 40 --configs C40 C20 C13 C20W
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nest import sparrow_bridge as sb    # noqa: E402
from nest.geometry import load_instance  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
OVERSHOOT = 2       # sparrow ends its current step after the time limit


def run(inst, m, budget, chunk, warm_after, slots, workers, seed):
    ext = sb.to_ext(inst, m, sb.separation(), name=f"b{m}")
    best = None
    cold = []
    end = time.time() + budget
    t0 = time.time()
    running = {}
    seeds = iter(range(seed, seed + 10000))

    def launch():
        warm = best[1] if (warm_after and time.time() - t0 >= warm_after - 1 and best) else None
        secs = (chunk if warm is None else end - time.time()) - OVERSHOOT
        secs = min(secs, end - time.time() - OVERSHOOT)
        if secs >= 4:
            running[sb.SparrowJob(ext, secs, workers, next(seeds), warm)] = warm is None

    for _ in range(slots):
        launch()
    while running:
        time.sleep(0.2)
        for job in [j for j in running if j.done()]:
            was_cold = running.pop(job)
            sol = job.result()
            if sol:
                if was_cold:
                    cold.append(sol["strip_width"])
                if best is None or sol["strip_width"] < best[0]:
                    best = (sol["strip_width"], sol)
            launch()
    return best[0] if best else float("inf"), sorted(cold)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", nargs="+", required=True, help="set:m pairs")
    ap.add_argument("--configs", nargs="+", default=["C40", "C20", "C13", "C20W"])
    ap.add_argument("--budget", type=int, default=40)
    ap.add_argument("--trials", type=int, default=2)
    ap.add_argument("--slots", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    score = {c: [] for c in a.configs}
    for case in a.cases:
        name, m = case.split(":")
        m = int(m)
        inst = load_instance(os.path.join(ROOT, "dataset", "train", name + ".json"))
        res = {}
        for cfg in a.configs:
            mt = re.fullmatch(r"C(\d+)(W?)", cfg)
            chunk, warm_after = int(mt[1]), (int(mt[1]) if mt[2] else 0)
            res[cfg] = [run(inst, m, a.budget, chunk, warm_after, a.slots, a.workers, 1000 * t + 11)
                        for t in range(a.trials)]
        ref = min(w for rs in res.values() for w, _ in rs)
        print(f"{name} m={m}", flush=True)
        for cfg, rs in res.items():
            ws = [w for w, _ in rs]
            score[cfg] += [w / ref - 1 for w in ws]
            colds = [c for _, cs in rs for c in cs]
            print(f"  {cfg:5s} best {[round(w, 1) for w in ws]}  cold runs: {len(colds)}, "
                  f"{min(colds):.1f}..{max(colds):.1f}" if colds else "", flush=True)
    print("\nmean excess over the best width seen per case (lower is better):")
    for cfg, xs in score.items():
        print(f"  {cfg:5s} {sum(xs) / len(xs):.2%}")


if __name__ == "__main__":
    main()
