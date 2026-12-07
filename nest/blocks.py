"""Block packing: pack m sets tightly into a short strip, then line such blocks up along the fabric.

All sets are identical, so a block of m sets can be repeated. sparrow converges much faster on a block
of ~30-120 pieces than on the whole fabric (300+ pieces), and the straight seams between blocks cost
little. Blocks of different sizes are combined by an exact knapsack over the fabric length.
"""
import math
from collections import Counter, defaultdict

import numpy as np

from . import sparrow_bridge as sb

TARGET_BLOCK_PIECES = 30     # phase A block sizes are chosen around this many pieces (tuned: 30 > 60 > 120)
MAX_BLOCK_PIECES = 150
FIT_EPS = 1e-6               # mm: the last block must end this far inside the fabric
SEAM_CLEAR = 1.02            # mm kept between pieces of neighbouring blocks (fabric gap 1.0 + margin)
SEAM_BAND = 0.25             # mm: block edges are compared in horizontal bands this tall
SEAM_STEP = 0.1              # mm: piece outlines are sampled this densely
SEAM_DEPTH = 100.0           # mm: only pieces this close to a block wall shape its edge


def pick_block_sizes(inst, k, cap, target=TARGET_BLOCK_PIECES, max_pieces=MAX_BLOCK_PIECES):
    """k block sizes (sets per block) whose piece counts are closest to `target` pieces."""
    p = inst.pieces_per_set
    cands = [m for m in range(1, max(1, cap) + 1) if m == 1 or m * p <= max_pieces]
    cands.sort(key=lambda m: (abs(math.log(m * p / target)), m))
    return sorted(cands[:k])


def phase_a_runs(inst, slots, cap, target=TARGET_BLOCK_PIECES, max_pieces=MAX_BLOCK_PIECES):
    """One run per block size; when there are fewer sizes than slots (big sets), the sizes closest to
    `target` pieces get a second seed instead of leaving a slot idle."""
    sizes = pick_block_sizes(inst, slots, cap, target, max_pieces)
    ranked = sorted(sizes, key=lambda m: abs(math.log(m * inst.pieces_per_set / target)))
    return sizes + [ranked[i % len(ranked)] for i in range(slots - len(sizes))]


def min_lengths(widths, kmax, gap):
    """f[k]: shortest line-up of blocks holding exactly k sets, as the sum of (width + gap) over the blocks;
    pick[k]: the last block size used. Exact (no rounding), O(kmax * number of sizes)."""
    f = [0.0] + [math.inf] * kmax
    pick = [0] * (kmax + 1)
    for k in range(1, kmax + 1):
        for m, w in widths.items():
            if m <= k and f[k - m] + w + gap < f[k]:
                f[k], pick[k] = f[k - m] + w + gap, m
    return f, pick


def _counts(pick, k):
    counts = Counter()
    while k > 0:
        counts[pick[k]] += 1
        k -= pick[k]
    return counts


def best_combination(widths, L, gap):
    """Most sets from blocks of sizes m and strip widths widths[m]; returns (total sets, Counter m -> count).

    Blocks sit side by side with `gap` between them: sum(width) + (count - 1) * gap <= L.
    """
    if not widths:
        return 0, Counter()
    kmax = int((L + gap) / min((w + gap) / m for m, w in widths.items())) + 1
    f, pick = min_lengths(widths, kmax, gap)
    n = max(k for k in range(kmax + 1) if f[k] <= L + gap - FIT_EPS)
    return n, _counts(pick, n)


def plan(widths, goal, L, gap):
    """The shortest line-up of exactly `goal` sets: (mm it overshoots the fabric by, Counter m -> count)."""
    if not widths:
        return math.inf, Counter()
    f, pick = min_lengths(widths, goal, gap)
    if math.isinf(f[goal]):
        return math.inf, Counter()
    return f[goal] - (L + gap), _counts(pick, goal)


def _clamp(verts, center, radius, w, H):
    """Nudges one piece (by at most sparrow's f32 rounding) into its block [0, w] x [0, H]."""
    if verts is not None:
        xs = [x for x, _ in verts]
        ys = [y for _, y in verts]
        lo_x, hi_x, lo_y, hi_y = min(xs), max(xs), min(ys), max(ys)
    else:
        lo_x, hi_x = center[0] - radius, center[0] + radius
        lo_y, hi_y = center[1] - radius, center[1] + radius
    dx = -lo_x if lo_x < 0 else (w - hi_x if hi_x > w else 0.0)
    dy = -lo_y if lo_y < 0 else (H - hi_y if hi_y > H else 0.0)
    return dx, dy


