"""WBFS, WUA, WUX and WUD images, built here from made-up data and keys."""
import ctypes
import os
import random
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes  # noqa: E402

from romextractor import codecs, containers, crypto, discs, wiiu  # noqa: E402
from romextractor.blob import BytesBlob, FileBlob  # noqa: E402
from romextractor.db import HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402

S = 0x8000
DISC_KEY, COMMON, TITLE_KEY = bytes(range(16)), bytes(range(16, 32)), bytes(range(32, 48))


def enc(key, iv, data):
    e = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return e.update(data) + e.finalize()


def pad(d, n):
    return d + bytes(-len(d) % n)


def noise(n, seed):
    return random.Random(seed).getrandbits(n * 8).to_bytes(n, "big")


def fake_nes(seed):
    body = bytearray(noise(0x8000 + 0x2000, seed))
    body[0x7FFA:0x8000] = struct.pack("<HHH", 0x8000, 0x8000, 0x8000)
    return b"NES\x1a\x02\x01\x01\0" + bytes(8) + bytes(body)


def ctx(ring=None):
    c = containers.Context(ring or crypto.Keyring(), log=lambda m: None)
    return c


def unpack(name, b, c):
    u = next(u for u in containers.REGISTRY if u.name == name)
    assert u.probe(b, c)
    return u.open(b, c)


def scan_path(path, ring=None):
    logs = []
    sc = Scanner(HashDB(), ring or crypto.Keyring(), {"unverified": True}, log=logs.append)
    with tempfile.TemporaryDirectory() as d:
        sc.scan_paths([path])
        return sc.write(os.path.join(d, "out"), dry_run=True)["results"], logs


# ------------------------------------------------------------------ WUA ---
def wua(files, compress=None):
    """files: {"dir/name": bytes}. compress(block) -> smaller bytes, or None to store."""
    tree = {}
    for p, d in files.items():
        node = tree
        *dirs, leaf = p.split("/")
        for x in dirs:
            node = node.setdefault(x, {})
        node[leaf] = d
    names, data, entries = bytearray(), bytearray(), [None]

    def name(n):
        n, at = n.encode(), len(names)
        names.extend(bytes([len(n)]) if len(n) < 0x80 else bytes([len(n) & 0x7F | 0x80, len(n) >> 7]))
        names.extend(n)
        return at

    queue = [(0, 0x7FFFFFFF, tree)]
    while queue:
        slot, no, node = queue.pop(0)
        entries[slot] = struct.pack(">IIII", no, len(entries), len(node), 0)
        for k in sorted(node):
            i = len(entries)
            entries.append(None)
            if isinstance(node[k], dict):
                queue.append((i, name(k), node[k]))
            else:
                entries[i] = struct.pack(">IIII", 0x80000000 | name(k), len(data), len(node[k]), 0)
                data.extend(node[k])
    data = pad(bytes(data), 0x10000)
    body, recs, sizes = bytearray(), bytearray(), []
    for i in range(0, len(data), 0x10000):
        if i // 0x10000 % 16 == 0:
            recs += struct.pack(">Q", len(body))
        c = compress(data[i:i + 0x10000]) if compress else None
        c = c or data[i:i + 0x10000]
        recs += struct.pack(">H", len(c) - 1)
        body += c
    recs += bytes(-len(recs) % 40)
    out, sections = bytearray(), []
    for s in (bytes(body), bytes(recs), bytes(names), b"".join(entries), b"", b""):
        sections += [len(out), len(s)]
        out += s
    total = len(out) + 144
    return bytes(out) + struct.pack(">12Q32sQ", *sections, bytes(32), total) + wiiu.ZAR_TAIL


def zstd_block(d):
    kind, lib = codecs._load_zstd()
    if kind == "py":
        return lib.compress(d)
    lib.ZSTD_compress.restype = ctypes.c_size_t
    lib.ZSTD_compress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    out = ctypes.create_string_buffer(len(d) + 4096)
    n = lib.ZSTD_compress(out, len(out), d, len(d), 3)
    return out.raw[:n]


