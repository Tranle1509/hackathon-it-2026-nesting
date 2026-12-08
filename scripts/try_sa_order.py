"""Team NOTE phase 2: simulated annealing over the piece order, decoded by the greedy bottom-left packer.

The order of goal sets (biggest pieces first) is packed on a fabric twice as long; SA swaps or moves pieces to
shorten the length used. Once that length fits the real fabric, one more set is added. Prints how far the strip
got next to the greedy floor (blf.solve) at the same time.

Usage: python scripts/try_sa_order.py SECONDS set_000450 [set_000000 ...]
"""
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nest import blf                          # noqa: E402
from nest.checker import check                # noqa: E402
from nest.geometry import load_instance       # noqa: E402

ANGLES = [k * math.pi / 2 for k in range(4)]


def sa(inst, time_limit, goal, seed=0):
    """Returns (solution, sets, length at start, shortest length seen, layouts decoded)."""
    t0 = time.time()
    rng = random.Random(seed)
    packer = blf.Packer(inst, ANGLES)
    packer.L = 2 * inst.L

    def value(order):
        placed = packer.pack(order)
        return max(X + o.width for _, _, o, X, _ in placed), placed

    order = blf.make_order(inst, goal)
    length, placed = value(order)
    start_len = min_len = length
    best_n, best_placed, evals = 0, None, 1
    T0 = 0.01 * length
    while time.time() - t0 < time_limit:
        if length <= inst.L:                  # goal sets fit: keep them, aim one set higher
            best_n, best_placed = goal, placed
            goal += 1
            order = order + [(goal, ti) for ti, pt in enumerate(inst.pieces) for _ in range(pt.quantity)]
            length, placed = value(order)
            evals += 1
            continue
        T = T0 * (1 - (time.time() - t0) / time_limit) + 1e-9
        new = order[:]
        i, j = rng.randrange(len(new)), rng.randrange(len(new))
        if rng.random() < 0.5:
            new[i], new[j] = new[j], new[i]
        else:
            new.insert(j, new.pop(i))
        l2, p2 = value(new)
        evals += 1
        if l2 <= length or rng.random() < math.exp((length - l2) / T):
            order, length, placed = new, l2, p2
            min_len = min(min_len, l2)
    sol = {"placements": []} if best_placed is None else blf.to_solution(inst, best_placed, set(range(1, best_n + 1)))
    return sol, best_n, start_len, min_len, evals


def main():
    seconds = float(sys.argv[1])
    for name in sys.argv[2:]:
        inst = load_instance(f"dataset/train/{name}.json")
        _, floor = blf.solve(inst, time_limit=seconds, angles=ANGLES)
        sol, n, start, best, evals = sa(inst, seconds, floor + 1)
        valid = check(inst, sol)["valid"] if n else True
        print(f"{name}: greedy floor {floor} sets | SA for {floor + 1} sets: {start:.0f} -> {best:.0f} mm "
              f"(fabric {inst.L:.0f}) after {evals} layouts, reached {n or '-'} sets, valid={valid}", flush=True)


if __name__ == "__main__":
    main()
