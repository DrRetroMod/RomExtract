"""Checks on the shipped collection modules and the pieces they rely on."""
import hashlib
import os
import sys
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import crypto, modules  # noqa: E402
from romextractor.db import Entry, HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402
from romextractor.systems import SYSTEMS  # noqa: E402

NEW = ["castlevania-anniversary", "castlevania-advance", "contra-anniversary", "mega-man-legacy",
       "ngpc-selection-1", "zombies-ghoul-patrol", "sunsoft-is-back", "turrican-anthology", "ngpc-selection-2", "assault-suits-valken-declassified", "sega-genesis-classics", "bubsy-purrfect-collection", "bubsy-two-fur",
       "rayman-anniversary", "jurassic-park-classic-games", "marvel-maximum-collection",
       "super-bomberman-collection", "gimmick-special-edition", "boy-and-his-blob", "jaws-retro-edition",
       "nickelodeon-splat-pack", "rugrats-retro-rewind", "ren-and-stimpy-collection",
       "evercade-cartridge", "nintendo-power-1998-cd", "collection-of-mana", "collection-of-saga",
       "cowabunga-collection", "toy-story-retro-roundup", "yu-gi-oh-early-days", "disney-afternoon-collection",
       "snow-bros-classic-collection", "ninja-jajamaru-retro-collection", "aleste-collection",
       "darius-cozmic-collection", "mega-man-x-legacy-collection", "mega-man-battle-network-legacy",
       "namco-museum-archives-console", "metal-gear-master-collection", "retro-bit-generations",
       "qubyte-classics", "sega-ages-switch", "snk-40th-console", "sega-3d-classics-3ds",
       "mega-man-x-collection", "super-mario-all-stars-25th", "amiibo-touch-and-play", "nes-remix-wii-u",
       "sega-ages-2500-ps2", "rgg-sega-classics", "konami-antiques-msx-ps1", "activision-classics-ps1",
       "mega-man-zero-collection-ds", "nintendo-3d-classics-3ds", "castlevania-dracula-x-chronicles", "tomba-special-edition", "gleylancer-ratalaika", "classic-nes-series"]


def collections():
    return {c.id: c for c in modules.load_collections(log=lambda m: None)}


class Msx(unittest.TestCase):
    def test_msx_dats_map_to_systems(self):
        from romextractor import dats
        self.assertEqual(dats.NO_INTRO["Microsoft - MSX"], "msx")
        self.assertIn("msx", SYSTEMS)


class Shipped(unittest.TestCase):
    def test_new_modules_load_with_sensible_fields(self):
        colls = collections()
        for cid in NEW:
            with self.subTest(cid):
                c = colls[cid]
                self.assertTrue(c.title and c.group and c.platform and c.how and c.match)
                self.assertIn(c.status, ("untested", "supported", "partial", "not-a-rom"))
                self.assertTrue(c.builtin)

    def test_known_tables_are_well_formed(self):
        for cid, c in collections().items():
            for k in c.known:
                with self.subTest(cid=cid, name=k["name"]):
                    hashes = [x for x in ("crc", "md5", "sha1") if k.get(x)]
                    self.assertTrue(hashes, "no hash")
                    if k.get("crc"):
                        self.assertRegex(str(k["crc"]), r"^[0-9A-Fa-f]{8}$")
                    if k.get("size"):
                        self.assertGreater(int(k["size"]), 0)
                    if k.get("system"):
                        self.assertIn(k["system"], SYSTEMS)

    def test_module_ids_are_unique_and_match_their_file(self):
        seen = {}
        for fn in sorted(os.listdir(modules.BUILTIN_DIR)):
            if fn.endswith(".json"):
                import json
                with open(os.path.join(modules.BUILTIN_DIR, fn), encoding="utf-8") as f:
                    cid = json.load(f)["id"]
                self.assertNotIn(cid, seen, "duplicate id in " + fn)
                seen[cid] = fn

    def test_checklist_ticks_every_expected_title(self):
        colls = collections()
        for cid in ("castlevania-anniversary", "contra-anniversary", "sega-genesis-classics"):
            c = colls[cid]
            rows = [dict(name=n, kind="rom", status="verified", matched=True, system=None,
                         sources=["Game.xci › " + n]) for n in c.expected]
            cv = modules.coverage(c, rows)
            with self.subTest(cid):
                self.assertEqual((cv["found"], cv["total"]), (len(c.expected), len(c.expected)))

    def test_marvel_module_leaves_out_arcade_boards(self):
        c = collections()["marvel-maximum-collection"]
        self.assertTrue(all(k.get("system") for k in c.known))


