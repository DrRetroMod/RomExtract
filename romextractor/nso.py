"""Nintendo Switch executables (NSO0) and zip files embedded in a binary.

Some Switch collections keep their ROMs as zip files inside the game's own
executable (the `main` file in exeFS). An NSO stores its code, read-only data
and data segments LZ4-compressed; this reads that layout from the published
header description, writes a small LZ4 block decoder of its own, and hands the
joined segments back so the rest of the scanner can look inside them.
"""
from __future__ import annotations

import struct
import zlib
from typing import List

from .blob import Blob, BytesBlob

MAX_OUTPUT = 512 << 20


class NsoError(Exception):
    pass


def lz4_block(src: bytes, out_size: int) -> bytes:
    """Decode one LZ4 block whose decoded size is known."""
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        token = src[i]
        i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                if i >= n:
                    raise NsoError("truncated literal length")
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out += src[i:i + lit]
        i += lit
        if i >= n:
            break                                   # the last sequence has no match
        if i + 2 > n:
            raise NsoError("truncated offset")
        off = src[i] | (src[i + 1] << 8)
        i += 2
        if off == 0 or off > len(out):
            raise NsoError("bad match offset")
        mlen = token & 15
        if mlen == 15:
            while True:
                if i >= n:
                    raise NsoError("truncated match length")
                b = src[i]
                i += 1
                mlen += b
                if b != 255:
                    break
        mlen += 4
        start = len(out) - off
        if off >= mlen:
            out += out[start:start + mlen]
        else:                                       # overlapping copy repeats the pattern
            pat = bytes(out[start:])
            out += (pat * (mlen // off + 1))[:mlen]
        if len(out) > out_size + 65536:
            raise NsoError("output larger than declared")
    if len(out) != out_size:
        raise NsoError("decoded size differs from the header")
    return bytes(out)


def is_nso(b: Blob) -> bool:
    return b.size > 0x100 and b.read(0, 4) == b"NSO0"


def nso_segments(b: Blob) -> bytes:
    """The decompressed code, read-only data and data segments, joined."""
    h = b.read(0, 0x100)
    flags = struct.unpack("<I", h[0xC:0x10])[0]
    segs = []
    for k in range(3):
        file_off, mem_off, size = struct.unpack("<III", h[0x10 + 0x10 * k:0x1C + 0x10 * k])
        csize = struct.unpack("<I", h[0x60 + 4 * k:0x64 + 4 * k])[0]
        segs.append((file_off, mem_off, size, csize, bool(flags >> k & 1)))
    out = bytearray()
    for file_off, mem_off, size, csize, packed in segs:
        if size > MAX_OUTPUT or len(out) + size > MAX_OUTPUT:
            raise NsoError("segment too large")
        raw = b.read(file_off, csize if packed else size)
        data = lz4_block(raw, size) if packed else raw
        if len(out) < mem_off:
            out += bytes(mem_off - len(out))
        out[mem_off:mem_off + size] = data
    return bytes(out)


def nso_open(b: Blob, ctx=None) -> List[Blob]:
    try:
        data = nso_segments(b)
    except (NsoError, struct.error) as e:
        if ctx is not None:
            ctx.warn("%s: %s" % (b.basename, e))
        return []
    return [BytesBlob(data, b.basename + " [decompressed]", b)]


def embedded_zip_members(b: Blob, limit: int = 256) -> List[Blob]:
    """Files stored in zip local entries found anywhere in a blob."""
    out: List[Blob] = []
    pos = 0
    while len(out) < limit:
        pos = b.find(b"PK\x03\x04", pos)
        if pos < 0:
            break
        h = b.read(pos, 30)
        pos += 4
        if len(h) < 30:
            break
        _v, flags, method, _t, _d, _crc, csize, usize, nlen, elen = struct.unpack("<HHHHHIIIHH", h[4:30])
        if flags & 8 or method not in (0, 8) or not 0 < usize <= 256 << 20 or csize == 0:
            continue                                # sizes come after the data, or an odd method
        name = b.read(pos - 4 + 30, nlen).decode("utf-8", "replace")
        data = b.read(pos - 4 + 30 + nlen + elen, csize)
        if len(data) != csize:
            continue
        try:
            raw = data if method == 0 else zlib.decompress(data, -15)
        except zlib.error:
            continue
        if len(raw) == usize:
            out.append(BytesBlob(raw, name or "member", b))
    return out
