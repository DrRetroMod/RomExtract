"""FAT12 / FAT16 / FAT32 volumes and MBR-partitioned disk images.

Handheld and multi-game cartridges that run Linux (Evercade cartridges are the
common example) keep their games on a small flash disk with a FAT file system,
and a dump of the cartridge or its SD-style image is that disk. This module
reads such an image: it finds the volume (directly, or through the partition
table), walks the folders, and hands back every file as a Blob with its path,
so the scanner can look inside each one.

Written from Microsoft's published FAT layout (boot sector fields, the file
allocation table, 8.3 and long file name directory entries). Read only.
"""
from __future__ import annotations

import struct
from typing import List, Optional

from .blob import Blob, BytesBlob

SECTOR_SIZES = (512, 1024, 2048, 4096)
FAT_PARTITION_TYPES = (0x01, 0x04, 0x06, 0x0B, 0x0C, 0x0E)
MAX_FAT_BYTES = 64 << 20        # the allocation table is read into memory
MAX_FRAGMENTED = 256 << 20      # a file scattered over the disk is read into memory
MAX_FILES = 100000
MAX_DEPTH = 16


class FatError(Exception):
    pass


class Volume:
    """One FAT volume that starts at `base` inside the blob."""

    def __init__(self, blob: Blob, base: int = 0, limit: Optional[int] = None):
        self.blob, self.base = blob, base
        boot = blob.read(base, 512)
        if len(boot) < 512 or boot[510:512] != b"\x55\xAA":
            raise FatError("no boot sector signature")
        (self.bps, self.spc, self.reserved, self.nfats, self.root_entries, total16,
         media, self.fat16_size) = struct.unpack("<HBHBHHBH", boot[11:24])
        total32 = struct.unpack("<I", boot[32:36])[0]
        self.fat32_size = struct.unpack("<I", boot[36:40])[0]
        self.root_cluster = struct.unpack("<I", boot[44:48])[0]
        if self.bps not in SECTOR_SIZES or not self.spc or self.spc & (self.spc - 1) or self.spc > 128:
            raise FatError("implausible geometry")
        if not 1 <= self.nfats <= 2 or self.reserved < 1 or media not in (0xF0,) + tuple(range(0xF8, 0x100)):
            raise FatError("implausible boot sector")
        self.total = total16 or total32
        self.fat_size = self.fat16_size or self.fat32_size
        if not self.total or not self.fat_size:
            raise FatError("empty volume")
        room = (limit if limit is not None else blob.size - base)
        if self.total * self.bps > room + self.bps * 8:
            raise FatError("volume larger than the image")
        self.root_sectors = (self.root_entries * 32 + self.bps - 1) // self.bps
        self.data_start = self.reserved + self.nfats * self.fat_size + self.root_sectors
        if self.data_start >= self.total:
            raise FatError("no data area")
        self.clusters = (self.total - self.data_start) // self.spc
        self.kind = 12 if self.clusters < 4085 else 16 if self.clusters < 65525 else 32
        if self.kind == 32 and not self.fat32_size:
            raise FatError("FAT32 without a FAT32 table size")
        if self.kind != 32 and not self.fat16_size:
            raise FatError("FAT12/16 without a table size")
        fat_bytes = self.fat_size * self.bps
        if fat_bytes > MAX_FAT_BYTES:
            raise FatError("allocation table too large")
        self.fat = blob.read(base + self.reserved * self.bps, fat_bytes)
        self.cluster_bytes = self.spc * self.bps

    # ------------------------------------------------------------- table ---
    def next_cluster(self, n: int) -> int:
        fat = self.fat
        if self.kind == 12:
            o = n + n // 2
            if o + 2 > len(fat):
                return 0xFFF
            v = fat[o] | (fat[o + 1] << 8)
            return (v >> 4) if n & 1 else (v & 0xFFF)
        if self.kind == 16:
            o = n * 2
            return struct.unpack("<H", fat[o:o + 2])[0] if o + 2 <= len(fat) else 0xFFFF
        o = n * 4
        return (struct.unpack("<I", fat[o:o + 4])[0] & 0x0FFFFFFF) if o + 4 <= len(fat) else 0x0FFFFFFF

    def chain(self, first: int) -> List[int]:
        end = {12: 0xFF8, 16: 0xFFF8, 32: 0x0FFFFFF8}[self.kind]
        out, n = [], first
        while 2 <= n < self.clusters + 2 and n < end and len(out) <= self.clusters:
            out.append(n)
            n = self.next_cluster(n)
        return out

    def cluster_offset(self, n: int) -> int:
        return self.base + (self.data_start + (n - 2) * self.spc) * self.bps

    def read_chain(self, clusters: List[int], limit: Optional[int] = None) -> bytes:
        parts = []
        for n in clusters:
            parts.append(self.blob.read(self.cluster_offset(n), self.cluster_bytes))
            if limit is not None and sum(map(len, parts)) >= limit:
                break
        return b"".join(parts)

    # --------------------------------------------------------- directories ---
    def _root_bytes(self) -> bytes:
        if self.kind == 32:
            return self.read_chain(self.chain(self.root_cluster))
        start = self.base + (self.reserved + self.nfats * self.fat_size) * self.bps
        return self.blob.read(start, self.root_sectors * self.bps)

    @staticmethod
    def _entries(raw: bytes):
        """(name, attr, first cluster, size) for each live entry in a directory."""
        lfn: List[tuple] = []
        for o in range(0, len(raw) - 31, 32):
            e = raw[o:o + 32]
            if e[0] == 0:
                return
            if e[0] == 0xE5:
                lfn = []
                continue
            attr = e[11]
            if attr == 0x0F:
                if e[0] & 0x40:
                    lfn = []
                chars = e[1:11] + e[14:26] + e[28:32]
                lfn.append((e[0] & 0x1F, chars))
                continue
            if attr & 0x08:                         # volume label
                lfn = []
                continue
            name = ""
            if lfn:
                text = b"".join(c for _s, c in sorted(lfn))
                text = text.decode("utf-16-le", "replace")
                name = text.split("\0")[0].split("\uffff")[0]
            lfn = []
            if not name:
                base = e[0:8].rstrip(b" ")
                if base[:1] == b"\x05":
                    base = b"\xE5" + base[1:]
                ext = e[8:11].rstrip(b" ")
                b8, x3 = base.decode("cp437", "replace"), ext.decode("cp437", "replace")
                if e[12] & 0x08:
                    b8 = b8.lower()
                if e[12] & 0x10:
                    x3 = x3.lower()
                name = b8 + ("." + x3 if x3 else "")
            first = struct.unpack("<H", e[26:28])[0] | (struct.unpack("<H", e[20:22])[0] << 16)
            yield name, attr, first, struct.unpack("<I", e[28:32])[0]

    def files(self) -> List[Blob]:
        out: List[Blob] = []
        seen_dirs = set()

        def walk(raw: bytes, path: str, depth: int):
            for name, attr, first, size in self._entries(raw):
                if name in (".", "..") or len(out) >= MAX_FILES:
                    continue
                if attr & 0x10:
                    if depth >= MAX_DEPTH or first in seen_dirs or first < 2:
                        continue
                    seen_dirs.add(first)
                    walk(self.read_chain(self.chain(first)), path + name + "/", depth + 1)
                elif size:
                    f = self._file(path + name, first, size)
                    if f is not None:
                        out.append(f)

        walk(self._root_bytes(), "", 0)
        return out

    def _file(self, path: str, first: int, size: int) -> Optional[Blob]:
        clusters = self.chain(first)
        if not clusters or len(clusters) * self.cluster_bytes < size:
            return None                      # a damaged chain: not a whole file
        if all(b == a + 1 for a, b in zip(clusters, clusters[1:])):
            return self.blob.slice(self.cluster_offset(clusters[0]), size, path)
        if size > MAX_FRAGMENTED:
            return None
        return BytesBlob(self.read_chain(clusters)[:size], path, self.blob)


