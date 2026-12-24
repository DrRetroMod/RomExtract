"""Switch executable and embedded-zip tests, built byte by byte."""
import hashlib
import os
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import crypto, modules, nso  # noqa: E402
from romextractor.blob import BytesBlob  # noqa: E402
from romextractor.db import HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402


def lz4_literals(data):
    """The simplest valid LZ4 block: everything as literals."""
    n = len(data)
    token = bytearray([min(n, 15) << 4])
    if n >= 15:
        rest = n - 15
        while rest >= 255:
            token.append(255)
            rest -= 255
        token.append(rest)
    return bytes(token) + data


def lz4_with_match(prefix, repeat_len):
    """Literals then one match that copies the prefix's last 3 bytes repeatedly (overlap case)."""
    lit = lz4_literals(prefix)[1:]
    ml = repeat_len - 4
    token = (min(len(prefix), 15) << 4) | min(ml, 15)
    head = bytearray([token])
    if len(prefix) >= 15:
        rest = len(prefix) - 15
        while rest >= 255:
            head.append(255)
            rest -= 255
        head.append(rest)
    block = bytes(head) + prefix + struct.pack("<H", 3)
    if ml >= 15:
        rest = ml - 15
        while rest >= 255:
            block += b"\xff"
            rest -= 255
        block += bytes([rest])
    return block + bytes([0x10]) + b"Z"          # final literal-only sequence of one byte


def build_nso(text, ro, data, compress=True):
    segs = [text, ro, data]
    comp = [lz4_literals(s) if compress else s for s in segs]
    off = 0x100
    h = bytearray(0x100)
    h[0:4] = b"NSO0"
    struct.pack_into("<I", h, 0xC, 7 if compress else 0)
    body = b""
    mem = 0
    for k, (s, c) in enumerate(zip(segs, comp)):
        struct.pack_into("<III", h, 0x10 + 0x10 * k, off + len(body), mem, len(s))
        struct.pack_into("<I", h, 0x60 + 4 * k, len(c))
        body += c
        mem += (len(s) + 0xFFF) & ~0xFFF
    return bytes(h) + body


class Lz4(unittest.TestCase):
    def test_literals_and_long_literals(self):
        for n in (1, 14, 15, 16, 300, 5000):
            d = os.urandom(n)
            self.assertEqual(nso.lz4_block(lz4_literals(d), n), d)

    def test_overlapping_match_repeats_the_pattern(self):
        prefix = b"abcXYZ"
        want = prefix + (b"XYZ" * 10)[:20] + b"Z"
        self.assertEqual(nso.lz4_block(lz4_with_match(prefix, 20), len(want)), want)

    def test_bad_input_raises(self):
        with self.assertRaises(nso.NsoError):
            nso.lz4_block(b"\x00", 5)                # decodes to nothing, header says 5
        with self.assertRaises(nso.NsoError):
            nso.lz4_block(bytes([0x10, 0x41, 0x05, 0x00]), 10)   # offset reaches before the start


class Nso(unittest.TestCase):
    def test_segments_are_decompressed_and_placed(self):
        t, r, d = os.urandom(5000), os.urandom(300), os.urandom(70)
        for compress in (True, False):
            image = nso.nso_segments(BytesBlob(build_nso(t, r, d, compress), "main"))
            self.assertEqual(image[:5000], t)
            self.assertEqual(image[0x2000:0x2000 + 300], r)
            self.assertEqual(image[0x3000:0x3000 + 70], d)

    def test_not_an_nso(self):
        self.assertFalse(nso.is_nso(BytesBlob(os.urandom(2000), "x")))


def fake_nes(seed=3, banks=2):
    prg = bytes((i * seed + i // 5) & 255 for i in range(16384 * banks))
    return b"NES\x1a" + bytes([banks, 0, 0, 0]) + bytes(8) + prg


class EmbeddedZip(unittest.TestCase):
    def _zip(self, name, data, method=zipfile.ZIP_DEFLATED):
        import io
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", method) as z:
            z.writestr(name, data)
        return buf.getvalue()

    def test_members_are_found_in_a_binary(self):
        a, b = os.urandom(3000), bytes(5000)
        host = os.urandom(777) + self._zip("a.bin", a) + os.urandom(100) + self._zip("b.bin", b, zipfile.ZIP_STORED)
        got = {m.name: m.data() for m in nso.embedded_zip_members(BytesBlob(host, "main"))}
        self.assertEqual(got, {"a.bin": a, "b.bin": b})

    def test_scanner_reads_a_rom_zipped_inside_an_nso_when_the_module_asks(self):
        rom = fake_nes(7)
        text = os.urandom(8000) + self._zip("game.nes", rom) + os.urandom(500)
        exe = build_nso(text, os.urandom(100), os.urandom(100))
        coll = modules.Collection({"id": "t", "match": ["turrican"], "hints": {"embedded_zip": True}}, "/x/t.json")
        sc = Scanner(HashDB(), crypto.Keyring(), {"unverified": True}, log=lambda m: None, modules=[coll])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Turrican Anthology", "main")
            os.makedirs(os.path.dirname(p))
            with open(p, "wb") as f:
                f.write(exe)
            sc.scan_paths([os.path.dirname(p)])
            rows = sc.write(os.path.join(d, "out"), dry_run=True)["results"]
        self.assertTrue(any(r["sha1"] == hashlib.sha1(rom).hexdigest() for r in rows), rows)


class Registered(unittest.TestCase):
    """The unpackers are called the way the scanner calls them: probe(blob, ctx), open(blob, ctx)."""

    def _ctx(self):
        from romextractor import containers
        return containers.Context(crypto.Keyring(), log=lambda m: None)

    def test_every_unpacker_probe_accepts_blob_and_context(self):
        from romextractor import containers
        ctx = self._ctx()
        blob = BytesBlob(os.urandom(70000), "x.bin")
        for u in containers.REGISTRY:
            with self.subTest(u.name):
                u.probe(blob, ctx)          # must not raise TypeError

    def test_nso_and_fat_unpackers_work_through_the_registry(self):
        from romextractor import containers
        ctx = self._ctx()
        by = {u.name: u for u in containers.REGISTRY}
        exe = BytesBlob(build_nso(os.urandom(4000), b"r" * 50, b"d" * 50), "main")
        self.assertTrue(by["nso"].probe(exe, ctx))
        self.assertEqual(len(by["nso"].open(exe, ctx)), 1)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_fat import build_fat
        disk = BytesBlob(build_fat({"a.bin": os.urandom(3000)}, 16), "d.img")
        self.assertTrue(by["fat"].probe(disk, ctx))
        self.assertEqual([f.name for f in by["fat"].open(disk, ctx)], ["a.bin"])


if __name__ == "__main__":
    unittest.main()
