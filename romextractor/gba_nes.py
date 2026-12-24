"""Probe for NES / Famicom games inside Game Boy Advance cartridges.

The Classic NES Series and Famicom Mini carts are said to hold their games in
a GBA-specific layout rather than as iNES files, and nobody has documented it.
This module does not claim to know that layout. It looks for the likeliest
ways such a layout would hide a game and reports what hashes to a No-Intro NES
entry, so a real cart dump shows which guess (if any) is right:

  * the data stored as it is (headerless PRG+CHR), at any 4-byte offset;
  * the same data wrapped in the GBA BIOS compression types: LZ77 (0x10) and
    run-length (0x30).

A candidate counts only when `nesheader.rebuild` reaches a No-Intro CRC, so
nothing unverified is ever reported as a hit.
"""
from __future__ import annotations

from typing import Iterator, List, Optional, Tuple

from . import nesheader

MIN_BODY, MAX_BODY = 0x4000, 0x100000   # 16 KB .. 1 MB of PRG+CHR


def lz77(data: bytes, pos: int) -> Optional[bytes]:
    """GBA BIOS LZ77 (type 0x10) at `pos`, or None if the stream is invalid."""
    if pos + 4 > len(data) or data[pos] != 0x10:
        return None
    size = int.from_bytes(data[pos + 1:pos + 4], "little")
    if not MIN_BODY <= size <= MAX_BODY:
        return None
    out, i = bytearray(), pos + 4
    while len(out) < size:
        if i >= len(data):
            return None
        flags = data[i]
        i += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                if i + 2 > len(data):
                    return None
                b0, b1 = data[i], data[i + 1]
                i += 2
                length, disp = (b0 >> 4) + 3, (((b0 & 0xF) << 8) | b1) + 1
                if disp > len(out):
                    return None
                for _ in range(length):
                    out.append(out[-disp])
            else:
                if i >= len(data):
                    return None
                out.append(data[i])
                i += 1
    return bytes(out[:size])


def rle(data: bytes, pos: int) -> Optional[bytes]:
    """GBA BIOS run-length (type 0x30) at `pos`."""
    if pos + 4 > len(data) or data[pos] != 0x30:
        return None
    size = int.from_bytes(data[pos + 1:pos + 4], "little")
    if not MIN_BODY <= size <= MAX_BODY:
        return None
    out, i = bytearray(), pos + 4
    while len(out) < size:
        if i >= len(data):
            return None
        flag = data[i]
        i += 1
        if flag & 0x80:
            if i >= len(data):
                return None
            out += bytes([data[i]]) * ((flag & 0x7F) + 3)
            i += 1
        else:
            n = (flag & 0x7F) + 1
            if i + n > len(data):
                return None
            out += data[i:i + n]
            i += n
    return bytes(out[:size])


def _targets(db) -> List:
    return [e for es in db.by_crc.values() for e in es if e.system == "nes" and e.crc is not None]


def candidates(rom: bytes) -> Iterator[Tuple[str, int, bytes]]:
    """(how, offset, body) for every plausible NES body in a GBA ROM."""
    for pos in range(0, len(rom) - 4, 4):
        for how, fn in (("LZ77", lz77), ("RLE", rle)):
            if rom[pos] == (0x10 if how == "LZ77" else 0x30):
                body = fn(rom, pos)
                if body and len(body) % 0x2000 == 0:
                    yield how, pos, body
    if rom[:4] == b"NES\x1a":
        yield "iNES", 0, rom[16:]


def probe(rom: bytes, db) -> List[dict]:
    """Verified NES games found in `rom`: [{name, how, offset, size, crc}]."""
    targets = _targets(db)
    hits, seen = [], set()
    for how, pos, body in candidates(rom):
        hit = nesheader.rebuild(body, targets)
        if hit and hit[0].crc not in seen:
            seen.add(hit[0].crc)
            hits.append({"name": hit[0].name, "how": how, "offset": pos, "size": len(hit[1]),
                         "crc": "%08X" % hit[0].crc, "data": hit[1]})
    return hits
