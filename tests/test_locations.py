"""Going straight to where a tested game's ROMs are, and noting where others are."""
import io
import json
import os
import random
import sys
import tempfile
import unittest
import zipfile
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import crypto, locations, summary  # noqa: E402
from romextractor.db import Entry, HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402


def noise(n, seed):
    return random.Random(seed).getrandbits(n * 8).to_bytes(n, "big")


ROM, OTHER = noise(0x8000, 1), noise(0x8000, 2)


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in files:
            z.writestr(n, d)
    return buf.getvalue()


def database():
    db = HashDB()
    db.add([Entry(zlib.crc32(d), len(d), None, None, n, n + ".a78", "7800", False, "No-Intro: x")
            for d, n in ((ROM, "One"), (OTHER, "Two"))])
    return db


class Known(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name

    def scan(self, files, name="Game (USA).zip", known=None, **opts):
        p = os.path.join(self.dir, name)
        with open(p, "wb") as f:
            f.write(zipped(files))
        self.lines = []
        with mock.patch.object(locations, "load", return_value=known or {}):
            sc = Scanner(database(), crypto.Keyring(), dict({"deep": True}, **opts), log=self.lines.append)
        self.opened = []
        orig = sc._process
        sc._process = lambda b, d: (self.opened.append(b.name), orig(b, d))
        sc.scan_paths([p])
        return sc, sorted(f.display_name() for f in sc.found.values())

    def learn(self, files):
        sc, _ = self.scan(files)
        report = sc.write(os.path.join(self.dir, "out"), True)
        log = summary.text(report, {"deep": True}, "test", 0)
        self.assertIn("      = One", log)
        f = os.path.join(self.dir, "locations.json")
        with open(f, "w") as h:
            json.dump({"games": locations.parse(log)}, h)
        return locations.load(f)

    files = [("menu.bin", noise(0x9000, 3)), ("data/pack.zip", zipped([("a.bin", ROM), ("b.bin", noise(0x7000, 4))])),
             ("z.bin", noise(0x9000, 5))]

    def test_only_the_known_files_are_opened(self):
        known = self.learn(self.files)
        self.assertEqual([list(g["files"]) for g in known.values()], [[("data/pack.zip", "a.bin")]])
        for deep in (True, False):          # and under any file name
            sc, got = self.scan(self.files, "renamed.zip", known, deep=deep)
            self.assertEqual((got, self.opened[1:]), (["One"], ["data/pack.zip", "a.bin"]))
            self.assertEqual((len(sc.straight), sc.locations), (1, []))

    def test_a_different_copy_is_searched_in_full(self):
        known = self.learn(self.files)
        # The same names and sizes, but another ROM in the known place, and one somewhere new.
        changed = [("menu.bin", noise(0x9000, 3)), ("data/pack.zip", zipped([("a.bin", OTHER), ("b.bin", noise(0x7000, 4))])),
                   ("z.bin", noise(0x9000, 5))]
        key = list(known)[0]
        with mock.patch.object(locations, "listing_id", return_value=key):
            for files, want in ((changed, ["Two"]), (changed[:1] + [("z.bin", OTHER)], ["Two"])):
                sc, got = self.scan(files, known=known)
                self.assertEqual((got, sc.straight, len(sc.locations)), (want, [], 1))
                self.assertTrue(any("differs from the tested one" in x for x in self.lines))
                self.assertIn("z.bin", self.opened)

    def test_switched_off(self):
        known = self.learn(self.files)
        with mock.patch.object(locations, "load", side_effect=AssertionError):
            Scanner(database(), crypto.Keyring(), {"known_locations": False}, log=lambda m: None)
        self.assertEqual(len(known), 1)

    def test_shipped_list(self):
        with open(locations.FILE, encoding="utf-8") as f:
            games = json.load(f)["games"]
        self.assertEqual(len(locations.load()), len(games))
        self.assertGreater(len(games), 0)


if __name__ == "__main__":
    unittest.main()
