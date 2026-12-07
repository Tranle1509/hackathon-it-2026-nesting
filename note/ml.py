"""Phase 3 of the team NOTE: XGBoost models for the packer.

Candidate ranking (a learned placement rule). Training data come from training sets that are not in the benchmark:
  1. pack one more set than the Best-Fit strategy fits, with a slightly shuffled order;
  2. at random steps, list the candidate positions of the next piece (engine.candidates: the best per orientation
     by bottom-left, by best-fit with beta 0.5 and 2, and by right edge) with their features;
  3. label each candidate by the real outcome: place it, pack the rest with Best-Fit, and measure the strip
     (length + mean frontier), relative to the best candidate of that step, in % of the fabric length;
  4. an XGBoost regressor learns the label; the packer then puts every piece on the candidate scored lowest.
Adaptive strategy selection. For each training set every strategy of the multi-start is run once (fractional sets
  it fits); an XGBoost regressor learns, from features of the set and of the strategy, how far a strategy falls
  short of the best one. Model 3 runs only the strategies ranked highest.

Usage:
  python -m note.ml data   [--sets 160] [--workers 20]     training data -> note/models/*.npz
  python -m note.ml train                                    XGBoost models -> note/models/*.json
"""
import argparse
import json
import math
import os
import random
import sys
import time
from multiprocessing import Pool

import numpy as np

from nest.geometry import load_instance

from . import engine as E

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, "models")
TRAIN_DIR = os.path.join(os.path.dirname(HERE), "dataset", "train")
BASE = (1, 0.5, "box")              # the Best-Fit strategy the labels continue with
STEPS_PER_LAYOUT = 14
LAYOUTS_PER_SET = 2


def benchmark_sets():
    return {f"set_{i:06d}" for i in range(0, 1000, 50)}


def training_sets(k, seed=7):
    names = sorted(f[:-5] for f in os.listdir(TRAIN_DIR) if f.endswith(".json"))
    pool = [n for n in names if n not in benchmark_sets()]
    random.Random(seed).shuffle(pool)
    return pool[:k]


# ---------------------------------------------------------------- features of a set (strategy selection)

def instance_features(inst):
    import shapely
    from shapely.geometry import Polygon
    areas, fills, convex, aspects, longs = [], [], [], [], []
    circles = 0
    for p in inst.pieces:
        for _ in range(p.quantity):
            areas.append(p.area)
            if p.is_circle:
                circles += 1
                fills.append(math.pi / 4)
                convex.append(1.0)
                aspects.append(1.0)
                longs.append(2 * p.radius)
                continue
            poly = Polygon(p.vertices)
            rect = poly.minimum_rotated_rectangle
            xs, ys = rect.exterior.coords.xy
            e1 = math.dist((xs[0], ys[0]), (xs[1], ys[1]))
            e2 = math.dist((xs[1], ys[1]), (xs[2], ys[2]))
            fills.append(p.area / max(rect.area, 1e-9))
            convex.append(p.area / max(shapely.convex_hull(poly).area, 1e-9))
            aspects.append(max(e1, e2) / max(min(e1, e2), 1e-9))
            longs.append(max(e1, e2))
    a = np.array(areas)
    return np.array([
        inst.pieces_per_set, len(inst.pieces), inst.set_area / (inst.L * inst.W) * 100,
        a.mean(), a.max(), a.std() / a.mean(), np.mean(fills), np.min(fills), np.mean(convex), np.min(convex),
        np.mean(aspects), np.max(aspects), np.max(longs) / inst.W, np.mean(longs) / inst.W, circles / len(a),
    ])


def strategy_features(strat):
    mode, beta, rule = strat
    return np.array([mode, beta] + [float(rule == r) for r in ("area", "long", "wide", "box", "per")])


# ---------------------------------------------------------------- data

