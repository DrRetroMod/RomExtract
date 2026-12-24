import hashlib
import os
import random
import struct
import tempfile
import unittest
import zlib

from romextractor import db as database, md_multi
from romextractor.crypto import Keyring
from romextractor.modules import Collection
from romextractor.scanner import Scanner

HALF = 0x80000


def program(base, seed, gap=0):
    """What follows the vectors and header: code that calls itself, a table, padding, then data."""
    r, out = random.Random(seed), bytearray()
    at = lambda: base + 0x1000 + 2 * r.randrange(0x100, 0x1000)
    for _ in range(100):
        out += struct.pack(">HI", 0x4EB9, at())                                  # jsr
        out += struct.pack(">HI", 0x41F9, at())                                  # lea
        out += b"\x21\x42\x00" + bytes([(base >> 16) + 1]) + b"\x4e\x71"         # move.l d2,n(a0): not an address
        out += b"\x4e\x75"
    out += bytes(0x1000 - len(out))
    for _ in range(64):
        out += struct.pack(">I", at())
    out += struct.pack(">HHHI", 0x0204, 0, 0, 0)
    dma = (base + 0x3000) // 2
    out += bytes([0x95, dma & 0xFF, 0x96, dma >> 8 & 0xFF, 0x97, dma >> 16, 0x4E, 0x75])
    out += bytes([0x13, 0xFC, 0, base + 0x18000 >> 16, 0, 0xA0, 0x1C, 0])        # sound bank
    out += b"\x44" * (0x4000 - len(out))
    return bytes(out)


def headed(base, seed, size=HALF):
    v = [base + 0x200] * 64
    v[0], v[1] = 0xFFFF00, base + 0x400
    head = b"SEGA MEGA DRIVE (C)TEST".ljust(0xA0) + struct.pack(">II", 0, size - 1)
    out = struct.pack(">64I", *v) + head.ljust(0x100) + program(base, seed)
    return out + b"\x55" * (size - len(out))


def record(stack, start, hint, vint):
    return b"\x4f\xf9" + struct.pack(">I", stack) + b"".join(b"\x4e\xf9" + struct.pack(">I", x) for x in (start, hint, vint))


