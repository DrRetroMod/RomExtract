import hashlib
import os
import random
import struct
import tempfile
import unittest
import zlib

from romextractor import db as database, gba_multi
from romextractor.crypto import Keyring
from romextractor.modules import Collection
from romextractor.scanner import Scanner

MB = 1 << 20
# What follows the logo's first 16 bytes doesn't matter to the reader.
STARTUP = b"\x12\x00\xa0\xe3\x00\xf0\x29\xe1"


def header(title, code, entry=gba_multi.NORMAL_ENTRY):
    h = bytearray(0xC0)
    h[:4] = entry
    h[4:20] = gba_multi.LOGO
    h[0xA0:0xAC] = title.ljust(12, b"\0")
    h[0xAC:0xB2] = code + b"78"
    h[0xB2] = 0x96
    h[0xBD] = (-(sum(h[0xA0:0xBD]) + 0x19)) & 0xFF
    return bytes(h)


def game(title, code, base, seed):
    """1 MB: code with constants that are its own addresses, a table, then graphics that hold none."""
    out = bytearray(header(title, code) + STARTUP)
    out += bytes(0x400 - len(out))
    r = random.Random(seed)
    for _ in range(120):                                # 8 loads, a return, then the 8 constants they load
        at = len(out)
        for k in range(8):
            pc = (at + k * 2 + 4) & ~3
            out += struct.pack("<H", 0x4800 | (at + 20 + k * 4 - pc) // 4)
        out += b"\x70\x47\xc0\x46"
        for k in range(8):
            out += struct.pack("<I", 0x08000000 + base + 0x20000 + 4 * r.randrange(0x100, 0x3000))
    out += bytes(0x20000 - len(out))
    for _ in range(2048):
        out += struct.pack("<I", 0x08000000 + base + 0x20000 + 4 * r.randrange(0x100, 0x3000))
    out += bytes(r.randrange(0x10, 0x18) for _ in range(MB - len(out)))
    return bytes(out)


class GbaMulti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.one = game(b"FIRST GAME", b"AAAE", 0, 1)
        cls.two = game(b"SECOND GAME", b"BBBE", 0, 2)
        cls.first = header(b"TWO PACK", b"CCCE", b"\x00\x00\x02\xea") + cls.one[0xC0:]
        cls.second = game(b"SECOND GAME", b"BBBE", MB, 2)
        cls.cart = cls.first + cls.second

    def test_split(self):
        self.assertEqual([(g.base, g.size, g.title, g.code) for g in gba_multi.split(self.cart)],
                         [(0, MB, "TWO PACK", "CCCE"), (MB, MB, "SECOND GAME", "BBBE")])

    def test_one_game_with_a_link_program_is_not_split(self):
        # Its header is complete, but it runs from RAM: no addresses of its own place in the cart.
        self.assertEqual(gba_multi.split(self.one + self.two), [])
        self.assertEqual(gba_multi.split(self.one), [])

    def test_addresses_are_moved_back_exactly(self):
        moved, n, hooked = gba_multi.relocate(self.second, MB)
        self.assertEqual(moved, self.two)
        self.assertEqual((n, hooked), (120 * 8 + 2048, 0))

    def test_save_hook_is_taken_out(self):
        # bl to 0x20 bytes before the header, where the two replaced instructions are the first ones
        was, at = bytes.fromhex("0004030c"), 0x300
        jump = (-0x20 - at - 4) & 0x7FFFFF
        call = struct.pack("<HH", 0xF000 | jump >> 12, 0xF800 | (jump >> 1) & 0x7FF)
        before = bytes(0xE0) + was + bytes.fromhex("0348c318704700000000000000000000000000000000000000000000")
        self.assertEqual(len(before), 0x100)
        cart_game = self.second[:at] + call + self.second[at + 4:]
        moved, _, hooked = gba_multi.relocate(cart_game, MB, before)
        self.assertEqual(hooked, 1)
        self.assertEqual(moved, self.two[:at] + was + self.two[at + 4:])
        self.assertEqual(gba_multi.relocate(self.second, MB, before)[2], 0)

    def test_code_that_looks_like_an_address_is_left_alone(self):
        # add r0, #3 / lsr r0, r2 is 0x08103003: odd, and here a function starts at 0x3002
        data = bytearray(self.second)
        data[0x3002:0x3004] = b"\x10\xb5"
        at = 0x43C                                      # inside code, not loaded as a constant
        data[at - 4:at + 8] = bytes.fromhex("c8001008" "03301008" "80006a46")
        self.assertFalse(at in gba_multi.addresses(bytes(data), MB))

    def test_sample_list(self):
        # (address, size) records: every address plus its size is the next one, so odd ones count too
        data, at, a = bytearray(self.second), 0x40000, 0x08000000 + MB + 0x50001
        rows = [0x1303, 0x977, 0x2011, 0x1555]
        for size in rows:
            struct.pack_into("<II", data, at, a, size)
            at, a = at + 8, a + size
        struct.pack_into("<I", data, at, a)
        moved, _, _ = gba_multi.relocate(bytes(data), MB)
        self.assertEqual(struct.unpack_from("<I", moved, 0x40000)[0], 0x08050001)
        self.assertEqual(struct.unpack_from("<I", moved, at)[0], a - MB)

    def test_filled_to_a_cartridge_size(self):
        moved, _, _ = gba_multi.relocate(self.second + bytes(0x1000), MB)
        self.assertEqual((len(moved), moved[-1]), (2 * MB, 0xFF))

    def test_first_game_starts_itself(self):
        fixed = gba_multi.first_game(self.first)
        self.assertEqual(fixed[:4], gba_multi.NORMAL_ENTRY)
        self.assertEqual(fixed[4:], self.first[4:])
        self.assertIsNone(gba_multi.first_game(bytes(0x1000)))

    def scan(self, module=None, **options):
        db = database.HashDB()
        db.add([database.Entry(zlib.crc32(d) & 0xFFFFFFFF, len(d), hashlib.md5(d).digest(), hashlib.sha1(d).digest(),
                               n, n + ".gba", "gba", source="No-Intro: test") for d, n in
                ((self.one, "First Game (USA)"), (self.two, "Second Game (USA)"))])
        m = Collection(dict({"id": "t", "title": "Test Pack"}, **(module or {})), "t.json")
        sc = Scanner(db, Keyring(), options, log=lambda m: None, modules=[m])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Two Pack.gba")
            with open(p, "wb") as f:
                f.write(self.cart)
            sc.scan_paths([p])
        return {hashlib.sha1(x.data).hexdigest(): x for x in sc.found.values()}

    MODULE = {"cart_games": {"CCCE": [{"name": "First Game"}, {"name": "Second Game", "move": True}]}}

    def test_scan_restores_known_games(self):
        diff = [[i, self.one[i]] for i in range(0xC0) if self.one[i] != self.first[i]]
        found = self.scan(dict(self.MODULE, repairs=[{"crc": "%08X" % zlib.crc32(self.first), "patch": diff}]))
        for want, as_found in ((self.one, self.first), (self.two, self.second)):
            f = found[hashlib.sha1(want).hexdigest()]
            self.assertEqual(f.status, "verified")
            self.assertEqual(f.originals[0]["sha1"], hashlib.sha1(as_found).hexdigest())

    def test_scan_keeps_unconfirmed_games_as_found(self):
        found = self.scan()
        second = found[hashlib.sha1(self.second).hexdigest()]
        self.assertEqual((second.status, second.changes), ("unverified", []))
        self.assertIn("won't run on its own", second.limitations[0])

    def test_nothing_is_changed_when_switched_off(self):
        found = self.scan(self.MODULE, fix_edits=False)
        for d in (self.first, self.second):
            self.assertEqual(found[hashlib.sha1(d).hexdigest()].status, "unverified")
        self.assertNotIn(hashlib.sha1(self.two).hexdigest(), found)


if __name__ == "__main__":
    unittest.main()
