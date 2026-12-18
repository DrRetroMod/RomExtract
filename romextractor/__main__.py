"""Command line:

  python3 -m romextractor                     # open the desktop UI
  python3 -m romextractor scan INPUT… -o OUT  # scan and extract
  python3 -m romextractor collections         # list collection modules
"""
from __future__ import annotations

import argparse
import sys

from . import VERSION_LABEL
from .app import load_settings, run_scan


def main(argv=None):
    ap = argparse.ArgumentParser(prog="romextractor", description="Find and extract ROMs from game collections, disc images, archives and save states.")
    ap.add_argument("--version", action="version", version="RomExtract " + VERSION_LABEL)
    sub = ap.add_subparsers(dest="cmd")

    sc = sub.add_parser("scan", help="scan files/folders and extract verified ROMs")
    sc.add_argument("inputs", nargs="+")
    sc.add_argument("-o", "--output", help="output folder (default: from settings)")
    sc.add_argument("--dry-run", action="store_true", help="identify only, write nothing")
    sc.add_argument("--deep", action="store_true", help="slower: hash-search headerless ROMs everywhere")
    sc.add_argument("--no-unverified", action="store_true", help="only save hash-verified ROMs")
    sc.add_argument("--dat", action="append", default=[], help="extra DAT file or folder (repeatable)")
    sc.add_argument("--keys", action="append", default=[], help="key file: prod.keys, title.keys, keys.txt, otp.bin")
    sc.add_argument("--bios-dir", action="append", default=[],
                    help="folder of BIOS files you own, to find embedded copies (repeatable)")
    sc.add_argument("--no-retroarch", action="store_true", help="don't use RetroArch's databases")
    sc.add_argument("--pie-key", help="custom assets.pie key, hex")
    sc.add_argument("-q", "--quiet", action="store_true")

    sub.add_parser("collections", help="list collection modules")
    ui = sub.add_parser("ui", help="open the desktop UI (default)")
    ui.add_argument("--port", type=int, default=0)
    ui.add_argument("--no-browser", action="store_true")

    a = ap.parse_args(argv)
    if a.cmd == "scan":
        s = load_settings()
        s["inputs"] = a.inputs
        if a.output:
            s["output"] = a.output
        s["dry_run"] = a.dry_run
        s["deep"] = a.deep
        s["unverified"] = not a.no_unverified
        s["dat_paths"] = list(s.get("dat_paths", [])) + a.dat
        s["key_files"] = list(s.get("key_files", [])) + a.keys
        s["bios_dirs"] = list(s.get("bios_dirs", [])) + a.bios_dir
        if a.no_retroarch:
            s["use_retroarch"] = False
        if a.pie_key:
            s["pie_key"] = a.pie_key
        log = (lambda m: None) if a.quiet else print
        rep = run_scan(s, log=log)
        for r in rep["results"]:
            print("%-10s %-38s %s" % (r["status"], r["system_name"][:38], r["file"]))
        for c in rep["coverage"]:
            if c["active"] and c["total"]:
                print("Collection %s%s: %d/%d expected titles found%s" % (
                    c["id"], (" [%s]" % c["release"]) if c.get("release") else "", c["found"], c["total"],
                    (" — " + c["note"]) if c.get("note") else ""))
        return 0
    if a.cmd == "collections":
        from .modules import load_collections
        for c in load_collections():
            print("%-32s %-12s %-46s %d titles" % (c.id, c.status, c.platform[:46], len(c.expected)))
        return 0
    from .ui.server import serve
    return serve(port=getattr(a, "port", 0), open_browser=not getattr(a, "no_browser", False))


if __name__ == "__main__":
    sys.exit(main())
