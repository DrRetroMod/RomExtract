"""File packs and packings used by collections on PlayStation, Saturn and PlayStation 2.
Each was worked out from the discs, and checked by the ROMs in it matching known dumps."""
from __future__ import annotations

import struct
import zlib
from typing import List, Optional

from .blob import Blob, BytesBlob

LIMIT = 64 << 20
# Pictures, sound and video in these packs: slow to unpack, and never a ROM.
MEDIA = {"bmp", "tm2", "tim", "tga", "png", "ico", "adx", "acx", "afs", "vag", "vb", "pss", "sfd", "fts", "ima"}


def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _name(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("latin-1")


def _copy(out: bytearray, dist: int, n: int) -> None:
    if not 0 < dist <= len(out):
        raise ValueError("damaged data")
    at = len(out) - dist
    out += out[at:at + n] if dist >= n else (out[at:] * (n // dist + 1))[:n]


def _window(d: bytes, p: int, size: int, bits: int, scrambled: bool) -> bytes:
    """LZ with flag bits from high to low. A pair is a position in a window of
    2**bits bytes and a length; `scrambled` has the pair's halves the other way
    round, and plain bytes XORed with their position."""
    out, n = bytearray(), len(d)
    low = 16 - bits
    wrap = (1 << bits) - 1
    while len(out) < size:
        if p >= n:
            raise ValueError("cut short")
        flags = d[p]
        p += 1
        for bit in (128, 64, 32, 16, 8, 4, 2, 1):
            o = len(out)
            if o >= size:
                break
            if flags & bit:
                if p + 2 > n:
                    raise ValueError("cut short")
                v = d[p] << 8 | d[p + 1]
                p += 2
                pos, length = (v & wrap, v >> bits) if scrambled else (v >> low, v & (1 << low) - 1)
                _copy(out, (o - pos) & wrap or wrap + 1, length + 3)
            else:
                if p >= n:
                    raise ValueError("cut short")
                out.append(d[p] ^ (o & 0xFF) if scrambled else d[p])
                p += 1
    return bytes(out[:size])


def lzs2(d: bytes) -> bytes:
    """"lzs2": files in Sega Ages 2500 BIN.PAK."""
    size = struct.unpack_from("<I", d, 4)[0] if len(d) >= 8 else 0
    if d[:4] != b"lzs2" or not 0 < size <= LIMIT:
        raise ValueError("not lzs2")
    return _window(d, 8, size, 12, True)


def shr(d: bytes) -> bytes:
    """"SHR": M2's packing on Sega Ages 2500 Vol. 25. Its header gives the window size."""
    packed, size, bits = struct.unpack_from("<IIB", d, 4) if len(d) >= 13 else (0, 0, 0)
    if d[:4] != b"SHR\0" or packed + 8 != len(d) or not 0 < size <= LIMIT or not 4 <= bits <= 15:
        raise ValueError("not SHR")
    return _window(d, 13, size, bits, False)


def is_shr(b: Blob) -> bool:
    return b.size > 13 and b.read(0, 4) == b"SHR\0" and b.u32le(4) + 8 == b.size


def pakfile_files(b: Blob) -> List[Blob]:
    """Sega Ages 2500 BIN.PAK ("PAKFILE"), sectors of 2048 bytes."""
    count = struct.unpack(">I", b.read(8, 4))[0]
    if not 0 < count <= 65536 or 16 + count * 64 > b.size:
        raise ValueError("damaged file list")
    table, out = b.read(16, count * 64), []
    for i in range(count):
        e = table[i * 64:i * 64 + 64]
        name = _name(e[:48])
        packed, stored, sector, _size = struct.unpack(">4I", e[48:])
        if _ext(name) in MEDIA or not stored or sector * 2048 + stored > b.size:
            continue
        f = b.slice(sector * 2048, stored, name)
        if packed and f.read(0, 4) == b"lzs2":
            f = BytesBlob(lzs2(f.data()), name)
        f.parent = b
        out.append(f)
    return out


def is_ccf(b: Blob) -> bool:
    """The PlayStation 2 kind; Wii Virtual Console's CCF is laid out differently."""
    return b.size > 0x40 and b.read(0, 4) == b"CCF\0" and b.u32le(4) + 8 == b.size \
        and 0 < b.u32le(8) <= (b.size - 0x20) // 0x20


def ccf_files(b: Blob) -> List[Blob]:
    count, out = b.u32le(8), []
    table = b.read(0x20, count * 0x20)
    for i in range(count):
        e = table[i * 32:i * 32 + 32]
        name, (at, size) = _name(e[:24]), struct.unpack("<II", e[24:])
        if size and at + size <= b.size and _ext(name) not in MEDIA:
            f = b.slice(at, size, name)
            f.parent = b
            out.append(f)
    return out


# ------------------------------------ Activision Classics (PlayStation) ---
def pkr_files(b: Blob) -> List[Blob]:
    count, out = b.u32le(8), []
    if not 0 < count <= 65536 or 12 + count * 48 > b.size:
        raise ValueError("damaged file list")
    table = b.read(12, count * 48)
    for i in range(count):
        e = table[i * 48:i * 48 + 48]
        name, (kind, at, size, stored) = _name(e[:32]), struct.unpack("<4I", e[32:])
        if _ext(name) in MEDIA or at + stored > b.size or size > LIMIT:
            continue
        d = b.read(at, stored)
        if kind == 2:
            d = zlib.decompress(d)
        if _ext(name) == "crt" and len(d) == 140 + 0x4000:
            out += cartridge_blobs(d[140:], name[:-4] + ".a26", b)
        else:
            f = BytesBlob(d, name)
            f.parent = b
            out.append(f)
    return out


def cartridge(d: bytes) -> List[bytes]:
    """An Atari cartridge that was repeated until it filled 16 KB, at its own size again."""
    size = len(d)
    while size > 2048 and d[:size // 2] == d[size // 2:size]:
        size //= 2
    # An 8 KB one with two banks sits at the end instead (H.E.R.O.); only a hash can tell.
    return [d[:size]] + ([d[size // 2:]] if size == len(d) else [])


REPEATS = "Repeats taken off (the collection repeats the ROM until it fills 16 KB)"


def cartridge_blobs(d: bytes, name: str, parent: Blob) -> List[Blob]:
    out = []
    for rom in cartridge(d):
        f = BytesBlob(rom, name)
        f.parent = parent
        if len(rom) < len(d) and d[:len(rom)] == rom:
            f.stored = (d, REPEATS, None)       # the copy as found stays available
        out.append(f)
    return out


# ------------------------------------ Konami Antiques MSX Collection ---
MSX_TITLES = {
    "antadv": "Antarctic Adventure", "athletic": "Athletic Land", "bakery": "Comic Bakery",
    "billiard": "Konami's Billiards", "boxing": "Konami's Boxing", "cobra": "Super Cobra",
    "gofer": "Gofer no Yabou Episode II", "golf": "Konami's Golf", "gradius": "Gradius", "gradius2": "Gradius 2",
    "hrally": "Konami Rally", "hsports2": "Hyper Sports 2", "hsports3": "Hyper Sports 3", "jaguar": "Sky Jaguar",
    "knight": "Knightmare", "kungfu": "Yie Ar Kung-Fu", "kungfu2": "Yie Ar Kung-Fu II", "kvalley": "King's Valley",
    "mpranger": "Mopi Ranger", "parodius": "Parodius", "penguin": "Penguin Adventure",
    "pingpong": "Konami's Ping-Pong", "pippols": "Pippols", "road": "Road Fighter", "salamand": "Salamander",
    "soccer": "Konami's Soccer", "tennis": "Konami's Tennis", "tpilot": "Time Pilot", "tree": "Magical Tree",
    "twinbee": "TwinBee",
}


def konami_msx(d: bytes, limit: int = 1 << 20) -> Optional[bytes]:
    """One packed MSX game, or None. The packing has no header, so it only counts
    when it ends exactly at the end of the file and gives an MSX cartridge ("AB")."""
    out, p, n = bytearray(), 0, len(d)
    try:
        while len(out) <= limit:
            flags = d[p]
            p += 1
            for bit in range(8):
                b = d[p]
                p += 1
                if not flags >> bit & 1:
                    out.append(b)
                elif b == 0xFF:
                    return bytes(out) if p == n and len(out) >= 0x2000 and out[:2] == b"AB" else None
                elif b >= 0xC0:
                    if p + b - 0xB8 > n:
                        return None
                    out += d[p:p + b - 0xB8]
                    p += b - 0xB8
                elif b >= 0x80:
                    _copy(out, (b & 15) + 1, (b >> 4 & 3) + 2)
                else:
                    _copy(out, (b & 3) << 8 | d[p], (b >> 2) + 3)
                    p += 1
                if len(out) >= 2 and out[:2] != b"AB":
                    return None
    except (IndexError, ValueError):
        pass
    return None


def is_konami_msx(b: Blob) -> bool:
    return b.ext == "bin" and 0x400 < b.size <= 0x80000 and b"AB" in b.read(0, 5)


def konami_msx_files(b: Blob) -> List[Blob]:
    d = konami_msx(b.data())
    if d is None:
        return []
    stem = b.basename.rsplit(".", 1)[0]
    f = BytesBlob(d, stem + ".rom")
    f.parent = b
    # MSX has no header a scan could go by, so this says what it is.
    f.rom = ("msx", MSX_TITLES.get(stem.lower(), stem))
    return [f]
