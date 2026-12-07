"""Block packing: pack m sets tightly into a short strip, then line such blocks up along the fabric.

All sets are identical, so a block of m sets can be repeated. sparrow converges much faster on a block
of ~30-120 pieces than on the whole fabric (300+ pieces), and the straight seams between blocks cost
little. Blocks of different sizes are combined by an exact knapsack over the fabric length.
"""
import math
from collections import Counter, defaultdict

from . import sparrow_bridge as sb

TARGET_BLOCK_PIECES = 30     # phase A block sizes are chosen around this many pieces (tuned: 30 > 60 > 120)
MAX_BLOCK_PIECES = 150
FIT_EPS = 1e-6               # mm: the last block must end this far inside the fabric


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

