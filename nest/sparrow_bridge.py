"""Bridge to the sparrow strip-packing engine (https://github.com/JeroenGar/sparrow, MIT licence).

sparrow minimises the strip length for a fixed list of items. We ask it to pack n copies of a set
into a strip of height W, then keep as many complete sets as lie fully within x <= L.
sparrow works in 32-bit floats, so we request a slightly larger separation than the 1 mm gap and
rebuild every output vertex from the original float64 input; the checker has the final word.
"""
import json
import math
import os
import shutil
import subprocess
import tempfile
import time

from .geometry import GAP

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SPARROW_EXE = os.path.join(ROOT, "engines", "sparrow", "target", "release", "sparrow.exe")
CIRCLE_SIDES = 64


def _shape(pt):
    if pt.is_circle:
        R = pt.radius / math.cos(math.pi / CIRCLE_SIDES)   # circumscribed: contains the true circle
        return [[R * math.cos(2 * math.pi * k / CIRCLE_SIDES), R * math.sin(2 * math.pi * k / CIRCLE_SIDES)]
                for k in range(CIRCLE_SIDES)]
    return [list(v) for v in pt.vertices]


def aligned_angles(pt, edges=2):
    """Rotations (degrees) that lay one of the piece's `edges` longest edges along the fabric (x axis),
    in all four quarter turns, plus the quarter turns of the piece as given."""
    v = pt.vertices
    lens = sorted(((math.dist(v[i], v[(i + 1) % len(v)]), i) for i in range(len(v))), reverse=True)
    base = [0.0]
    for _, i in lens[:edges]:
        (x0, y0), (x1, y1) = v[i], v[(i + 1) % len(v)]
        base.append(-math.degrees(math.atan2(y1 - y0, x1 - x0)))
    out = []
    for b in base:
        for q in range(4):
            a = (b + 90 * q) % 360
            if all(min(abs(a - o), 360 - abs(a - o)) > 0.5 for o in out):
                out.append(round(a, 4))
    return sorted(out)


def to_ext(inst, n, separation, name="inst", rotation="continuous"):
    """rotation: "continuous", a list of angles (degrees) for every piece, or a function piece -> angles."""
    items = []
    for ti, pt in enumerate(inst.pieces):
        if rotation == "continuous" and not pt.is_circle:
            rot = {"mode": "continuous"}
        elif pt.is_circle:
            rot = {"mode": "discrete", "angles": [0.0]}
        else:
            rot = {"mode": "discrete", "angles": rotation(pt) if callable(rotation) else rotation}
        items.append({"id": ti, "demand": pt.quantity * n, "orientation": {"rotation": rot},
                      "shape": {"type": "simple_polygon", "data": _shape(pt)}})
    return {"name": name, "min_item_separation": separation, "strip_height": inst.W, "items": items}