class Wua(unittest.TestCase):
    FILES = {"0005000010172900_v0/content/a/one.bin": noise(70000, 1),
             "0005000010172900_v0/content/a/" + "n" * 200 + ".bin": noise(300, 2),
             "0005000010172900_v0/content/zeros.bin": bytes(1200000),      # past the first 16 blocks
             "0005000010172900_v0/meta/last.bin": noise(5000, 3)}

    def check(self, raw):
        got = wiiu.wua_files(BytesBlob(raw, "game.wua"))
        self.assertEqual({f.name: f.read() for f in got}, self.FILES)

    def test_stored_blocks_names_and_folders(self):
        self.check(wua(self.FILES))

    def test_zstd_blocks(self):
        if codecs._load_zstd()[0] not in ("py", "lib"):
            self.skipTest("no zstd library")
        raw = wua(self.FILES, zstd_block)
        self.assertLess(len(raw), 200000)
        self.check(raw)

    def test_finds_a_rom(self):
        rom = fake_nes(4)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Game.wua")
            with open(p, "wb") as f:
                f.write(wua({"t/content/rom.bin": rom}))
            rows, _ = scan_path(p)
        self.assertTrue(any(r["system"] == "nes" and r["size"] == len(rom) for r in rows), rows)

    def test_damage_is_reported(self):
        raw = wua(self.FILES)
        c = ctx()
        self.assertEqual(unpack("wua", BytesBlob(raw[100:], "cut.wua"), c), [])
        self.assertIn("cut short", c.warnings[0])


# ------------------------------------------------------------- WUX / WUD ---
def fst(entries, clusters):
    """entries: (is_dir, name, offset or parent, size or end, cluster)."""
    names, table = bytearray(b"\0"), [struct.pack(">IIIHH", 0x01000000, 0, len(entries) + 1, 0, 0)]
    for kind, name, a, b, c in entries:
        table.append(struct.pack(">IIIHH", kind << 24 | len(names), a, b, 0, c))
        names += name.encode() + b"\0"
    cl = b"".join(struct.pack(">IIQIB11x", sec, n, 0, 0, mode) for sec, n, mode in clusters)
    return b"FST\0" + struct.pack(">II", 0x20, len(clusters)) + bytes(20) + cl + b"".join(table) + bytes(names)


def partition(key, table, clusters):
    """clusters: already encrypted bytes, placed from sector 2 on."""
    head = struct.pack(">IIIIIII", wiiu.PART_MAGIC, S, 0, 0, 0, len(table), 1)
    out = pad(head, S) + pad(enc(key, bytes(16), pad(table, 16)), S)
    return out + b"".join(clusters)


