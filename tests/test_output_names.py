"""File names, subfolders, counts and sources of what a scan saves."""
import os
import random
import re
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import bios, codecs, crypto, detect, summary  # noqa: E402
from romextractor.blob import BytesBlob, FileBlob  # noqa: E402
from romextractor.db import Entry, HashDB  # noqa: E402
from romextractor.scanner import Found, Scanner  # noqa: E402

NES = "Nintendo - Nintendo Entertainment System"


def noise(n, seed):
    return random.Random(seed).getrandbits(n * 8).to_bytes(n, "big")


def scanner(out=None, db=None):
    return Scanner(db or HashDB(), crypto.Keyring(), {"out_dir": out} if out else {}, log=lambda m: None)


class Folders(unittest.TestCase):
    def save(self, out, items):
        sc = scanner(out)
        for data, source, entry in items:
            f = Found(data, "nes", "verified" if entry else "unverified", entry, source, "" if entry else "Some Game")
            sc.found[f.sha1] = f
            sc._save(f, out, False)
        return [os.path.relpath(f.path, out) for f in sc.found.values()]

    def test_second_version_goes_in_its_games_folder(self):
        e = lambda d: Entry(zlib.crc32(d), len(d), None, None, "Bike (USA)", "Bike (USA).nes", "nes", False, "No-Intro: x")
        a, b, c = noise(4096, 1), noise(4096, 2), noise(4096, 3)
        items = [(a, "One Pack (USA).iso › a.nes", e(a)), (b, "Two Pack (Europe).iso › b.nes", e(b)),
                 (c, "Two Pack (Europe).iso › c.nes", e(c))]
        with tempfile.TemporaryDirectory() as out:
            sub = os.path.join(NES, "Two Pack (Europe)")
            want = [os.path.join(NES, "Bike (USA).nes"), os.path.join(sub, "Bike (USA).nes"),
                    os.path.join(sub, "Bike (USA) (%08X).nes" % zlib.crc32(c))]
            self.assertEqual(self.save(out, items), want)
            self.assertEqual(self.save(out, items), want)           # a second scan finds the same places

    def test_unverified_versions(self):
        a, b, c = noise(4096, 4), noise(4096, 5), noise(4096, 6)
        items = [(a, "One Pack (USA).iso › a.nes", None), (b, "One Pack (USA).iso › b.nes", None),
                 (c, "Two Pack (Europe).iso › c.nes", None)]
        with tempfile.TemporaryDirectory() as out:
            folders = [os.path.dirname(p) for p in self.save(out, items)]
        base = os.path.join("_Unverified", NES)
        self.assertEqual(folders, [base, base, os.path.join(base, "Two Pack (Europe)")])


class Names(unittest.TestCase):
    def test_bios_uses_the_dat_name(self):
        from unittest import mock
        import hashlib
        d = noise(8192, 7)
        with mock.patch.dict(bios.KNOWN, {hashlib.md5(d).hexdigest(): ("disksys.rom", "fds", "Disk System: BIOS")}):
            for name, want in (("[BIOS] Disk System (Japan)", "[BIOS] Disk System (Japan).bin"),
                               (None, "Disk System - BIOS.rom")):
                db = HashDB()
                if name:
                    db.add([Entry(zlib.crc32(d), len(d), None, None, name, name + ".bin", "fds", True, "No-Intro: x")])
                sc = scanner(db=db)
                b = BytesBlob(d, "x.bin")
                sc._emit(d, "fds", "bios", db.lookup(d) or Entry(None, len(d), None, None, "Disk System: BIOS",
                         bios.identify(d)["save_as"], "fds", True, "built-in BIOS list"), b)
                f, = sc.found.values()
                self.assertEqual(f.filename(), want)
                self.assertIn("Emulators look for this file as disksys.rom", f.notes)

    def test_daily_dat_name_wins(self):
        d, db = noise(4096, 8), HashDB()
        for source, name in (("RetroArch: NES", "Old (USA)"), ("No-Intro: NES", "New (USA)")):
            db.add([Entry(zlib.crc32(d), len(d), None, None, name, name + ".nes", "nes", False, source)])
        self.assertEqual(db.lookup(d).name, "New (USA)")


    def test_no_intros_nes_header_wins_in_any_order(self):
        from romextractor import nesheader
        body = noise(0x8000, 10)
        ours, theirs = (b"NES\x1a" + bytes([2, 0, x]) + bytes(9) for x in (0x42, 0x40))
        rows = [Entry(zlib.crc32(h + body), len(body) + 16, None, None, "Star (Japan)", "Star (Japan).nes", "nes", False, src)
                for h, src in ((ours, "No-Intro: NES (Headered)"), (theirs, "DAT: Some Collection"), (ours, "RetroArch: NES"))]
        for targets in (rows, rows[::-1]):
            self.assertEqual(nesheader.rebuild(body, targets)[1][:16], ours)