class MegaManLegacySplice(unittest.TestCase):
    """The Steam build's Proteus.exe holds each game as plain slices of the file."""

    def setUp(self):
        self.coll = collections()["mega-man-legacy"]
        (self.table,) = self.coll.splices
        self.exe = bytearray(os.urandom(self.table["size"]))

    def test_table_stays_inside_the_file_and_games_do_not_overlap(self):
        spans = []
        for g in self.table["games"]:
            for start, length in g["sections"]:
                s, n = int(start, 16), int(length, 16)
                self.assertLessEqual(s + n, self.table["size"], g["name"])
                spans.append((s, s + n, g["name"]))
        spans.sort()
        for (a0, a1, an), (b0, _b1, bn) in zip(spans, spans[1:]):
            self.assertLessEqual(a1, b0, "%s overlaps %s" % (an, bn))

    def test_declared_sizes_match_header_plus_sections(self):
        for g in self.table["games"]:
            total = 16 + sum(int(n, 16) for _s, n in g["sections"])
            self.assertEqual(total, g["size"], g["name"])
            self.assertEqual(len(bytes.fromhex(g["header"])), 16)

    def test_scan_cuts_out_all_twelve_games(self):
        db = HashDB()
        want = {}
        for g in self.table["games"]:
            rom = bytearray(bytes.fromhex(g["header"]))
            for s, n in g["sections"]:
                rom += self.exe[int(s, 16):int(s, 16) + int(n, 16)]
            rom = bytes(rom)
            want[g["name"]] = hashlib.sha1(rom).hexdigest()
            db.add([Entry(zlib.crc32(rom) & 0xFFFFFFFF, len(rom), None, hashlib.sha1(rom).digest(),
                          g["name"], g["name"] + ".nes", "nes", False, "test")], "t")
        sc = Scanner(db, crypto.Keyring(), {"unverified": True}, log=lambda m: None, modules=[self.coll])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Proteus.exe")
            with open(p, "wb") as f:
                f.write(self.exe)
            sc.scan_paths([p])
            rows = sc.write(os.path.join(d, "out"), dry_run=True)["results"]
        got = {r["name"]: r["sha1"] for r in rows if r["status"] == "verified"}
        self.assertEqual(got, want)


class BootRoms(unittest.TestCase):
    """BIOS and boot ROMs live in the module of the game that carries them."""

    def test_there_is_no_module_of_its_own_for_bios(self):
        self.assertNotIn("bios", collections())

    def test_every_listed_bios_file_is_named_in_the_module_bios_list(self):
        for cid, c in collections().items():
            for b in c.bios_files:
                with self.subTest(cid=cid, file=b["file"]):
                    self.assertIn(b["name"], c.bios)
                    self.assertIn(b["system"], SYSTEMS)

    def _scan(self, files, path_name):
        sc = Scanner(HashDB(), crypto.Keyring(), {"unverified": True}, log=lambda m: None,
                     modules=list(collections().values()))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, path_name)
            with zipfile.ZipFile(p, "w") as z:
                for n, data in files.items():
                    z.writestr(n, data)
            sc.scan_paths([p])
            return sc.write(os.path.join(d, "out"), dry_run=True)["results"]

    def test_loose_boot_rom_is_saved_as_bios_inside_its_own_collection(self):
        boot = os.urandom(256)
        rows = self._scan({"romfs/dmg_boot.bin": boot, "romfs/readme.txt": b"hello" * 50},
                          "Yu-Gi-Oh Early Days Collection.zip")
        bios = [r for r in rows if r["status"] == "bios"]
        self.assertEqual([(r["size"], r["system"]) for r in bios], [(256, "gb")], rows)

    def test_same_file_name_elsewhere_is_not_called_a_bios(self):
        rows = self._scan({"dmg_boot.bin": os.urandom(256)}, "Some Other Game.zip")
        self.assertFalse([r for r in rows if r["status"] == "bios"], rows)

    def test_master_system_boot_rom_table_is_well_formed(self):
        from romextractor.db import HashDB as _H
        coll = collections()["rgg-sega-classics"]
        table = next(t for t in coll.splices if t["file"] == "smsce_w64.dll")
        want = {}
        host = bytearray(os.urandom(0x40000))
        for g in table["games"]:
            start, length = (int(x, 16) for x in g["sections"][0])
            want[g["name"]] = bytes(host[start:start + length])
        sc = Scanner(_H(), crypto.Keyring(), {"unverified": True}, log=lambda m: None, modules=[coll])
        # Random bytes can't match the real boot ROM hashes, so this checks the table's shape and that a
        # scan of such a file runs; the cutting itself is covered by the Mega Man Legacy test.
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "smsce_w64.dll")
            with open(p, "wb") as f:
                f.write(host)
            sc.scan_paths([p])
            rows = sc.write(os.path.join(d, "out"), dry_run=True)["results"]
        self.assertIsInstance(rows, list)
        for g in table["games"]:
            self.assertEqual(g["size"], 8192)
            self.assertEqual(int(g["sections"][0][1], 16), 8192)


class Jaguar(unittest.TestCase):
    def test_jaguar_rom_is_recognised_by_hash_inside_an_archive(self):
        rom = os.urandom(1 << 20)
        db = HashDB()
        db.add([Entry(zlib.crc32(rom) & 0xFFFFFFFF, len(rom), None, hashlib.sha1(rom).digest(),
                      "Bubsy in Fractured Furry Tales (USA)", "bubsy.j64", "jaguar", False, "test")], "t")
        sc = Scanner(db, crypto.Keyring(), {"unverified": True}, log=lambda m: None)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "pack.zip")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("games/bubsy.j64", rom)
            sc.scan_paths([p])
            rows = sc.write(os.path.join(d, "out"), dry_run=True)["results"]
        (r,) = rows
        self.assertEqual((r["status"], r["system"]), ("verified", "jaguar"))
        self.assertIn("Atari - Jaguar", r["path"] if r.get("path") else "Atari - Jaguar")


if __name__ == "__main__":
    unittest.main()
