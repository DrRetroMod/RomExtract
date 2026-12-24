"""Records that travel with the files: status labels, the manifest, the verify check.

Every saved ROM gets one status from a small fixed list, the same words in the
checklist, the manifest and the log. The manifest (romextract-manifest.json and
.txt) says where each file came from, what was changed in it, and its hashes, so
a result can be checked later without the app. romextract.dat lists the saved
ROMs in the Logiqx format ROM managers read; unmatched.csv lists what matched no
known dump, for submitting to No-Intro or Redump.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import time
from typing import Dict, List, Optional
from xml.sax.saxutils import escape, quoteattr

MANIFEST = "romextract-manifest.json"
MANIFEST_TEXT = "romextract-manifest.txt"
SIDECAR_DAT = "romextract.dat"
UNMATCHED = "unmatched.csv"
SCHEMA = 1

# key -> (label, what it means)
STATUSES = {
    "exact": ("Verified exact", "Byte for byte as found, and it matches a known dump."),
    "fixed": ("Verified after fix", "Matches a known dump only after the changes listed. The bytes as found are kept too."),
    "reconstructed": ("Reconstructed", "An extra file RomExtract built from other parts or converted; the parts are kept."),
    "name-only": ("Identified by name only", "Named by its file name and size: no hash for it is published."),
    "differences": ("Unverified, known differences", "Matches no known dump. It differs from one in the ways listed."),
    "unverified": ("Unverified", "Valid structure, but it matches no known dump (a modified, demo, test or uncatalogued copy)."),
}
_BUILT = ("Converted:", "Rebuilt:", "Derived")


def status_of(row: dict) -> str:
    """The one status key for a result row (see STATUSES)."""
    changes = [c for c in (row.get("changes") or []) if c]
    if any(c.startswith(_BUILT) for c in changes):
        return "reconstructed"
    if any("file name and size" in n for n in (row.get("notes") or [])):
        return "name-only"
    matched = row.get("matched")
    if matched is None:
        from .bios import is_match
        matched = is_match(row)
    if matched:
        changed = [c for c in changes if not c.startswith("Kept as found")]
        return "fixed" if changed or row.get("as_found") else "exact"
    return "differences" if (row.get("limitations") or any(c.startswith("Kept as found") for c in changes)) else "unverified"


def label_of(key: str) -> str:
    return STATUSES[key][0]


def _rel(path: Optional[str], out_dir: str) -> Optional[str]:
    if not path:
        return None
    try:
        return os.path.relpath(path, out_dir)
    except ValueError:
        return path


def build_manifest(report: dict, out_dir: str, version: str, module_status: Optional[Dict[str, str]] = None) -> dict:
    module_status = module_status or {}
    files = []
    for r in report.get("results", []):
        if not r.get("path"):
            continue
        key = status_of(r)
        copies = [dict(size=c.get("size"), crc32=c.get("crc32"), sha1=c.get("sha1"), path=_rel(c.get("path"), out_dir),
                       sources=c.get("sources"), changes=c.get("changes")) for c in
                  [r.get("as_found")] + (r.get("also_as_found") or []) if c]
        files.append({
            "path": _rel(r["path"], out_dir), "name": r.get("name"), "system": r.get("system_name"),
            "kind": r.get("kind"), "size": r.get("size"),
            "crc32": r.get("crc32"), "md5": r.get("md5"), "sha1": r.get("sha1"),
            "status": key, "status_label": label_of(key),
            "matched_database": r.get("db"), "matched_name": r.get("name") if key in ("exact", "fixed") else None,
            "found_in": r.get("sources"), "changes": r.get("changes") or [], "limitations": r.get("limitations") or [],
            "notes": r.get("notes") or [],
            "module": r.get("module"), "module_status": module_status.get(r.get("module") or ""),
            "as_found_copies": copies})
    counts: Dict[str, int] = {}
    for f in files:
        counts[f["status"]] = counts.get(f["status"], 0) + 1
    return {"schema": SCHEMA, "tool": "RomExtract", "version": version,
            "generated": report.get("generated") or time.strftime("%Y-%m-%d %H:%M:%S"),
            "complete": report.get("complete", True), "databases": report.get("databases", []),
            "inputs": sorted({s.partition(" › ")[0] for f in files for s in (f["found_in"] or [])}),
            "problems": report.get("problems", []), "counts": counts,
            "statuses": {k: {"label": v[0], "meaning": v[1]} for k, v in STATUSES.items()},
            "files": files}


def manifest_text(m: dict) -> str:
    out = ["RomExtract manifest", "=" * 19, "Tool: %s %s" % (m["tool"], m["version"]), "Generated: %s" % m["generated"]]
    if not m["complete"]:
        out.append("INCOMPLETE: the scan was cancelled or stopped early.")
    out += ["Databases: " + ("; ".join(m["databases"][:12]) or "none"), "",
            "Files saved: %d" % len(m["files"])]
    for k in STATUSES:
        if m["counts"].get(k):
            out.append("  %-30s %d" % (label_of(k), m["counts"][k]))
    out += ["", "What the labels mean"]
    out += ["  %s: %s" % (v[0], v[1]) for v in STATUSES.values()]
    for f in m["files"]:
        out += ["", f["path"], "  %s%s" % (f["status_label"], " (%s)" % f["system"] if f["system"] else ""),
                "  CRC32 %s  MD5 %s" % (f["crc32"], f["md5"]), "  SHA-1 %s  %d bytes" % (f["sha1"], f["size"])]
        if f["matched_database"]:
            out.append("  Matched: %s" % f["matched_database"])
        for s in f["found_in"] or []:
            out.append("  Found in: %s" % s)
        for c in f["changes"]:
            out.append("  Change: %s" % c)
        for c in f["limitations"]:
            out.append("  Difference: %s" % c)
        if f["module_status"] == "untested":
            out.append("  Note: the collection module for this game has not been checked against a real copy.")
        for c in f["as_found_copies"]:
            out.append("  As found: %s (SHA-1 %s)" % (c.get("path") or "not saved", c.get("sha1")))
    if m["problems"]:
        out += ["", "Problems"] + ["  " + p for p in m["problems"]]
    return "\n".join(out) + "\n"


def sidecar_dat(m: dict) -> str:
    """A Logiqx DAT of what was saved, for ROM managers to audit the folder with."""
    rows = []
    for f in m["files"]:
        rows.append('  <game name=%s><description>%s</description><rom name=%s size="%s" crc=%s md5=%s sha1=%s/></game>' % (
            quoteattr(f["path"]), escape(f["name"] or f["path"]), quoteattr(f["path"]), f["size"],
            quoteattr(f["crc32"]), quoteattr(f["md5"]), quoteattr(f["sha1"])))
    return ('<?xml version="1.0"?>\n<datafile>\n  <header><name>RomExtract output</name><description>Files saved by RomExtract %s</description>'
            '<date>%s</date><author>RomExtract</author></header>\n%s\n</datafile>\n') % (
        escape(m["version"]), escape(m["generated"][:10]), "\n".join(rows))


def unmatched_csv(m: dict) -> str:
    """Saved ROMs that match no known dump, with what a submission needs."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["file", "system", "size", "crc32", "md5", "sha1", "status", "found_in", "changes"])
    for f in m["files"]:
        if f["status"] in ("unverified", "differences", "name-only") and f["kind"] != "bios" or \
                (f["kind"] == "bios" and f["status"] in ("unverified", "differences")):
            w.writerow([f["path"], f["system"], f["size"], f["crc32"], f["md5"], f["sha1"], f["status_label"],
                        " | ".join(f["found_in"] or []), " | ".join(f["changes"])])
    return buf.getvalue()


