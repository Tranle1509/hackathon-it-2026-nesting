"""How much could choosing block sizes per set (the team NOTE's "adaptive strategy selection") gain?

Reads every solver log in out/*/set_*.log, takes the phase-A strip of each block size (mm per set), and resamples
those runs to compare, at the same 5 slots:
  now      one seed per block size (the solver today)
  oracle   5 seeds of the size that is best on that set (knows the answer in advance)
  learned  2 seeds of the size a model fitted on the other 19 sets ranks first, 1 seed for the next 3

Usage: python scripts/block_choice.py
"""
import collections
import glob
import math
import random
import re
import statistics as st

DRAWS = 3000


def load():
    rows = collections.defaultdict(lambda: collections.defaultdict(list))   # set -> m -> [mm/set], one per run
    pps = {}
    for path in glob.glob("out/*/set_*.log"):
        name = re.search(r"(set_\d+)", path).group(1)
        seen, in_a = {}, False
        for line in open(path, encoding="utf-8"):
            head = re.search(r"pha 1: xếp khối m = \[[\d, ]+\].*\((\d+) mảnh/bộ\)", line)
            if head:
                in_a, pps[name] = True, int(head.group(1))
                continue
            if not in_a:
                continue
            k = re.search(r"khối (\d+) bộ: dài\s+[\d.]+ mm =\s+([\d.]+) mm/bộ", line)
            if k:
                seen.setdefault(int(k.group(1)), []).append(float(k.group(2)))
            if "pha 1: ghép" in line or "pha 2" in line:
                break
        for m, v in seen.items():
            rows[name][m].append(min(v))
    return rows, pps


def main():
    rows, pps = load()
    rng = random.Random(1)
    runs = sum(len(v) for r in rows.values() for v in r.values())
    print(f"{len(rows)} sets, {runs} phase-A block runs\n")

    def draw(name, m):
        return rng.choice(rows[name][m])

    def expected(name, seeds):
        return st.mean(min(draw(name, m) for m in seeds) for _ in range(DRAWS))

    def best_pieces(name):
        return min(rows[name], key=lambda m: st.median(rows[name][m])) * pps[name]

    def by_target(name, others):          # learned target piece count, then closest sizes first
        T = math.exp(st.mean(math.log(best_pieces(o)) for o in others))
        return sorted(rows[name], key=lambda m: abs(math.log(m * pps[name] / T)))

    def knn(name, others, k=3):           # same, from the 3 sets with the closest pieces per set
        near = sorted(others, key=lambda o: abs(math.log(pps[o] / pps[name])))[:k]
        T = math.exp(st.mean(math.log(best_pieces(o)) for o in near))
        return sorted(rows[name], key=lambda m: abs(math.log(m * pps[name] / T)))

    def by_excess(name, others):          # mean excess of each block piece-count bucket on the other sets
        ex = collections.defaultdict(list)
        for o in others:
            b = min(st.median(v) for v in rows[o].values())
            for m, v in rows[o].items():
                ex[round(math.log2(m * pps[o]) * 2)].append(st.median(v) / b - 1)
        return sorted(rows[name], key=lambda m: st.mean(ex.get(round(math.log2(m * pps[name]) * 2), [9])))

    noise = [st.pstdev(v) / st.mean(v) * 100 for r in rows.values() for v in r.values() if len(v) >= 3]
    print(f"seed noise of one block size: {st.mean(noise):.2f}% (std / mean)")
    policies = {"oracle: 5 seeds of the best size": None,
                "learned target piece count": by_target,
                "3 nearest sets by pieces per set": knn,
                "learned excess per piece count": by_excess}
    for label, rank in policies.items():
        gain = []
        for name in sorted(rows):
            now = expected(name, list(rows[name]))
            if rank is None:
                seeds = [min(rows[name], key=lambda m: st.median(rows[name][m]))] * 5
            else:
                r = rank(name, [o for o in rows if o != name])
                seeds = [r[0], r[0]] + r[1:4]
            gain.append((expected(name, seeds) - now) / now * 100)
        print(f"{label:36s} best strip vs now: mean {st.mean(gain):+.2f}%, worst set {max(gain):+.2f}%")


if __name__ == "__main__":
    main()
