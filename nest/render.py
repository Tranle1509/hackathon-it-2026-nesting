"""Draw a solution as SVG (y axis flipped so the picture matches the problem's coordinates).

Usage: python -m nest.render input.json solution.json out.svg
"""
import colorsys
import json
import sys

from .geometry import load_instance


def render_svg(inst, sol, title=""):
    L, W = inst.L, inst.W
    scale = 1600.0 / L
    pad = 10
    w, h = L * scale + 2 * pad, W * scale + 2 * pad + 24
    types = inst.by_id()
    ids = [p.id for p in inst.pieces]
    color = {pid: "#%02x%02x%02x" % tuple(int(255 * c) for c in colorsys.hls_to_rgb(i / max(1, len(ids)), 0.62, 0.55))
             for i, pid in enumerate(ids)}

    def X(x):
        return pad + x * scale

    def Y(y):
        return pad + 24 + (W - y) * scale

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.1f} {h:.1f}" '
             f'font-family="sans-serif">',
             f'<text x="{pad}" y="16" font-size="13">{title}</text>',
             f'<rect x="{X(0):.2f}" y="{Y(W):.2f}" width="{L * scale:.2f}" height="{W * scale:.2f}" fill="#f7f4ee" stroke="#555"/>']
    for pl in sol["placements"]:
        pid = pl["piece_id"]
        fill = color.get(pid, "#ccc")
        if "center" in pl:
            cx, cy = pl["center"]
            r = types[pid].radius
            parts.append(f'<circle cx="{X(cx):.2f}" cy="{Y(cy):.2f}" r="{r * scale:.2f}" fill="{fill}" stroke="#333" stroke-width="0.3"/>')
        else:
            pts = " ".join(f"{X(x):.2f},{Y(y):.2f}" for x, y in pl["vertices"])
            parts.append(f'<polygon points="{pts}" fill="{fill}" stroke="#333" stroke-width="0.3"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 2
    inst = load_instance(argv[1])
    with open(argv[2], encoding="utf-8") as f:
        sol = json.load(f)
    with open(argv[3], "w", encoding="utf-8") as f:
        f.write(render_svg(inst, sol))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
