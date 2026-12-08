"""Baseline solver: greedy "frontier" bottom-left placement.

Every piece is inflated by just over half the cutting gap, then cut into 1 mm horizontal
bands. For each band we know the leftmost and rightmost x of the inflated piece. The
fabric keeps a frontier F[row] = rightmost inflated x used so far in that row. A piece
placed at row offset Y must start at X >= F[Y + j] - left[j] for every band j, so the
leftmost legal X for every Y is one vectorised max. Two inflated pieces that never share
x-ranges within any band are disjoint, so the real pieces are at least the gap apart.

The frontier ignores holes left behind it, so this is a baseline, not the final method.
"""
import math
import random
import time
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import Polygon

from .geometry import GAP

INFLATE = GAP / 2 + 0.006          # covers buffer chord sag (quad_segs=8) plus a safety margin
QUAD_SEGS = 8
CIRCLE_SIDES = 96


@dataclass
class Orientation:
    type_index: int
    theta: float
    verts: np.ndarray        # rotated vertices, shifted so min x = 0 and min y = 0
    width: float             # x extent of the real piece
    height: float            # y extent of the real piece
<<<<<<< HEAD
    cx: float                # centroid x relative to min x = 0
    cy: float                # centroid y relative to min y = 0
=======
>>>>>>> origin/main
    left: np.ndarray         # per band: min x of inflated piece (inf if band empty)
    right: np.ndarray        # per band: max x of inflated piece (-inf if band empty)
    band0: int               # local index of the first band (bands cover [band0 + j, band0 + j + 1))
    area_inflated: float


def _shape_vertices(pt):
    if pt.is_circle:
        # circumscribed polygon: contains the real circle, so packing it is safe
        R = pt.radius / math.cos(math.pi / CIRCLE_SIDES)
        return [(R * math.cos(2 * math.pi * k / CIRCLE_SIDES), R * math.sin(2 * math.pi * k / CIRCLE_SIDES))
                for k in range(CIRCLE_SIDES)]
    return pt.vertices


def build_orientation(type_index, pt, theta):
    base = np.asarray(_shape_vertices(pt), dtype=float)
    c, s = math.cos(theta), math.sin(theta)
    rot = base @ np.array([[c, s], [-s, c]])
    mn = rot.min(axis=0)
    rot = rot - mn
    width, height = rot.max(axis=0)
<<<<<<< HEAD
    if pt.is_circle:
        cx = float((rot[:, 0].max() + rot[:, 0].min()) / 2)
        cy = float((rot[:, 1].max() + rot[:, 1].min()) / 2)
    else:
        cx, cy = float(rot[:, 0].mean()), float(rot[:, 1].mean())
=======
>>>>>>> origin/main
    infl = Polygon(rot).buffer(INFLATE, quad_segs=QUAD_SEGS)
    minx, miny, maxx, maxy = infl.bounds
    band0 = math.floor(miny)
    nb = math.ceil(maxy) - band0
    ys = band0 + np.arange(nb)
    boxes = shapely.box(minx - 1, ys, maxx + 1, ys + 1)
    parts = shapely.intersection(infl, boxes)
    b = shapely.bounds(parts)              # NaN for empty parts
    left = np.where(np.isnan(b[:, 0]), np.inf, b[:, 0])
    right = np.where(np.isnan(b[:, 2]), -np.inf, b[:, 2])
<<<<<<< HEAD
    return Orientation(type_index, theta, rot, float(width), float(height), cx, cy, left, right, band0, infl.area)
=======
    return Orientation(type_index, theta, rot, float(width), float(height), left, right, band0, infl.area)
>>>>>>> origin/main


class Packer:
    def __init__(self, inst, angles):
        self.inst = inst
        self.L, self.W = inst.L, inst.W
        self.H = int(math.floor(self.W))
        self.orients = []
        for ti, pt in enumerate(inst.pieces):
            if pt.is_circle:
                self.orients.append([build_orientation(ti, pt, 0.0)])
            else:
                self.orients.append([build_orientation(ti, pt, a) for a in angles])

    def fits_at_all(self):
        return all(any(o.width <= self.L and o.height <= self.W for o in os) for os in self.orients)

<<<<<<< HEAD
    def pack(self, order, score="left", on_place=None):
=======
    def pack(self, order, score="left"):