def _candidate_data(args):
    name, seed = args
    from .solver import largest_fit, start_count
    inst = load_instance(os.path.join(TRAIN_DIR, f"{name}.json"))
    tb = E.Tables(inst)
    mode, beta, rule = BASE
    n, _, _ = largest_fit(inst.L, lambda n: E.run(tb, E.order_by(tb, n, rule), mode=mode, beta=beta)[0],
                          start_count(inst))
    rng = random.Random(seed)
    rows, labels, groups = [], [], []
    cq, cx, cy = np.zeros(E.MAX_CAND, dtype=np.int64), np.zeros(E.MAX_CAND), np.zeros(E.MAX_CAND, dtype=np.int64)
    feats = np.zeros((E.MAX_CAND, E.N_FEAT))
    for lay_i in range(LAYOUTS_PER_SET):
        order = E.order_by(tb, n + 1, rule)
        for _ in range(len(order) // 20):
            i, j = rng.randrange(len(order)), rng.randrange(len(order))
            order[i], order[j] = order[j], order[i]
        N = len(order)
        genes = np.zeros(N, dtype=np.int64)
        steps = sorted(rng.sample(range(N), min(STEPS_PER_LAYOUT, N)))
        lay = E.Layout(tb, N)
        for t in steps:
            lay.decode(order, genes, mode, beta, t)
            k = lay.candidates(order, 0, cq, cx, cy, feats)
            if k < 2:
                continue
            costs = []
            for c in range(k):
                trial = lay.copy()
                trial.place(cq[c], cx[c], cy[c])
                length = trial.decode(order, genes, mode, beta, N)
                costs.append(length + trial.mean_frontier if length < math.inf else math.inf)
            costs = np.array(costs)
            if not np.isfinite(costs).all():
                continue
            g = f"{name}/{lay_i}/{t}"
            for c in range(k):
                rows.append(feats[c].copy())
                labels.append((costs[c] - costs.min()) / inst.L * 100)
                groups.append(g)
    return name, np.array(rows), np.array(labels), groups


def _strategy_data(name):
    from .solver import STRATEGIES, _eval_strategy
    path = os.path.join(TRAIN_DIR, f"{name}.json")
    inst = load_instance(path)
    out = [_eval_strategy((path, s, None)) for s in STRATEGIES]
    best = max(f for _, _, f, _ in out)
    fi = instance_features(inst)
    X = np.array([np.concatenate([fi, strategy_features(s)]) for s, _, _, _ in out])
    y = np.array([(best - f) / max(best, 1e-9) * 100 for _, _, f, _ in out])     # % short of the best strategy
    return name, X, y


def make_data(k, workers):
    os.makedirs(MODELS, exist_ok=True)
    sets = training_sets(k)
    t = time.time()
    with Pool(workers) as pool:
        Xs, ys, gs = [], [], []
        for name, X, y, g in pool.imap_unordered(_candidate_data, [(s, i) for i, s in enumerate(sets)]):
            if len(X):
                Xs.append(X), ys.append(y), gs.extend(g)
        np.savez(os.path.join(MODELS, "candidates.npz"), X=np.vstack(Xs), y=np.concatenate(ys), g=np.array(gs))
        print(f"candidate data: {sum(len(y) for y in ys)} rows, {len(set(gs))} steps, {time.time() - t:.0f}s")
        t = time.time()
        Xs, ys, names = [], [], []
        for name, X, y in pool.imap_unordered(_strategy_data, sets):
            Xs.append(X), ys.append(y), names.extend([name] * len(y))
        np.savez(os.path.join(MODELS, "strategies.npz"), X=np.vstack(Xs), y=np.concatenate(ys), g=np.array(names))
        print(f"strategy data: {sum(len(y) for y in ys)} rows, {time.time() - t:.0f}s")


# ---------------------------------------------------------------- training

def _split(groups, share=0.2, seed=3):
    """Held-out groups by training set (the part of the group name before the first '/')."""
    sets = sorted({g.split("/")[0] for g in groups})
    random.Random(seed).shuffle(sets)
    test = set(sets[:int(len(sets) * share)])
    return np.array([g.split("/")[0] in test for g in groups])


def _pick_quality(pred, y, groups, mask):
    """Mean label of the chosen candidate per step: learned argmin vs the best-fit rule (feature 27 == 0)."""
    chosen, base, oracle = [], [], []
    for g in np.unique(groups[mask]):
        idx = np.where(groups == g)[0]
        chosen.append(y[idx[np.argmin(pred[idx])]])
        b = idx[np.argmin(_cand["X"][idx, 27])]
        base.append(y[b])
        oracle.append(0.0)
    return np.mean(chosen), np.mean(base)


_cand = {}


def train():
    import xgboost as xgb
    d = np.load(os.path.join(MODELS, "candidates.npz"))
    X, y, g = d["X"], d["y"], d["g"]
    _cand["X"] = X
    test = _split(g)
    m = xgb.XGBRegressor(n_estimators=300, max_depth=6, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                         tree_method="hist", n_jobs=os.cpu_count())
    m.fit(X[~test], np.clip(y[~test], 0, 3))
    pred = m.predict(X)
    q_ml, q_base = _pick_quality(pred, y, g, test)
    print(f"candidate ranking, held-out steps: learned pick {q_ml:.3f}% worse than the best candidate, "
          f"best-fit pick {q_base:.3f}%")
    m.fit(X, np.clip(y, 0, 3))
    m.get_booster().save_model(os.path.join(MODELS, "candidates.json"))

    d = np.load(os.path.join(MODELS, "strategies.npz"))
    X, y, g = d["X"], d["y"], d["g"]
    test = _split(g)
    m = xgb.XGBRegressor(n_estimators=200, max_depth=4, learning_rate=0.05, tree_method="hist", n_jobs=os.cpu_count())
    m.fit(X[~test], y[~test])
    pred = m.predict(X)
    hit, gap_ml, gap_fixed = [], [], []
    fixed = X[:, -7:]          # strategy part
    for name in np.unique(g[test]):
        idx = np.where(g == name)[0]
        gap_ml.append(y[idx[np.argmin(pred[idx])]])
        gap_fixed.append(y[idx[0]])                     # the first strategy of the list (Best-Fit, box order)
    print(f"strategy selection, held-out sets: predicted best strategy is {np.mean(gap_ml):.2f}% short of the "
          f"best on average, the fixed first strategy {np.mean(gap_fixed):.2f}%")
    m.fit(X, y)
    m.get_booster().save_model(os.path.join(MODELS, "strategies.json"))


# ---------------------------------------------------------------- use in the packer

def load_ranker(model_file):
    """XGBoost JSON -> flat tree arrays for engine.tree_predict (the base score is folded into one leaf)."""
    with open(model_file) as f:
        js = json.load(f)
    trees = js["learner"]["gradient_booster"]["model"]["trees"]
    roots, feat, thr, left, right, dleft, value = [], [], [], [], [], [], []
    for tr in trees:
        base = len(feat)
        roots.append(base)
        lc, rc = tr["left_children"], tr["right_children"]
        for i in range(len(lc)):
            leaf = lc[i] == -1
            feat.append(tr["split_indices"][i])
            thr.append(tr["split_conditions"][i])
            left.append(-1 if leaf else base + lc[i])
            right.append(-1 if leaf else base + rc[i])
            dleft.append(bool(tr["default_left"][i]))
            value.append(tr["split_conditions"][i] if leaf else 0.0)
    # ranking only needs the order of scores, so the base score does not matter
    return (np.array(roots, dtype=np.int64), np.array(feat, dtype=np.int64), np.array(thr, dtype=np.float32).astype(np.float64),
            np.array(left, dtype=np.int64), np.array(right, dtype=np.int64), np.array(dleft, dtype=np.bool_),
            np.array(value, dtype=np.float64))


def strategy_ranker(model_file=os.path.join(MODELS, "strategies.json"), keep=6):
    """Returns f(inst, strategies) -> the `keep` strategies predicted best, plus any learned ones."""
    import xgboost as xgb
    booster = xgb.Booster()
    booster.load_model(model_file)

    def rank(inst, strats):
        plain = [s for s in strats if s[0] >= 0]
        fi = instance_features(inst)
        X = np.array([np.concatenate([fi, strategy_features(s)]) for s in plain])
        pred = booster.predict(xgb.DMatrix(X))
        chosen = [plain[i] for i in np.argsort(pred)[:keep]]
        return chosen + [s for s in strats if s[0] < 0]
    return rank


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["data", "train"])
    ap.add_argument("--sets", type=int, default=160)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    if a.what == "data":
        make_data(a.sets, a.workers)
    else:
        train()


if __name__ == "__main__":
    sys.exit(main())
