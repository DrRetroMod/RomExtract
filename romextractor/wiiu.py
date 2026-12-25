"""Wii U images, read in place without unpacking them to disk.

* WUA (Cemu's ZArchive): decrypted game files in zstd-compressed blocks. No keys needed.
* WUX: a WUD disc image with repeated sectors stored once. Still encrypted.
* WUD: the raw disc image. Needs the disc's own key and the Wii U common key.

Layouts follow the ZArchive source and Cemu's FST reader."""
from __future__ import annotations

import os
import struct
import sys
from array import array
from typing import List, Optional

from . import codecs, crypto
from .blob import Blob, TransformBlob

SECTOR = 0x8000


class WiiUError(Exception):
    pass


# ------------------------------------------------------- WUA (ZArchive) ---
ZAR_TAIL = b"\x61\xbf\x3a\x01\x16\x9f\x52\xd6"      # version 1 + magic, the last 8 bytes
ZAR_BLOCK = 0x10000
MAX_TABLE = 256 << 20


def is_wua(b: Blob) -> bool:
    return b.ext in ("wua", "zar") and b.size > 144 and b.read(b.size - 8, 8) == ZAR_TAIL


def wua_files(b: Blob) -> List[Blob]:
    foot = struct.unpack(">12Q32sQ", b.read(b.size - 144, 136))
    (data_off, data_size), (rec_off, rec_size), (name_off, name_size), (tree_off, tree_size) = \
        [foot[i:i + 2] for i in range(0, 8, 2)]
    if foot[13] != b.size:
        raise WiiUError("the archive is cut short or damaged (%d bytes, should be %d)" % (b.size, foot[13]))
    if any(o + s > b.size for o, s in zip(foot[0:12:2], foot[1:12:2])) \
            or max(rec_size, name_size, tree_size) > MAX_TABLE or rec_size % 40 or tree_size % 16:
        raise WiiUError("the archive's tables are damaged")
    recs, names, tree = b.read(rec_off, rec_size), b.read(name_off, name_size), b.read(tree_off, tree_size)

    def block(i):
        r = struct.unpack_from(">Q16H", recs, i // 16 * 40)
        k = i % 16
        off = r[0] + sum(r[1:1 + k]) + k                # sizes are stored minus one
        size = r[1 + k] + 1
        if off + size > data_size:
            raise WiiUError("a block lies outside the archive")
        d = b.read(data_off + off, size)
        if size < ZAR_BLOCK:
            d = codecs.zstd_decompress(d, ZAR_BLOCK)
        if len(d) != ZAR_BLOCK:
            raise WiiUError("a block has the wrong size")
        return d

    data = TransformBlob(rec_size // 40 * 16 * ZAR_BLOCK, ZAR_BLOCK, block, parent=b, cache=32)

    def name_at(o):
        n = names[o]
        o += 1
        if n & 0x80:                                    # long names use a second length byte
            n = (n & 0x7F) | names[o] << 7
            o += 1
        return names[o:o + n].decode("utf-8", "replace")

    out: List[Blob] = []
    count, seen = tree_size // 16, set()
    todo = [(0, "")]
    while todo:
        node, path = todo.pop()
        if node in seen or node >= count:
            raise WiiUError("the archive's file list is damaged")
        seen.add(node)
        word, a, size, high = struct.unpack_from(">IIII", tree, node * 16)
        if node:
            path += name_at(word & 0x7FFFFFFF)
        if word & 0x80000000:
            off, size = a | (high & 0xFFFF) << 32, size | (high >> 16) << 32
            if off + size > data.size:
                raise WiiUError("the archive's file list is damaged")
            if size:
                f = data.slice(off, size, path)
                f.parent = b
                out.append(f)
        else:
            if a + size > count:
                raise WiiUError("the archive's file list is damaged")
            todo.extend((i, path + "/" if path else "") for i in range(a + size - 1, a - 1, -1))
    return out


# ----------------------------------------------------------------- WUX ---
WUX_MAGIC = b"WUX0\x2e\xd0\x99\x10"


class WuxBlob(Blob):
    """The WUD a .wux stands for: a table gives the stored sector for each one."""

    def __init__(self, parent: Blob):
        h = parent.read(0, 0x20)
        if len(h) < 0x20 or h[:8] != WUX_MAGIC:
            raise WiiUError("not a WUX image")
        self.bs, self.size = struct.unpack("<I", h[8:12])[0], struct.unpack("<Q", h[16:24])[0]
        if not 0x100 <= self.bs <= 0x10000000 or self.bs & (self.bs - 1) or not 0 < self.size <= 64 << 30:
            raise WiiUError("the WUX header is damaged")
        n = (self.size + self.bs - 1) // self.bs
        raw = parent.read(0x20, n * 4) if 0x20 + n * 4 <= parent.size else b""
        if len(raw) != n * 4:
            raise WiiUError("the WUX image is cut short")
        self.table = array("I", raw)
        if sys.byteorder == "big":
            self.table.byteswap()
        self.base = (0x20 + n * 4 + self.bs - 1) // self.bs * self.bs
        if self.base + max(self.table) * self.bs >= parent.size:
            raise WiiUError("the WUX image is cut short")
        self.parent = parent
        self.name = os.path.splitext(parent.basename)[0] + " [wux].wud"

    def read(self, off=0, n=None):
        if n is None:
            n = self.size - off
        n = max(0, min(n, self.size - off))
        parts = []
        while n > 0:
            i, inner = divmod(off, self.bs)
            take = min(n, self.bs - inner)
            d = self.parent.read(self.base + self.table[i] * self.bs + inner, take)
            parts.append(d + bytes(take - len(d)))
            off += take
            n -= take
        return b"".join(parts)


# ----------------------------------------------------------- WUD disc ---
DISC_MAGIC = 0xCC549EB9
TOC_MAGIC = b"\xCC\xA6\xE6\x7B"
PART_MAGIC = 0xCC93A4F5


def is_wud(b: Blob) -> bool:
    return b.size > 0x20000 and b.u32be(0x10000) == DISC_MAGIC


def _keys_beside(path: Optional[str]) -> List[bytes]:
    """The disc key dumpers save next to the image: "<name>.key" or "game.key".
    A "<name>.key" next to the image's own folder counts too."""
    out = []
    if path:
        folder = os.path.dirname(path)
        name = os.path.splitext(os.path.basename(path))[0] + ".key"
        for p in (os.path.join(folder, name), os.path.join(folder, "game.key"), os.path.join(folder, "disc.key"),
                  os.path.join(os.path.dirname(folder), name)):
            try:
                if os.path.getsize(p) <= 256:
                    with open(p, "rb") as f:
                        k = crypto.key_bytes(f.read())
                    if k:
                        out.append(k)
            except OSError:
                pass
    return out


class _Volume:
    """One partition's file system. Its files sit in clusters, each encrypted
    in one of two ways (plain CBC, or 64 KB blocks that start with hashes)."""

    def __init__(self, disc: Blob, start: int, key: bytes):
        self.disc, self.start, self.key = disc, start, key
        h = disc.read(start, 0x20)
        if struct.unpack(">I", h[:4])[0] != PART_MAGIC:
            raise WiiUError("a partition header is damaged")
        size, sector = struct.unpack(">II", h[0x14:0x1C])
        self.ok = False
        if not 0x20 <= size <= 64 << 20:
            raise WiiUError("a partition header is damaged")
        enc = disc.read(start + sector * SECTOR, (size + 15) & ~15)
        if len(enc) % 16 or len(enc) < size or crypto.aes_cbc_decrypt(key, bytes(16), enc[:16])[:4] != b"FST\0":
            return
        self.fst = crypto.aes_cbc_decrypt(key, bytes(16), enc)[:size]
        self.ok = True

    def _cluster(self, i: int, sector: int, sectors: int, mode: int) -> Blob:
        disc, key, base = self.disc, self.key, self.start + sector * SECTOR

        def raw(n):
            iv = struct.pack(">H", i) + bytes(14) if n == 0 else disc.read(base + n * SECTOR - 16, 16)
            return crypto.aes_cbc_decrypt(key, iv, disc.read(base + n * SECTOR, SECTOR).ljust(SECTOR, b"\0"))

        def hashed(n):
            d = disc.read(base + n * 0x10000, 0x10000).ljust(0x10000, b"\0")
            hashes = crypto.aes_cbc_decrypt(key, bytes(16), d[:0x400])
            h0 = n % 16 * 20
            return crypto.aes_cbc_decrypt(key, hashes[h0:h0 + 16], d[0x400:])

        if mode == 2:
            return TransformBlob(sectors * SECTOR // 0x10000 * 0xFC00, 0xFC00, hashed, parent=disc, cache=32)
        return TransformBlob(sectors * SECTOR, SECTOR, raw, parent=disc, cache=32)

    def files(self, prefix: str = "") -> List[Blob]:
        fst = self.fst
        factor, n_clusters = struct.unpack(">II", fst[4:12])
        table = 0x20 + n_clusters * 0x20
        if n_clusters >= 0x1000 or table + 16 > len(fst):
            raise WiiUError("a partition's file list is damaged")
        clusters = []
        for i in range(n_clusters):
            sector, sectors = struct.unpack_from(">II", fst, 0x20 + i * 0x20)
            clusters.append(self._cluster(i, sector, sectors, fst[0x20 + i * 0x20 + 0x14]))
        total = struct.unpack_from(">I", fst, table + 8)[0]
        names = table + total * 16
        if not total or names > len(fst):
            raise WiiUError("a partition's file list is damaged")
        out: List[Blob] = []
        dirs = [(total, prefix)]
        for i in range(1, total):
            word, off, size, _perm, ci = struct.unpack_from(">IIIHH", fst, table + i * 16)
            while len(dirs) > 1 and i >= dirs[-1][0]:
                dirs.pop()
            s = names + (word & 0xFFFFFF)
            e = fst.find(b"\0", s)
            path = dirs[-1][1] + fst[s:e if e >= 0 else None].decode("utf-8", "replace")
            kind = word >> 24
            if kind & 1:
                dirs.append((size, path + "/"))
            elif not kind & 0x80 and size and ci < n_clusters:      # 0x80: a file that isn't on this disc
                c = clusters[ci]
                if off * factor + size <= c.size:
                    f = c.slice(off * factor, size, path)
                    f.parent = self.disc
                    out.append(f)
        return out


def wud_files(b: Blob, keyring) -> List[Blob]:
    """The decrypted files of every game partition."""
    if not crypto.available():
        raise crypto.CryptoMissing("the 'cryptography' module")
    loose = list(keyring.loose)
    toc_enc = b.read(0x18000, SECTOR)
    disc_key = next((k for k in _keys_beside(b.fs_path()) + loose
                     if crypto.aes_cbc_decrypt(k, bytes(16), toc_enc[:16])[:4] == TOC_MAGIC), None)
    if disc_key is None:
        raise crypto.KeyMissing("this disc's own key (a .key file with the image's name, or game.key, next to it)")
    toc = crypto.aes_cbc_decrypt(disc_key, bytes(16), toc_enc)
    parts = []
    for i in range(min(struct.unpack(">I", toc[0x1C:0x20])[0], 240)):
        e = toc[0x800 + i * 0x80:0x880 + i * 0x80]
        parts.append((e[:31].split(b"\0")[0].decode("latin-1"), struct.unpack(">I", e[0x20:0x24])[0] * SECTOR))
    si = next((off for name, off in parts if name.startswith("SI")), None)
    if si is None:
        raise WiiUError("the disc has no ticket partition")
    vol = _Volume(b, si, disc_key)
    if not vol.ok:
        raise WiiUError("the disc's ticket partition couldn't be decrypted")
    tickets = {f.name.lower(): f for f in vol.files()}
    commons = keyring.wiiu_common + loose + keyring.wii_common
    games = [(i, name, off) for i, (name, off) in enumerate(parts) if name.startswith("GM")]
    out: List[Blob] = []
    for i, name, off in games:
        t = tickets.get("%02x/title.tik" % i)
        if t is None or t.size < 0x1E4:
            continue
        tik = t.read(0, 0x1E4)
        for ck in commons:
            v = _Volume(b, off, crypto.aes_cbc_decrypt(ck, tik[0x1DC:0x1E4] + bytes(8), tik[0x1BF:0x1CF]))
            if v.ok:
                out.extend(v.files(name + "/" if len(games) > 1 else ""))
                break
        else:
            raise crypto.KeyMissing("the Wii U common key (a Wii U otp.bin, or a keys file with "
                                    "wiiu_common_key = ...)")
    return out