>>>>>>> origin/main
        """order: list of (set_id, type_index). Returns list of placements (set_id, type_index, orientation, X, Y)
        for the pieces that fit."""
        H = self.H
        pad = 4
        # frontier with padding rows (outside the fabric -> -inf, never constrain)
        F = np.full(H + 2 * pad + 8, -np.inf)
        placed = []
        for set_id, ti in order:
            best = None
<<<<<<< HEAD
            trials = [] if on_place is not None else None
=======
>>>>>>> origin/main
            for o in self.orients[ti]:
                if o.width > self.L or o.height > self.W:
                    continue
                nY = int(math.floor(self.W - o.height)) + 1          # integer Y with Y + height <= W
                if nY <= 0:
                    continue
                nb = len(o.left)
                # rows touched by band j at offset Y: Y + band0 + j  -> F index pad + Y + band0 + j
                start = pad + o.band0
                win = np.lib.stride_tricks.sliding_window_view(F[start:start + nY + nb - 1], nb)
                need = win - o.left                                   # (nY, nb)
                X = np.max(need, axis=1)
                X = np.maximum(X, 0.0)
                ok = X + o.width <= self.L
                if not ok.any():
<<<<<<< HEAD
                    if trials is not None:
                        y_fail = int(np.argmin(X))
                        trials.append((o, float(X[y_fail]), float(y_fail), False))
=======
>>>>>>> origin/main
                    continue
                if score == "left":
                    key = np.where(ok, X * 1e4 + np.arange(nY), np.inf)
                else:  # "right": minimise right extent, then left
                    key = np.where(ok, (X + o.width) * 1e4 + np.arange(nY), np.inf)
                Y = int(np.argmin(key))
                k = key[Y]
