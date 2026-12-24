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


def literal_stream(body):
    out = bytearray()
    for i in range(0, len(body), 8):
        out += b"\xff" + body[i:i + 8]
    return bytes(out) + bytes(-len(out) % 4)


def program(prg, chr_=0):
    body = bytearray((i * 7 + i // 256) & 0xFF for i in range(prg + chr_))
    body[prg - 6:prg] = bytes([0x00, 0x80, 0x10, 0x80, 0xF0, 0xFF])
    return bytes(body)


class ClassicCart(unittest.TestCase):
    """Loader records as the real carts have them."""

    def cart(self, code, ip, stream, word, tail=b""):
        rom = bytearray(ip + 0x100)
        rom[0xAC:0xB0] = code
        rom[ip:ip + 4] = b"\xd4\x00\x00\x04"
        rom[ip - 10:ip - 8] = (0x100 // 4).to_bytes(2, "little")
        rom[ip + 4:ip + 8] = word(len(rom) + len(stream) + len(tail)).to_bytes(4, "little")
        return bytes(rom) + stream + tail + b"\xff\x10\x42\x84" * 64

    def test_one_player_cart(self):
        body = program(0x4000, 0x2000)
        got = gba_nes.classic(self.cart(b"FBME", 0x118, literal_stream(body), lambda end: 0x08000000 + end))
        self.assertEqual([(g["prg"], g["chr"], g["data"]) for g in got],
                         [(0x4000, 0x2000, gba_nes.ines_header(0x4000, 0x2000, 0, True) + body)])

    def test_two_player_cart_uses_addresses_relative_to_its_image(self):
        body, ip = program(0x8000, 0x2000), 0x13000
        got = gba_nes.classic(self.cart(b"FDKE", ip, literal_stream(body), lambda end: 0x02F00000 + end - (ip - 0x5C)))
        self.assertEqual([g["body"] for g in got], [body])
        self.assertEqual(got[0]["data"][6], 0)      # Donkey Kong: mapper 0, horizontal

    def test_graphics_stored_as_two_sets_of_gba_tiles(self):
        prg = program(0x8000)
        sets = [bytes((i * k) & 0xFF for i in range(0x2000)) for k in (3, 5)]

        def tiles(chr_):
            out = bytearray()
            for t in range(0, len(chr_), 16):
                for y in range(8):
                    px = [(chr_[t + y] >> (7 - x) & 1) | (chr_[t + y + 8] >> (7 - x) & 1) << 1 for x in range(8)]
                    out += bytes(px[x] | px[x + 1] << 4 for x in range(0, 8, 2))
            return bytes(out)
        self.assertEqual(gba_nes.tiles_to_chr(tiles(sets[0])), sets[0])
        got = gba_nes.classic(self.cart(b"FLBE", 0x120, literal_stream(prg), lambda end: 0x08000000 + end,
                                        tiles(sets[0]) + tiles(sets[1])))
        self.assertEqual([(g["set"], g["body"]) for g in got], [(1, prg + sets[0]), (2, prg + sets[1])])

    def test_image_without_a_game(self):
        rom = bytearray(self.cart(b"FDKE", 0x118, literal_stream(program(0x4000)), lambda end: 0x08000000 + end))
        rom[0x118 - 10:0x118 - 8] = bytes(2)
        self.assertEqual(gba_nes.classic(bytes(rom)), [])


if __name__ == "__main__":
    unittest.main()
