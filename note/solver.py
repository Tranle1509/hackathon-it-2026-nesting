"""The three models of the team NOTE (ablation study), on the engine in note/engine.py.

Model 1, baseline (phase 1): plain Bottom-Left. Pieces sorted by area, 4 rotations, each piece at the smallest X then
  the smallest Y, no hole filling. The answer is the largest number of sets whose strip fits the fabric.
Model 2, advanced (phase 2), within the time limit:
  1. multi-start: every strategy of STRATEGIES (Bottom-Left-Fill with Best-Fit or right-edge scoring, several
     piece orders) finds its largest fitting set count, in parallel;
  2. simulated annealing on the best strategies, one chain per CPU: the genome is the piece order plus a rotation per
     piece (0 = free), the cost is the strip length plus the mean frontier for one set more than found so far. When
     the strip fits the fabric, the chain keeps that layout and aims one set higher;
  3. local search: the last LS_SHARE of the time runs the same moves without accepting worse layouts.
Model 3, machine learning (phase 3): Model 2 plus two XGBoost models from note/ml.py. One ranks the strategies from
  instance features (adaptive strategy selection: only the 6 ranked highest are tried); the other scores candidate
  positions inside the packer. Alone that learned rule packs ~3% worse than Best-Fit; added to the best-fit key
  (w_bf = 1) it packs ~0.9% better on 20 unseen training sets, so the learned strategies use that blend.
"""
import math
import os
import random
import time
from multiprocessing import Pool

import numpy as np

from nest.geometry import load_instance

from . import engine as E

STRATEGIES = [(1, 0.5, "box"), (1, 0.5, "area"), (1, 0.5, "long"), (1, 0.25, "box"), (1, 1.0, "area"),
              (2, 1.0, "box"), (2, 1.0, "long"), (2, 1.0, "area"), (1, 0.5, "per"), (1, 0.5, "wide")]
LEARNED = -1          # strategy mode that uses the learned placement rule; its beta is the best-fit weight w_bf
LS_SHARE = 0.25       # last share of the annealing time without uphill moves
T_START, T_END = 0.004, 0.0003   # annealing temperature, as a share of the fabric length
SAFETY = 4.0          # s kept free before the time limit

_cache = {}


def _tables(path):
    if path not in _cache:
        _cache[path] = E.Tables(load_instance(path))
    return _cache[path]


def _model(model_file):
    if not model_file:
        return None
    key = ("model", model_file)
    if key not in _cache:
        from .ml import load_ranker
        _cache[key] = load_ranker(model_file)
    return _cache[key]


def largest_fit(L, length_of, n0):
    """Largest n with length_of(n) <= L, stepping from n0; returns (n, fractional sets, length_of(n))."""
    n = max(1, n0)
    ln = length_of(n)
    if ln <= L:
        while True:
            nxt = length_of(n + 1)
            if nxt > L:
                return n, n + (L - ln) / max(nxt - ln, 1e-9) if nxt < math.inf else n, ln
            n, ln = n + 1, nxt
    while n > 1:
        prev = length_of(n - 1)
        if prev <= L:
            return n - 1, n - 1 + (L - prev) / max(ln - prev, 1e-9) if ln < math.inf else n - 1, prev
        n, ln = n - 1, prev
    return 0, 0.0, math.inf


def start_count(inst, ratio=0.75):
    return max(1, int(ratio * inst.L * inst.W / inst.set_area))


# ---------------------------------------------------------------- model 1

def model1(inst, ystep=1):
    """Plain Bottom-Left, area order. Returns (solution, n, info)."""
    tb = E.Tables(inst)
    runs = {}

    def length_of(n):
        runs[n] = E.run(tb, E.order_by(tb, n, "area"), mode=0, fill=False, ystep=ystep)
        return runs[n][0]

    n, frac, _ = largest_fit(inst.L, length_of, start_count(inst))
    if n == 0:
        return {"placements": []}, 0, {"frac": 0.0}
    _, _, Q, X, Y = runs[n]
    return E.to_solution(tb, E.order_by(tb, n, "area"), Q, X, Y), n, {"frac": frac}


