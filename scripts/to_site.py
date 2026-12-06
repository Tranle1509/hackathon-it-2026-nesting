"""Convert a solution to a file the demo site (it-hackathon-2026.vercel.app) can load with "Nạp bố trí".

On the site: paste the INPUT JSON into the "JSON đầu vào" box (do not use "Mở tệp JSON", which renames
piece ids to A, B, C... and then clashes with the sample set), then load this file with "Nạp bố trí".

Usage: python scripts/to_site.py input.json solution.json site_solution.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nest.geometry import load_instance  # noqa: E402
from nest.site_format import to_site     # noqa: E402


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 2
    inst = load_instance(argv[1])
    with open(argv[2], encoding="utf-8") as f:
        sol = json.load(f)
    out = to_site(inst, sol)
    with open(argv[3], "w", encoding="utf-8") as f:
        json.dump(out, f)
    print(f"wrote {len(out['placements'])} placements to {argv[3]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
