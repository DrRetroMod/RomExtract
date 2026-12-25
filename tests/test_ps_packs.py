"""Packs from PlayStation, Saturn and PlayStation 2 collections. All data is made up here."""
import os
import random
import struct
import sys
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import containers, crypto, detect, modules, ps_packs  # noqa: E402
from romextractor.blob import BytesBlob  # noqa: E402
from romextractor.db import Entry, HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402


def noise(n, seed):
    return random.Random(seed).getrandbits(n * 8).to_bytes(n, "big")


SAMPLE = noise(300, 1) + bytes(5000) + noise(40, 2) * 30 + noise(100, 3) + b"\xff" * 70


def match(d, i, far, most):
    """The longest earlier copy at i: (length, distance)."""
    best = (0, 0)
    for dist in (1, 40):
        n = 0
        while dist <= min(i, far) and n < most and i + n < len(d) and d[i + n] == d[i + n - dist]:
            n += 1
        best = max(best, (n, dist))
    return best


def window(d, bits, scrambled):
    low, wrap, i, items = 16 - bits, (1 << bits) - 1, 0, []
    while i < len(d):
        n, dist = match(d, i, wrap, (1 << low) + 2)
        if n >= 3:
            pos = i - dist & wrap
            items.append((1, struct.pack(">H", n - 3 << 12 | pos if scrambled else pos << low | n - 3)))
            i += n
        else:
            items.append((0, bytes([d[i] ^ (i & 255 if scrambled else 0)])))
            i += 1
    out = b""
    for k in range(0, len(items), 8):
        g = items[k:k + 8]
        out += bytes([sum(f << 7 - j for j, (f, _) in enumerate(g))]) + b"".join(x for _, x in g)
    return out


def lzs2(d):
    return b"lzs2" + struct.pack("<I", len(d)) + window(d, 12, True)


def shr(d, bits):
    body = struct.pack("<IB", len(d), bits) + window(d, bits, False)
    return b"SHR\0" + struct.pack("<I", len(body)) + body


def msx(d):
    i, items = 0, []
    while i < len(d):
        n, dist = match(d, i, 1023, 34)
        if 2 <= n <= 5 and dist <= 16:
            items.append((1, bytes([0x80 | n - 2 << 4 | dist - 1])))
        elif n >= 3:
            items.append((1, bytes([n - 3 << 2 | dist >> 8, dist & 255])))
        elif len(items) % 5 == 4 and i + 8 <= len(d):
            n = min(len(d) - i, 0x46)
            items.append((1, bytes([0xB8 + n]) + d[i:i + n]))
        else:
            n = 1
            items.append((0, d[i:i + 1]))
        i += n
    items.append((1, b"\xff"))
    out = b""
    for k in range(0, len(items), 8):
        g = items[k:k + 8]
        out += bytes([sum(f << j for j, (f, _) in enumerate(g))]) + b"".join(x for _, x in g)
    return out


def opened(raw, name):
    c = containers.Context(crypto.Keyring(), log=lambda m: None)
    b = BytesBlob(raw, name)
    for u in containers.REGISTRY:
        if u.probe(b, c):
            return u.name, {f.name: f.data() for f in u.open(b, c)}, c.warnings
    return None, {}, c.warnings


def scan(raw, name, entries=()):
    db = HashDB()
    db.add([Entry(zlib.crc32(d), len(d), None, None, n, n, s, False, "No-Intro: x") for n, d, s in entries])
    sc = Scanner(db, crypto.Keyring(), {"unverified": True}, log=lambda m: None)
    sc._current = name
    sc.process(BytesBlob(raw, name), 0)
    return sorted((f.system, f.status, f.entry.name if f.entry else f.title, bytes(f.data)) for f in sc.found.values())


