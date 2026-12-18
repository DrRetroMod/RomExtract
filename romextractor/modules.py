"""Collection modules: drop-in descriptions of a compilation (what it ships,
where the ROMs live, what the user needs) plus optional Python hooks that add
decoders. The generic scanner does the extraction; modules add knowledge.

A module is either
  * ``<id>.json`` – metadata only (most collections), or
  * ``<id>.py``   – defines ``MODULE = {...}`` and optionally ``register(api)``.

Modules load from the built-in ``collections`` folder and from the user
folder (``~/Library/Application Support/RomExtract/collections`` on macOS),
so new games can be added without touching the code.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import unicodedata
from typing import Dict, List, Optional

BUILTIN_DIR = os.path.join(os.path.dirname(__file__), "collections")


def user_dir():
    home = os.path.expanduser("~")
    if os.path.isdir(os.path.join(home, "Library")):
        return os.path.join(home, "Library/Application Support/RomExtract/collections")
    return os.path.join(home, ".config/romextract/collections")


class Collection:
    def __init__(self, d: dict, path: str):
        self.raw = d
        self.path = path
        self.id = d["id"]
        self.title = d.get("title", self.id)
        self.platform = d.get("platform", "")
        self.source = d.get("source", "")
        self.how = d.get("how", "")
        self.needs = d.get("needs", [])
        self.status = d.get("status", "supported")
        self.match = [m.lower() for m in d.get("match", [])]
        self.expected = d.get("expected", [])
        self.bios = d.get("bios", [])
        # Regional / revision versions: [{label, ids: ["GAFP*"], rev?, expected, bios, tested, notes}]
        self.versions = d.get("versions", [])
        self.known = list(d.get("known", []))
        # Splices: ROMs at fixed places inside a file, e.g. an executable.
        # [{"file": "Proteus.exe", "size": 6083696 (optional),
        #   "games": [{"name", "system", "crc", "header": hex (optional),
        #              "sections": [["0x512230", "0x20000"], ...]}]}]
        self.splices = d.get("splices", [])
        for sp in self.splices:
            for g in sp.get("games", []):
                if g.get("crc"):
                    self.known.append({"name": g["name"], "crc": g["crc"], "system": g.get("system"),
                                       "size": g.get("size")})
        # Repairs: known edits a collection made to a game, to undo when the
        # result is the reference dump. [{"crc": as-found CRC32 hex,
        #   "patch": [[offset, original byte], ...],
        #   "fill": [[start, end (inclusive), byte], ...], "why": "..."}]
        self.repairs = d.get("repairs", [])
        self.hints = d.get("hints", {})
        self.notes = d.get("notes", "")
        self.group = d.get("group", "Other")
        self.builtin = path.startswith(BUILTIN_DIR)

    def to_dict(self):
        return {"id": self.id, "title": self.title, "platform": self.platform, "group": self.group,
                "source": self.source, "how": self.how, "needs": self.needs, "status": self.status,
                "expected": self.expected, "bios": self.bios, "versions": self.versions,
                "notes": self.notes, "builtin": self.builtin,
                "file": os.path.basename(self.path)}


class API:
    """What a Python module's register(api) receives."""

    def __init__(self):
        from . import codecs, containers, detect
        from .blob import BytesBlob
        self.containers = containers
        self.detect = detect
        self.codecs = codecs
        self.Unpacker = containers.Unpacker
        self.register_unpacker = containers.register
        self.BytesBlob = BytesBlob


_loaded_hooks = set()


def load_collections(extra_dirs=None, log=print) -> List[Collection]:
    out: Dict[str, Collection] = {}
    dirs = [BUILTIN_DIR, user_dir()] + list(extra_dirs or [])
    api = None
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            try:
                if fn.endswith(".json"):
                    with open(p, encoding="utf-8") as f:
                        c = Collection(json.load(f), p)
                    out[c.id] = c
                elif fn.endswith(".py") and not fn.startswith("_"):
                    spec = importlib.util.spec_from_file_location("romx_coll_" + fn[:-3], p)
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    meta = getattr(mod, "MODULE", None)
                    if meta:
                        c = Collection(meta, p)
                        out[c.id] = c
                    if hasattr(mod, "register") and p not in _loaded_hooks:
                        api = api or API()
                        mod.register(api)
                        _loaded_hooks.add(p)
            except Exception as e:
                log("Could not load collection %s: %s" % (fn, e))
    return sorted(out.values(), key=lambda c: (c.group, c.title.lower()))