def assemble(inst, blocks, counts, gap):
    """Lines up the chosen blocks from x = 0; blocks[m] is sparrow's solution for m sets."""
    placements = []
    x0 = 0.0
    set_base = 0
    for m in sorted(counts.elements(), reverse=True):
        sol = blocks[m]
        w = sol["strip_width"]
        per_type = defaultdict(list)
        for item in sol["layout"]["placed_items"]:
            ti, verts, center = sb.placed_geometry(inst, item)
            pt = inst.pieces[ti]
            dx, dy = _clamp(verts, center, pt.radius, w, inst.W)
            if verts is not None:
                per_type[ti].append(("v", [[x + dx + x0, y + dy] for x, y in verts]))
            else:
                per_type[ti].append(("c", [center[0] + dx + x0, center[1] + dy]))
        for ti, pt in enumerate(inst.pieces):
            for j, (kind, g) in enumerate(per_type[ti][: m * pt.quantity]):
                pl = {"set_id": set_base + j // pt.quantity + 1, "piece_id": pt.id}
                pl["vertices" if kind == "v" else "center"] = g
                placements.append(pl)
        set_base += m
        x0 += w + gap
    return {"placements": placements}


def describe(counts, widths):
    parts = [f"{c}×khối {m} bộ ({widths[m]:.0f} mm)" for m, c in sorted(counts.items(), reverse=True)]
    return " + ".join(parts) if parts else "không khối nào"


# ---------------------------------------------------------------- seams: blocks slid together
#
# A block is a strip [0, w] x [0, W]; side by side, blocks were simply `gap` apart wall to wall. But
# the pieces along a wall are irregular, so the next block can usually slide a few mm to the left
# before any of its pieces come within SEAM_CLEAR of a piece of the block before it. A block may also
# be turned 180 degrees (a rotation, so allowed), which changes the edge it shows its neighbours.
#
# The test is conservative: two pieces whose heights differ by less than SEAM_CLEAR must be at least
# SEAM_CLEAR apart horizontally. Outlines are sampled every SEAM_STEP mm and compared per band of
# SEAM_BAND mm; the slack lost to sampling is subtracted. The checker still verifies the result.

class Shape:
    """One block in one orientation: its pieces in block coordinates and the profiles of both edges."""

    def __init__(self, inst, m, sol, turned):
        self.m, self.turned = m, turned
        self.w = w = sol["strip_width"]
        H = inst.W
        self.items = []                                  # (type index, "v" or "c", geometry)
        for item in sol["layout"]["placed_items"]:
            ti, verts, center = sb.placed_geometry(inst, item)
            dx, dy = _clamp(verts, center, inst.pieces[ti].radius, w, H)
            if verts is not None:
                g = [(x + dx, y + dy) for x, y in verts]
                if turned:
                    g = [(w - x, H - y) for x, y in g]
                self.items.append((ti, "v", g))
            else:
                cx, cy = center[0] + dx, center[1] + dy
                self.items.append((ti, "c", (w - cx, H - cy) if turned else (cx, cy)))
        nb = int(math.ceil(H / SEAM_BAND)) + 1
        self.right = np.full(nb, -np.inf)                # per band: largest x of any piece
        left = np.full(nb, np.inf)                       # per band: smallest x of any piece
        for ti, kind, g in self.items:
            P = _outline(inst.pieces[ti], kind, g)
            near_r, near_l = P[:, 0].max() > w - SEAM_DEPTH, P[:, 0].min() < SEAM_DEPTH
            if not (near_r or near_l):
                continue
            j = np.clip((P[:, 1] / SEAM_BAND).astype(int), 0, nb - 1)
            if near_r:
                np.maximum.at(self.right, j, P[:, 0])
            if near_l:
                np.minimum.at(left, j, P[:, 0])
        k = int(math.ceil((SEAM_CLEAR + SEAM_STEP) / SEAM_BAND))
        pad = np.pad(left, k, constant_values=np.inf)
        self.left = np.min(np.stack([pad[i:i + nb] for i in range(2 * k + 1)]), axis=0)   # widened by +-k bands


def _outline(pt, kind, g):
    if kind == "c":
        r = pt.radius
        t = np.linspace(0, 2 * math.pi, max(16, int(2 * math.pi * r / SEAM_STEP)), endpoint=False)
        return np.c_[g[0] + r * np.cos(t), g[1] + r * np.sin(t)]
    V = np.asarray(g, float)
    seg = np.roll(V, -1, axis=0) - V
    parts = []
    for a, d in zip(V, seg):
        n = max(2, int(math.ceil(math.hypot(d[0], d[1]) / SEAM_STEP)) + 1)
        parts.append(a + np.linspace(0, 1, n)[:, None] * d)
    return np.vstack(parts)


def shapes_of(inst, m, sol):
    return [Shape(inst, m, sol, False), Shape(inst, m, sol, True)]


def seam_slide(a, b, gap):
    """How far block b can move left from `gap` mm wall-to-wall behind block a."""
    slack = (a.w + gap + b.left) - a.right
    slack = slack[np.isfinite(slack)]
    cap = min(SEAM_DEPTH / 2, a.w / 2, b.w / 2)
    if slack.size == 0:
        return cap
    return float(min(cap, max(0.0, slack.min() - SEAM_CLEAR - SEAM_STEP)))


def _lineups(states, slide, kmax, gap):
    """f[k][t]: smallest right end of a line-up holding exactly k sets that ends with state t."""
    T = len(states)
    f = [[math.inf] * T for _ in range(kmax + 1)]
    back = [[None] * T for _ in range(kmax + 1)]
    for k in range(1, kmax + 1):
        for t, st in enumerate(states):
            if st.m > k:
                continue
            if st.m == k and st.w < f[k][t]:
                f[k][t], back[k][t] = st.w, (0, None)
            prev = f[k - st.m]
            for s_, x in enumerate(prev):
                if x < math.inf:
                    end = x + gap - slide[s_][t] + st.w
                    if end < f[k][t]:
                        f[k][t], back[k][t] = end, (k - st.m, s_)
    return f, back


def _sequence(back, k, t):
    seq = []
    while t is not None:
        seq.append(t)
        k, t = back[k][t]
    return seq[::-1]


class Lineups:
    """Best line-ups of the current blocks, with seams slid together."""

    def __init__(self, states, L, gap):
        self.states, self.L, self.gap = states, L, gap
        self.slide = [[seam_slide(a, b, gap) for b in states] for a in states]

    def _solve(self, kmax):
        return _lineups(self.states, self.slide, kmax, self.gap)

    def best(self):
        """(sets, sequence of state indices) of the line-up with the most sets that fits the fabric."""
        if not self.states:
            return 0, []
        kmax = int((self.L + self.gap) / min((s.w + self.gap) / s.m for s in self.states)) + 2
        f, back = self._solve(kmax)
        for k in range(kmax, 0, -1):
            t = min(range(len(self.states)), key=lambda t: f[k][t])
            if f[k][t] <= self.L - FIT_EPS:
                return k, _sequence(back, k, t)
        return 0, []

    def plan(self, goal):
        """(mm the shortest line-up of exactly `goal` sets overshoots the fabric by, sequence)."""
        if not self.states:
            return math.inf, []
        f, back = self._solve(goal)
        t = min(range(len(self.states)), key=lambda t: f[goal][t])
        if math.isinf(f[goal][t]):
            return math.inf, []
        return f[goal][t] - self.L, _sequence(back, goal, t)

    def fractional(self):
        """n plus the share of the (n+1)-th set that the leftover fabric already holds: a smooth score
        for comparing settings (n alone jumps by whole sets and hides most progress)."""
        n, _ = self.best()
        if not n:
            return 0.0
        top = n + max(st.m for st in self.states)
        f, _ = self._solve(top)
        fn = min(f[n])
        for k in range(n + 1, top + 1):              # the next set count a line-up can hold
            fk = min(f[k])
            if fk < math.inf and fk > fn:
                return n + max(0.0, min(0.999, (k - n) * (self.L - fn) / (fk - fn)))
        return float(n)

    def counts(self, seq):
        return Counter(self.states[t].m for t in seq)

    def recovered(self, seq):
        """mm given back by the slid seams of this line-up."""
        return sum(self.slide[a][b] for a, b in zip(seq, seq[1:]))

    def describe(self, seq):
        counts, turned = self.counts(seq), sum(self.states[t].turned for t in seq)
        ws = {self.states[t].m: self.states[t].w for t in seq}
        parts = [f"{c}×khối {m} bộ ({ws[m]:.0f} mm)" for m, c in sorted(counts.items(), reverse=True)]
        extra = f", {turned} khối xoay 180°" if turned else ""
        return f"{' + '.join(parts)}; trượt mép lấy lại {self.recovered(seq):.1f} mm{extra}"

    def assemble(self, inst, seq):
        """Places the line-up from x = 0 (set ids numbered block by block)."""
        placements = []
        x0, set_base = 0.0, 0
        for i, t in enumerate(seq):
            st = self.states[t]
            if i:
                prev = seq[i - 1]
                x0 += self.states[prev].w + self.gap - self.slide[prev][t]
            per_type = defaultdict(list)
            for ti, kind, g in st.items:
                if kind == "v":
                    per_type[ti].append(("vertices", [[x + x0, y] for x, y in g]))
                else:
                    per_type[ti].append(("center", [g[0] + x0, g[1]]))
            for ti, pt in enumerate(inst.pieces):
                for j, (key, g) in enumerate(per_type[ti][: st.m * pt.quantity]):
                    placements.append({"set_id": set_base + j // pt.quantity + 1, "piece_id": pt.id, key: g})
            set_base += st.m
        return {"placements": placements}