class Packings(unittest.TestCase):
    def test_round_trips(self):
        self.assertEqual(ps_packs.lzs2(lzs2(SAMPLE)), SAMPLE)
        for bits in (6, 8, 11, 13):
            self.assertEqual(ps_packs.shr(shr(SAMPLE, bits)), SAMPLE)

    def test_damaged(self):
        for fn, d in ((ps_packs.lzs2, lzs2(SAMPLE)), (ps_packs.shr, shr(SAMPLE, 11))):
            for bad in (d[:-40], d[:6], b"", b"\0" * 40):
                with self.assertRaises(ValueError):
                    fn(bad)

    def test_pakfile(self):
        files = [("a.sms", lzs2(SAMPLE), 1), ("b.bin", b"plain" * 9, 0), ("c.bmp", lzs2(SAMPLE), 1)]
        table, body, at = b"", b"", 1
        for n, d, packed in files:
            table += n.encode().ljust(48, b"\0") + struct.pack(">4I", packed, len(d), at, 1)
            body += d + bytes(-len(d) % 2048)
            at = 1 + len(body) // 2048
        raw = (b"PAKFILE\0" + struct.pack(">II", 3, 0) + table).ljust(2048, b"\0") + body
        self.assertEqual(opened(raw, "BIN.PAK"), ("pakfile", {"a.sms": SAMPLE, "b.bin": b"plain" * 9}, []))
        name, got, warnings = opened(raw[:8] + b"\0\0\xff\xff" + raw[12:], "BIN.PAK")
        self.assertEqual((got, len(warnings)), ({}, 1))

    def test_ccf_with_shr(self):
        a, b = shr(SAMPLE, 12), b"x" * 50
        at = 0x20 + 2 * 0x20
        raw = struct.pack("<II", 2, 0).ljust(24, b"\0") + \
            b"game_gg.shr".ljust(24, b"\0") + struct.pack("<II", at, len(a)) + \
            b"b.dat".ljust(24, b"\0") + struct.pack("<II", at + len(a), len(b)) + a + b
        raw = b"CCF\0" + struct.pack("<I", len(raw)) + raw
        self.assertEqual(opened(raw, "DATA.CCF")[:2], ("ccf-ps2", {"game_gg.shr": a, "b.dat": b}))
        self.assertEqual(opened(a, "game_gg.shr"), ("shr", {"game_gg.gg": SAMPLE}, []))
        self.assertEqual(opened(a, "game.shr"), ("shr", {"game.bin": SAMPLE}, []))

    def test_rpf_counts_padding_from_the_first_file(self):
        files = [("cover.gif", noise(1001, 5)), ("rom.bin", noise(4096, 6)), ("z.vis", noise(33, 7))]
        table = b"".join((struct.pack("<5I", len(d), 0, len(d), 0, 0) + n.encode().ljust(64, b"\0")) for n, d in files)
        body = b"".join((d + b"\xfd" * 4).ljust((len(d) + 4 + 63) // 64 * 64, b"\0") for _, d in files)
        size = 64 + len(table) + len(body)
        self.assertNotEqual((64 + len(table)) % 64, 0)
        self.assertEqual(opened(struct.pack("<II", size, 3).ljust(64, b"\0") + table + body, "A.RPF")[1], dict(files))


class Activision(unittest.TestCase):
    def test_cartridges_get_their_own_size_back(self):
        two, four, big, eight = noise(2048, 8), noise(4096, 9), noise(16384, 10), noise(8192, 11)
        self.assertEqual(ps_packs.cartridge(two * 8), [two])
        self.assertEqual(ps_packs.cartridge(four * 4), [four])
        self.assertEqual(ps_packs.cartridge(big)[0], big)
        roms = {"two": two * 8, "four": four * 4, "big": big, "hero": noise(8192, 12) + eight}
        table, body = b"", b""
        for n, d in roms.items():
            z = zlib.compress(bytes(140) + d)
            table += (n + ".crt").encode().ljust(32, b"\0") + struct.pack("<4I", 2, 12 + 48 * 4 + len(body), 140 + 16384, len(z))
            body += z
        got = scan(b"PKR1" + struct.pack("<II", 4, 4) + table + body, "MAINSCR.PKR",
                   [("Two", two, "a2600"), ("Four", four, "a2600"), ("Big", big, "a2600"), ("Hero", eight, "a2600")])
        self.assertEqual(got, [("a2600", "verified", n, d) for n, d in
                               (("Big", big), ("Four", four), ("Hero", eight), ("Two", two))])


class KonamiMsx(unittest.TestCase):
    game = b"AB\x10\x40" + noise(700, 13) + bytes(3000) + noise(40, 14) * 60 + b"ab" * 700 + noise(700, 15)
    game = game + bytes(0x4000 - len(game))

    def test_kept_as_unverified_with_its_name(self):
        packed = msx(self.game)
        self.assertEqual(ps_packs.konami_msx(packed), self.game)
        self.assertEqual(scan(packed, "KVALLEY.BIN"), [("msx", "unverified", "King's Valley", self.game)])
        self.assertEqual(scan(packed, "KVALLEY.BIN", [("King's Valley (Japan)", self.game, "msx")]),
                         [("msx", "verified", "King's Valley (Japan)", self.game)])

    def test_other_files_are_left_alone(self):
        packed = msx(self.game)
        for d in (packed[:-1], packed + b"\0", msx(b"XY" + self.game[2:]), msx(self.game[:0x1000]), b"\0AB" + noise(3000, 16)):
            self.assertIsNone(ps_packs.konami_msx(d))


class FalseFinds(unittest.TestCase):
    def test_a_pattern_is_not_a_snes_title(self):
        def rom(title):
            d = bytearray(noise(0x10000, 17))
            d[0x7FC0:0x7FE0] = title.ljust(21) + bytes([0x20, 0, 8, 0, 1, 0, 0]) + struct.pack("<HH", 0xEDCB, 0x1234)
            return [c.title for c in detect.detect_snes(BytesBlob(bytes(d), "x"), 9) if c.strong]
        self.assertEqual(rom(b"A GAME"), ["A GAME"])
        self.assertEqual(rom(b'"' * 21), [])

    def test_sega_header_after_sound_data(self):
        def strong(first):
            d = noise(0x1000, 18) + bytes([first]) + noise(0x7FEF, 19) + b"TMR SEGA" + bytes(7) + b"\x6f" + noise(0x20000, 20)
            return sum(c.strong for c in detect.detect_sms(BytesBlob(d, "menu.pak"), 9))
        self.assertEqual((strong(0xF3), strong(0x81)), (1, 0))


class Lists(unittest.TestCase):
    def test_versions_are_complete(self):
        colls = {c.id: c for c in modules.load_collections(log=lambda m: None)}
        for cid, sizes in (("konami-antiques-msx-ps1", [10, 10, 10, 30]), ("sega-ages-2500-ps2", [3, 7, 2, 13, 38])):
            self.assertEqual([len(v["expected"]) for v in colls[cid].versions], sizes)
        self.assertEqual(len(colls["activision-classics-ps1"].expected), 30)
        self.assertEqual(len(colls["activision-anthology-remix"].versions[-1]["expected"]), 50)

    def test_as_found_copy_of_a_repeated_game(self):
        two = noise(2048, 21)
        f = ps_packs.cartridge_blobs(two * 8, "rom.bin", BytesBlob(b"", "A.RPF"))[0]
        self.assertEqual((f.data(), f.stored[0]), (two, two * 8))


if __name__ == "__main__":
    unittest.main()
