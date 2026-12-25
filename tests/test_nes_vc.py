"""NES and disk games in Nintendo's Wii U and 3DS emulators, built from made-up data."""
import os
import random
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import nes_vc, wiiu  # noqa: E402
from romextractor.blob import BytesBlob  # noqa: E402


def noise(n, seed):
    return random.Random(seed).getrandbits(n * 8).to_bytes(n, "big")


def wiiu_file(game, bios=b""):
    end = 0x30 + len(game)
    tail = bytes(16) + bios + bytes(16)
    bios_end = end + 16 + len(bios) if bios else 0
    head = struct.pack("<8I", 0, end + len(tail), 0x30, end, end, 0, bios_end, 0)
    return head + b"WUP-TEST".ljust(16, b"\0") + game + tail


def disk(sides=2):
    return b"".join((nes_vc.DISK + b"TST").ljust(0x10000, bytes([i + 1])) for i in range(sides))


class WiiU(unittest.TestCase):
    def test_cartridge(self):
        body = noise(0x6000, 1)
        for magic in (b"\0", b"\x1a"):
            game = b"NES" + magic + b"\x01\x01\x01\0" + bytes(8) + body
            b = BytesBlob(wiiu_file(game), "WUP-FAAA.bin")
            self.assertTrue(nes_vc.is_wiiu(b))
            f, = nes_vc.wiiu_files(b)
            self.assertEqual(f.data(), b"NES\x1a" + game[4:])
            stored = getattr(f, "stored", None)
            self.assertEqual(stored and stored[0], game if magic == b"\0" else None)

    def test_disk_and_bios(self):
        bios = noise(0x2000, 2)
        b = BytesBlob(wiiu_file(disk(), bios), "WUP-FBBA.bin")
        self.assertTrue(nes_vc.is_wiiu(b))
        self.assertEqual([f.data() for f in nes_vc.wiiu_files(b)], [disk(), bios])

    def test_other_files(self):
        good = wiiu_file(b"NES\0\x01\x01\0\0" + bytes(8) + noise(0x6000, 3))
        for bad in (good[:-1], good[:0x30] + b"XXXX" + good[0x34:], bytes(100), noise(500, 4), b""):
            self.assertFalse(nes_vc.is_wiiu(BytesBlob(bad, "x.bin")))


class Tnes(unittest.TestCase):
    def test_header(self):
        body = noise(0x20000 + 0x2000, 5)
        # mapper code, mirroring, battery -> bytes 6 and 7 of the iNES header
        for code, mirror, battery, want in ((3, 0, 0, b"\x40\x00"), (0, 2, 0, b"\x01\x00"), (1, 1, 1, b"\x12\x00"),
                                            (31, 0, 0, b"\x60\x50")):
            d = b"TNES" + bytes([code, 16, 1, 0, mirror, battery]) + bytes(6) + body
            b = BytesBlob(d + b"tail", "SMB")
            self.assertTrue(nes_vc.is_tnes(b))
            f, = nes_vc.tnes_files(b)
            self.assertEqual(f.data(), b"NES\x1a\x08\x01" + want + bytes(8) + body)
            self.assertEqual(f.stored[0], d)

    def test_known_settings(self):
        """The 3DS copy leaves the mirroring out; for a known game it's filled in."""
        import zlib
        from unittest import mock
        body = noise(0x6000, 8)
        b = BytesBlob(b"TNES" + bytes([0, 2, 1]) + bytes(9) + body, "BIKE")
        self.assertEqual(nes_vc.tnes_files(b)[0].data()[6], 0)
        with mock.patch.dict(nes_vc.SETTINGS, {zlib.crc32(body): 3}):
            self.assertEqual(nes_vc.tnes_files(b)[0].data()[6], 3)

    def test_disk(self):
        bios = noise(0x2000, 6)
        b = BytesBlob(b"TNES\x64" + bytes(5) + b"\x02\x02" + bytes(4) + bios + disk(), "ZELDA")
        self.assertTrue(nes_vc.is_tnes(b))
        self.assertEqual([f.data() for f in nes_vc.tnes_files(b)], [disk(), bios])

    def test_other_files(self):
        for bad in (b"TNES", b"TNES\x63\x02\x01" + bytes(0x8000), b"TNES\x00\x04\x01" + bytes(0x8000)):
            self.assertFalse(nes_vc.is_tnes(BytesBlob(bad, "x")))


class KeyFile(unittest.TestCase):
    def test_one_folder_up(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "Game"))
            key = noise(16, 7)
            with open(os.path.join(d, "Game.key"), "w") as f:
                f.write(key.hex())
            self.assertEqual(wiiu._keys_beside(os.path.join(d, "Game", "Game.wux")), [key])
            self.assertEqual(wiiu._keys_beside(os.path.join(d, "Game", "Other.wux")), [])


if __name__ == "__main__":
    unittest.main()
