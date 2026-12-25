"""Where the ROMs are in games that have been scanned in full before.

A full scan notes which files inside a game held ROMs. locations.json has those
notes for games tested on a real copy, so a later scan of the same game opens
only those files. A game is recognised by the list of files in it, not by its
file name, region or image format. Each file is compared with the size and CRC
noted for it; when one is missing or different the whole game is searched.

The notes hold names, sizes and checksums only, never game data. "RomExtract
Log.txt" lists them for each scan, and tools/add_locations.py adds them here.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import zlib
from typing import Dict, List

from .blob import FileBlob, SliceBlob

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locations.json")
SEP = " › "


def load(path: str = FILE) -> Dict[str, dict]:
    """{listing ID: {"game", "files": {path inside the game: (size, crc)}}}"""
    try:
        with open(path, encoding="utf-8") as f:
            games = json.load(f)["games"]
        return {k: {"game": g["game"], "files": {tuple(x["path"]): (x["size"], int(x["crc"], 16)) for x in g["files"]}}
                for k, g in games.items() if g["files"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def listing_id(reader: str, children) -> str:
    """The same for every copy of a game, whatever its image format."""
    h = hashlib.sha1(reader.encode())
    for c in children:
        # Other kinds of piece are unpacked to learn their size.
        size = c.size if isinstance(c, (SliceBlob, FileBlob)) else -1
        h.update(("\n%s\t%d" % (c.name, size)).encode("utf-8", "surrogatepass"))
    return h.hexdigest()


def checksum(blob) -> int:
    crc, pos = 0, 0
    while pos < blob.size:
        buf = blob.read(pos, min(8 << 20, blob.size - pos))
        if not buf:
            break
        crc = zlib.crc32(buf, crc)
        pos += len(buf)
    return crc & 0xFFFFFFFF


class Record:
    """What a full scan finds in one game."""

    def __init__(self, listing: str, base: int):
        self.listing, self.base = listing, base
        self.files: Dict[tuple, dict] = {}
        self.outside = set()            # found in the image around the game's files

    def add(self, stack, sha1: str):
        rel = tuple(b.name for b in stack[self.base:])
        if not rel:
            self.outside.add(sha1)
            return
        f = self.files.get(rel)
        if f is None:
            f = self.files[rel] = {"size": stack[-1].size, "crc": checksum(stack[-1]), "roms": set()}
        f["roms"].add(sha1)

    def result(self, game: str) -> dict:
        # A search of raw bytes also finds what is stored plainly in the files below it.
        def below(rel):
            return set().union(*(f["roms"] for r, f in self.files.items() if len(r) > len(rel) and r[:len(rel)] == rel))
        files = {r: f for r, f in self.files.items() if not f["roms"] <= below(r)}
        every = set().union(*(f["roms"] for f in files.values()))
        return {"listing": self.listing, "game": game, "complete": self.outside <= every,
                "files": [{"path": list(r), "size": f["size"], "crc": "%08X" % f["crc"], "roms": sorted(f["roms"])}
                          for r, f in sorted(files.items())]}


class Trail:
    """The known files of the game being scanned."""

    def __init__(self, known: dict, base: int):
        self.files, self.base = known["files"], base
        self.on_the_way = {r[:i] for r in self.files for i in range(1, len(r) + 1)}
        self.seen = set()

    def rel(self, stack) -> tuple:
        return tuple(b.name for b in stack[self.base:])

    def check(self, rel: tuple, blob):
        if rel in self.files and rel not in self.seen and (blob.size, checksum(blob)) == self.files[rel]:
            self.seen.add(rel)

    def embedded(self, rel: tuple) -> bool:
        """Is a known file a compressed stream hidden in this one's bytes?"""
        n = len(rel)
        return any(len(r) > n and r[:n] == rel and r[n].startswith(("Yaz0@", "zlib@")) for r in self.files)

    def complete(self) -> bool:
        return len(self.seen) == len(self.files)


# ---------------------------------------------------------------- the log ---
def lines(found: List[dict], names: Dict[str, str], deep: bool) -> List[str]:
    out = []
    for g in found:
        out.append("  Game: %s" % g["game"])
        out.append("  Listing: %s (%s scan%s)" % (g["listing"], "deep" if deep else "normal",
                                                  "" if g["complete"] else ", some ROMs are outside its files"))
        for f in g["files"]:
            out.append("    %s %d %s" % (f["crc"], f["size"], SEP.join(f["path"])))
            out += ["      = %s" % n for n in sorted(names[s] for s in f["roms"] if s in names)]
    return out


def parse(text: str) -> Dict[str, dict]:
    """The games in a "RomExtract Log.txt" that can be added to locations.json."""
    games, game, cur = {}, "", None
    for line in text.splitlines():
        m = re.fullmatch(r"  Game: (.+)", line)
        if m:
            game, cur = m.group(1), None
        m = re.fullmatch(r"  Listing: ([0-9a-f]{40}) \((deep|normal) scan(, .*)?\)", line)
        if m:
            cur = None if m.group(3) else games.setdefault(m.group(1), {"game": game, "scan": m.group(2), "files": []})
        m = re.fullmatch(r"    ([0-9A-F]{8}) (\d+) (.+)", line)
        if m and cur is not None:
            f = {"path": m.group(3).split(SEP), "size": int(m.group(2)), "crc": m.group(1)}
            if f not in cur["files"]:
                cur["files"].append(f)
        if line and not line.startswith(" "):
            cur = None
    return games
