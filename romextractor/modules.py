"""Collection modules: drop-in descriptions of a compilation (what it ships,
where the ROMs live, what the user needs) plus optional Python hooks that add
decoders. The generic scanner does the extraction; modules add knowledge.

A module is either
  * ``<id>.json`` – metadata only (most collections), or
  * ``<id>.py``   – defines ``MODULE = {...}`` and optionally ``register(api)``.

Modules load from the built-in ``collections`` folder and from the user
folder (``~/Library/Application Support/ROM Extractor/collections`` on macOS),
so new games can be added without touching the code.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import unicodedata
from typing import Dict, List

BUILTIN_DIR = os.path.join(os.path.dirname(__file__), "collections")


def user_dir():
    home = os.path.expanduser("~")
    if os.path.isdir(os.path.join(home, "Library")):
        return os.path.join(home, "Library/Application Support/ROM Extractor/collections")
    return os.path.join(home, ".config/rom-extractor/collections")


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
        self.known = d.get("known", [])
        self.hints = d.get("hints", {})
        self.notes = d.get("notes", "")
        self.group = d.get("group", "Other")
        self.builtin = path.startswith(BUILTIN_DIR)

    def to_dict(self):
        return {"id": self.id, "title": self.title, "platform": self.platform, "group": self.group,
                "source": self.source, "how": self.how, "needs": self.needs, "status": self.status,
                "expected": self.expected, "notes": self.notes, "builtin": self.builtin,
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


def coverage(coll: Collection, found_rows: List[dict]) -> dict:
    names = [(norm(r["name"]), r) for r in found_rows]
    items = []
    for exp in coll.expected:
        e = norm(exp)
        hit = next((r for n, r in names if n == e), None)
        exact = hit is not None
        if hit is None:
            t = _title(exp)
            hit = next((r for n, r in names if t and _title(n) == t), None)
        items.append({"name": exp, "found": hit is not None, "exact": exact,
                      "match": hit["name"] if hit else None,
                      "status": hit["status"] if hit else None})
    sources = " ".join(" ".join(r.get("sources", [])) for r in found_rows).lower()
    touched = any(i["exact"] for i in items) or any(m in sources for m in coll.match)
    return {"id": coll.id, "items": items, "found": sum(1 for i in items if i["found"]),
            "total": len(items), "active": touched}
