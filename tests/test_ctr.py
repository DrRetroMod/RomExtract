"""Nintendo 3DS images, and finds that aren't ROMs. All data is made up here."""
import os
import random
import struct
import sys
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import containers, crypto, ctr, detect, marchive, modules, releases  # noqa: E402
from romextractor.blob import BytesBlob  # noqa: E402
from romextractor.db import Entry, HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402

NONE = 0xFFFFFFFF


def noise(n, seed):
    return random.Random(seed).getrandbits(n * 8).to_bytes(n, "big")


def pad(d, n):
    return d + bytes(-len(d) % n)


def compress(d):
    """Packs a program the way the 3DS does: from its end towards its start."""
    r, i, tokens = d[::-1], 0, []
    while i < len(r):
        best = (0, 0)
        for dist in range(3, min(i, 64) + 1):
            n = 0
            while n < 18 and i + n < len(r) and r[i + n] == r[i + n - dist]:
                n += 1
            best = max(best, (n, dist))
        if best[0] >= 3:
            tokens.append(struct.pack(">H", best[0] - 3 << 12 | best[1] - 3))
            i += best[0]
        else:
            tokens.append(r[i:i + 1])
            i += 1
    out = bytearray()
    for k in range(0, len(tokens), 8):
        group = tokens[k:k + 8]
        out.append(sum(0x80 >> j for j, t in enumerate(group) if len(t) == 2))
        out += b"".join(group)
    size = len(out) + 8
    return bytes(out[::-1]) + struct.pack("<II", 8 << 24 | size, len(d) - size)


def romfs(files):
    """files: {"dir/name": data}, one folder deep."""
    dirs, metas, data = bytearray(), bytearray(), bytearray()
    folders = [""] + sorted({p.split("/")[0] for p in files if "/" in p})
    at, spots = 0, []
    for f in folders:
        spots.append(at)
        at += len(pad(bytes(24) + f.encode("utf-16le"), 4))
    for i, f in enumerate(folders):
        mine = [p for p in files if (p.split("/")[0] if "/" in p else "") == f]
        first = len(metas) if mine else NONE
        for k, p in enumerate(mine):
            data = bytearray(pad(bytes(data), 16))
            n = p.split("/")[-1].encode("utf-16le")
            m = pad(bytes(32) + n, 4)
            follow = len(metas) + len(m) if k + 1 < len(mine) else NONE
            metas += struct.pack("<IIQQII", spots[i], follow, len(data), len(files[p]), NONE, len(n)) + m[32:]
            data += files[p]
        sibling = spots[i + 1] if 0 < i < len(folders) - 1 else NONE
        child = spots[1] if i == 0 and len(folders) > 1 else NONE
        n = f.encode("utf-16le")
        dirs += pad(struct.pack("<6I", 0, sibling, child, first, NONE, len(n)) + n, 4)
    d_at, f_at = 0x28, 0x28 + len(dirs)
    body = (f_at + len(metas) + 15) // 16 * 16
    level3 = struct.pack("<10I", 0x28, 0, 0, d_at, len(dirs), 0, 0, f_at, len(metas), body) + bytes(dirs) + bytes(metas)
    head = bytearray(0x60)
    head[:4] = b"IVFC"
    struct.pack_into("<I", head, 8, 0x20)
    struct.pack_into("<I", head, 0x4C, 12)
    return pad(bytes(head), 0x1000) + pad(level3, 16) + bytes(data)


CODE = bytes(3000) + noise(500, 1) + b"abcabcabc" * 40 + noise(90, 2)
FILES = {"top.bin": noise(700, 3), "roms/a.bin": noise(5000, 4), "roms/b.bin": noise(33, 5), "zz/c.bin": noise(64, 6)}
WANT = dict({"romfs/" + k: v for k, v in FILES.items()}, **{"exefs/code.bin": CODE, "exefs/icon": b"icon" * 30})