# ---------------------------------------------------------------- model 2 / 3 workers

def _eval_strategy(args):
    path, strat, model_file = args
    tb = _tables(path)
    mode, beta, rule = strat
    model = _model(model_file) if mode == LEARNED else None
    runs = {}

    def length_of(n):
        order = E.order_by(tb, n, rule)
        runs[n] = (order,) + E.run(tb, order, mode=max(mode, 0), beta=beta, model=model, w_bf=beta)
        return runs[n][1]

    n, frac, _ = largest_fit(tb.inst.L, length_of, start_count(tb.inst))
    if n == 0:
        return strat, 0, 0.0, None
    order, _, _, Q, X, Y = runs[n]
    return strat, n, frac, (order, Q, X, Y)


def _add_set(tb, order, genes, rng):
    """One more set: each new piece goes right after a random piece of its type."""
    order, genes = list(order), list(genes)
    for ti, pt in enumerate(tb.inst.pieces):
        for _ in range(pt.quantity):
            pos = [i for i, x in enumerate(order) if x == ti]
            i = rng.choice(pos) + 1 if pos else len(order)
            order.insert(i, ti)
            genes.insert(i, 0)
    return np.array(order, dtype=np.int64), np.array(genes, dtype=np.int64)


class _Packing:
    """A genome with layouts saved every `seg` pieces, so a change at position i re-packs from the save before i."""

    def __init__(self, tb, order, genes, mode, beta, model):
        self.tb, self.mode, self.beta, self.model = tb, mode, beta, model
        self.order, self.genes = order, genes
        self.N = len(order)
        self.seg = max(24, self.N // 8)
        self.saves = [E.Layout(tb, self.N)]
        self.cost, self.length, self.lay = self._pack(order, genes, 0, self.saves)

    def _pack(self, order, genes, i, saves):
        k = min(i // self.seg, len(saves) - 1)
        lay = saves[k].copy()
        del saves[k + 1:]
        while lay.t < self.N:
            t1 = min(self.N, lay.t + self.seg)
            length = lay.decode(order, genes, max(self.mode, 0), self.beta, t1, self.model, self.beta)
            if length == math.inf:
                return math.inf, math.inf, lay
            if t1 < self.N:
                saves.append(lay.copy())
        return lay.length + lay.mean_frontier, lay.length, lay

    def try_change(self, order, genes, i):
        """Packs a changed genome from position i; returns (cost, length, layout, saves)."""
        saves = list(self.saves)
        cost, length, lay = self._pack(order, genes, i, saves)
        return cost, length, lay, saves

    def accept(self, order, genes, cost, length, lay, saves):
        self.order, self.genes, self.cost, self.length, self.lay, self.saves = order, genes, cost, length, lay, saves


def _chain(args):
    """Simulated annealing, then local search, on one strategy; returns the best layout that fits, or None."""
    path, strat, goal, seed, deadline, model_file = args
    tb = _tables(path)
    L = tb.inst.L
    mode, beta, rule = strat
    model = _model(model_file) if mode == LEARNED else None
    rng = random.Random(seed)
    order = E.order_by(tb, goal, rule)
    genes = np.zeros(len(order), dtype=np.int64)
    for _ in range(seed % 7):       # chains on the same strategy start from slightly different orders
        i, j = rng.randrange(len(order)), rng.randrange(len(order))
        order[i], order[j] = order[j], order[i]
    cur = _Packing(tb, order, genes, mode, beta, model)
    best = None
    t0 = time.time()
    span = max(1.0, deadline - t0)
    evals = 0
    while time.time() < deadline:
        if cur.length <= L:                                    # goal sets fit: keep them, aim one set higher
            best = (goal, cur.order.copy(), cur.lay.Q.copy(), cur.lay.X.copy(), cur.lay.Y.copy())
            goal += 1
            o2, g2 = _add_set(tb, cur.order, cur.genes, rng)
            cur = _Packing(tb, o2, g2, mode, beta, model)
            continue
        frac = (time.time() - t0) / span
        T = 0.0 if frac > 1 - LS_SHARE else L * T_START * (T_END / T_START) ** (frac / (1 - LS_SHARE))
        o2, g2 = cur.order.copy(), cur.genes.copy()
        N = len(o2)
        u = rng.random()
        if u < 0.4:                                            # swap two pieces of different types
            i, j = rng.randrange(N), rng.randrange(N)
            if o2[i] == o2[j]:
                continue
            o2[i], o2[j], g2[i], g2[j] = o2[j], o2[i], g2[j], g2[i]
            start = min(i, j)
        elif u < 0.7:                                          # move one piece elsewhere
            i = rng.randrange(N)
            j = min(N - 1, max(0, i + rng.randint(-N // 4, N // 4)))
            if i == j:
                continue
            pi, gi = o2[i], g2[i]
            o2 = np.insert(np.delete(o2, i), j, pi)
            g2 = np.insert(np.delete(g2, i), j, gi)
            start = min(i, j)
        else:                                                  # rotation of one piece: free or one fixed angle
            i = rng.randrange(N)
            g2[i] = rng.randint(0, int(tb.tcount[o2[i]]))
            if g2[i] == cur.genes[i]:
                continue
            start = i
        cost, length, lay, saves = cur.try_change(o2, g2, start)
        evals += 1
        d = cost - cur.cost
        if d <= 0 or (T > 0 and rng.random() < math.exp(-d / T)):
            cur.accept(o2, g2, cost, length, lay, saves)
    return strat, best, evals


# ---------------------------------------------------------------- model 2 / 3

def model2(path, time_limit=110.0, workers=None, model_file=None, strategy_ranker=None, log=None):
    """Model 2; with model_file and strategy_ranker it is Model 3. Returns (solution, n, info)."""
    t_start = time.time()
    deadline = t_start + time_limit - SAFETY
    workers = workers or max(1, (os.cpu_count() or 2) - 2)
    inst = load_instance(path)
    strats = list(STRATEGIES)
    if model_file:
        strats += [(LEARNED, 1.0, "box"), (LEARNED, 1.0, "area"), (LEARNED, 1.0, "long")]
    say = log or (lambda *_: None)
    with Pool(workers) as pool:
        if strategy_ranker is not None:                        # adaptive strategy selection
            strats = strategy_ranker(inst, strats)
        res = pool.map(_eval_strategy, [(path, s, model_file) for s in strats])
        res.sort(key=lambda r: -r[2])
        n_best, frac_best = res[0][1], res[0][2]
        best = (n_best, res[0][3], res[0][0], "multi-start")
        say(f"[{time.time() - t_start:5.1f}s] multi-start: best {res[0][0]} {n_best} sets ({frac_best:.2f}); "
            + ", ".join(f"{s[0]}/{s[1]}/{s[2]}={f:.2f}" for s, n, f, _ in res[:6]))
        top = [r[0] for r in res[:max(1, min(4, len(res)))]]
        jobs = [(path, top[k % len(top)], n_best + 1, k, deadline, model_file) for k in range(workers)]
        out = pool.map(_chain, jobs)
    evals = sum(e for _, _, e in out)
    for strat, found, _ in out:
        if found is not None and found[0] > best[0]:
            n, order, Q, X, Y = found
            best = (n, (order, Q, X, Y), strat, "annealing")
    n, lay, strat, src = best
    tb = _tables(path)
    sol = E.to_solution(tb, *lay) if lay is not None else {"placements": []}
    say(f"[{time.time() - t_start:5.1f}s] result {n} sets from {src} ({strat}), {evals} annealing layouts")
    return sol, n, {"frac": frac_best, "strategy": strat, "source": src, "evals": evals}
