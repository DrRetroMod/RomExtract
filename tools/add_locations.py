#!/usr/bin/env python3
"""Add the ROM locations in a "RomExtract Log.txt" to romextractor/locations.json.

    python3 tools/add_locations.py "RomExtract Log.txt" [more logs]

Only add logs of Deep scans whose results have been checked: RomExtract looks
nowhere else in a game listed here."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from romextractor import locations  # noqa: E402


def main(paths):
    try:
        with open(locations.FILE, encoding="utf-8") as f:
            games = json.load(f)["games"]
    except FileNotFoundError:
        games = {}
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for key, g in locations.parse(f.read()).items():
                if g.pop("scan") != "deep" or not g["files"]:
                    print("Left out (not a deep scan, or nothing found): %s" % g["game"])
                    continue
                print("%s: %s, %d file(s)" % ("Updated" if key in games else "Added", g["game"], len(g["files"])))
                games[key] = g
    games = dict(sorted(games.items(), key=lambda x: (x[1]["game"].lower(), x[0])))
    with open(locations.FILE, "w", encoding="utf-8") as f:
        json.dump({"games": games}, f, indent=1, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
