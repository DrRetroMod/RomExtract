"""Several complete games on one Mega Drive cartridge (Sega's Mega Games).

The menu starts a game through a small record: the stack address, and jumps to
the game's start and its two interrupt routines. Finding those records gives
the games. Each was rebuilt for the place it has in the cart, so to stand on
its own at address 0 three kinds of values have to change:

* 32-bit addresses in the 68000 code and in tables,
* the upper address bits in the video chip's copy commands (95xx 96xx 97xx),
* the cartridge bank and the address that are sent to the sound processor.

Some games also lost their first 512 bytes (vectors and header). The vectors
are made again from the menu's record. The cart has no list of the addresses;
`addresses` works them out, and may miss one or take data for an address.
"""
from __future__ import annotations

import re
import struct
from bisect import bisect
from typing import Dict, Iterable, List, NamedTuple, Optional

_RECORD = re.compile(rb"\x4f\xf9\x00\xff..\x4e\xf9\x00...\x4e\xf9....\x4e\xf9\x00...", re.S)
_CALLS = {0x4E75, 0x4E73, 0x4EB9, 0x4EF9, 0x4EBA, 0x6000, 0x6100}      # rts, rte, jsr, jmp, bsr, bra
HEAD = 0x200


class Game(NamedTuple):
    base: int
    size: int
    stack: int
    start: int
    hint: int
    vint: int
    headed: bool        # its own vectors and header are still there


def _long(d: bytes, o: int) -> int:
    return struct.unpack_from(">I", d, o)[0]


def split(data: bytes) -> List[Game]:
    """The games on a multi-game cart, or [] when it holds one game."""
    if len(data) < 0x100000 or data[0x100:0x104] != b"SEGA":
        return []
    at = [m.start() for m in _RECORD.finditer(data)]
    runs, run = [], []
    for o in at:
        if run and o != run[-1] + 24:
            runs.append(run)
            run = []
        run.append(o)
    runs.append(run)
    run = max(runs, key=len)
    if len(run) < 3:
        return []
    menu = _long(data, 4) & ~0xFFFF
    found: Dict[int, tuple] = {}
    for o in run:
        stack, start, hint, vint = (_long(data, o + k) for k in (2, 8, 14, 20))
        if menu <= start < menu + 0x10000 or start >= len(data):
            continue
        base = start & ~0x1FFFF
        own = base > 0 and data[base + 0x100:base + 0x104] == b"SEGA" and _long(data, base) == stack
        if base and not own and start != base:
            return []                           # not a layout we know
        found[base] = (stack, start, hint, vint, own)
    bases = sorted(found)
    if len(bases) < 2:
        return []
    ends = bases[1:] + [menu if menu > bases[-1] else len(data)]
    games = []
    for b, e in zip(bases, ends):
        size, used = 0x20000, len(data[b:e].rstrip(b"\xff\0"))
        while size < used:
            size *= 2
        games.append(Game(b, min(size, e - b), *found[b]))
    return games


def _source_words(op: int) -> int:
    """Extension words of a move instruction's source operand."""
    mode, long = op & 0x3F, op >> 12 == 2
    if mode == 0x3C:
        return 2 if long else 1
    if mode == 0x39:
        return 2
    return 1 if mode in (0x38, 0x3A, 0x3B) or mode >> 3 in (5, 6) else 0