def ncch(code="CTR-P-TESP", flag=4):
    packed = compress(CODE)
    icon = b"icon" * 30
    table = pad(b"".join(struct.pack("<8sII", n, o, len(d)) for n, o, d in (
        (b".code", 0, packed), (b"icon", len(pad(packed, 0x200)), icon))), 0x200)
    exefs = table + pad(packed, 0x200) + pad(icon, 0x200)
    fs = pad(romfs(FILES), 0x200)
    h = bytearray(0xA00)
    h[0x100:0x104], h[0x150:0x15A], h[0x18F] = b"NCCH", code.encode(), flag
    struct.pack_into("<I", h, 0x180, 0x400)
    h[0x200 + 0xD] = 1
    struct.pack_into("<II", h, 0x1A0, len(h) // 0x200, len(exefs) // 0x200)
    struct.pack_into("<II", h, 0x1B0, (len(h) + len(exefs)) // 0x200, len(fs) // 0x200)
    return bytes(h) + exefs + fs


def ncsd(part):
    h = bytearray(0x4000)
    h[0x100:0x104] = b"NCSD"
    struct.pack_into("<II", h, 0x120, 0x20, len(part) // 0x200)
    struct.pack_into("<II", h, 0x120 + 7 * 8, 0x20 + len(part) // 0x200, 2)     # a console update: left alone
    return bytes(h) + part + bytes(0x400)


def cia(part, kind=0):
    tmd = bytearray(0xB34)
    tmd[:4] = b"\0\1\0\4"
    struct.pack_into(">H", tmd, 0x1DE, 1)
    struct.pack_into(">IHHQ", tmd, 0xB04, 0, 0, kind, len(part))
    head = bytearray(struct.pack("<IHHIIIIQ", 0x2020, 0, 0, 100, 200, len(tmd), 0, len(part)) + bytes(0x2000))
    head[0x20] = 0x80
    return b"".join(pad(x, 64) for x in (bytes(head), bytes(100), bytes(200), bytes(tmd))) + part


def unpack(raw, name="g.3ds"):
    c = containers.Context(crypto.Keyring(), log=lambda m: None)
    b = BytesBlob(raw, name)
    u = next(u for u in containers.REGISTRY if u.name == "3ds")
    return ({f.name: f.read() for f in u.open(b, c)} if u.probe(b, c) else None), c.warnings


class Images(unittest.TestCase):
    def test_every_kind_gives_the_same_files(self):
        part = ncch()
        for raw in (ncsd(part), part, cia(part)):
            got, warnings = unpack(raw)
            self.assertEqual(got, WANT)
            self.assertEqual(warnings, [])

    def test_decrypted_without_the_flag(self):
        self.assertEqual(unpack(ncsd(ncch(flag=0)))[0], WANT)

    def test_encrypted_is_reported(self):
        part = bytearray(ncch(flag=0))
        at = struct.unpack("<I", part[0x1B0:0x1B4])[0] * 0x200
        part[at:at + 0x1000] = noise(0x1000, 7)
        for raw in (ncsd(bytes(part)), cia(bytes(part)), cia(ncch(), kind=1)):
            got, warnings = unpack(raw)
            self.assertEqual(got, {})
            self.assertIn("encrypted", warnings[0])

    def test_cut_short_or_damaged(self):
        got, warnings = unpack(ncsd(ncch())[:-0x2000])
        self.assertEqual(got, {})
        self.assertIn("cut short", warnings[0])
        for bad in (b"", b"\xff" * 40, noise(200, 8)):
            with self.assertRaises(ctr.CtrError):
                ctr.code_decompress(bad)

    def test_release(self):
        for raw in (ncsd(ncch()), ncch()):
            r = releases.from_blob(BytesBlob(raw, "x"))
            self.assertEqual((r["platform"], r["id"], r["region"]), ("3ds", "TESP", "Europe"))
        self.assertEqual(releases.from_umd_data("ULES-00556|72C0|0001|G")["id"], "ULES-00556")

    def test_m2_file_that_is_only_packed(self):
        d = noise(900, 9)
        self.assertEqual(marchive.unpack(b"mdf\0" + struct.pack("<I", 900) + zlib.compress(d), "md.cro"), d)


class NotRoms(unittest.TestCase):
    def results(self, raw, name, db=None, **opts):
        sc = Scanner(db or HashDB(), crypto.Keyring(), dict({"unverified": True}, **opts), log=lambda m: None)
        sc._current = name
        sc.process(BytesBlob(raw, name), 0)
        return list(sc.found.values())

    def test_lynx_needs_a_real_header(self):
        def header(bank0=0x400, version=1):
            return b"LYNX" + struct.pack("<HHH", bank0, 0, version) + b"Chip".ljust(32, b"\0") + bytes(22)
        for raw, n in ((header() + noise(0x40000, 1), 1), (header(version=0x5751) + noise(0x40000, 1), 0),
                       (header(bank0=0xFB00) + noise(0x40000, 1), 0)):
            got = list(detect.detect_lynx(BytesBlob(noise(500, 2) + raw, "x"), 10))
            self.assertEqual(len(got), n)
        self.assertEqual(next(detect.detect_lynx(BytesBlob(header() + noise(0x40000, 1), "x"), 9)).size_hint, 0x40040)

    def test_sega_words_in_a_program(self):
        def at(region):
            return noise(0x9000, 3) + b"TMR SEGA" + bytes(4) + b"\x01\x02\x03" + bytes([region << 4 | 0xF]) + noise(0x30000, 4)
        strong = lambda raw: [c for c in detect.detect_sms(BytesBlob(raw, "code.bin"), 10) if c.strong]
        self.assertEqual(strong(at(0xE)), [])
        self.assertEqual(len(strong(at(4))), 1)

    def test_whole_sms_file_keeps_its_size(self):
        d = bytearray(noise(0x40000, 5))
        d[0x7FF0:0x8000] = b"TMR SEGA" + bytes(7) + b"\x4f"         # the header says 128 KB
        got = self.results(bytes(d), "game.bin")
        self.assertEqual([(f.system, len(f.data)) for f in got], [("sms", 0x40000)])

    def test_disc_track_is_not_a_rom_in_deep_scan(self):
        for size in (0x4000, 0x6000):
            d = bytearray(noise(size, 6))
            d[:2] = b"\xaa\x55"
            for source, n in (("Redump: Sony - PlayStation", 0), ("No-Intro: ColecoVision", 1)):
                db = HashDB()
                db.add([Entry(zlib.crc32(bytes(d)), size, None, None, "X (Track 2)", "X (Track 2).bin", "coleco", False, source)])
                self.assertEqual(len(self.results(bytes(d), "X (Track 2).bin", db, deep=True)), n, (size, source))


class Claims(unittest.TestCase):
    def test_a_named_module_without_a_list_is_not_guessed_away(self):
        names = ["Game %d (USA)" % i for i in range(4)]
        named = modules.Collection({"id": "a", "title": "A", "match": ["genesis pack"]}, "a.json")
        other = modules.Collection({"id": "b", "title": "B", "match": ["ultimate"], "expected": names}, "b.json")
        rows = lambda disc: [{"name": n, "status": "verified", "sources": [disc + ".iso › " + n]} for n in names]
        self.assertEqual(modules.parents([named, other], rows("Genesis Pack"))["b"], set())
        self.assertEqual(modules.parents([named, other], rows("Something Else"))["b"], {"Something Else.iso"})

    def test_genesis_collection_discs(self):
        colls = [c for c in modules.load_collections(log=lambda m: None) if c.group.upper() == "SEGA"]
        c = next(c for c in colls if c.id == "sega-genesis-collection-ps2")
        for disc, serial, total in (("Sega Genesis Collection (USA)", "SLUS-21542", 28),
                                    ("Sega Genesis Collection (USA)", "ULUS-10192", 28),
                                    ("Sega Mega Drive Collection (Europe)", "ULES-00556", 27)):
            want = next(v for v in c.versions if serial in v["ids"]).get("expected", c.expected)
            rows = [{"name": n, "status": "verified", "matched": True, "sources": [disc + ".iso › x"]} for n in want]
            got = {v["id"]: v for v in modules.checklists(colls, rows, [{"id": serial, "input": disc + ".iso", "region": "?"}])}
            self.assertEqual([i for i in got if got[i]["active"]], [c.id])
            self.assertEqual((got[c.id]["found"], got[c.id]["total"]), (total, total))


if __name__ == "__main__":
    unittest.main()
