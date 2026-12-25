"""NES and Famicom Disk System games in Nintendo's Wii U and 3DS emulators.

* Wii U: a 48-byte header with little-endian offsets (0x04 file size, 0x08 start
  of the game, 0x0C its end, 0x10 end of the part behind it, 0x18 end of the disk
  system BIOS), then the game. The iNES magic often has 00 where 1A belongs.
* 3DS: "TNES", described at https://www.nesdev.org/wiki/TNES. Cartridge games have
  a 16-byte header of their own; disk games are the BIOS and then Quick Disk sides."""
from __future__ import annotations

import struct
import zlib
from typing import List

from .blob import Blob, BytesBlob

HEAD = 0x30
BIOS = 0x2000
QD_SIDE = 0x10000
DISK = b"\x01*NINTENDO-HVC*"
# TNES mapper number -> iNES mapper number
MAPPERS = {0: 0, 1: 1, 2: 9, 3: 4, 4: 10, 5: 5, 6: 2, 7: 3, 9: 7, 31: 86}
FDS = 100
# The 3DS games leave the mirroring at 0 even where the board needs it. These are the
# settings (iNES byte 6) in Nintendo's own Wii U copies, by the CRC of the game.
SETTINGS = {
    0x49AEB3A6: 0x03,     # Excitebike (Japan, USA)
    0x4864C304: 0x01,     # Donkey Kong Jr. (World) (Rev 1)
    0xDE581355: 0x12,     # Dr. Mario (Japan, USA) (Rev 1)
    0xD445F698: 0x01,     # Super Mario Bros. (World)
}

WIIU_MAGIC = "One header byte put back (the Wii U copy has 00 where an iNES header has 1A)"
TNES_HEADER = "Header changed from Nintendo's 3DS format (TNES) to iNES; the game itself is unchanged"


def is_wiiu(b: Blob) -> bool:
    if not HEAD + 16 < b.size <= 8 << 20:
        return False
    zero, size, start, end = struct.unpack("<4I", b.read(0, 16))
    if zero or size != b.size or start != HEAD or not start + 16 < end <= size:
        return False
    h = b.read(start, 15)
    return h == DISK or h[:3] == b"NES" and h[3] in (0, 0x1A) and h[4] > 0


def _child(data: bytes, name: str, parent: Blob, stored=None) -> Blob:
    f = BytesBlob(data, name, parent)
    if stored:
        f.stored = stored
    return f


def wiiu_files(b: Blob) -> List[Blob]:
    d = b.read(0, b.size)
    _, _, start, end, _, _, bios_end = struct.unpack_from("<7I", d)
    stem = b.basename.rsplit(".", 1)[0]
    game = d[start:end]
    if game[:15] == DISK:
        out = [_child(game, stem + ".qd", b)]
        if end + BIOS <= bios_end <= len(d):
            out.append(_child(d[bios_end - BIOS:bios_end], stem + " disksys.rom", b))
        return out
    if game[3] == 0x1A:
        return [_child(game, stem + ".nes", b)]
    return [_child(game[:3] + b"\x1a" + game[4:], stem + ".nes", b, (game, WIIU_MAGIC, None))]


def is_tnes(b: Blob) -> bool:
    if not 16 < b.size <= 8 << 20 or b.read(0, 4) != b"TNES":
        return False
    h = b.read(0, 16)
    if h[4] == FDS:
        return b.size >= 16 + BIOS + QD_SIDE and b.read(16 + BIOS, 15) == DISK
    return h[4] in MAPPERS and h[5] > 0 and h[5] % 2 == 0 and b.size >= 16 + (h[5] + h[6]) * 0x2000


def tnes_files(b: Blob) -> List[Blob]:
    d = b.read(0, b.size)
    if d[4] == FDS:
        sides = (len(d) - 16 - BIOS) // QD_SIDE
        return [_child(d[16 + BIOS:16 + BIOS + sides * QD_SIDE], b.basename + ".qd", b),
                _child(d[16:16 + BIOS], b.basename + " disksys.rom", b)]
    mapper, prg, chr_, _wram, mirror, battery = d[4:10]
    m = MAPPERS[mapper]
    size = 16 + (prg + chr_) * 0x2000
    flags = (m & 15) << 4 | bool(battery) << 1 | (mirror == 2)
    if mirror == 0:
        flags = SETTINGS.get(zlib.crc32(d[16:size]) & 0xFFFFFFFF, flags)
    head = b"NES\x1a" + bytes([prg // 2, chr_, flags, m & 0xF0]) + bytes(8)
    return [_child(head + d[16:size], b.basename + ".nes", b, (d[:size], TNES_HEADER, "tnes"))]
