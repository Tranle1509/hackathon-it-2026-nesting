"""sparrow's own settings on our blocks: the exploration / compression time split, polygon simplification
and the closing of narrow concavities (the last two need our patched sparrow).

Every config packs the same block sizes cold for the same time on `slots` parallel slots (one seed per
slot); reports the best and the median block width as excess over the best width seen per case.

Configs: base (80% exploration), e40 / e60 / e90 (exploration share), nosimpl (--simpl-tolerance 0), noconc
(--concavity-cutoff 0), raw (both off); rotations instead of free rotation: d4 (quarter turns), d8 (every 45
degrees), aligned / aligned1 (the 2 / 1 longest edges laid along the fabric, in quarter turns).
Usage: python scripts/tune_sparrow_cfg.py --cases set_000000:3 set_000450:4 --time 40
"""
import argparse
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nest import sparrow_bridge as sb    # noqa: E402
from nest.geometry import load_instance  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
ROTATIONS = {
    "d4": [0.0, 90.0, 180.0, 270.0],
    "d8": [45.0 * k for k in range(8)],
    "aligned": sb.aligned_angles,
    "aligned1": lambda pt: sb.aligned_angles(pt, 1),
}
CONFIGS = {
    "base": (None, ()),
    "e40": (0.4, ()),
    "e60": (0.6, ()),
    "e90": (0.9, ()),
    "nosimpl": (None, ("--simpl-tolerance", "0")),
    "noconc": (None, ("--concavity-cutoff", "0")),
    "raw": (None, ("--simpl-tolerance", "0", "--concavity-cutoff", "0")),
}


def widths(inst, m, cfg, seconds, slots, workers, seed):
    explore, extra = CONFIGS.get(cfg, (None, ()))
    ext = sb.to_ext(inst, m, sb.separation(), name=f"b{m}", rotation=ROTATIONS.get(cfg, "continuous"))
    jobs = [sb.SparrowJob(ext, seconds, workers, seed + i, explore=explore, extra=extra) for i in range(slots)]
    while not all(j.done() for j in jobs):
        time.sleep(0.2)
    return sorted(s["strip_width"] for s in (j.result() for j in jobs) if s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", nargs="+", required=True, help="set:m pairs")
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS), help=f"any of {list(CONFIGS) + list(ROTATIONS)}")
    ap.add_argument("--time", type=int, default=40)
    ap.add_argument("--trials", type=int, default=2)
    ap.add_argument("--slots", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    best_x = {c: [] for c in a.configs}
    med_x = {c: [] for c in a.configs}
    for case in a.cases:
        name, m = case.split(":")
        m = int(m)
        inst = load_instance(os.path.join(ROOT, "dataset", "train", name + ".json"))
        res = {}
        for t in range(a.trials):                 # configs interleaved so drift in machine load is shared
            for cfg in a.configs:
                res.setdefault(cfg, []).append(widths(inst, m, cfg, a.time, a.slots, a.workers, 100 * t + 1))
        ref = min(w for rs in res.values() for ws in rs for w in ws)
        print(f"{name} m={m} (best seen {ref:.1f} mm)", flush=True)
        for cfg, rs in res.items():
            for ws in rs:
                best_x[cfg].append(ws[0] / ref - 1)
                med_x[cfg].append(statistics.median(ws) / ref - 1)
            print(f"  {cfg:8s} " + "  |  ".join(" ".join(f"{w:.1f}" for w in ws) for ws in rs), flush=True)
    print("\nmean excess over the best width seen (lower is better):   best of slots   median")
    for cfg in a.configs:
        print(f"  {cfg:8s} {statistics.mean(best_x[cfg]):14.2%} {statistics.mean(med_x[cfg]):10.2%}")


if __name__ == "__main__":
    main()
