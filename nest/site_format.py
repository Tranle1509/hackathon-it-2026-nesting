"""Convert a solution into a file the organisers' demo site (it-hackathon-2026.vercel.app) can import.

The site only recognises pieces turned by exactly 0/90/180/270 degrees from their vertices. For other
angles it reads its own fields: rotation (degrees in [0, 360)) and x, y = centroid - R, where the centroid
is the polygon's area centroid and R the largest centroid-to-vertex distance. The official "vertices" are
kept, so the file stays valid for the real checker.
"""
import math

from .geometry import best_rigid_fit


def area_centroid(P):
    a = cx = cy = 0.0
    for i in range(len(P)):
        x0, y0 = P[i]
        x1, y1 = P[(i + 1) % len(P)]
        m = x0 * y1 - x1 * y0
        a += m
        cx += (x0 + x1) * m
        cy += (y0 + y1) * m
    return cx / (3 * a), cy / (3 * a)


def to_site(inst, solution):
    types = inst.by_id()
    out = []
    for pl in solution["placements"]:
        t = types[pl["piece_id"]]
        if t.is_circle:
            out.append(dict(pl))
            continue
        P = t.vertices
        fitted, _ = best_rigid_fit(P, [tuple(v) for v in pl["vertices"]])
        (p0x, p0y), (p1x, p1y) = P[0], P[1]
        (q0x, q0y), (q1x, q1y) = fitted[0], fitted[1]
        th = math.atan2(q1y - q0y, q1x - q0x) - math.atan2(p1y - p0y, p1x - p0x)
        c, s = math.cos(th), math.sin(th)
        tx, ty = q0x - (c * p0x - s * p0y), q0y - (s * p0x + c * p0y)
        gx, gy = area_centroid(P)
        R = max(math.hypot(x - gx, y - gy) for x, y in P)
        cx, cy = tx + c * gx - s * gy, ty + s * gx + c * gy
        deg = math.degrees(th) % 360.0
        if deg >= 360.0:
            deg = 0.0
        out.append({**pl, "rotation": deg, "x": cx - R, "y": cy - R})
    return {"placements": out}