def write_all(out_dir: str, manifest: dict, write) -> None:
    """Save the manifest files with `write(path, bytes)`."""
    write(os.path.join(out_dir, MANIFEST), json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8"))
    write(os.path.join(out_dir, MANIFEST_TEXT), manifest_text(manifest).encode("utf-8"))
    write(os.path.join(out_dir, SIDECAR_DAT), sidecar_dat(manifest).encode("utf-8"))
    write(os.path.join(out_dir, UNMATCHED), unmatched_csv(manifest).encode("utf-8"))


def _hash_file(path: str) -> Dict[str, object]:
    h = hashlib.sha1()
    n = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return {"sha1": h.hexdigest(), "size": n}


def verify(folder: str) -> dict:
    """Re-hash every file in a folder's manifest. Returns ok / changed / missing lists."""
    mp = os.path.join(folder, MANIFEST)
    with open(mp, "r", encoding="utf-8") as fh:
        m = json.load(fh)
    res = {"ok": [], "changed": [], "missing": [], "version": m.get("version"), "generated": m.get("generated"),
           "extra": []}
    listed = set()
    entries = [(f["path"], f["sha1"], f["size"]) for f in m["files"]]
    for f in m["files"]:
        entries += [(c["path"], c["sha1"], c["size"]) for c in f.get("as_found_copies", []) if c.get("path")]
    for rel, sha1, size in entries:
        listed.add(os.path.normpath(rel))
        p = os.path.join(folder, rel)
        if not os.path.isfile(p):
            res["missing"].append(rel)
        elif _hash_file(p) == {"sha1": sha1, "size": size}:
            res["ok"].append(rel)
        else:
            res["changed"].append(rel)
    skip = {MANIFEST, MANIFEST_TEXT, SIDECAR_DAT, UNMATCHED, "extraction-report.json"}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("Logs",)]
        for fn in files:
            rel = os.path.normpath(os.path.relpath(os.path.join(root, fn), folder))
            if rel not in listed and fn not in skip and not fn.startswith(".") and not fn.endswith(".part") \
                    and not fn.endswith(".txt"):
                res["extra"].append(rel)
    return res
