"""Phase B schedule: one long warm-started sparrow run per slot, or a chain of shorter runs that each
restart from the best block found so far (new seed every time)?

For each instance and block size m: one shared phase-A block (cold run), then every config gets the same
wall time on `slots` parallel slots; reports the shortest block width reached.

Config "KxS" = chained runs of S seconds (K of them fit in the budget); "1x50" is a single warm run.
"cold" = every slot runs one cold sparrow run (new seed) for the whole budget, ignoring the phase-A block
except as the width to beat. "halfS" = 2 slots cold for the whole budget, the others chained warm runs of
S seconds.
Usage: python scripts/tune_phaseb.py --cases set_000500:1 set_000350:1 --budget 50 --configs 1x50 3x16 cold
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


def chained(inst, m, warm, budget, chunk, slots, workers, seed, cold_slots=0):
    """Best width after `budget` s: `cold_slots` slots run one cold run each for the whole budget, the
    other slots chain warm runs of `chunk` s from the best block so far."""
    sep = sb.separation()
    ext = sb.to_ext(inst, m, sep, name=f"b{m}")
    best = (warm["strip_width"], warm)
    end = time.time() + budget
    running = set()
    seeds = iter(range(seed, seed + 10000))

    def launch():
        secs = min(chunk, end - time.time()) - OVERSHOOT
        if secs >= 4:
            running.add(sb.SparrowJob(ext, secs, workers, next(seeds), best[1]))

    for _ in range(cold_slots):
        running.add(sb.SparrowJob(ext, budget - OVERSHOOT, workers, next(seeds)))
    cold = set(running)
    for _ in range(slots - cold_slots):
        launch()
    while running:
        time.sleep(0.2)
        for job in [j for j in running if j.done()]:
            running.discard(job)
            sol = job.result()
            if sol and sol["strip_width"] < best[0]:
                best = (sol["strip_width"], sol)
            if job not in cold:
                launch()
    return best[0]


def parse(cfg, budget, slots):
    """(chunk seconds, cold slots) of a config name."""
    if cfg == "cold":
        return budget, slots
    if cfg.startswith("half"):
        return int(cfg[4:]), 2
    return int(re.fullmatch(r"\d+x(\d+)", cfg)[1]), 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", nargs="+", required=True, help="set:m pairs")
    ap.add_argument("--configs", nargs="+", default=["1x50", "3x16", "5x10"])
    ap.add_argument("--budget", type=int, default=50)
    ap.add_argument("--phase-a", type=int, default=40)
    ap.add_argument("--trials", type=int, default=2)
    ap.add_argument("--slots", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    total = {c: 0.0 for c in a.configs}
    for case in a.cases:
        name, m = case.split(":")
        m = int(m)
        inst = load_instance(os.path.join(ROOT, "dataset", "train", name + ".json"))
        ext = sb.to_ext(inst, m, sb.separation(), name=f"b{m}")
        jobs = [sb.SparrowJob(ext, a.phase_a - OVERSHOOT, a.workers, 7 + i) for i in range(a.slots)]
        while not all(j.done() for j in jobs):
            time.sleep(0.2)
        sols = sorted((s for s in (j.result() for j in jobs) if s), key=lambda s: s["strip_width"])
        warm = sols[len(sols) // 2]        # a typical phase-A block, not the lucky one
        print(f"{name} m={m}: phase A widths {[round(s['strip_width'], 1) for s in sols]}, "
              f"start from {warm['strip_width']:.1f}", flush=True)
        for cfg in a.configs:
            chunk, cold = parse(cfg, a.budget, a.slots)
            ws = [chained(inst, m, warm, a.budget, chunk, a.slots, a.workers, 100 * t + 1, cold)
                  for t in range(a.trials)]
            gain = sum(1 - w / warm["strip_width"] for w in ws) / len(ws)
            total[cfg] += gain
            print(f"  {cfg:5s} best widths {[round(w, 1) for w in ws]}  mean squeeze {gain:.2%}", flush=True)
    print("\nmean squeeze per config:", {c: f"{v / len(a.cases):.2%}" for c, v in total.items()})


if __name__ == "__main__":
    main()