class SparrowJob:
    """One sparrow process in its own scratch folder; can be polled and killed.

    target: stop as soon as a feasible strip of at most this width is found (needs our patched sparrow).
    """

    def __init__(self, ext, seconds, workers=None, seed=0, warm=None, target=None, exe=SPARROW_EXE,
                 explore=None, extra=()):
        self.name = ext["name"]
        self.started = time.time()
        self.work = tempfile.mkdtemp(prefix="sparrow_")
        inp = os.path.join(self.work, "input.json")
        # a warm start is sparrow's own output format: the instance fields plus a "solution" key
        payload = dict(ext)
        if warm is not None:
            payload["solution"] = warm
        with open(inp, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        secs = max(2, int(seconds))
        if explore is None:              # sparrow's default split: 80% exploration, 20% compression
            cmd = [exe, "-i", inp, "-t", str(secs), "-s", str(seed)]
        else:
            e = min(secs - 1, max(1, round(secs * explore)))
            cmd = [exe, "-i", inp, "-e", str(e), "-c", str(secs - e), "-s", str(seed)]
        cmd += list(extra)
        if workers:
            cmd += ["--workers", str(workers)]
        if target is not None:
            cmd += ["--target-width", f"{target:.3f}"]
        self.proc = subprocess.Popen(cmd, cwd=self.work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def done(self):
        return self.proc.poll() is not None

    def result(self):
        """The solution dict (strip_width, layout, ...) once finished, else None; removes the scratch folder."""
        try:
            out = os.path.join(self.work, "output", f"final_{self.name}.json")
            if self.proc.returncode != 0 or not os.path.exists(out):
                return None
            with open(out, encoding="utf-8") as f:
                return json.load(f)["solution"]
        finally:
            shutil.rmtree(self.work, ignore_errors=True)

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        shutil.rmtree(self.work, ignore_errors=True)


def run_sparrow(ext, seconds, workers=None, seed=0, exe=SPARROW_EXE, warm=None, target=None):
    """Runs sparrow to completion; returns its solution dict (strip_width, layout...) or None."""
    job = SparrowJob(ext, seconds, workers, seed, warm, target, exe)
    try:
        job.proc.wait(timeout=seconds * 3 + 60)
    except subprocess.TimeoutExpired:
        job.kill()
        return None
    return job.result()


def placed_geometry(inst, item):
    """Exact float64 placement of one sparrow item: (type_index, vertices or None, center or None)."""
    ti = int(item["item_id"])
    pt = inst.pieces[ti]
    tr = item["transformation"]
    th = math.radians(tr["rotation"])
    c, s = math.cos(th), math.sin(th)
    tx, ty = tr["translation"]
    if pt.is_circle:
        return ti, None, (tx, ty)          # circle polygon is centred on the origin
    verts = [(c * x - s * y + tx, s * x + c * y + ty) for x, y in pt.vertices]
    return ti, verts, None


def _window_sets(spans, need, L, s):
    """Complete sets whose pieces all lie in the window [s, s + L] (pieces of one type are interchangeable)."""
    cnt = [0] * len(need)
    for ti, lo, hi in spans:
        if lo >= s and hi <= s + L:
            cnt[ti] += 1
    return min(c // q for c, q in zip(cnt, need))


def from_ext(inst, solution, n_requested):
    """Keeps the largest number of complete sets that fit on the fabric.

    When sparrow's strip is a little longer than the fabric, a window of length L is slid along it
    and the position that keeps the most complete sets wins; the kept pieces are shifted into [0, L].
    """
    L, W = inst.L, inst.W
    need = [pt.quantity for pt in inst.pieces]
    items = []      # (ti, minx, maxx, verts, center)
    for item in solution["layout"]["placed_items"]:
        ti, verts, center = placed_geometry(inst, item)
        pt = inst.pieces[ti]
        if verts is not None:
            xs = [x for x, _ in verts]
            ys = [y for _, y in verts]
            if min(ys) < 0 or max(ys) > W:
                continue
            items.append((ti, min(xs), max(xs), verts, None))
        else:
            cx, cy = center
            if cy - pt.radius < 0 or cy + pt.radius > W:
                continue
            items.append((ti, cx - pt.radius, cx + pt.radius, None, center))
    if not items:
        return {"placements": []}, 0
    spans = [(ti, lo, hi) for ti, lo, hi, _, _ in items]
    lo_all = max(0.0, min(lo for _, lo, _ in spans))
    hi_all = max(hi for _, _, hi in spans)
    # candidate windows: flush with the strip start, flush with the strip end, and every piece edge in between
    starts = {lo_all, max(lo_all, hi_all - L)}
    if hi_all - L > lo_all:
        starts.update(lo for _, lo, _ in spans if lo_all <= lo <= hi_all - L)
        starts.update(hi - L for _, _, hi in spans if lo_all <= hi - L <= hi_all - L)
    best_s, k = lo_all, -1
    for s in sorted(starts):
        v = _window_sets(spans, need, L, s)
        if v > k:
            best_s, k = s, v
    k = min(k, n_requested)
    s = best_s
    inside = {ti: [] for ti in range(len(inst.pieces))}
    for ti, lo, hi, verts, center in items:
        if lo >= s and hi <= s + L:
            inside[ti].append((lo, verts, center))
    placements = []
    for ti, pt in enumerate(inst.pieces):
        lst = sorted(inside[ti], key=lambda t: t[0])[: k * pt.quantity]
        for j, (_, verts, center) in enumerate(lst):
            pl = {"set_id": j // pt.quantity + 1, "piece_id": pt.id}
            if verts is not None:
                pl["vertices"] = [[x - s, y] for x, y in verts]
            else:
                pl["center"] = [center[0] - s, center[1]]
            placements.append(pl)
    return {"placements": placements}, k


def _pose(src, dst):
    """Rotation (degrees) and translation with dst ~= R(src) + t (least squares, no reflection)."""
    n = len(src)
    sx = sum(x for x, _ in src) / n
    sy = sum(y for _, y in src) / n
    dx = sum(x for x, _ in dst) / n
    dy = sum(y for _, y in dst) / n
    cross = dot = 0.0
    for (ax, ay), (bx, by) in zip(src, dst):
        ax, ay, bx, by = ax - sx, ay - sy, bx - dx, by - dy
        dot += ax * bx + ay * by
        cross += ax * by - ay * bx
    th = math.atan2(cross, dot)
    c, s = math.cos(th), math.sin(th)
    return math.degrees(th), (dx - (c * sx - s * sy), dy - (s * sx + c * sy))


def to_sparrow_solution(inst, solution, extra_sets=1, gap=2.0):
    """Turns our answer (n complete sets) into a sparrow warm start for n + extra_sets sets.

    The n sets keep their exact poses; the extra pieces are stacked in columns to the right of the
    layout, so the strip is longer than the fabric but free of overlaps. sparrow then shrinks it.
    """
    by_id = {pt.id: ti for ti, pt in enumerate(inst.pieces)}
    items = []
    right = 0.0
    for pl in solution["placements"]:
        ti = by_id[pl["piece_id"]]
        pt = inst.pieces[ti]
        if pt.is_circle:
            cx, cy = pl["center"]
            items.append({"item_id": ti, "transformation": {"rotation": 0.0, "translation": [cx, cy]}})
            right = max(right, cx + pt.radius)
        else:
            rot, (tx, ty) = _pose(pt.vertices, pl["vertices"])
            items.append({"item_id": ti, "transformation": {"rotation": rot, "translation": [tx, ty]}})
            right = max(right, max(x for x, _ in pl["vertices"]))
    # extra pieces: tallest first, in columns of height W beyond the current layout
    extra = []
    for ti, pt in enumerate(inst.pieces):
        if pt.is_circle:
            box = (-pt.radius, -pt.radius, pt.radius, pt.radius)
            rot = 0.0
        else:
            xs = [x for x, _ in pt.vertices]
            ys = [y for _, y in pt.vertices]
            box, rot = (min(xs), min(ys), max(xs), max(ys)), 0.0
            if box[3] - box[1] > inst.W - 2 * gap:          # too tall upright: lay it on its side
                box, rot = (-max(ys), min(xs), -min(ys), max(xs)), 90.0
        extra += [(ti, box, rot)] * (pt.quantity * extra_sets)
    extra.sort(key=lambda e: e[1][3] - e[1][1], reverse=True)
    col_x, col_w, y = right + gap, 0.0, gap
    for ti, (x0, y0, x1, y1), rot in extra:
        w, h = x1 - x0, y1 - y0
        if y + h > inst.W - gap and y > gap:
            col_x, col_w, y = col_x + col_w + gap, 0.0, gap
        items.append({"item_id": ti, "transformation": {"rotation": rot, "translation": [col_x - x0, y - y0]}})
        col_w = max(col_w, w)
        y += h + gap
    width = col_x + col_w + gap
    return {"strip_width": width, "layout": {"container_id": 0, "placed_items": items, "density": 0.0},
            "density": 0.0, "run_time_sec": 0}


def separation(margin=0.02):
    return GAP + margin
