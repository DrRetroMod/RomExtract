"""FAT12/16/32 reader tests. The images are built here, byte by byte."""
import hashlib
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import crypto, fat  # noqa: E402
from romextractor.blob import BytesBlob  # noqa: E402
from romextractor.db import HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402


def fake_nes(seed=1, banks=2):
    prg = bytes((i * seed + i // 7) & 255 for i in range(16384 * banks))
    return b"NES\x1a" + bytes([banks, 0, 0, 0]) + bytes(8) + prg


def short_name(name):
    base, _, ext = name.upper().partition(".")
    return base[:8].ljust(8).encode() + ext[:3].ljust(3).encode()


def lfn_entries(name, short):
    chk = 0
    for c in short:
        chk = ((chk >> 1) | ((chk & 1) << 7)) & 255
        chk = (chk + c) & 255
    units = name.encode("utf-16-le") + b"\0\0"
    units += b"\xff\xff" * (-len(units) % 26 // 2)
    pieces = [units[i:i + 26] for i in range(0, len(units), 26)]
    out = []
    for n, piece in reversed(list(enumerate(pieces, 1))):
        seq = n | (0x40 if n == len(pieces) else 0)
        out.append(bytes([seq]) + piece[0:10] + b"\x0f\x00" + bytes([chk]) + piece[10:22] + b"\0\0" + piece[22:26])
    return out


def build_fat(files, kind=16, sector=512, per_cluster=None, fragment=None):
    """files: {path: bytes}; folders are made from the paths. Returns the image."""
    per_cluster = per_cluster or {12: 1, 16: 4, 32: 1}[kind]
    total = {12: 2880, 16: 20000, 32: 70000}[kind]
    reserved = 32 if kind == 32 else 1
    root_entries = 0 if kind == 32 else 512
    root_sectors = root_entries * 32 // sector
    clusters_guess = total // per_cluster
    entry = {12: 1.5, 16: 2, 32: 4}[kind]
    fat_sectors = int(clusters_guess * entry // sector) + 2
    data_start = reserved + 2 * fat_sectors + root_sectors
    img = bytearray(total * sector)
    boot = bytearray(512)
    boot[0:3] = b"\xEB\x3C\x90"
    boot[3:11] = b"MSDOS5.0"
    struct.pack_into("<HBHBH", boot, 11, sector, per_cluster, reserved, 2, root_entries)
    struct.pack_into("<H", boot, 19, total if kind != 32 else 0)
    boot[21] = 0xF8
    struct.pack_into("<H", boot, 22, fat_sectors if kind != 32 else 0)
    struct.pack_into("<HHI", boot, 24, 32, 64, 0)
    struct.pack_into("<I", boot, 32, total if kind == 32 else 0)
    if kind == 32:
        struct.pack_into("<I", boot, 36, fat_sectors)
        struct.pack_into("<I", boot, 44, 2)
    boot[510:512] = b"\x55\xAA"
    img[0:512] = boot
    cluster_bytes = per_cluster * sector
    table = {}                       # cluster -> next
    nxt = [3 if kind == 32 else 2]   # FAT32 root is cluster 2

    def alloc(data, skip=0):
        count = max(1, -(-len(data) // cluster_bytes))
        ids = list(range(nxt[0], nxt[0] + count))
        nxt[0] += count
        if fragment and len(ids) > 2:               # swap the last two clusters
            ids[-1], ids[-2] = ids[-2], ids[-1]
            nxt[0] += 0
        end = {12: 0xFFF, 16: 0xFFFF, 32: 0x0FFFFFFF}[kind]
        for a, b in zip(ids, ids[1:]):
            table[a] = b
        table[ids[-1]] = end
        for i, c in enumerate(ids):
            o = (data_start + (c - 2) * per_cluster) * sector
            img[o:o + cluster_bytes] = data[i * cluster_bytes:(i + 1) * cluster_bytes].ljust(cluster_bytes, b"\0")
        return ids[0]

    def dir_bytes(tree, parent_first):
        ents = []
        for name, val in tree.items():
            sn = short_name(name if len(name) <= 12 and name.upper() == name else name.upper()[:6] + "~1." + name.rpartition(".")[2][:3]) \
                if (len(name) > 12 or name != name.upper() or "." not in name and False) else short_name(name)
            long_needed = len(name) > 12 or name != name.upper()
            if long_needed:
                ents += lfn_entries(name, sn)
            if isinstance(val, dict):
                first = alloc(dir_bytes(val, 0))
                e = bytearray(sn + bytes([0x10]) + bytes(20))
                struct.pack_into("<H", e, 20, first >> 16)
                struct.pack_into("<H", e, 26, first & 0xFFFF)
                ents.append(bytes(e))
            else:
                first = alloc(val) if val else 0
                e = bytearray(sn + bytes([0x20]) + bytes(20))
                struct.pack_into("<H", e, 20, first >> 16)
                struct.pack_into("<H", e, 26, first & 0xFFFF)
                struct.pack_into("<I", e, 28, len(val))
                ents.append(bytes(e))
        return b"".join(ents)

    tree = {}
    for path, data in files.items():
        node = tree
        parts = path.split("/")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = data
    root = dir_bytes(tree, 0)
    if kind == 32:
        o = (data_start) * sector
        img[o:o + len(root)] = root
        table[2] = 0x0FFFFFFF
    else:
        o = (reserved + 2 * fat_sectors) * sector
        assert len(root) <= root_entries * 32
        img[o:o + len(root)] = root
    # write the allocation tables
    t = bytearray(fat_sectors * sector)
    t[0] = 0xF8
    if kind == 12:
        t[1] = t[2] = 0xFF
        for c, n in table.items():
            o = c + c // 2
            v = t[o] | (t[o + 1] << 8)
            v = (v & 0x000F) | (n << 4) if c & 1 else (v & 0xF000) | n
            t[o], t[o + 1] = v & 255, v >> 8
    elif kind == 16:
        t[1:4] = b"\xFF\xFF\xFF"
        for c, n in table.items():
            struct.pack_into("<H", t, c * 2, n)
    else:
        t[1:12] = b"\xFF" * 11
        for c, n in table.items():
            struct.pack_into("<I", t, c * 4, n)
    for k in range(2):
        o = (reserved + k * fat_sectors) * sector
        img[o:o + len(t)] = t
    return bytes(img)


def names(blobs):
    return {b.name: b for b in blobs}


class Fat(unittest.TestCase):
    def test_fat16_with_folders_and_long_names(self):
        a, b = fake_nes(1), os.urandom(9000)
        img = build_fat({"game/Super Mario Bros 3.nes": a, "game/art/cover.png": b, "RUN.SH": b"#!/bin/sh\n"}, 16)
        got = names(fat.fat_open(BytesBlob(img, "cart.img")))
        self.assertEqual(sorted(got), ["RUN.SH", "game/Super Mario Bros 3.nes", "game/art/cover.png"])
        self.assertEqual(got["game/Super Mario Bros 3.nes"].data(), a)
        self.assertEqual(got["game/art/cover.png"].data(), b)

    def test_fat12_floppy(self):
        data = os.urandom(5000)
        got = names(fat.fat_open(BytesBlob(build_fat({"A.BIN": data, "B.BIN": data[::-1]}, 12), "f.img")))
        self.assertEqual(got["A.BIN"].data(), data)
        self.assertEqual(got["B.BIN"].data(), data[::-1])

    def test_fat32_root_in_cluster_chain(self):
        data = os.urandom(3000)
        got = names(fat.fat_open(BytesBlob(build_fat({"games/x.bin": data}, 32), "f.img")))
        self.assertEqual(got["games/x.bin"].data(), data)

    def test_fragmented_file_is_reassembled(self):
        data = os.urandom(4 * 2048 + 100)
        img = build_fat({"frag.bin": data}, 16, fragment=True)
        got = names(fat.fat_open(BytesBlob(img, "f.img")))
        self.assertEqual(got["frag.bin"].data(), data)

    def test_mbr_partition(self):
        data = os.urandom(12000)
        vol = build_fat({"x.bin": data}, 16)
        mbr = bytearray(512)
        mbr[446] = 0x80
        mbr[450] = 0x06
        struct.pack_into("<II", mbr, 454, 2048, len(vol) // 512)
        mbr[510:512] = b"\x55\xAA"
        img = bytes(mbr) + bytes(2048 * 512 - 512) + vol
        blob = BytesBlob(img, "disk.img")
        self.assertTrue(fat.fat_probe(blob))
        self.assertEqual(names(fat.fat_open(blob))["x.bin"].data(), data)

    def test_not_a_volume(self):
        junk = bytearray(os.urandom(100000))
        junk[510:512] = b"\x55\xAA"
        self.assertFalse(fat.fat_probe(BytesBlob(bytes(junk), "x")))
        self.assertFalse(fat.fat_probe(BytesBlob(os.urandom(100000), "x")))

    def test_scanner_finds_a_rom_on_a_cartridge_disk(self):
        nes = fake_nes(5)
        img = build_fat({"game/Excitebike Test.nes": nes, "game/art.png": os.urandom(5000)}, 16)
        sc = Scanner(HashDB(), crypto.Keyring(), {"unverified": True}, log=lambda m: None)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "evercade.img")
            with open(p, "wb") as f:
                f.write(img)
            sc.scan_paths([p])
            rows = sc.write(os.path.join(d, "out"), dry_run=True)["results"]
        self.assertTrue(any(r["sha1"] == hashlib.sha1(nes).hexdigest() for r in rows), rows)


if __name__ == "__main__":
    unittest.main()
