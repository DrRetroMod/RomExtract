"""NES / Famicom games inside Game Boy Advance cartridges.

Classic NES Series and Famicom Mini carts keep the game as one compressed
stream, with a small table in the cart header area telling the loader where
it is. Worked out from the cart's own start-up code (no source existed):

  * The loader scans the ROM, 4 bytes at a time, for the word 0x040000D4
    (a literal for the DMA registers). Call that offset `ip`.
  * The game's stream starts at `ip + 4 * u16[ip - 10]` and the emulator's own
    stream starts at the ROM address stored at `ip + 4`.
  * The stream is a byte-oriented LZ: a flag byte read MSB first, a set bit is
    one literal byte, a clear bit is a match of two bytes `b0 b1`. The offset
    is `((b0 & 15) << 8 | b1) + 1`; the length is `(b0 >> 4) + 2`, or when
    `b0 < 16`, a third byte `n` follows and the length is `n + 18`.
  * The output is the PRG then CHR data with no iNES header, so the header is
    rebuilt by `nesheader` and the result accepted only when it matches a
    No-Intro CRC.

Other layouts (raw, BIOS LZ77, run-length) are still probed as before.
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


def classic_lz(data: bytes, pos: int, end: int) -> Optional[bytes]:
    """Decode the Classic NES Series stream from `pos` until the source reaches `end`."""
    out = bytearray()
    try:
        while pos < end:
            flags = data[pos]
            pos += 1
            for bit in range(7, -1, -1):
                if pos >= end:
                    break
                if flags >> bit & 1:
                    out.append(data[pos])
                    pos += 1
                else:
                    b0, b1 = data[pos], data[pos + 1]
                    pos += 2
                    if b0 >= 0x10:
                        length = (b0 >> 4) + 2
                    else:
                        length = data[pos] + 0x12
                        pos += 1
                    offset = ((b0 & 0xF) << 8 | b1) + 1
                    if offset > len(out):
                        return None
                    for _ in range(length):
                        out.append(out[-offset])
    except IndexError:
        return None
    return bytes(out)


def classic_stream(rom: bytes) -> Optional[Tuple[int, int]]:
    """(start, end) of the game's compressed stream, from the loader's table."""
    for ip in range(0x10, min(len(rom) - 8, 0x2000), 4):
        if rom[ip:ip + 4] == b"\xd4\x00\x00\x04":
            start = ip + 4 * int.from_bytes(rom[ip - 10:ip - 8], "little")
            end = int.from_bytes(rom[ip + 4:ip + 8], "little") - 0x08000000
            if 0 < start < end <= len(rom):
                return start, end
            return None
    return None


def _targets(db) -> List:
    return [e for es in db.by_crc.values() for e in es if e.system == "nes" and e.crc is not None]


def candidates(rom: bytes) -> Iterator[Tuple[str, int, bytes]]:
    """(how, offset, body) for every plausible NES body in a GBA ROM."""
    span = classic_stream(rom)
    if span:
        body = classic_lz(rom, *span)
        if body:
            # The stream may end in padding: try every whole-bank length.
            for size in range(len(body) // 0x2000 * 0x2000, MIN_BODY - 1, -0x2000):
                yield "Classic NES Series LZ", span[0], body[:size]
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


def _vectors_ok(body: bytes, prg: int) -> bool:
    nmi, reset, irq = (int.from_bytes(body[prg - 6 + i:prg - 4 + i], "little") for i in (0, 2, 4))
    return min(nmi, reset, irq) >= 0x8000 and len({nmi, reset, irq}) > 1 and reset != 0xFFFF


def _sizes_for(db, title: str) -> List[int]:
    """Body sizes (without the 16-byte header) of No-Intro NES games named like `title`."""
    stem = title.casefold().strip()
    sizes = {}
    for es in db.by_crc.values():
        for e in es:
            if e.system == "nes" and e.size and e.name.casefold().split(" (")[0] == stem:
                sizes[e.size - 16] = sizes.get(e.size - 16, 0) + 1
    return sorted(sizes, key=lambda n: (-sizes[n], n))


def _is_pow2(n: int) -> bool:
    return n > 0 and n & (n - 1) == 0


def _split(body: bytes, size: int) -> Optional[Tuple[int, int]]:
    """(PRG size, CHR size) for a body of `size` bytes: the largest PRG whose
    last six bytes are plausible vectors and whose CHR is empty or a power of two."""
    prg = size
    while prg >= 16384:
        chr_ = size - prg
        if _is_pow2(prg) and (chr_ == 0 or (_is_pow2(chr_) and chr_ % 8192 == 0)) and _vectors_ok(body, prg):
            return prg, chr_
        prg -= 8192
    return None


def guess_mapper(prg: bytes, chr_size: int) -> int:
    """Mapper from the program's own bank-switch writes. Falls back to NROM.

    MMC1 games write one bit at a time to $E000/$A000/$C000 ($8000 for control),
    UNROM games write a bank number straight to ROM space. Both are guesses
    from a handful of opcode patterns and can be wrong.
    """
    if len(prg) <= 32768 and chr_size <= 8192:
        return 0
    mmc1 = sum(prg.count(bytes([0x8D, 0x00, hi])) for hi in (0xE0, 0xA0, 0xC0))
    if mmc1 >= 3:
        return 1
    writes = sum(1 for i in range(len(prg) - 2) if prg[i] in (0x8D, 0x9D, 0x99) and prg[i + 2] >= 0x80)
    if chr_size == 0:
        return 2 if writes else 0
    return 1 if chr_size > 8192 and writes else 0


def ines_header(prg: int, chr_: int, mapper: int, vertical: bool = True) -> bytes:
    return (b"NES\x1a" + bytes([prg // 16384, chr_ // 8192, (mapper & 15) << 4 | int(vertical), mapper & 0xF0])
            + bytes(8))


def classic(rom: bytes, title: Optional[str] = None, db=None) -> List[dict]:
    """The NES program inside a Classic NES Series cart, as found.

    Nintendo patched these games for the GBA (a few hundred bytes differ from
    the NES releases), so the result rarely matches No-Intro's NES dumps and
    should be kept as unverified. Every copy of the loader's literal
    (0x040000D4) carries a 16-bit count at -10 bytes; `ip + 4 * count` is
    where a stream starts. A stream counts only when it decodes cleanly and
    its PRG ends in plausible NES vectors. The length comes from the loader's
    own table when there is one, else from No-Intro's size for the same title.

    The iNES header is inferred, not read: PRG/CHR sizes from the length and
    the vectors, the mapper from the program's bank-switch writes, mirroring
    set to vertical. Result items have `data` (header + body).
    """
    found = []
    word = b"\xd4\x00\x00\x04"
    for ip in range(0x10, len(rom) - 8, 4):
        if rom[ip:ip + 4] != word:
            continue
        start = ip + 4 * int.from_bytes(rom[ip - 10:ip - 8], "little")
        if start < 0x200 or start >= len(rom) - 16:
            continue
        end = int.from_bytes(rom[ip + 4:ip + 8], "little") - 0x08000000
        exact = start < end <= len(rom)
        body = classic_lz(rom, start, end if exact else min(len(rom), start + 0x50000))
        if not body:
            continue
        if exact:
            sizes, how = [len(body) // 0x2000 * 0x2000], "loader table"
        else:
            sizes = [n for n in (_sizes_for(db, title) if db is not None and title else [])
                     if n % 0x2000 == 0 and n <= len(body)]
            how = "size from No-Intro"
        for size in sizes:
            split = _split(body, size)
            if split:
                prg, chr_ = split
                mapper = guess_mapper(body[:prg], chr_)
                found.append({"how": how, "offset": start, "prg": prg, "chr": chr_, "mapper": mapper,
                              "body": body[:size], "data": ines_header(prg, chr_, mapper) + body[:size]})
                break
    return found
