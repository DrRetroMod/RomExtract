"""Nintendo 3DS images: cartridge dumps (.3ds / .cci, "NCSD"), single programs
(.cxi / .app, "NCCH") and installable packages (.cia). Read in place.

Only decrypted images can be read: a 3DS's keys aren't something RomExtract has.
Layouts as documented on 3dbrew."""
from __future__ import annotations

import struct
from typing import List

from .blob import Blob, BytesBlob

UNIT = 0x200
NONE = 0xFFFFFFFF


class CtrError(Exception):
    pass


class Encrypted(CtrError):
    pass


def _align(n: int, to: int) -> int:
    return (n + to - 1) // to * to


def is_ncsd(b: Blob) -> bool:
    return b.size > 0x4000 and b.read(0x100, 4) == b"NCSD"


def is_ncch(b: Blob) -> bool:
    return b.size > 0x400 and b.read(0x100, 4) == b"NCCH"


def is_cia(b: Blob) -> bool:
    return b.size > 0x2040 and b.read(0, 8) == b"\x20\x20\0\0\0\0\0\0"


def ncsd_files(b: Blob) -> List[Blob]:
    out: List[Blob] = []
    table = struct.unpack("<16I", b.read(0x120, 0x40))
    for i in range(6):                              # 6 and 7 hold console updates, not the game
        off, size = table[i * 2] * UNIT, table[i * 2 + 1] * UNIT
        if not size:
            continue
        if off + size > b.size:
            raise CtrError("the image is cut short")
        part = b.slice(off, size)
        if is_ncch(part):
            out += ncch_files(part, b, "" if i == 0 else "partition%d/" % i)
    return out


def ncch_files(part: Blob, owner: Blob, prefix: str = "") -> List[Blob]:
    h = part.read(0, 0x200)
    ex_off, _ex_size = (x * UNIT for x in struct.unpack("<II", h[0x1A0:0x1A8]))
    rom_off, rom_size = (x * UNIT for x in struct.unpack("<II", h[0x1B0:0x1B8]))
    # The "not encrypted" flag, or the data itself: some tools leave the flag as it was.
    if not h[0x18F] & 4 and not (rom_size and part.read(rom_off, 4) == b"IVFC"):
        raise Encrypted()
    out: List[Blob] = []
    if ex_off:
        packed = bool(struct.unpack("<I", h[0x180:0x184])[0]) and bool(part.read(0x200 + 0xD, 1)[0] & 1)
        table = part.read(ex_off, 0xA0)
        for i in range(10):
            name = table[i * 16:i * 16 + 8].rstrip(b"\0").decode("latin-1")
            off, size = struct.unpack("<II", table[i * 16 + 8:i * 16 + 16])
            if not name or not size or ex_off + UNIT + off + size > part.size:
                continue
            f = part.slice(ex_off + UNIT + off, size, prefix + "exefs/" + name.lstrip("."))
            if name == ".code":
                f.name += ".bin"
                if packed:
                    f = BytesBlob(code_decompress(f.data()), f.name)
            f.parent = owner
            out.append(f)
    if rom_size:
        out += romfs_files(part, rom_off, owner, prefix + "romfs/")
    return out


def code_decompress(d: bytes, limit: int = 128 << 20) -> bytes:
    """A 3DS program, compressed from its end towards its start."""
    if len(d) < 8:
        raise CtrError("the program is damaged")
    info, extra = struct.unpack("<II", d[-8:])
    comp, foot = info & 0xFFFFFF, info >> 24
    if not 8 <= foot <= comp <= len(d) or len(d) + extra > limit:
        raise CtrError("the program is damaged")
    out = bytearray(d) + bytes(extra)
    src, dst, stop = len(d) - foot, len(out), len(d) - comp
    while src > stop:
        src -= 1
        flags = out[src]
        for bit in range(7, -1, -1):
            if src <= stop:
                break
            if flags >> bit & 1:
                src -= 2
                if src < stop:
                    raise CtrError("the program is damaged")
                v = out[src] | out[src + 1] << 8
                n, dist = (v >> 12) + 3, (v & 0xFFF) + 3
                if dst - n < stop or dst + dist > len(out):
                    raise CtrError("the program is damaged")
                for _ in range(n):
                    dst -= 1
                    out[dst] = out[dst + dist]
            else:
                src -= 1
                dst -= 1
                out[dst] = out[src]
    return bytes(out)


def romfs_files(part: Blob, off: int, owner: Blob, prefix: str) -> List[Blob]:
    h = part.read(off, 0x60)
    if h[:4] != b"IVFC":
        raise CtrError("the game's file system is damaged")
    base = off + _align(0x60 + struct.unpack("<I", h[8:12])[0], 1 << min(struct.unpack("<I", h[0x4C:0x50])[0], 24))
    _hs, _dh, _dhs, dir_off, dir_size, _fh, _fhs, file_off, file_size, data_off = \
        struct.unpack("<10I", part.read(base, 0x28))
    if max(dir_size, file_size) > 64 << 20:
        raise CtrError("the game's file system is damaged")
    dirs, files = part.read(base + dir_off, dir_size), part.read(base + file_off, file_size)
    out: List[Blob] = []
    seen_d, seen_f = set(), set()
    todo = [(0, prefix)]
    while todo:
        d, path = todo.pop()
        if d in seen_d or d + 24 > len(dirs):
            raise CtrError("the game's file list is damaged")
        seen_d.add(d)
        _up, sibling, child, f, _hash, n = struct.unpack_from("<6I", dirs, d)
        inside = path + dirs[d + 24:d + 24 + n].decode("utf-16le", "replace") + "/" if n else path
        while f != NONE:
            if f in seen_f or f + 32 > len(files):
                raise CtrError("the game's file list is damaged")
            seen_f.add(f)
            _dir, following, at, size, _hash, n = struct.unpack_from("<IIQQII", files, f)
            if size and base + data_off + at + size <= part.size:
                b = part.slice(base + data_off + at, size, inside + files[f + 32:f + 32 + n].decode("utf-16le", "replace"))
                b.parent = owner
                out.append(b)
            f = following
        if sibling != NONE:
            todo.append((sibling, path))
        if child != NONE:
            todo.append((child, inside))
    return out


def cia_files(b: Blob) -> List[Blob]:
    head, _type, cert, tik, tmd, _meta = struct.unpack("<IIIIII", b.read(0, 4) + bytes(4) + b.read(8, 16))
    tmd_off = _align(_align(_align(head, 64) + cert, 64) + tik, 64)
    pos = _align(tmd_off + tmd, 64)
    t = b.read(tmd_off, tmd)
    if t[:4] != b"\0\1\0\4" or len(t) < 0xB04:
        raise CtrError("the package's contents list is damaged")
    present = b.read(0x20, 0x2000)
    out: List[Blob] = []
    for i in range(struct.unpack(">H", t[0x1DE:0x1E0])[0]):
        rec = t[0xB04 + i * 0x30:0xB34 + i * 0x30]
        if len(rec) < 0x30:
            break
        index, kind, size = struct.unpack(">HHQ", rec[4:16])
        if not present[index // 8] & 0x80 >> index % 8:
            continue
        if kind & 1:
            raise Encrypted()
        if pos + size > b.size:
            raise CtrError("the package is cut short")
        part = b.slice(pos, size)
        if is_ncch(part):
            out += ncch_files(part, b, "" if index == 0 else "content%d/" % index)
        pos = _align(pos + size, 64)
    return out


def files(b: Blob) -> List[Blob]:
    return ncsd_files(b) if is_ncsd(b) else ncch_files(b, b) if is_ncch(b) else cia_files(b)
