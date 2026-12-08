"""Ablation study of the team NOTE: Model 1 (baseline), Model 2 (advanced), Model 3 (ML) on the benchmark sets.

Every answer is checked with nest/checker.py. Reports complete sets, waste area, fabric utilisation, run time and
validity per model, next to the v8 solver (out/sparrow_v8b/results.csv). Results are appended to
out/note_ablation/results.csv, so an interrupted run resumes where it stopped.

Usage: python scripts/ablation.py [--models 1 2 3] [--time 110] [--sets set_000000 ...]
"""
import argparse
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nest.checker import check                  # noqa: E402
from nest.geometry import load_instance         # noqa: E402
from note import ml, solver                     # noqa: E402

OUT = "out/note_ablation"
FIELDS = ["set", "model", "n", "valid", "waste_mm2", "utilization", "seconds", "source"]


def run_model(model, path, inst, seconds):
    if model == 1:
        sol, n, info = solver.model1(inst)
        return sol, n, "bottom-left"
    if model == 2:
        sol, n, info = solver.model2(path, time_limit=seconds)
    else:
        sol, n, info = solver.model2(path, time_limit=seconds, model_file=os.path.join(ml.MODELS, "candidates.json"),
                                     strategy_ranker=ml.strategy_ranker())
    s = info["strategy"]
    return sol, n, f"{info['source']} {'learned' if s[0] == solver.LEARNED else 'mode%d' % s[0]}/{s[1]}/{s[2]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--time", type=float, default=110.0)
    ap.add_argument("--sets", nargs="+", default=sorted(ml.benchmark_sets()))
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    path_csv = os.path.join(OUT, "results.csv")
    done = set()
    if os.path.exists(path_csv):
        with open(path_csv) as f:
            done = {(r["set"], int(r["model"])) for r in csv.DictReader(f)}
    new = not os.path.exists(path_csv)
    with open(path_csv, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        for name in a.sets:
            path = os.path.join("dataset", "train", f"{name}.json")
            inst = load_instance(path)
            for model in a.models:
                if (name, model) in done:
                    continue
                t = time.time()
                sol, n, src = run_model(model, path, inst, a.time)
                dt = time.time() - t
                res = check(inst, sol)
                n_ok = res["n"] if res["valid"] else 0
                waste = inst.L * inst.W - n_ok * inst.set_area
                row = {"set": name, "model": model, "n": n_ok, "valid": res["valid"], "waste_mm2": round(waste, 1),
                       "utilization": round(n_ok * inst.set_area / (inst.L * inst.W), 4), "seconds": round(dt, 1),
                       "source": src}
                w.writerow(row)
                f.flush()
                with open(os.path.join(OUT, f"{name}_model{model}.json"), "w") as g:
                    json.dump(sol, g)
                print(f"{name} model {model}: {n_ok} sets, valid={res['valid']}, {dt:.1f}s, {src}", flush=True)
    summary(path_csv)


def summary(path_csv):
    with open(path_csv) as f:
        rows = list(csv.DictReader(f))
    v8 = {}
    if os.path.exists("out/sparrow_v8b/results.csv"):
        with open("out/sparrow_v8b/results.csv") as f:
            v8 = {r["file"]: r for r in csv.DictReader(f)}
    sets = sorted({r["set"] for r in rows})
    print(f"\n{'model':8s} {'sets':>5s} {'n total':>8s} {'waste (m2)':>11s} {'utilization':>12s} {'s/set':>6s} {'valid':>6s}")
    for model in sorted({int(r["model"]) for r in rows}):
        rs = [r for r in rows if int(r["model"]) == model]
        print(f"Model {model:<2d} {len(rs):5d} {sum(int(r['n']) for r in rs):8d} "
              f"{sum(float(r['waste_mm2']) for r in rs) / 1e6:11.2f} "
              f"{sum(float(r['utilization']) for r in rs) / len(rs) * 100:11.1f}% "
              f"{sum(float(r['seconds']) for r in rs) / len(rs):6.1f} "
              f"{sum(r['valid'] == 'True' for r in rs):3d}/{len(rs)}")
    if v8:
        rs = [v8[s] for s in sets if s in v8]
        tot = sum(int(r["n"]) for r in rs)
        print(f"{'v8':8s} {len(rs):5d} {tot:8d} {'':>11s} {sum(float(r['utilization']) for r in rs) / len(rs) * 100:11.1f}% "
              f"{sum(float(r['seconds']) for r in rs) / len(rs):6.1f}")
    print("\nper set:", "  ".join(f"{s[-4:]}: " + "/".join(
        next((r["n"] for r in rows if r["set"] == s and int(r["model"]) == m), "-") for m in (1, 2, 3))
        + (f" (v8 {v8[s]['n']})" if s in v8 else "") for s in sets))


if __name__ == "__main__":
    main()