<<<<<<< HEAD
                if trials is not None:
                    y_alt = 0 if Y > 25 else min(nY - 1, Y + max(30, nY // 3))
                    if y_alt != Y and ok[y_alt] and abs(float(X[y_alt]) - float(X[Y])) > 2.0:
                        trials.append((o, float(X[y_alt]), float(y_alt), True))
                    trials.append((o, float(X[Y]), float(Y), True))
=======
>>>>>>> origin/main
                if best is None or k < best[0]:
                    best = (k, o, float(X[Y]), Y)
            if best is None:
                continue
            _, o, X, Y = best
            start = pad + o.band0 + Y
            seg = F[start:start + len(o.right)]
            np.maximum(seg, X + o.right, out=seg)
            F[:pad] = -np.inf
            F[pad + H:] = -np.inf
            placed.append((set_id, ti, o, X, float(Y)))
<<<<<<< HEAD
            if on_place is not None:
                trial_dicts = [
                    {
                        "cx": round(tx + to.cx, 2),
                        "cy": round(ty + to.cy, 2),
                        "rot": round(math.degrees(to.theta) % 360, 2),
                        "valid": valid_t,
                    }
                    for to, tx, ty, valid_t in trials
                ]
                on_place(_placement_dict(self.inst, set_id, ti, o, X, float(Y)), trial_dicts)
        return placed


def _placement_dict(inst, set_id, ti, o, X, Y):
    """Build one exact placement dictionary from an accepted orientation and offset."""
    pt = inst.pieces[ti]
    if pt.is_circle:
        cx = X + (o.verts[:, 0].max() + o.verts[:, 0].min()) / 2
        cy = Y + (o.verts[:, 1].max() + o.verts[:, 1].min()) / 2
        return {"set_id": set_id, "piece_id": pt.id, "center": [cx, cy]}
    # recompute from the original vertices so the output is an exact rigid copy
    base = np.asarray(pt.vertices, dtype=float)
    c, s = math.cos(o.theta), math.sin(o.theta)
    rot = base @ np.array([[c, s], [-s, c]])
    rot = rot - rot.min(axis=0) + np.array([X, Y])
    return {"set_id": set_id, "piece_id": pt.id, "vertices": rot.tolist()}


def to_solution(inst, placed, keep_sets):
    return {"placements": [_placement_dict(inst, set_id, ti, o, X, Y)
                           for set_id, ti, o, X, Y in placed if set_id in keep_sets]}
=======
        return placed


def to_solution(inst, placed, keep_sets):
    out = []
    for set_id, ti, o, X, Y in placed:
        if set_id not in keep_sets:
            continue
        pt = inst.pieces[ti]
        if pt.is_circle:
            R = pt.radius / math.cos(math.pi / CIRCLE_SIDES)
            # verts were the circumscribed polygon centred at origin, shifted by -min -> centre at (R', R')
            cx = X + (o.verts[:, 0].max() + o.verts[:, 0].min()) / 2
            cy = Y + (o.verts[:, 1].max() + o.verts[:, 1].min()) / 2
            out.append({"set_id": set_id, "piece_id": pt.id, "center": [cx, cy]})
        else:
            # recompute from the original vertices so the output is an exact rigid copy
            base = np.asarray(pt.vertices, dtype=float)
            c, s = math.cos(o.theta), math.sin(o.theta)
            rot = base @ np.array([[c, s], [-s, c]])
            rot = rot - rot.min(axis=0) + np.array([X, Y])
            out.append({"set_id": set_id, "piece_id": pt.id, "vertices": rot.tolist()})
    return {"placements": out}
>>>>>>> origin/main


def complete_sets(inst, placed):
    need = sum(p.quantity for p in inst.pieces)
    cnt = {}
    for set_id, *_ in placed:
        cnt[set_id] = cnt.get(set_id, 0) + 1
    return {s for s, c in cnt.items() if c == need}


def make_order(inst, n, rng=None, jitter=0.0):
    items = []
    for s in range(1, n + 1):
        for ti, pt in enumerate(inst.pieces):
            for _ in range(pt.quantity):
                key = pt.area
                if rng is not None and jitter > 0:
                    key *= math.exp(rng.gauss(0, jitter))
                items.append((key, s, ti))
    items.sort(key=lambda t: (-t[0], t[1]))
    return [(s, ti) for _, s, ti in items]


<<<<<<< HEAD
def solve(inst, time_limit=60.0, angles=None, seed=0, verbose=False, start_ratio=0.72,
          on_place=None, on_solution=None):
=======
def solve(inst, time_limit=60.0, angles=None, seed=0, verbose=False, start_ratio=0.72):
>>>>>>> origin/main
    t0 = time.time()
    if angles is None:
        angles = [k * math.pi / 2 for k in range(4)]
    packer = Packer(inst, angles)
    if not packer.fits_at_all():
        return {"placements": []}, 0
    ub = int(math.floor(inst.L * inst.W / inst.set_area + 1e-9))
    rng = random.Random(seed)
    best_n, best_sol = 0, {"placements": []}

<<<<<<< HEAD
    def attempt(n, jitter, score, place_cb=None):
        placed = packer.pack(make_order(inst, n, rng, jitter), score=score, on_place=place_cb)
=======
    def attempt(n, jitter, score):
        placed = packer.pack(make_order(inst, n, rng, jitter), score=score)
>>>>>>> origin/main
        done = complete_sets(inst, placed)
        # renumber kept sets 1..k
        keep = sorted(done)
        remap = {s: i + 1 for i, s in enumerate(keep)}
        placed = [(remap[s], ti, o, X, Y) for s, ti, o, X, Y in placed if s in remap]
        return len(keep), placed

    # start near a typical utilisation, climb by one set after each success,
    # step down after repeated failures while that lower count is still unproven
    target = max(1, int(start_ratio * ub))
    fails = 0
    tried = 0
    while time.time() - t0 < time_limit and best_n < ub:
        jitter = 0.0 if fails < 2 else 0.2
        score = "left" if fails % 2 == 0 else "right"
<<<<<<< HEAD
        k, placed = attempt(target, jitter, score, on_place if tried == 0 else None)
=======
        k, placed = attempt(target, jitter, score)
>>>>>>> origin/main
        tried += 1
        if verbose:
            print(f"  ask n={target:3d} jitter={jitter:.2f} score={score:5s} -> complete {k}  ({time.time() - t0:.1f}s)")
        if k > best_n:
            best_n, best_sol = k, to_solution(inst, placed, set(range(1, k + 1)))
<<<<<<< HEAD
            if on_solution is not None:
                on_solution(best_sol, best_n)
        elif tried == 1 and on_place is not None and on_solution is not None:
            on_solution(best_sol, best_n)
=======
>>>>>>> origin/main
        if k >= target:
            target, fails = k + 1, 0
        else:
            fails += 1
            if fails >= 4 and target - 1 > best_n:
                target, fails = target - 1, 0
    return best_sol, best_n