def hashed_cluster(key, data):
    import hashlib
    out, blocks = bytearray(), [pad(data[i:i + 0xFC00], 0xFC00) for i in range(0, len(data), 0xFC00)]
    for n, b in enumerate(blocks):
        group = blocks[n // 16 * 16:n // 16 * 16 + 16]
        h = pad(b"".join(hashlib.sha1(x).digest() for x in group), 0x400)
        out += enc(key, bytes(16), h) + enc(key, h[n % 16 * 20:n % 16 * 20 + 16], b)
    return bytes(out)


RAW, HASHED = noise(S * 2 + 777, 5), fake_nes(6) + noise(0xFC00 * 17, 7)     # both cross block limits


def wud():
    tid = bytes.fromhex("0005000010172900")
    tik = bytearray(0x350)
    tik[0x1DC:0x1E4] = tid
    tik[0x1BF:0x1CF] = enc(COMMON, tid + bytes(8), TITLE_KEY)
    si = partition(DISC_KEY, fst([(1, "01", 0, 3, 0), (0, "title.tik", 0, len(tik), 1)], [(0, 1, 0), (2, 1, 0)]),
                   [enc(DISC_KEY, b"\0\1" + bytes(14), pad(bytes(tik), S))])
    raw = enc(TITLE_KEY, b"\0\1" + bytes(14), pad(bytes(0x20) + RAW, S))
    hashed = hashed_cluster(TITLE_KEY, bytes(0x40) + HASHED)
    n_raw = len(raw) // S
    gm = partition(TITLE_KEY, fst(
        [(1, "code", 0, 3, 0), (0, "app.bin", 1, len(RAW), 1), (1, "content", 0, 6, 0),
         (0, "rom.bin", 2, len(HASHED), 2), (0x80, "elsewhere.bin", 0, 50, 2)],
        [(0, 1, 0), (2, n_raw, 1), (2 + n_raw, len(hashed) // S, 2)]), [raw, hashed])
    si_at = 4
    gm_at = si_at + len(si) // S
    toc = bytearray(S)
    toc[:8] = wiiu.TOC_MAGIC + struct.pack(">I", S)
    toc[0x1C:0x20] = struct.pack(">I", 2)
    for i, (n, at) in enumerate(((b"SI", si_at), (b"GM0005000010172900", gm_at))):
        toc[0x800 + i * 0x80:0x880 + i * 0x80] = n.ljust(31, b"\0") + b"\1" + struct.pack(">I", at) + bytes(0x5C)
    disc = b"WUP-P-TEST".ljust(S * 2, b"\0") + pad(struct.pack(">I", wiiu.DISC_MAGIC), S)
    return disc + enc(DISC_KEY, bytes(16), bytes(toc)) + si + gm + bytes(S * 40)


def wux(disc):
    seen, table, body = {}, [], []
    for i in range(0, len(disc), S):
        s = disc[i:i + S]
        if s not in seen:
            seen[s] = len(body)
            body.append(s)
        table.append(seen[s])
    return pad(wiiu.WUX_MAGIC + struct.pack("<IIQQ", S, 0, len(disc), 0)
               + struct.pack("<%dI" % len(table), *table), S) + b"".join(body)


def ring(disc=DISC_KEY, common=COMMON):
    r = crypto.Keyring()
    r.loose = [bytes(16)] + ([disc] if disc else [])
    r.wiiu_common = [common] if common else []
    return r


class Wux(unittest.TestCase):
    def test_sectors_read_back(self):
        disc = wud()
        raw = wux(disc)
        self.assertLess(len(raw), len(disc))
        b = wiiu.WuxBlob(BytesBlob(raw, "g.wux"))
        self.assertEqual(b.read(), disc)
        self.assertEqual(b.read(S - 5, 11), disc[S - 5:S + 6])

    def test_files_decrypt_from_both_kinds(self):
        disc = wud()
        for kind, raw in (("wux", wux(disc)), ("wud", disc)):
            got = {f.name: f.read() for f in unpack(kind, BytesBlob(raw, "g." + kind), ctx(ring()))}
            self.assertEqual(got, {"code/app.bin": RAW, "content/rom.bin": HASHED})

    def test_key_file_beside_the_image(self):
        for name, text in (("Game.key", DISC_KEY), ("game.key", DISC_KEY.hex().encode() + b"\n")):
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "Game.wux")
                with open(p, "wb") as f:
                    f.write(wux(wud()))
                with open(os.path.join(d, name), "wb") as f:
                    f.write(text)
                rows, _ = scan_path(p, ring(disc=None))
            self.assertTrue(any(r["system"] == "nes" for r in rows), rows)

    def test_missing_keys_are_named(self):
        raw = wux(wud())
        for r, want in ((ring(disc=None), "needs this disc's own key"), (ring(common=None), "needs the Wii U common key")):
            c = ctx(r)
            self.assertEqual(unpack("wux", BytesBlob(raw, "g.wux"), c), [])
            self.assertIn(want, c.warnings[0])

    def test_not_compared_with_redump(self):
        """A .wux as big as some other disc isn't called a modified copy of it."""
        from unittest import mock
        from romextractor import scanner
        raw = wux(wud())
        for head, compared in ((raw, False), (b"\1" + raw[1:], True)):
            db, logs = HashDB(), []
            db.disc_sizes = {len(raw)}
            sc = Scanner(db, crypto.Keyring(), {"check_discs": True}, log=logs.append)
            with mock.patch.object(scanner, "WHOLE_LIMIT", 0):
                sc._check_disc(BytesBlob(head, "g.wux"))
            self.assertEqual(any("Redump" in m for m in logs), compared)

    def test_cut_short(self):
        c = ctx(ring())
        self.assertEqual(unpack("wux", BytesBlob(wux(wud())[:-S], "g.wux"), c), [])
        self.assertIn("cut short", c.warnings[0])


class Keys(unittest.TestCase):
    def test_key_files(self):
        with tempfile.TemporaryDirectory() as d:
            otp = bytearray(0x400)
            otp[0x14:0x24], otp[0xE0:0xF0] = TITLE_KEY, COMMON
            for n, data in (("otp.bin", bytes(otp)),
                            ("keys.txt", ("# Cemu\n%s # My game\n" % DISC_KEY.hex()).encode()),
                            ("more.txt", ("wiiu_common_key = %s\n" % TITLE_KEY.hex()).encode())):
                with open(os.path.join(d, n), "wb") as f:
                    f.write(data)
            r = crypto.Keyring()
            for n in ("otp.bin", "keys.txt", "more.txt"):
                r.load_file(os.path.join(d, n))
        self.assertEqual((r.wii_common, r.wiiu_common, r.loose), ([TITLE_KEY], [COMMON, TITLE_KEY], [DISC_KEY]))
        self.assertEqual(r.switch, {})


# ----------------------------------------------------------------- WBFS ---
def wbfs(disc, shift=21):
    wb = 1 << shift
    n = (143432 * 2 * S + wb - 1) // wb
    table, body = [0] * n, []
    for i in range(0, len(disc), wb):
        if any(disc[i:i + wb]):
            table[i // wb] = len(body) + 1
            body.append(pad(disc[i:i + wb], wb))
    head = b"WBFS" + struct.pack(">IBBBB", (len(body) + 1) * wb >> 9, 9, shift, 1, 0) + b"\1"
    return pad(pad(head, 512) + disc[:0x100] + struct.pack(">%dH" % n, *table), wb) + b"".join(body)


class Wbfs(unittest.TestCase):
    def setUp(self):
        d = bytearray(7 << 20)                      # blocks 1 and 2 are empty and left out
        d[:0x100] = noise(0x100, 8)
        d[0x18:0x1C] = struct.pack(">I", discs.WII_MAGIC)
        d[6 << 20:7 << 20] = noise(1 << 20, 9)
        self.disc = bytes(d)

    def test_reads_back(self):
        raw = wbfs(self.disc)
        img, = discs.wbfs_images(BytesBlob(raw, "Game.wbfs"))
        self.assertEqual(img.read(0, len(self.disc)), self.disc)
        self.assertEqual(img.name, "Game [wbfs].iso")

    def test_split_files(self):
        raw = wbfs(self.disc)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Game.wbfs")
            for i, at in enumerate(range(0, len(raw), 3000000)):
                with open(p if not i else p[:-1] + str(i), "wb") as f:
                    f.write(raw[at:at + 3000000])
            c, b = ctx(), FileBlob(p)
            img, = unpack("wbfs", b, c)
            self.assertEqual(img.read(0, len(self.disc)), self.disc)
            self.assertEqual(img.fs_path(), p)
            _, logs = scan_path(d)                  # the later parts aren't scanned on their own
            self.assertEqual(sum(m.startswith("Scanning ") for m in logs), 1)
            for x in c.open_files + [b]:
                x.close()
            os.remove(p[:-1] + "1")
            c = ctx()
            self.assertEqual(unpack("wbfs", FileBlob(p), c), [])
            self.assertIn("missing", c.warnings[0])


if __name__ == "__main__":
    unittest.main()