class MdMulti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.menu = 3 * HALF
        first = bytearray(headed(0, 1))
        first[4:8] = struct.pack(">I", cls.menu + 0x100)                    # the cart starts in its menu
        # The second lost its first 512 bytes: code, padding up to a round address, data.
        cls.code = program(HALF, 2)
        bare = cls.code + b"\xff" * 0x1000 + b"\x66" * (HALF - 0x5000)
        recs = record(0xFFFF00, 0x400, 0x200, 0x200) + record(0xFFFE00, HALF, 0x200, HALF + 0x40) \
            + record(0xFFFF00, 2 * HALF + 0x400, 2 * HALF + 0x200, 2 * HALF + 0x200)
        cls.cart = bytes(first) + bare + headed(2 * HALF, 3) + b"\x4e\x71" * 0x100 + recs + bytes(0x10000)

    def test_split(self):
        self.assertEqual([(g.base, g.size, g.headed) for g in md_multi.split(self.cart)],
                         [(0, HALF, False), (HALF, HALF, False), (2 * HALF, HALF, True)])

    def test_one_game_is_not_split(self):
        self.assertEqual(md_multi.split(headed(0, 1, 2 * HALF)), [])

    def test_first_game_gets_its_vectors(self):
        new, moved, chips, vectors = md_multi.rebuild(self.cart, md_multi.split(self.cart)[0])
        self.assertEqual(struct.unpack(">2I", new[:8]), (0xFFFF00, 0x400))
        self.assertTrue(new[0x100:] == self.cart[0x100:HALF])
        self.assertEqual((moved, chips, vectors), (0, 0, True))

    def test_game_with_a_header_is_moved_back_exactly(self):
        new, moved, chips, vectors = md_multi.rebuild(self.cart, md_multi.split(self.cart)[2])
        want = bytearray(headed(0, 3))
        for o in range(0x200 + 14, 0x200 + 2000, 20):                       # an operand, so it stays
            want[o:o + 2] = self.cart[2 * HALF + o:2 * HALF + o + 2]
        self.assertFalse([hex(o) for o in range(HALF) if new[o] != want[o]][:8])
        self.assertEqual((moved, chips, vectors), (63 + 264, 2, False))

    def test_game_without_a_header_gets_room_for_one(self):
        g = md_multi.split(self.cart)[1]
        new, _, chips, vectors = md_multi.rebuild(self.cart, g, title="Test")
        self.assertEqual((len(new), chips, vectors), (HALF, 2, True))
        self.assertEqual(struct.unpack_from(">2I", new), (0xFFFE00, 0x200))
        self.assertEqual(struct.unpack_from(">I", new, 0x78)[0], 0x240)
        self.assertEqual(new[0x100:0x110], b"SEGA MEGA DRIVE ")
        was, now = struct.unpack_from(">I", self.code, 2)[0], struct.unpack_from(">I", new, 0x202)[0]
        self.assertEqual(now, was - HALF + 0x200)                           # code moved up by the header
        self.assertTrue(new[0x5000:] == self.cart[HALF + 0x5000:2 * HALF])  # aligned data did not

    def test_corrections_and_return_marks(self):
        base = 2 * HALF
        data = bytearray(self.cart[base:base + HALF])
        at = lambda n: base + 0x9000 + n * 16
        words = b"".join(struct.pack(">I", at(n)) for n in range(6))
        data[0x8000:0x8000 + len(words) + 4] = words + struct.pack(">I", at(2) | 0xFF000000)
        found = md_multi.addresses(bytes(data), base)
        self.assertIn(0x8018, found)
        self.assertNotIn(0x8004, md_multi.addresses(bytes(data), base, skip=[0x8004]))
        data[0x20000:0x20004] = struct.pack(">I", at(9))
        self.assertNotIn(0x20000, md_multi.addresses(bytes(data), base))
        self.assertIn(0x20000, md_multi.addresses(bytes(data), base, add=[0x20000]))

    def scan(self, module=None, **options):
        m = Collection(dict({"id": "t", "title": "Test"}, **(module or {})), "t.json")
        crc = zlib.crc32(self.cart) & 0xFFFFFFFF
        db = database.HashDB()
        db.add([database.Entry(crc, len(self.cart), hashlib.md5(self.cart).digest(), hashlib.sha1(self.cart).digest(),
                               "Three Pack (Europe)", "Three Pack (Europe).md", "md", source="No-Intro: test")])
        sc = Scanner(db, Keyring(), options, log=lambda m: None, modules=[m])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Three Pack.md")
            with open(p, "wb") as f:
                f.write(self.cart)
            sc.scan_paths([p])
        return list(sc.found.values())

    def module(self):
        return {"cart_games": {"%08X" % (zlib.crc32(self.cart) & 0xFFFFFFFF):
                               [{"name": "One"}, {"name": "Two", "move": True}, {"name": "Three", "move": True}]}}

    def test_scan(self):
        found = self.scan(self.module(), unverified=True)
        self.assertEqual(sorted((x.title or x.display_name(), x.status, len(x.data)) for x in found if x.status != "verified"),
                         [("One", "unverified", HALF), ("Three", "unverified", HALF), ("Two", "unverified", HALF)])
        three = next(x for x in found if x.title == "Three")
        self.assertTrue(any("moved back" in c for c in three.changes))
        self.assertEqual(three.originals[0]["sha1"], hashlib.sha1(self.cart[2 * HALF:3 * HALF]).hexdigest())

    def test_scan_unknown_cart_or_fix_off_keeps_games_as_found(self):
        for found in (self.scan(unverified=True), self.scan(self.module(), unverified=True, fix_edits=False)):
            data = [x.data for x in found]
            self.assertIn(self.cart[HALF:2 * HALF], data)
            self.assertIn(self.cart[2 * HALF:3 * HALF], data)

    def test_a_text_file_with_the_same_extension_is_skipped(self):
        from romextractor import modules
        sc = Scanner(database.HashDB(), Keyring(), {}, log=lambda m: None,
                     modules=[modules.Collection({"id": "t", "match": ["test collection"]}, "t")])
        with tempfile.TemporaryDirectory() as d0:
            d = os.path.join(d0, "Test Collection")
            os.makedirs(d)
            for name, data in (("README.md", b"# Notes\n" * 9000), ("Game.md", headed(0, 1))):
                with open(os.path.join(d, name), "wb") as f:
                    f.write(data)
            sc.scan_paths([d])
        self.assertEqual([len(x.data) for x in sc.found.values()], [HALF])


if __name__ == "__main__":
    unittest.main()
