import os, struct, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from romextractor import discs  # noqa: E402

BASE = 45000


def rec(name, ext, size, flags=0):
    nm = name.encode()
    r = bytearray(33 + len(nm) + ((33 + len(nm)) % 2))
    r[0] = len(r)
    r[2:6] = struct.pack("<I", ext)
    r[10:14] = struct.pack("<I", size)
    r[25] = flags
    r[32] = len(nm)
    r[33:33 + len(nm)] = nm
    return bytes(r)


def raw_sector(data):
    return b"\x00" + b"\xff" * 10 + b"\x00" + b"\x00\x00\x00\x01" + data.ljust(2048, b"\0") + b"\0" * 288


class Gdi(unittest.TestCase):
    def test_absolute_sectors_and_second_track(self):
        payload = b"HELLO-ROM" * 100
        with tempfile.TemporaryDirectory() as d:
            sectors = [raw_sector(b"")] * 40
            pvd = bytearray(2048)
            pvd[0:6] = b"\x01CD001"
            pvd[156:156 + 34] = rec("\0", BASE + 20, 2048, 2)[:34].ljust(34, b"\0")
            sectors[16] = raw_sector(bytes(pvd))
            root = rec("\0", BASE + 20, 2048, 2) + rec("A.BIN;1", BASE + 100, len(payload))
            sectors[20] = raw_sector(root)
            open(os.path.join(d, "t3.bin"), "wb").write(b"".join(sectors))
            # second data track further on, holding the file at sector BASE+100
            t6 = [raw_sector(b"")] * 10
            t6[0] = raw_sector(payload)
            open(os.path.join(d, "t6.bin"), "wb").write(b"".join(t6))
            open(os.path.join(d, "g.gdi"), "w").write(
                '3\n1 %d 4 2352 "t3.bin" 0\n2 %d 0 2352 "x.bin" 0\n3 %d 4 2352 "t6.bin" 0\n' % (BASE, BASE + 50, BASE + 100))
            g = discs.GdiBlob(os.path.join(d, "g.gdi"))
            files = discs.iso9660_files(g)
            self.assertEqual([f.name for f in files], ["A.BIN"])
            self.assertEqual(files[0].read(0, len(payload)), payload)


if __name__ == "__main__":
    unittest.main()
