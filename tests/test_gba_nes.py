import hashlib
import os
import random
import unittest
import zlib

from romextractor import db as database, gba_nes


def lz77_literals(body):
    out = bytearray(b"\x10" + len(body).to_bytes(3, "little"))
    for i in range(0, len(body), 8):
        chunk = body[i:i + 8]
        out.append(0)
        out += chunk
    return bytes(out)


def rle_raw(body):
    out = bytearray(b"\x30" + len(body).to_bytes(3, "little"))
    for i in range(0, len(body), 128):
        chunk = body[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


class GbaNes(unittest.TestCase):
    def setUp(self):
        r = random.Random(7)
        self.body = bytes(r.getrandbits(8) for _ in range(2 * 16384 + 8192))
        self.nes = b"NES\x1a" + bytes([2, 1, 0, 0]) + bytes(8) + self.body
        self.db = database.HashDB()
        self.db.add([database.Entry(zlib.crc32(self.nes) & 0xFFFFFFFF, len(self.nes), hashlib.md5(self.nes).digest(),
                                    hashlib.sha1(self.nes).digest(), "Test Game (USA)", "Test Game (USA).nes", "nes")])

    def cart(self, blob):
        return os.urandom(0x400) + blob + os.urandom(0x400)

    def test_layouts(self):
        for name, wrap in (("LZ77", lz77_literals), ("RLE", rle_raw)):
            hits = gba_nes.probe(self.cart(wrap(self.body)), self.db)
            self.assertEqual([(h["name"], h["how"], h["data"]) for h in hits], [("Test Game (USA)", name, self.nes)])

    def test_unknown_data_is_never_reported(self):
        other = bytes(len(self.body))
        self.assertEqual(gba_nes.probe(self.cart(lz77_literals(other)), self.db), [])


if __name__ == "__main__":
    unittest.main()


class ClassicLz(unittest.TestCase):
    def test_literals_and_matches(self):
        # flags 0b11100000: three literals, then matches; first match: offset 3, length 3+? (b0=0x10 -> len 3)
        src = bytes([0b11100000, 1, 2, 3, 0x10, 0x02, 0x00]) + bytes([0xFF]) * 4
        from romextractor import gba_nes
        self.assertEqual(gba_nes.classic_lz(src, 0, 6), bytes([1, 2, 3, 1, 2, 3]))

    def test_extended_length(self):
        from romextractor import gba_nes
        src = bytes([0b10000000, 7, 0x00, 0x00, 4])   # literal 7, then offset 1, length 4+18
        self.assertEqual(gba_nes.classic_lz(src, 0, 5), bytes([7]) * 23)


class Header(unittest.TestCase):
    def test_split_and_header(self):
        from romextractor import gba_nes
        body = bytearray(40960)
        body[32768 - 6:32768] = bytes([0x00, 0x80, 0x00, 0x80, 0xF0, 0xFF])   # vectors at the end of 32 KB of PRG
        self.assertEqual(gba_nes._split(bytes(body), 40960), (32768, 8192))
        self.assertEqual(gba_nes.ines_header(32768, 8192, 0), b"NES\x1a\x02\x01\x01\x00" + bytes(8))
        self.assertEqual(gba_nes.ines_header(131072, 0, 1)[6:8], bytes([0x11, 0x00]))
