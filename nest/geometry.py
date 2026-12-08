"""Shared geometry helpers: loading instances, areas, rigid transforms."""
import json
import math
from dataclasses import dataclass, field

GAP = 1.0          # required distance between any two pieces (mm)
EPS = 1e-6         # checker tolerance (mm)


@dataclass
class PieceType:
    id: str
    quantity: int
    vertices: list = None      # [(x, y), ...] counter-clockwise, or None for a circle
    radius: float = None       # circle radius, or None for a polygon
    area: float = 0.0

    @property
    def is_circle(self):
        return self.radius is not None


@dataclass
class Instance:
    L: float
    W: float
    pieces: list = field(default_factory=list)   # list[PieceType]

    @property
    def set_area(self):
        return sum(p.area * p.quantity for p in self.pieces)

    @property
    def pieces_per_set(self):
        return sum(p.quantity for p in self.pieces)

    def by_id(self):
        return {p.id: p for p in self.pieces}


def polygon_area(v):
    s = 0.0
    n = len(v)
    for i in range(n):
        x1, y1 = v[i]
        x2, y2 = v[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return 0.5 * s


def instance_from_dict(d):
    """Builds an Instance from parsed input JSON; raises ValueError with a readable message."""
    if not isinstance(d, dict) or not isinstance(d.get("pieces"), list) or not d["pieces"]:
        raise ValueError("JSON đầu vào cần có L, W và danh sách 'pieces'.")
    try:
        inst = Instance(L=float(d.get("L", 6000)), W=float(d.get("W", 1500)))
    except (TypeError, ValueError):
        raise ValueError("L và W phải là số.")
    if inst.L <= 0 or inst.W <= 0:
        raise ValueError("L và W phải dương.")
    seen = set()
    for p in d["pieces"]:
        pid = str(p.get("id", ""))
        if not pid or pid in seen:
            raise ValueError(f"Mỗi loại mảnh cần một id riêng (lỗi ở {pid!r}).")
        seen.add(pid)
        q = int(p.get("quantity", 1))
        if q < 1:
            raise ValueError(f"Số lượng của {pid} phải >= 1.")
        if "radius" in p and p.get("vertices") is None:
            r = float(p["radius"])
            if r <= 0:
                raise ValueError(f"Bán kính của {pid} phải dương.")
            inst.pieces.append(PieceType(pid, q, radius=r, area=math.pi * r * r))
        else:
            v = [(float(x), float(y)) for x, y in p.get("vertices") or []]
            if len(v) < 3:
                raise ValueError(f"Mảnh {pid} cần ít nhất 3 đỉnh.")
            # keep the given vertex order: the output must list vertices in the same order
            inst.pieces.append(PieceType(pid, q, vertices=v, area=abs(polygon_area(v))))
    return inst


def load_instance(path):
    with open(path, encoding="utf-8") as f:
        return instance_from_dict(json.load(f))


def rotate_translate(vertices, theta, dx, dy):
    c, s = math.cos(theta), math.sin(theta)
    return [(c * x - s * y + dx, s * x + c * y + dy) for x, y in vertices]


def best_rigid_fit(src, dst):
    """Least-squares rotation+translation mapping src onto dst (complex-number method,
    centred on vertex means, as the official checker describes). Returns (fitted, max_dev)."""
    n = len(src)
    sx = sum(p[0] for p in src) / n
    sy = sum(p[1] for p in src) / n
    tx = sum(p[0] for p in dst) / n
    ty = sum(p[1] for p in dst) / n
    re = im = 0.0
    for (px, py), (qx, qy) in zip(src, dst):
        ax, ay = px - sx, py - sy
        bx, by = qx - tx, qy - ty
        # q * conj(p)
        re += bx * ax + by * ay
        im += by * ax - bx * ay
    mag = math.hypot(re, im)
    if mag == 0.0:
        c, s = 1.0, 0.0
    else:
        c, s = re / mag, im / mag
    fitted = [(tx + c * (px - sx) - s * (py - sy), ty + s * (px - sx) + c * (py - sy)) for px, py in src]
    dev = max(math.hypot(fx - qx, fy - qy) for (fx, fy), (qx, qy) in zip(fitted, dst))
    return fitted, dev
