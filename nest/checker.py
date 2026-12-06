"""Exact vector checker following the rules in the IT Hackathon 2026 problem statement.

Usage: python -m nest.checker input.json solution.json
"""
import json
import math
import sys
from collections import Counter, defaultdict

import shapely
from shapely.geometry import Point, Polygon

from .geometry import EPS, GAP, best_rigid_fit, load_instance


def check(inst, solution, eps=EPS, gap=GAP, max_errors=50):
    L, W = inst.L, inst.W
    types = inst.by_id()
    errors = []

    def err(msg):
        if len(errors) < max_errors:
            errors.append(msg)

    placements = solution.get("placements")
    if not isinstance(placements, list):
        return _result(inst, False, 0, ["'placements' must be a list"])

    shapes = []      # (index, kind, geom, extra) ; kind 'poly' -> shapely Polygon ; 'circle' -> (cx, cy, r)
    sets = defaultdict(Counter)
    for i, pl in enumerate(placements):
        tag = f"#{i}"
        sid = pl.get("set_id")
        pid = pl.get("piece_id")
        if not isinstance(sid, int) or isinstance(sid, bool):
            err(f"{tag}: set_id phải là số nguyên")
            continue
        if pid not in types:
            err(f"{tag}: không có loại mảnh {pid!r} trong đề")
            continue
        t = types[pid]
        tag = f"#{i} (bộ {sid}, {pid})"
        sets[sid][pid] += 1
        if t.is_circle:
            c = pl.get("center")
            if not (isinstance(c, (list, tuple)) and len(c) == 2):
                err(f"{tag}: hình tròn cần trường 'center' [x, y]")
                continue
            cx, cy = float(c[0]), float(c[1])
            r = t.radius
            if cx - r < -eps or cx + r > L + eps or cy - r < -eps or cy + r > W + eps:
                err(f"{tag}: hình tròn ra ngoài tấm vải")
            shapes.append((i, tag, "circle", (cx, cy, r)))
        else:
            v = pl.get("vertices")
            if not isinstance(v, list) or len(v) != len(t.vertices):
                err(f"{tag}: cần {len(t.vertices)} đỉnh, nhận {len(v) if isinstance(v, list) else 'không có'}")
                continue
            try:
                dst = [(float(x), float(y)) for x, y in v]
            except (TypeError, ValueError):
                err(f"{tag}: tọa độ đỉnh sai định dạng")
                continue
            fitted, dev = best_rigid_fit(t.vertices, dst)
            if not dev <= eps:
                err(f"{tag}: không phải bản xoay + dời của mảnh trong đề (lệch tối đa {dev:.3g} mm)")
                continue
            xs = [p[0] for p in fitted]
            ys = [p[1] for p in fitted]
            if min(xs) < -eps or max(xs) > L + eps or min(ys) < -eps or max(ys) > W + eps:
                err(f"{tag}: mảnh ra ngoài tấm vải")
            shapes.append((i, tag, "poly", Polygon(fitted)))

    # complete sets
    need = Counter({p.id: p.quantity for p in inst.pieces})
    for sid, cnt in sets.items():
        if cnt != need:
            missing = need - cnt
            extra = cnt - need
            err(f"bộ {sid}: không đủ hoặc sai số lượng (thiếu {dict(missing)}, thừa {dict(extra)})")

    # pairwise gap
    geoms = []
    for _, _, kind, g in shapes:
        if kind == "poly":
            geoms.append(g)
        else:
            cx, cy, r = g
            geoms.append(Point(cx, cy).buffer(r + 1e-9, quad_segs=64))  # used only for candidate search
    if geoms:
        tree = shapely.STRtree(geoms)
        left, right = tree.query(geoms, predicate="dwithin", distance=gap + 1e-3)
        for a, b in zip(left, right):
            if a >= b:
                continue
            d = _distance(shapes[a], shapes[b])
            if d < gap - eps:
                err(f"khe {d:.6f} mm < {gap} mm giữa {shapes[a][1]} và {shapes[b][1]}")

    n = len(sets)
    valid = not errors
    return _result(inst, valid, n if valid else 0, errors)


def _distance(sa, sb):
    _, _, ka, ga = sa
    _, _, kb, gb = sb
    if ka == "poly" and kb == "poly":
        return ga.distance(gb)
    if ka == "circle" and kb == "circle":
        return max(0.0, math.hypot(ga[0] - gb[0], ga[1] - gb[1]) - ga[2] - gb[2])
    if ka == "circle":
        ga, gb = gb, ga
    cx, cy, r = gb
    return max(0.0, ga.distance(Point(cx, cy)) - r)


def _result(inst, valid, n, errors):
    total = inst.L * inst.W
    used = n * inst.set_area
    return {
        "valid": valid,
        "n": n,
        "waste_area": total - used,
        "utilization": used / total,
        "errors": errors,
    }


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # error messages are Vietnamese
    if len(argv) != 3:
        print(__doc__)
        return 2
    inst = load_instance(argv[1])
    with open(argv[2], encoding="utf-8") as f:
        sol = json.load(f)
    res = check(inst, sol)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