def looks_like_volume(b: Blob, base: int = 0) -> bool:
    try:
        Volume(b, base)
        return True
    except (FatError, struct.error):
        return False


def partitions(b: Blob) -> List[tuple]:
    """(start byte, length) of each FAT partition in an MBR disk image."""
    mbr = b.read(0, 512)
    if len(mbr) < 512 or mbr[510:512] != b"\x55\xAA" or mbr[0] in (0xEB, 0xE9):
        return []                            # not an MBR (a volume boot record starts with a jump)
    out = []
    for i in range(4):
        e = mbr[446 + i * 16:462 + i * 16]
        status, ptype = e[0], e[4]
        start, count = struct.unpack("<II", e[8:16])
        if status not in (0x00, 0x80) or ptype not in FAT_PARTITION_TYPES or not count:
            continue
        if (start + 1) * 512 <= b.size:
            out.append((start * 512, min(count * 512, b.size - start * 512)))
    return out


def fat_probe(b: Blob) -> bool:
    if b.size < 0x10000 or b.read(510, 2) != b"\x55\xAA":
        return False
    if b.read(0, 1) in (b"\xEB", b"\xE9"):
        return looks_like_volume(b)
    return any(looks_like_volume(b, s) for s, _n in partitions(b))


def fat_open(b: Blob) -> List[Blob]:
    out: List[Blob] = []
    if b.read(0, 1) in (b"\xEB", b"\xE9"):
        return Volume(b).files()
    for n, (start, length) in enumerate(partitions(b), 1):
        try:
            vol = Volume(b, start, length)
        except (FatError, struct.error):
            continue
        for f in vol.files():
            f.name = "partition%d/%s" % (n, f.name) if len(partitions(b)) > 1 else f.name
            out.append(f)
    return out