def known_tables(colls: List[Collection]):
    return {c.id: c.known for c in colls if c.known}


# ------------------------------------------------------------ coverage ---
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = s.replace("’", "'").replace("‘", "'")
    s = re.sub(r"\.(nes|fds|qd|sfc|smc|z64|n64|gb|gbc|gba|mb|md|bin|gg|sms|ngc|ngp|col|int|a26|min)$",
               "", s.strip(), flags=re.I)
    s = re.sub(r"[^a-z0-9()\[\] ]+", " ", s.lower())
    return " ".join(s.split())


def _title(s: str) -> str:
    return norm(s.split(" (")[0])


def version_for(coll: Collection, rels: List[dict]):
    """The collection version matching one of the scanned releases, if any."""
    import fnmatch
    for r in rels or []:
        for v in coll.versions:
            ids = v.get("ids", [])
            if r.get("id") and any(fnmatch.fnmatchcase(r["id"], pat) for pat in ids):
                if v.get("rev") is None or v.get("rev") == r.get("rev"):
                    return v, r
    return None, None


def coverage(coll: Collection, found_rows: List[dict], rels: Optional[List[dict]] = None) -> dict:
    version, rel = version_for(coll, rels)
    if version is not None and any(any(ch in p for ch in "*?[") for p in version.get("ids", [])):
        # A pattern such as SLES-* fits many discs: trust it only when the
        # input is this collection by name or by most of its titles.
        if not coverage(coll, found_rows, None).get("claim"):
            version, rel = None, None
    expected = version.get("expected", coll.expected) if version else coll.expected
    bios = version.get("bios", coll.bios) if version else coll.bios
    names = [(norm(r["name"]), r) for r in found_rows]
    names += [(norm(n), r) for r in found_rows for n in r.get("aka") or []]
    items = []
    for kind, lst in (("rom", expected), ("bios", bios)):
        for exp in lst:
            e = norm(exp)
            pool = [(n, r) for n, r in names if (r["status"] == "bios") == (kind == "bios")] or names
            hit = next((r for n, r in pool if n == e), None)
            exact = hit is not None
            if hit is None:
                t = _title(exp)
                hit = next((r for n, r in pool if t and _title(n) == t), None)
            if hit is None and t:
                # A series subtitle in the full name: "Baseball Stars Color - Pocket Sports Series"
                hit = next((r for n, r in pool if norm(r["name"].split(" (")[0].split(" - ")[0]) == t), None)
            items.append({"name": exp, "kind": kind, "found": hit is not None, "exact": exact,
                          "match": hit["name"] if hit else None,
                          "status": hit["status"] if hit else None})
    sources = " ".join(" ".join(r.get("sources", [])) for r in found_rows).lower()
    # Listed only when this module is about the input: its name is in the path,
    # a release of it was detected, or most of its titles turned up. A few
    # shared titles (Space Fury is in two collections) aren't enough.
    got = sum(1 for i in items if i["found"])
    claim = "release" if version is not None else "name" if any(m in sources for m in coll.match) else \
        "titles" if (got >= 3 and got * 2 >= len(items)) else None
    touched = claim is not None
    if not rel and touched:          # a release of this collection we have no version entry for
        rel = next((r for r in rels or [] if any(m in (r.get("input") or "").lower() for m in coll.match)), None)
    out = {"id": coll.id, "items": items, "found": sum(1 for i in items if i["found"]),
           "total": len(items), "active": touched, "claim": claim}
    if rel:
        from .releases import label
        out["release"] = label(rel)
        out["version"] = version.get("label") if version else None
        out["tested"] = bool(version and version.get("tested"))
        if coll.versions and not version:
            out["note"] = "This release (%s) isn't described in the collection yet; the list shown is the default." % label(rel)
        elif version and not version.get("tested"):
            out["note"] = "This version's list hasn't been checked against a real disc yet."
    return out