class Results(unittest.TestCase):
    def test_bios_is_not_counted_as_a_verified_rom(self):
        rows = [{"status": s, "kind": k, "name": s, "file": s, "matched": s != "unverified", "sources": []}
                for s, k in (("verified", "rom"), ("bios", "bios"), ("unverified", "rom"))]
        report = {"results": rows, "counts": {"verified": 1, "bios": 1, "unverified": 1}, "inputs_done": 1,
                  "inputs_total": 1, "elapsed": 1, "output": "/x", "generated": ""}
        text = summary.text(report, {}, "test", 0)
        from romextractor.checklist import totals
        self.assertEqual(totals(rows)["verified"], 1)       # what the app's results page shows
        self.assertIn("  1 verified", text)
        self.assertIn("  1 BIOS", text)

    def test_a_scanned_ds_cartridge_is_not_an_extraction(self):
        d = bytearray(noise(0x20000, 9))
        d[:16] = b"SOME GAME\0\0\0ABCP"
        d[0x15C:0x15E] = b"\x56\xCF"
        sc = scanner()
        from unittest import mock
        from romextractor import releases
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(releases, "from_blob", return_value={"platform": "nds", "id": "ABCP"}):
            p = os.path.join(t, "game.nds")
            with open(p, "wb") as f:
                f.write(d)
            whole = FileBlob(p)
            self.assertTrue(sc._is_parent(bytes(d), whole, None))
            self.assertFalse(sc._is_parent(bytes(d), BytesBlob(bytes(d), "inner.nds", whole), None))
            whole.close()

    def test_converted_disk_copy_lists_every_source(self):
        side = (b"\x01*NINTENDO-HVC*" + b"TST").ljust(0x38, b"\0") + b"\0\0\x02\x00\0\0"
        qd = side.ljust(0x10000, b"\0")
        fds, db = codecs.qd_to_fds(qd), HashDB()
        for d, n in ((qd, "Game.qd"), (fds, "Game.fds")):
            db.add([Entry(zlib.crc32(d), len(d), None, None, "Game", n, "fds", False, "No-Intro: x")])
        sc = scanner(db=db)
        for n in ("one.wua", "two.wua"):
            sc._emit(qd, "fds", "verified", db.lookup(qd), BytesBlob(qd, n))
        self.assertEqual([len(f.sources) for f in sc.found.values()], [2, 2])


class Intellivision(unittest.TestCase):
    def test_same_as_the_plain_pattern(self):
        """The quick search must find exactly what these patterns describe."""
        be = re.compile(rb"(?:[\x00-\x03][\x00-\xff]){1024,}", re.S)
        le = re.compile(rb"(?:[\x00-\xff][\x00-\x03]){1024,}", re.S)
        r = random.Random(3)

        def part():
            n, k = r.choice((1, 7, 1022, 1023, 1024, 1025, 2046, 2047, 2048, 2049, 3000)), r.randrange(5)
            if k == 0:
                return bytes(n)
            if k == 1:
                return b"\xff" * n
            return bytes(r.randrange(4) if i % 2 == k % 2 else r.randrange(256) for i in range(n))
        found = 0
        for _ in range(150):
            d = b"".join(part() for _ in range(r.randrange(1, 7)))
            runs = detect._small_runs(d)
            for rx, little in ((be, False), (le, True)):
                want = [m.span() for m in rx.finditer(d)]
                self.assertEqual(list(detect._intv_spans(runs, len(d), little)), want)
                found += len(want)
        self.assertGreater(found, 50)


if __name__ == "__main__":
    unittest.main()
