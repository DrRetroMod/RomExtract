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

import functools
import importlib.util
import json
import os
import re
import unicodedata
from typing import Dict, List, Optional

from .bios import is_match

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
        # Regional / revision versions: [{label, ids: ["GAFP*"], rev?, expected, bios, tested, notes,
        #   found: "5/6" (what the last test gave), result: "partial" if not everything came out}]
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
        # Games that come out but can't match the original dump: {expected name: why}
        self.inexact = d.get("inexact", {})
        self.group = d.get("group", "Other")
        self.builtin = path.startswith(BUILTIN_DIR)

    def to_dict(self):
        return {"id": self.id, "title": self.title, "platform": self.platform, "group": self.group,
                "source": self.source, "how": self.how, "needs": self.needs, "status": self.status,
                "expected": self.expected, "bios": self.bios, "versions": self.versions,
                "notes": self.notes, "inexact": self.inexact, "builtin": self.builtin,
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
@functools.lru_cache(maxsize=1 << 16)       # the same names are compared with every collection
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
    return next(_versions(coll, rels), (None, None))


def _versions(coll: Collection, rels: List[dict]):
    import fnmatch
    for r in rels or []:
        for v in coll.versions:
            ids = v.get("ids", [])
            if r.get("id") and any(fnmatch.fnmatchcase(r["id"], pat) for pat in ids):
                if v.get("rev") is None or v.get("rev") == r.get("rev"):
                    yield v, r
                    break


def outer(source: str) -> str:
    """The scanned file a source names, without the path inside it."""
    return source.split(" › ")[0]


def parents(colls: List[Collection], rows: List[dict], rels: Optional[List[dict]] = None) -> Dict[str, set]:
    """Which collection each scanned file belongs to: {collection id: files}.
    By the release read from the disc, then by name (the most specific one, so
    Sonic Mega Collection Plus isn't also Sonic Mega Collection), then by what
    is inside."""
    import fnmatch
    out: Dict[str, set] = {c.id: set() for c in colls}
    listed = [c for c in colls if c.expected or c.versions]
    inside: Dict[str, List[dict]] = {}
    for r in rows:
        for s in r.get("sources") or []:
            got = inside.setdefault(outer(s), [])
            if not any(x is r for x in got):
                got.append(r)
    ids = {r.get("input"): r.get("id") for r in rels or [] if r.get("id")}
    left = {}
    for src, got in inside.items():
        # "SLES-*" only says PlayStation 2, so it doesn't identify a game.
        hits = [c for c in listed if any(not p.endswith("-*") and fnmatch.fnmatchcase(ids.get(src) or "", p)
                                         for v in c.versions for p in v.get("ids", []))]
        for text in (src, " ".join(s for r in got for s in r["sources"] if outer(s) == src)):
            if not hits:
                best = {c.id: max([len(m) for m in c.match if m in text.lower()] or [0]) for c in listed}
                top = max(best.values()) if best else 0
                hits = [c for c in listed if top and best[c.id] == top]
        if hits:
            if len(hits) > 1:           # two volumes with the same name
                n = {c.id: coverage(c, got)["found"] for c in hits}
                hits = [c for c in hits if n[c.id] == max(n.values())]
            for c in hits:
                out[c.id].add(src)
        else:
            # Loose files in one folder are one game; an image is a game of its own.
            loose = not any(outer(s) == src and s != src for r in got for s in r["sources"])
            left.setdefault(os.path.dirname(src) + "/" if loose else src, {})[src] = got
    for files in left.values():
        got = list({id(r): r for rs in files.values() for r in rs}.values())
        n = {c.id: (v["found"], v["found"] / v["total"]) for c in listed for v in [coverage(c, got)]
             if v["found"] >= 3 and v["found"] * 2 >= max(v["total"], len(got))}
        for cid in [k for k in n if n[k] == max(n.values())]:
            out[cid].update(files)
    return out


def _scanned_game(row: dict) -> bool:
    """Is this a copy of the cartridge that was scanned, not something in it?
    0.0.8 and earlier saved one for games such as Pokemon Stadium."""
    if row.get("system") not in ("n64", "nds"):
        return False
    return any(s.count(" › ") <= 1 and norm(os.path.splitext(re.split(r" › |/", s)[-1])[0]) == norm(row["name"])
               for s in row.get("sources") or [])


def checklists(colls: List[Collection], rows: List[dict], rels: Optional[List[dict]] = None) -> List[dict]:
    """Every collection's checklist. Only ROMs that came out of the collection
    itself are ticked; the same game from another one is marked "elsewhere".
    "extra" is everything else that came out of it: ROMs the list doesn't name,
    such as builds No-Intro hasn't catalogued."""
    par, out = parents(colls, rows, rels), []
    for c in colls:
        if not (c.expected or c.versions):      # the BIOS list: from any game
            out.append(dict(coverage(c, rows), scanned=[], extra=[]))
            continue
        mine = par[c.id]
        own = [r for r in rows if any(outer(s) in mine for s in r.get("sources") or [])]
        rel = [r for r in rels or [] if r.get("input") in mine]
        used = set()
        cv = coverage(c, own, rel, used)
        cv.update(active=bool(mine), scanned=sorted(mine))
        cv["extra"] = sorted(({"name": r["name"], "status": r["status"], "matched": is_match(r), "system": r.get("system"),
                               "file": os.path.basename(r.get("path") or r.get("file") or "")}
                              for r in own if id(r) not in used and not _scanned_game(r)),
                             key=lambda x: (not x["matched"], x["name"].lower(), x["file"]))
        rest = {i["name"]: i for i in coverage(c, [r for r in rows if not any(r is o for o in own)])["items"] if i["found"]}
        for i in cv["items"]:
            if not i["found"] and i["name"] in rest:
                i["elsewhere"] = rest[i["name"]]["from"]
        out.append(cv)
    return out


def coverage(coll: Collection, found_rows: List[dict], rels: Optional[List[dict]] = None,
             used: Optional[set] = None) -> dict:
    """`used` collects the id() of each row that ticked something."""
    version, rel = version_for(coll, rels)
    if version is not None and any(any(ch in p for ch in "*?[") for p in version.get("ids", [])):
        # A pattern such as SLES-* fits many discs: trust it only when the
        # input is this collection by name or by most of its titles.
        if not coverage(coll, found_rows, None).get("claim"):
            version, rel = None, None
    expected = version.get("expected", coll.expected) if version else coll.expected
    bios = version.get("bios", coll.bios) if version else coll.bios
    labels = []
    if version is not None and not any(ch in p for p in version.get("ids", []) for ch in "*?["):
        # Several releases scanned, such as Pokemon Stadium 1 and 2: the list covers them all.
        for v, r in _versions(coll, rels):
            if not any(ch in p for p in v.get("ids", []) for ch in "*?["):
                expected = expected + [n for n in v.get("expected", coll.expected) if n not in expected]
                bios = bios + [n for n in v.get("bios", coll.bios) if n not in bios]
                if v.get("label") not in labels:
                    labels.append(v.get("label"))
    names = [(norm(r["name"]), r) for r in found_rows]
    names += [(norm(n), r) for r in found_rows for n in r.get("aka") or []]
    # "CV40-121514.exe [Ms. Space Fury]": a piece named by the module that cut it out
    names += [(norm(m.group(1)), r) for r in found_rows if r["status"] == "unverified"
              for m in [re.search(r" \[([^\[\]]+)\]$", r["name"])] if m]
    items = []
    for kind, lst in (("rom", expected), ("bios", bios)):
        for exp in lst:
            e = norm(exp)
            pool = [(n, r) for n, r in names if (r["status"] == "bios" or r.get("kind") == "bios") == (kind == "bios")] or names
            hit = next((r for n, r in pool if n == e), None)
            exact = hit is not None
            if hit is None:
                t = _title(exp)
                hit = next((r for n, r in pool if t and _title(n) == t), None)
            if hit is None and t:
                # A series subtitle in the full name: "Baseball Stars Color - Pocket Sports Series"
                hit = next((r for n, r in pool if norm(r["name"].split(" (")[0].split(" - ")[0]) == t), None)
            if hit is not None and used is not None:
                used.add(id(hit))
            items.append({"name": exp, "kind": kind, "found": hit is not None, "exact": exact,
                          "match": hit["name"] if hit else None,
                          "status": hit["status"] if hit else None,
                          "matched": bool(hit and is_match(hit)),
                          "from": outer((hit.get("sources") or [""])[0]) if hit else None})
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
        out["version"] = ", ".join(x for x in labels if x) or version.get("label") if version else None
        out["tested"] = bool(version and version.get("tested"))
        if coll.versions and not version:
            out["note"] = "This release (%s) isn't described in the collection yet; the list shown is the default." % label(rel)
        elif version and not version.get("tested"):
            out["note"] = "This version's list hasn't been checked against a real disc yet."
    return out
