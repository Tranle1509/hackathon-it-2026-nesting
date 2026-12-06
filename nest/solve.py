"""Solve one input file and write the placements JSON.

Usage: python -m nest.solve input.json -o output.json [--time 60] [--angles 4] [--svg out.svg]
"""
import argparse
import json
import math
import time

from . import blf
from .checker import check
from .geometry import load_instance
from .render import render_svg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--time", type=float, default=60.0, help="time budget in seconds")
    ap.add_argument("--angles", type=int, default=4, help="number of equally spaced rotation angles")
    ap.add_argument("--svg", help="also draw the layout to this SVG file")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    inst = load_instance(a.input)
    angles = [2 * math.pi * k / a.angles for k in range(a.angles)]
    sol, n = blf.solve(inst, time_limit=a.time, angles=angles, verbose=a.verbose)

    # never submit something the checker rejects: fall back to dropping sets until valid
    res = check(inst, sol)
    while not res["valid"] and sol["placements"]:
        last = max(p["set_id"] for p in sol["placements"])
        sol = {"placements": [p for p in sol["placements"] if p["set_id"] != last]}
        res = check(inst, sol)

    with open(a.output, "w", encoding="utf-8") as f:
        json.dump(sol, f)
    if a.svg:
        title = f"n={res['n']}  utilization={res['utilization']:.2%}  waste={res['waste_area']:.0f} mm2"
        with open(a.svg, "w", encoding="utf-8") as f:
            f.write(render_svg(inst, sol, title))
    ub = inst.L * inst.W / inst.set_area
    print(json.dumps({"n": res["n"], "area_bound": round(ub, 2), "utilization": round(res["utilization"], 4),
                      "valid": res["valid"], "seconds": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
