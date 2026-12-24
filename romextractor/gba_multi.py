"""Several complete games on one Game Boy Advance cartridge ("2 Games in 1",
the Crash & Spyro Super Packs).

The first game starts at the beginning of the cart. Its cartridge header was
replaced by the compilation's: a new title and code, and an entry point that
goes to the menu. Everything after the header is the game.

The second game keeps its own header, but a GBA game holds absolute addresses,
so the publisher rebuilt it for the place it has in the cart. On its own it
would sit at the start of the cartridge space, and every address must be moved
back by the same distance. The cart has no list of them. `relocate` works them
out, and may miss one or take data for an address, so a game made this way is
only called exact when its hash says so.
"""
from __future__ import annotations

import struct
from typing import Iterator, List, NamedTuple, Optional

ROM = 0x08000000
LOGO = bytes.fromhex("24FFAE51699AA2213D84820A84E409AD")
NORMAL_ENTRY = b"\x2e\x00\x00\xea"      # branch to 0xC0, right after the header
MIN_GAME = 0x100000
PAGE = 0x1000


class Game(NamedTuple):
    base: int
    size: int
    title: str
    code: str


def header(h: bytes) -> Optional[tuple]:
    """(title, code) of a cartridge header with a real title and game code."""
    if len(h) < 0xC0 or h[4:20] != LOGO or h[0xB2] != 0x96 or (-(sum(h[0xA0:0xBD]) + 0x19)) & 0xFF != h[0xBD]:
        return None
    title, code = h[0xA0:0xAC].rstrip(b"\0 "), h[0xAC:0xB0]
    if not title or not code.isalnum() or not all(32 <= c < 127 for c in title) or len(set(title + code)) < 3:
        return None
    return title.decode("ascii"), code.decode("ascii")


def _literals(data: bytes) -> Iterator[int]:
    """Offsets of the words that Thumb code loads as constants (ldr rX, [pc, #n])."""
    n = len(data) // 2
    for i, op in enumerate(struct.unpack("<%dH" % n, data[:n * 2])):
        if op >> 11 == 9:
            yield ((i * 2 + 4) & ~3) + (op & 0xFF) * 4


def _own_addresses(data: bytes, base: int) -> int:
    """How many constants in the code right after a header are addresses in the game itself."""
    code = data[base:base + 0x80000]
    lo, hi = ROM + base, ROM + len(data)
    return sum(1 for o in set(_literals(code)) if o + 4 <= len(code) and lo <= struct.unpack_from("<I", code, o)[0] < hi)


def split(data: bytes) -> List[Game]:
    """The games on a multi-game cart, or [] when it holds one game.

    Link and multiboot programs inside ordinary games have headers too (Mario
    Kart: Super Circuit). They run from RAM, so they hold no addresses of their
    own place in the cart."""
    if len(data) < 2 * MIN_GAME or header(data[:0xC0]) is None:
        return []
    bases, pos = [], data.find(LOGO, MIN_GAME)
    while pos >= 0:
        base = pos - 4
        if base % 0x100 == 0 and header(data[base:base + 0xC0]) and _own_addresses(data, base) >= 100:
            bases.append(base)
        pos = data.find(LOGO, pos + 0xC0)
    if not bases:
        return []
    bases = [0] + bases
    return [Game(b, e - b, *header(data[b:b + 0xC0])) for b, e in zip(bases, bases[1:] + [len(data)])]


def first_game(data: bytes) -> Optional[bytes]:
    """The first game, set to start itself instead of the menu. Its title and
    code are still the compilation's. None when it doesn't start like a game."""
    if data[0xC0:0x100].find(b"\x12\x00\xa0\xe3\x00\xf0\x29\xe1") < 0:      # the usual start-up code
        return None
    return NORMAL_ENTRY + data[4:]