def _takes_long(w, i: int) -> bool:
    """Is the 32-bit value at word i an operand of a 68000 instruction that starts just before it?"""
    to_abs = lambda op: op >> 12 in (1, 2, 3) and op >> 6 & 0x3F == 0x0F        # move ..., (xxx).l
    op = w[i - 1] if i >= 1 else 0
    if op not in (0xA0, 0xA1, 0xC0, 0xFF):      # those are the upper half of a hardware address
        t, mode, size = op >> 12, op & 0x3F, op >> 6 & 7
        if mode == 0x39 and (t in (1, 2, 3, 5, 8, 9, 0xB, 0xC, 0xD) or op & 0xF1C0 == 0x41C0
                             or op >> 8 in (0x40, 0x42, 0x44, 0x46, 0x48, 0x4A, 0x4C, 0x4E)):
            return True
        if mode == 0x3C and (t == 2 and size in (0, 1, 3, 5, 7) or t in (8, 9, 0xB, 0xC, 0xD) and size == 2
                             or t in (9, 0xB, 0xD) and size == 7):
            return True
        if to_abs(op) and _source_words(op) == 0:
            return True
        if op >> 8 in (2, 4, 6, 0xA, 0xC) and op >> 6 & 3 == 2 and mode < 0x39 and mode >> 3 != 1:
            return True
    if i >= 2:
        op = w[i - 2]
        if to_abs(op) and _source_words(op) == 1:
            return True
        if op & 0x3F == 0x39 and (op >> 8 in (0, 2, 4, 6, 8, 0xA, 0xC) and op >> 6 & 3 != 2
                                  or op >> 8 == 8 or op & 0xFB80 == 0x4880):
            return True
    if i >= 3:
        op = w[i - 3]
        if to_abs(op) and _source_words(op) == 2:
            return True
        if op & 0x3F == 0x39 and op >> 8 in (0, 2, 4, 6, 0xA, 0xC) and op >> 6 & 3 == 2:
            return True
    return False


def _takes_word(w, i: int) -> bool:
    """Is word i a 16-bit operand of the instruction before it, so not the start of an address?"""
    op = w[i - 1]
    t, mode = op >> 12, op & 0x3F
    if w[i - 2] in (0x4EFA, 0x6000):            # a jump and its distance: no code follows, so it can be a table
        return False
    if op >= 0x100 and (
            t in (1, 3) and (mode == 0x3C or mode >> 3 == 5)
            or t in (1, 2, 3) and op >> 6 & 7 in (5, 6) and _source_words(op) == 0
            or t in (8, 9, 0xB, 0xC, 0xD) and mode >> 3 in (5, 6)
            or t == 6 and not op & 0xFF
            or t in (4, 5) and mode >> 3 == 5 and op >> 8 != 0x4E
            or op >> 8 in (2, 4, 6, 8, 0xA, 0xC) and op >> 6 & 3 != 2 and mode < 0x38 and mode >> 3 != 1
            or t in (8, 0xC) and op >> 6 & 3 == 3 and mode == 0x3C):
        return True
    op = w[i - 3]                               # a 32-bit number, then where it goes
    if op >> 12 == 2 and op & 0x3F == 0x3C and op >> 6 & 7 in (5, 6) \
            or op >> 8 in (2, 4, 6, 0xA, 0xC) and op >> 6 & 3 == 2 and op >> 3 & 7 in (5, 6):
        return True
    op = w[i - 2]
    t, mode = op >> 12, op & 0x3F
    return (t in (1, 3) and (mode in (0x38, 0x3A, 0x3B, 0x3C) or mode >> 3 in (5, 6)) and op >> 6 & 7 in (5, 6)
            or op >> 8 in (2, 4, 6, 8, 0xA, 0xC) and mode >> 3 == 5
            or t == 2 and mode == 0x3C)


