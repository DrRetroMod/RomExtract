"""NES / Famicom games inside Game Boy Advance cartridges.

Classic NES Series carts (and, by the same maker and loader, Famicom Mini)
keep the game as one compressed stream. Worked out from the carts' own
start-up code and checked on 12 Classic NES Series carts:

  * Each program image in the cart has a loader record around the word
    0x040000D4 (a literal for the DMA registers). Call its offset `ip`. The
    game's stream starts at `ip + 4 * u16[ip - 10]`; a count of 0 means the
    image has no game of its own.
  * The word at `ip + 4` is where the data after the game starts. In
    one-player carts it is a cart address (0x08......). Two-player carts hold
    three images, and the one with the game runs from work RAM: the word is
    0x02F....., relative to the image, which starts at `ip - 0x5C`.
  * The stream is a byte-oriented LZ: a flag byte read MSB first, a set bit is
    one literal byte, a clear bit is a match of two bytes `b0 b1`. The offset
    is `((b0 & 15) << 8 | b1) + 1`; the length is `(b0 >> 4) + 2`, or when
    `b0 < 16`, a third byte `n` follows and the length is `n + 18`. It is
    padded with zeros to a multiple of 4.
  * The output is the PRG then CHR data with no iNES header.
  * Zelda II's stream is the PRG alone. Its CHR follows uncompressed as GBA
    4-bit tiles, twice: two complete sets that differ in some tiles. Only
    values 0-3 occur, so turning them back into NES tiles loses nothing.

The games are not plain NES dumps. Compared with the retail ROMs, graphics
were redrawn for the 160-line screen, copyright text changed, and in the
one-player carts some instructions replaced by opcode $42, which a real 6502
doesn't have: it calls the GBA emulator. Those games can stop at such a call
in a NES emulator. Nothing in the cart says what the original bytes were.

Other layouts (raw, BIOS LZ77, run-length) are still probed as before.
"""
from __future__ import annotations

from typing import Iterator, List, Optional, Tuple

from . import nesheader

_LITERAL = b"\xd4\x00\x00\x04"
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
                if pos >= end or (end - pos < 8 and out and len(out) % 0x2000 == 0
                                  and not any(data[pos:end])):
                    return bytes(out)       # what is left is padding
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


def classic_records(rom: bytes) -> List[Tuple[int, int]]:
    """(start, end) of every game stream the cart's loader records point to."""
    out = []
    ip = rom.find(_LITERAL, 0x10)
    while 0 <= ip < len(rom) - 8:
        count = int.from_bytes(rom[ip - 10:ip - 8], "little")
        word = int.from_bytes(rom[ip + 4:ip + 8], "little")
        if ip % 4 == 0 and count:
            start = ip + 4 * count
            if word >> 24 in (0x08, 0x09):
                end = word - 0x08000000
            elif word >> 16 == 0x02F0:
                end = ip - 0x5C + (word & 0xFFFF)
            else:
                end = 0
            if start < end <= len(rom):
                out.append((start, end))
        ip = rom.find(_LITERAL, ip + 1)
    return out


def tiles_to_chr(data: bytes) -> Optional[bytes]:
    """GBA 4-bit tiles as NES 2-bit tiles, or None if a pixel needs more than 2 bits."""
    if len(data) % 32 or any(b & 0xCC for b in data):
        return None
    out = bytearray()
    for t in range(0, len(data), 32):
        lo, hi = bytearray(8), bytearray(8)
        for y in range(8):
            for x in range(4):
                b = data[t + 4 * y + x]         # low nibble is the left pixel
                lo[y] |= ((b & 1) << 1 | b >> 4 & 1) << (6 - 2 * x)
                hi[y] |= ((b >> 1 & 1) << 1 | b >> 5 & 1) << (6 - 2 * x)
        out += lo + hi
    return bytes(out)


def _bodies(rom: bytes, start: int, end: int) -> List[Tuple[bytes, Optional[bytes]]]:
    """[(stream output, separate CHR or None)] for one record."""
    body = classic_lz(rom, start, end)
    if body and len(body) % 0x2000 == 0 and MIN_BODY <= len(body) <= MAX_BODY:
        return [(body, None)]
    # Zelda II's layout: the PRG, then two sets of GBA tiles (each 2 x the CHR).
    for chr_size in (0x20000, 0x10000, 0x8000, 0x4000, 0x2000):
        tiles = end - 4 * chr_size
        if tiles <= start or any(b & 0xCC for b in rom[tiles:end]):
            continue
        prg = classic_lz(rom, start, tiles)
        if prg and len(prg) % 0x4000 == 0 and len(prg) >= MIN_BODY:
            sets = [tiles_to_chr(rom[tiles + n * 2 * chr_size:tiles + (n + 1) * 2 * chr_size]) for n in (0, 1)]
            return [(prg, c) for c in (sets if sets[0] != sets[1] else sets[:1])]
    return []


def _targets(db) -> List:
    return [e for es in db.by_crc.values() for e in es if e.system == "nes" and e.crc is not None]


def candidates(rom: bytes) -> Iterator[Tuple[str, int, bytes]]:
    """(how, offset, body) for every plausible NES body in a GBA ROM."""
    for start, end in classic_records(rom):
        for body, chr_ in _bodies(rom, start, end):
            yield "Classic NES Series LZ", start, body + (chr_ or b"")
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


# (mapper, vertical mirroring, battery) of the original boards, by the two
# title letters of the GBA game code (FBME -> BM). The cart doesn't store them.
BOARDS = {
    "BM": (0, True, False),     # Bomberman
    "AD": (2, True, False),     # Castlevania
    "DK": (0, False, False),    # Donkey Kong
    "DM": (1, False, False),    # Dr. Mario
    "EB": (0, True, False),     # Excitebike
    "IC": (0, False, False),    # Ice Climber
    "MR": (1, False, False),    # Metroid
    "P7": (0, False, False),    # Pac-Man
    "SM": (0, True, False),     # Super Mario Bros.
    "XV": (0, False, False),    # Xevious
    "ZL": (1, False, True),     # The Legend of Zelda
    "LB": (1, False, True),     # Zelda II
}


def ines_header(prg: int, chr_: int, mapper: int, vertical: bool = True, battery: bool = False) -> bytes:
    return (b"NES\x1a" + bytes([prg // 16384, chr_ // 8192, (mapper & 15) << 4 | int(battery) << 1 | int(vertical),
                                mapper & 0xF0]) + bytes(8))


def classic(rom: bytes) -> List[dict]:
    """The NES program(s) inside a Classic NES Series cart, as found.

    Start, end and size all come from the cart. The iNES header doesn't exist
    in the cart: sizes come from the data, mapper and mirroring from BOARDS,
    or for a title not listed there from `guess_mapper` (`board_known` False).
    Two results mean two graphics sets for the same program.
    """
    found = []
    code = rom[0xAD:0xAF].decode("latin-1") if rom[0xAC:0xAD] == b"F" else ""
    for start, end in classic_records(rom):
        for n, (body, chr_data) in enumerate(_bodies(rom, start, end), 1):
            split = (len(body), len(chr_data)) if chr_data else _split(body, len(body))
            if not split or not _vectors_ok(body, split[0]):
                continue
            prg, chr_ = split
            mapper, vertical, battery = BOARDS.get(code) or (guess_mapper(body[:prg], chr_), True, False)
            body += chr_data or b""
            found.append({"offset": start, "end": end, "prg": prg, "chr": chr_, "mapper": mapper, "set": n,
                          "board_known": code in BOARDS, "body": body,
                          "data": ines_header(prg, chr_, mapper, vertical, battery) + body})
    return found