def addresses(data: bytes, base: int) -> List[int]:
    """Offsets of the words in a game that are addresses in the game itself."""
    n = len(data) // 4
    words = struct.unpack("<%dI" % n, data[:n * 4])
    half = struct.unpack("<%dH" % (n * 2), data[:n * 4])
    lo, hi = ROM + base, ROM + base + len(data)
    def ends(h: int) -> bool:
        """Does the code before this halfword end there (a jump or a return, then padding)?"""
        h -= 1
        while h > 0 and half[h] in (0, 0x46C0):
            h -= 1
        op = half[h]
        return op >> 7 == 0x8E or op >> 8 == 0xBD or op >> 11 == 0x1C or op & 0xFF87 == 0x4687 \
            or op >> 11 == 0x1F and half[h - 1] >> 11 == 0x1E     # a call that never comes back

    refs = set()                            # constants loaded by Thumb code, kept after the end of a function
    for i in sorted(o // 4 for o in _literals(data) if o // 4 < n):
        if i - 1 in refs or ends(i * 2):
            refs.add(i)
    cand = {i for i, w in enumerate(words) if lo <= w < hi}
    per = PAGE // 4

    def real(i: int) -> bool:
        """A constant code would load: an address, a small number, a mask."""
        w = words[i]
        return i in cand or w < 0x10000 or w >= 0xFFFF0000 or w >> 24 in (2, 3, 4, 5, 6, 7) and w & 0xFFFFFF < 0x40000

    own, sane, total = {}, {}, {}           # page -> constants loaded there: own addresses, any real ones, all
    for i in refs:
        p, w = i // per, words[i]
        total[p] = total.get(p, 0) + 1
        if i in cand:
            own[p] = own.get(p, 0) + 1
        if real(i):
            sane[p] = sane.get(p, 0) + 1
    code = {p for p, c in own.items() if c >= 4 and 2 * sane[p] >= total[p]}
    pure = set(code)
    busy = sorted(code | {0})               # with the quieter pages in between, and just after
    code = {q for a, b in zip(busy, busy[1:] + busy[-1:]) for q in range(a, b if b - a <= 16 else a + 2)}
    code |= {busy[-1] + k for k in range(4)}
    # ARM code (at the start, and what is copied to fast memory) has its own way of loading constants.
    arm = {i + 2 + (words[i] & 0xFFF) // 4 for i in range(n) if words[i] & 0xFFFF0003 == 0xE59F0000}

    def near(i: int, dist: int) -> int:
        return sum((i + k) in cand for k in range(-dist, dist + 1) if k)

    def pair(w: int) -> bool:
        """Two similar halfwords, as in a tile map, or a small number and a flag."""
        return w & 0xFFFF <= 0x100 or abs((w >> 16) - (w & 0xFFFF)) <= 0x100

    def function(i: int) -> bool:
        """The address of a Thumb function: odd, and right where one starts."""
        t = words[i] - lo
        if not t & 1 or t // PAGE not in code or t < 0xC0:
            return False
        h = t // 2
        return half[h] >> 8 == 0xB5 or ends(h) or h // 2 - 1 in refs

    def points_well(i: int) -> bool:
        t = words[i] - lo
        return function(i) if t & 1 else not t & 3

    def spaced(i: int) -> bool:
        """One of a row of records: the same distance on, addresses close to this one."""
        def like(j: int) -> bool:
            return j in cand and not words[j] & 3 and 0 < abs(words[j] - words[i]) < 0x1000
        return not words[i] & 3 and any(like(i + k) and (like(i - k) or like(i + 2 * k)) for k in range(-32, 33) if k)

    def rising(i: int) -> bool:
        """Among three or more addresses in a row, in order, of things kept close by."""
        def step(j: int) -> bool:
            return j in cand and j + 1 in cand and not (words[j] | words[j + 1]) & 3 \
                and 0 < words[j + 1] - words[j] < 0x1000 and abs(words[j] - lo - j * 4) < 0x10000
        return any(step(j) and step(j + 1) for j in (i - 2, i - 1, i))

    def records(i: int) -> bool:
        """One of four or more addresses at equal distances: whole words anywhere in
        the game, or any bytes if they follow each other closely."""
        def like(j: int) -> bool:
            return j in cand and not (words[j] & 3 or pair(words[j]))
        def next_to(j: int, k: int) -> bool:
            return j in cand and j + k in cand and 0 < words[j + k] - words[j] < 0x400
        for k in range(2, 17):
            for a in range(i - 3 * k, i + 1, k):
                if all(like(j) for j in range(a, a + 4 * k, k)) or all(next_to(j, k) for j in range(a, a + 3 * k, k)):
                    return True
        return False

    def in_table(i: int) -> bool:
        """In a list of addresses among the code. Code never runs into one: a jump, a
        return or another constant comes first."""
        if not (points_well(i) or not words[i] & 1):
            return False
        a = i
        while a - 1 in cand and a - 1 not in refs:
            a -= 1
        if i == a and i + 1 not in cand:
            return False
        if a - 1 in refs:
            return real(a - 1)
        return ends(a * 2)

    # Data that only looks like addresses (graphics, maps) has as many values
    # just outside the game's own range as inside it.
    inside, outside = {}, {}
    for i, w in enumerate(words):
        if 0x08000000 <= w < 0x0A000000 and not w & 3 and not pair(w):
            d = inside if lo <= w < hi else outside
            d[i // per] = d.get(i // per, 0) + 1
    tables = {p for p, c in inside.items() if c >= 12 and c >= 4 * outside.get(p, 0) or c >= 7 and not outside.get(p, 0)}

    # Lists of (address, size) where every address plus its size is the next address.
    sized, held = set(), set()
    for i in cand:
        if i + 2 in cand and words[i + 2] - words[i] == words[i + 1] > 0:
            sized |= {i, i + 2}
            first, last = (words[i] - lo + 3) // 4, (words[i + 2] - lo) // 4
            held.update(j for j in range(first, last) if j in cand)     # the data itself holds none

    cand -= held

    out = []
    for i in sorted(cand):
        p, w = i // per, words[i]
        ok = i in arm or i in sized or p in code and (i in refs or in_table(i))
        if not ok and p not in pure and not w & 3 and abs(w - lo - i * 4) < 0x400:
            ok = True                       # points right next to itself: too close to be chance
        if not ok and p not in pure and (rising(i) or records(i)):
            ok = True
        if not ok and p not in pure and not w & 3 and abs(w - lo - i * 4) < 0x1000 and 0 < i < n - 1 \
                and words[i - 1] < 0x10000 and words[i + 1] < 0x10000:
            ok = True                       # a record on its own: the address between small numbers
        if not ok and function(i) and (p not in pure or i > 0 and (words[i - 1] in (0, 0xFFFFFFFF) or i * 4 - 4 in out[-1:])) and any(0 <= i + k < n and (words[i + k] == 0 or i + k in cand) for k in (-1, 1)):
            ok = True
        if not ok and p not in pure and not pair(w) and spaced(i) and 4 * outside.get(p, 0) <= inside.get(p, 0):
            ok = True
        if not ok and p in tables and p not in pure and (not pair(w) or near(i, 1)):
            stride = any((i + k) in cand and ((i - k) in cand or (i + 2 * k) in cand)
                         for k in range(-32, 33) if k)
            ok = (points_well(i) or (stride and not w & 1))
        if ok:
            out.append(i * 4)
    # Three or more addresses in a row, close to ones that are known.
    done = set(o // 4 for o in out)
    cand = {i for i in cand if i // per not in pure}
    plain = {i for i in cand if not words[i] & 3 and not pair(words[i])}
    done |= {i for a in plain if a + 1 in plain and a + 2 in plain
             and any(a + k in done for k in range(-8, 11)) for i in (a, a + 1, a + 2)}
    # Gaps in a list of records whose other addresses are known.
    more = True
    while more:
        more = set()
        for i in cand - done:
            if words[i] & 3:
                continue
            for k in range(3, 17):
                rows = [d for d in ((-2 * k, -k), (-k, k), (k, 2 * k)) if i + d[0] in done and i + d[1] in done]
                if any(c and i + c in done and i + c + d[0] in done and i + c + d[1] in done
                       for d in rows for c in range(1 - k, k)):
                    more.add(i)
                    break
        done |= more
    return sorted(i * 4 for i in done)


def hooks(data: bytes, before: bytes) -> List[tuple]:
    """(offset, original 4 bytes) of calls the publisher put into the game's code.

    To make the save chip work in a bigger cart, two routines of the Crash games
    call a few instructions placed just before the game's header. Each begins
    with the two instructions that the call replaced."""
    out = []
    near = min(len(before), 0x100)
    n = min(len(data), 0x100000) // 2
    half = struct.unpack("<%dH" % n, data[:n * 2])
    for i in range(n - 1):
        if half[i] >> 11 == 0x1E and half[i + 1] >> 11 == 0x1F:
            jump = (half[i] & 0x7FF) << 12 | (half[i + 1] & 0x7FF) << 1
            to = i * 2 + 4 + jump - (0x800000 if jump & 0x400000 else 0)
            if -near <= to < 0:
                was = before[len(before) + to:][:4]
                # lsl r0, #16 and lsr rX, r0, #16: the start of both save routines
                if was[:2] == b"\x00\x04" and len(was) == 4 and was[3] == 0x0C:
                    out.append((i * 2, was))
    return out


def relocate(data: bytes, base: int, before: bytes = b"") -> tuple:
    """(the game set for the start of a cartridge, addresses changed, hooks taken out).
    `before` is what the cart holds just before the game."""
    out = bytearray(data)
    hooked = hooks(data, before)
    for o, was in hooked:
        out[o:o + 4] = was
    found = addresses(bytes(out), base)
    for o in found:
        struct.pack_into("<I", out, o, struct.unpack_from("<I", out, o)[0] - base)
    # Crash Bandicoot 2 grew just past 8 MB; cartridges come in powers of two.
    full = MIN_GAME
    while full < len(out):
        full *= 2
    return bytes(out) + b"\xff" * (full - len(out)), len(found), len(hooked)