def addresses(data: bytes, base: int, add: Iterable[int] = (), skip: Iterable[int] = ()) -> List[int]:
    """Offsets of the 32-bit values in a game that are addresses in the game itself.
    `add` and `skip` are offsets known to be, or not to be, one."""
    n = len(data) // 2
    w = struct.unpack(">%dH" % n, data[:n * 2])
    value = {i: w[i] << 16 | w[i + 1] for i in range(n - 1) if base <= w[i] << 16 | w[i + 1] < base + len(data)}
    for o in skip:
        value.pop(o // 2, None)
    sure = {o // 2 for o in add if o // 2 in value}
    calls = [0]
    for x in w:
        calls.append(calls[-1] + (x in _CALLS))

    def program(i: int, least: int = 3) -> bool:
        return calls[min(n, i + 0x80)] - calls[max(0, i - 0x80)] >= least

    code = set(sure)
    for i, v in value.items():
        op = w[i - 1] if i else 0
        if v == base and op & 0xF1FF != 0xD1FC:         # only adda.l; else a number that happens to be the same
            continue
        if _takes_long(w, i) and program(i) or program(i, 1) and (op in (0x4EB9, 0x4EF9) or op & 0xF1FF == 0x41F9):
            code.add(i)

    def twin(i: int) -> bool:
        return any(j in value and 0 < abs(value[j] - value[i]) < 0x400 for j in (i - 2, i + 2))

    def operand(i: int) -> bool:
        return i >= 3 and program(i) and (_takes_word(w, i) or w[i - 1] == w[i + 1] == 0x6000)

    def beside_video(i: int) -> bool:
        """Right after a video memory address: a list of what to copy where."""
        pair = lambda j: 0 <= j < n - 1 and w[j] & 0xC01F == 0x4000 and w[j + 1] < 4
        return pair(i - 2) and (not program(i) or pair(i + 2) or pair(i - 6))

    def animation(i: int) -> bool:
        """One picture of an animation: address and duration, over and over."""
        return any(j in known and 0 < abs(value[j] - value[i]) < 0x400 and not (value[j] | value[i]) & 1
                   and w[min(i, j) + 2] & 0xFF == 0 and w[min(i, j) + 2] <= 0x2000 for j in (i - 3, i + 3))

    def numbers(i: int) -> bool:
        """Coordinates or pixels."""
        low = "%04x" % w[i + 1]
        return (w[i + 1] >= 0xFF80
                or all(w[j + 1] < 0x400 for j in (i, i - 2, i + 2) if j in value)
                or len(set(low)) == 1 or w[i] & 0xF == w[i] >> 4 & 0xF and set(low) <= set("01234"))

    known = {i for i in value if i in code or beside_video(i) or value[i] - base >= 0x80
             and (i - 2 in value and not operand(i - 2) or i - 2 in value and i + 2 in value or twin(i) and not operand(i) or not (operand(i) or w[i + 1] < 0x80))}
    known = {i for i in known if i in code or beside_video(i) or not numbers(i) or twin(i)}

    # Tables: three or more in a row, or at equal distances, that point near each other.
    pool = known - code - {i + k for i in code for k in (-1, 1)}
    score = {}
    for i in pool:
        best = 0
        for k in [2] + list(range(3, 17)):
            c = 0
            for step in (-k, k):
                j = i
                while c < 12 and j in known and j + step in known and 0 < abs(value[j] - value[j + step]) < 0x4000 \
                        and value[j + step] != value[i]:
                    j += step
                    c += 1
            best = max(best, c)
        score[i] = best
    done = code | {i for i in pool if score[i] >= 2 and score[i] >= max(score.get(i - 1, 0), score.get(i + 1, 0))}
    for i in sorted(done - code):
        if i in done and i + 1 in done and i + 1 not in code:
            done.discard(i + 1)

    # Single ones among those.
    while True:
        order, targets, new = sorted(done), {value[i] for i in done}, set()
        for i in known - done:
            v = value[i]
            if i < 2 or i - 1 in done or i + 1 in done or v & 1 and v not in targets and not (twin(i) and min(w[i - 1], w[i - 3]) < 2) \
                    or bisect(order, i + 0x80) - bisect(order, i - 0x80) < 3:
                continue
            pair = any(j in known and j - 1 not in done and j + 1 not in done and abs(value[j] - v) < 0x10000
                       for j in (i - 2, i + 2))
            if (v in targets or beside_video(i) or twin(i) or animation(i) or i - 2 in done or i + 2 in done or pair and w[i] & 15
                    or w[i - 2] == 0xFF or i + 2 < n and w[i + 2] == 0xFF       # beside a work memory address
                    or w[i - 1] < 0x200 or i + 2 < n and w[i + 2] < 0x200):
                new.add(i)
        for i in sorted(new):
            if i in new and i + 1 in new:
                new.discard(i + 1 if value[i] in targets or w[i - 1] == 0 else i)
        if not new:
            break
        done |= new

    # FF and an address: how a list says "go back to", so it names one of the addresses already found.
    order, targets = sorted(done), {value[i] for i in done}
    back = {i for i in range(n - 1) if w[i] >> 8 == 0xFF and ((w[i] & 0xFF) << 16 | w[i + 1]) in targets
            and not program(i) and bisect(order, i + 0x80) - bisect(order, i - 0x80) >= 3}
    return sorted(i * 2 for i in done | back)


def _chips(data: bytes, base: int) -> List[tuple]:
    """(offset, new byte): cartridge positions given to the video and sound chips."""
    out, end = [], base + len(data)
    for o in range(0, len(data) - 15, 2):
        a = data[o]
        if a == 0x95 and data[o + 2] == 0x96 and data[o + 4] == 0x97:          # source of a copy, in words
            src = (data[o + 5] << 16 | data[o + 3] << 8 | data[o + 1]) * 2
            if base <= src < end:
                out.append((o + 5, data[o + 5] - (base >> 17)))
        elif a == 0x13 and data[o + 1:o + 3] == b"\xfc\0" and data[o + 4:o + 8] == b"\0\xa0\x1c\0":
            if base <= data[o + 3] << 16 < end:                                # bank for the sound processor
                out.append((o + 3, data[o + 3] - (base >> 16)))
        elif a == 0x12 and data[o:o + 16:4] == b"\x12" * 4 and data[o + 1:o + 16:4] == b"\xfc" * 4 \
                and not any(data[o + 2:o + 16:4]):                             # an address, lowest byte first
            v = int.from_bytes(data[o + 3:o + 16:4], "little")
            if base <= v < end:
                out.append((o + 11, (v - base) >> 16))
    return out


def rebuild(data: bytes, game: Game, add: Iterable[int] = (), skip: Iterable[int] = (),
            title: str = "") -> Optional[tuple]:
    """(the game set for address 0, addresses changed, chip values changed, vectors made again).
    `add` and `skip` correct the list of addresses for a known cart."""
    part = bytearray(data[game.base:game.base + game.size])
    base = game.base
    vectors = [HEAD] * 64
    if base == 0:                               # was at address 0 all along: only the menu's vectors to undo
        vectors[0], vectors[1], vectors[28], vectors[30] = game.stack, game.start, game.hint, game.vint
        part[:0x100] = struct.pack(">64I", *vectors)
        return bytes(part), 0, 0, True
    gap = 0
    if not game.headed:
        # Everything up to the first padding moves up to make room; what follows is aligned and stays.
        m = re.search(rb"\xff{512,}", bytes(part))
        while m and m.end() & 0xFFF:
            m = re.compile(rb"\xff{512,}").search(bytes(part), m.end())
        if not m:
            return None
        gap = m.start() + (m.start() & 1)

    def new(v: int) -> int:
        flag = v & 0xFF000000 if v >> 24 == 0xFF else 0
        v -= flag
        if not base <= v < base + len(part):
            return v | flag
        v -= base
        return (v + HEAD if v < gap else v) | flag

    found = set(addresses(bytes(part), base, add, skip))
    if game.headed:
        found = {o for o in found if o >= HEAD} | set(range(4, 0x100, 4))
    chips = _chips(bytes(part), base)
    changed = 0
    for o in found:
        v = _long(part, o)
        if new(v) != v:
            struct.pack_into(">I", part, o, new(v))
            changed += 1
    for o, b in chips:
        part[o] = b
    if game.headed:
        return bytes(part), changed, len(chips), False
    vectors[0], vectors[1], vectors[28], vectors[30] = game.stack, new(game.start), new(game.hint), new(game.vint)
    name = title.upper().encode("ascii", "replace")[:48].ljust(48)
    head = b"SEGA MEGA DRIVE " + b" " * 16 + name + name + b" " * 14 + b"\0\0" + b"J".ljust(16) \
        + struct.pack(">4I", 0, len(part) - 1, 0xFF0000, 0xFFFFFF)
    part = bytearray(struct.pack(">64I", *vectors) + head.ljust(0xF0) + b"JUE".ljust(16)) + part[:gap] + part[gap + HEAD:]
    struct.pack_into(">H", part, 0x18E, sum(struct.unpack(">%dH" % ((len(part) - HEAD) // 2), part[HEAD:])) & 0xFFFF)
    return bytes(part), changed, len(chips), True
