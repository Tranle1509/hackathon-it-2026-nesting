"""Block packing: pack m sets tightly into a short strip, then line such blocks up along the fabric.

All sets are identical, so a block of m sets can be repeated. sparrow converges much faster on a block
of ~30-120 pieces than on the whole fabric (300+ pieces), and the straight seams between blocks cost
little. Blocks of different sizes are combined by an unbounded knapsack over the fabric length.
"""
import math
from collections import Counter, defaultdict

from . import sparrow_bridge as sb

TARGET_BLOCK_PIECES = 30     # phase A block sizes are chosen around this many pieces (tuned: 30 > 60 > 120)
LARGE_BLOCK_PIECES = 120     # phase B also tries a few large blocks, which win on some instances
MAX_BLOCK_PIECES = 150
KNAPSACK_UNIT = 0.1          # mm


def pick_block_sizes(inst, k, cap, target=TARGET_BLOCK_PIECES, max_pieces=MAX_BLOCK_PIECES):
    """k block sizes (sets per block) whose piece counts are closest to `target` pieces."""
    p = inst.pieces_per_set
    cands = [m for m in range(1, max(1, cap) + 1) if m == 1 or m * p <= max_pieces]
    cands.sort(key=lambda m: (abs(math.log(m * p / target)), m))
    return sorted(cands[:k])


def best_combination(widths, L, gap):
    """Unbounded knapsack: block sizes m with strip widths widths[m]; returns (total sets, Counter m -> count).

    Blocks sit side by side with `gap` between them: sum(width) + (count - 1) * gap <= L.
    """
    cap = int(math.floor((L + gap) / KNAPSACK_UNIT))
    cost = {m: int(math.ceil((w + gap) / KNAPSACK_UNIT)) for m, w in widths.items()}
    dp = [0] * (cap + 1)
    choice = [0] * (cap + 1)
    for x in range(1, cap + 1):
        best, pick = dp[x - 1], 0
        for m, c in cost.items():
            if c <= x and dp[x - c] + m > best:
                best, pick = dp[x - c] + m, m
        dp[x], choice[x] = best, pick
    counts = Counter()
    x = cap
    while x > 0:
        m = choice[x]
        if m == 0:
            x -= 1
            continue
        counts[m] += 1
        x -= cost[m]
    return dp[cap], counts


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
