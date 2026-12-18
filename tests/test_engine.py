"""Engine tests. Synthetic containers are built here so no game data is
needed; tests that use real ROMs from ~/Games are skipped when absent.

Run:  /usr/bin/python3 -m unittest discover -s tests -v
"""
import io
import hashlib
import os
import plistlib
import random
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from romextractor import app, codecs, crypto, detect, modules  # noqa: E402
from romextractor.blob import BytesBlob, FileBlob  # noqa: E402
from romextractor.db import HashDB  # noqa: E402
from romextractor.scanner import Scanner  # noqa: E402

GAMES = os.path.expanduser("~/Games")
EMERALD = os.path.join(GAMES, "Pokemon - Emerald Version (USA, Europe).gba")
Z64 = os.path.join(GAMES, "Retroid - Transfer Folder/To-RP5/baserom.us.z64")

_DB = None


def full_db():
    global _DB
    if _DB is None:
        colls = modules.load_collections(log=lambda m: None)
        _DB = app.build_database(app.DEFAULTS, colls, log=lambda m: None)
    return _DB


def scan(data_or_path, name="input.bin", db=None, **opts):
    """Scan bytes (written to a temp file) or a path; return result rows."""
    sc = Scanner(db or HashDB(), crypto.Keyring(), dict({"unverified": True}, **opts), log=lambda m: None)
    with tempfile.TemporaryDirectory() as d:
        if isinstance(data_or_path, (bytes, bytearray)):
            p = os.path.join(d, name)
            with open(p, "wb") as f:
                f.write(data_or_path)
        else:
            p = data_or_path
        sc.scan_paths([p])
        return sc.write(os.path.join(d, "out"), dry_run=True)["results"]


def m2_pack(data, name, seed="25G/xpvTbsb+6"):
    """An M2 "*.m" file: mdf header, zlib, XOR key from the seed + file name."""
    from romextractor import marchive
    key = marchive._key(seed, name, 64)
    z = zlib.compress(data)
    return b"mdf\0" + struct.pack("<I", len(data)) + bytes(a ^ key[i % 64] for i, a in enumerate(z))


def psb_archive(file_info):
    """A minimal PSB v3 document {"id": "archive", "version": 1, "file_info": {...}}."""
    names = ["file_info", "id", "version"] + sorted(file_info)
    vals, tree, nodes = {0: 1}, {0: 0}, {(): 0}
    tails = []
    nxt = [1]

    def node_for(prefix):
        if prefix not in nodes:
            parent = node_for(prefix[:-1])
            idx = vals[parent] + prefix[-1]
            nodes[prefix], tree[idx] = idx, parent
            nxt[0] += 300
            vals[idx] = nxt[0]
        return nodes[prefix]
    for n in names:
        b = tuple(n.encode())
        last = node_for(b)
        term = vals[last]                      # terminating "\0" child
        tree[term] = last
        vals[term] = len(tails)
        tails.append(term)
    size = max(max(tree), max(vals)) + 1

    def uarr(xs):
        return bytes([16]) + struct.pack("<I", len(xs)) + bytes([16]) + b"".join(struct.pack("<I", x) for x in xs)
    strings = ["archive"]

    def val(v):
        if isinstance(v, str):
            return bytes([21, strings.index(v)])
        if isinstance(v, int):
            return bytes([8]) + struct.pack("<i", v)
        if isinstance(v, list):
            parts = [val(x) for x in v]
            offs = [sum(len(q) for q in parts[:i]) for i in range(len(parts))]
            return bytes([32]) + uarr(offs) + b"".join(parts)
        keys = sorted(v)
        parts = [val(v[k]) for k in keys]
        offs = [sum(len(q) for q in parts[:i]) for i in range(len(parts))]
        return bytes([33]) + uarr([names.index(k) for k in keys]) + uarr(offs) + b"".join(parts)
    root = val({"id": "archive", "version": 1, "file_info": file_info})
    keys = uarr([vals.get(i, 0) for i in range(size)]) + uarr([tree.get(i, 0) for i in range(size)]) + uarr(tails)
    sblob = b"archive\0"
    soffs = uarr([0])
    hdr_len = 8 + 36
    keys_off = hdr_len
    str_offs_off = keys_off + len(keys)
    str_blob = str_offs_off + len(soffs)
    root_off = str_blob + len(sblob)
    hdr = b"PSB\0" + struct.pack("<HH", 3, 0) + struct.pack("<9I", keys_off, keys_off, str_offs_off, str_blob,
                                                               root_off, root_off, root_off, root_off, 0)
    return hdr + keys + soffs + sblob + root


def nds(files):
    """A minimal DS cartridge with a flat NitroFS."""
    from romextractor import containers
    hdr = bytearray(0x200)
    hdr[:12] = b"TESTCART\0\0\0\0"
    fnt = bytearray(struct.pack("<IHH", 8, 0, 1))
    for name, _ in files:
        fnt += bytes([len(name)]) + name.encode()
    fnt += b"\0"
    fnt_off = 0x200
    fat_off = fnt_off + len(fnt)
    data_off = fat_off + 8 * len(files)
    fat, blob, pos = b"", b"", data_off
    for _, d in files:
        fat += struct.pack("<II", pos, pos + len(d))
        blob += d
        pos += len(d)
    struct.pack_into("<IIII", hdr, 0x40, fnt_off, len(fnt), fat_off, len(fat))
    struct.pack_into("<H", hdr, 0x15E, containers._crc16(bytes(hdr[:0x15E])))
    return bytes(hdr) + bytes(fnt) + fat + blob


# ----------------------------------------------------------- builders ---
def fake_nes(prg_banks=2, chr_banks=1, seed=1):
    r = random.Random(seed)
    hdr = b"NES\x1a" + bytes([prg_banks, chr_banks]) + bytes(10)
    return hdr + bytes(r.getrandbits(8) for _ in range(prg_banks * 16384 + chr_banks * 8192))


def fake_gb(seed=2):
    r = random.Random(seed)
    rom = bytearray(r.getrandbits(8) for _ in range(32768))
    logo = bytes.fromhex("CEED6666CC0D000B03730083000C000D0008111F8889000EDCCC6EE6DDDDD999BBBB67636E0EECCCDDDC999FBBB9333E")
    rom[0x104:0x134] = logo
    rom[0x134:0x143] = b"TESTGAME".ljust(15, b"\0")
    rom[0x147] = 0
    rom[0x148] = 0
    chk = 0
    for b in rom[0x134:0x14D]:
        chk = (chk - b - 1) & 0xFF
    rom[0x14D] = chk
    return bytes(rom)


def yaz0_literal(data):
    out = bytearray(b"Yaz0" + struct.pack(">I", len(data)) + bytes(8))
    for i in range(0, len(data), 8):
        out.append(0xFF)
        out += data[i:i + 8]
    return bytes(out)


def prs_literal(data):
    out, bits, nbits, cmd_pos, payload = bytearray(), 0, 0, 0, bytearray()
    groups = []
    # emit 1-bits for literals, then the end marker 0,1 + word 0
    seq = [(1, bytes([b])) for b in data] + [(0, b""), (1, b"\0\0")]
    for bit, extra in seq:
        if nbits == 0:
            cmd_pos = len(out)
            out.append(0)
        out[cmd_pos] |= bit << nbits
        nbits = (nbits + 1) % 8
        out += extra
    return bytes(out)


def rarc(files):
    """Minimal RARC with one directory node."""
    names = b".\0..\0" + b"".join(n.encode() + b"\0" for n, _ in files)
    ents, data, noff = bytearray(), bytearray(), 5
    for i, (n, d) in enumerate(files):
        ents += struct.pack(">HHHHII", i, 0, 0x1100, noff, len(data), len(d)) + bytes(4)
        noff += len(n) + 1
        data += d + bytes((-len(d)) % 32)
    nodes = b"ROOT" + struct.pack(">IHHI", 0, 0, len(files), 0)
    node_off = 0x40 - 0x20
    ent_off = node_off + 0x20 + 16
    ent_off += (-ent_off) % 32
    str_off = ent_off + len(ents)
    str_off += (-str_off) % 32
    data_off = str_off + len(names)
    data_off += (-data_off) % 32
    h = bytearray(0x40)
    h[0:4] = b"RARC"
    struct.pack_into(">II", h, 4, 0x20 + data_off + len(data), 0x20)
    struct.pack_into(">I", h, 0x0C, data_off)
    struct.pack_into(">IIIIII", h, 0x20, 1, node_off, len(files), ent_off, len(names), str_off)
    body = bytearray(data_off + 0x20)
    body[0:0x40] = h
    body[0x20 + node_off:0x20 + node_off + len(nodes)] = nodes
    body[0x20 + ent_off:0x20 + ent_off + len(ents)] = ents
    body[0x20 + str_off:0x20 + str_off + len(names)] = names
    return bytes(body) + bytes(data)


def gcm(files):
    """Minimal GameCube disc image with files in the root of the FST."""
    names = b"".join(n.encode() + b"\0" for n, _ in files)
    fst_off = 0x2000
    fst_size = 12 * (len(files) + 1) + len(names)
    data_off = (fst_off + fst_size + 0x7FFF) & ~0x7FFF
    fst = bytearray(struct.pack(">III", 0x01000000, 0, len(files) + 1))
    pos, noff, blobs = data_off, 0, bytearray()
    for n, d in files:
        fst += struct.pack(">III", noff, pos, len(d))
        noff += len(n) + 1
        pad = bytes((-len(d)) % 0x8000)
        blobs += d + pad
        pos += len(d) + len(pad)
    fst += names
    img = bytearray(data_off)
    img[0:6] = b"GAFE01"
    struct.pack_into(">I", img, 0x1C, 0xC2339F3D)
    struct.pack_into(">III", img, 0x420, 0, fst_off, fst_size)
    img[fst_off:fst_off + len(fst)] = fst
    return bytes(img) + bytes(blobs)


# -------------------------------------------------------------- tests ---
class Codecs(unittest.TestCase):
    def test_yaz0(self):
        d = bytes(range(256)) * 9 + b"tail"
        self.assertEqual(codecs.yaz0_decompress(yaz0_literal(d)), d)

    def test_prs(self):
        d = b"Sonic the Hedgehog Game Gear ROM" * 5
        self.assertEqual(codecs.prs_decompress(prs_literal(d)), d)

    def test_pie_roundtrip(self):
        key = codecs.PIE_KEYS[next(iter(codecs.PIE_KEYS))]
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_STORED) as z:
            z.writestr("roms/test.nes", fake_nes())
        plain = zbuf.getvalue()
        enc = codecs.pie_decrypt_range(plain, 0, key)      # XOR stream: same op
        self.assertEqual(codecs.pie_find_key(enc[:4]), key)
        self.assertEqual(codecs.pie_decrypt_range(enc[1000:2000], 1000, key), plain[1000:2000])

    def test_smc_dat(self):
        plain = bytearray(random.Random(5).getrandbits(8) for _ in range(5000))
        shuffled = bytearray(plain)
        size, se, k = len(shuffled), 156, 0
        while k < size:
            if k + se >= size:
                se = size - k - 1
            j = 0
            while j * 3 < se:
                shuffled[k + j], shuffled[k + se - j] = shuffled[k + se - j], shuffled[k + j]
                j += 1
            k += 157
        lz = bytearray()
        for i in range(0, len(shuffled), 8):
            lz.append(0xFF)
            lz += shuffled[i:i + 8]
        buf = bytearray(struct.pack("<I", len(lz) + 4)) + lz
        for j in range(4, len(buf)):
            buf[j] ^= 0x54
        swapend = 0x702
        i = 0
        while 3 * i < swapend:
            buf[i], buf[swapend - i] = buf[swapend - i], buf[i]
            i += 1
        self.assertEqual(codecs.smc_dat_decompress(bytes(buf)), bytes(plain))

    def test_qd_to_fds(self):
        side = bytearray(0x10000)
        side[0:0x38] = b"\x01*NINTENDO-HVC*" + bytes(0x38 - 15)
        p = 0x3A
        side[p:p + 2] = b"\x02\x01"
        p += 4
        hdr = bytearray(16)
        hdr[0] = 3
        hdr[0xD:0xF] = struct.pack("<H", 4)
        side[p:p + 16] = hdr
        p += 18
        side[p:p + 5] = b"\x04ABCD"
        fds = codecs.qd_to_fds(bytes(side))
        self.assertEqual(len(fds), 65500)
        self.assertEqual(fds[0x38:0x3A], b"\x02\x01")
        self.assertEqual(fds[0x3A], 3)
        self.assertEqual(fds[0x4A:0x4F], b"\x04ABCD")


class Detection(unittest.TestCase):
    def test_nes_inside_noise(self):
        rom = fake_nes()
        blob = os.urandom(12345) + rom + os.urandom(999)
        rows = scan(blob, "savestate.p2s")
        self.assertTrue(any(r["system"] == "nes" and r["size"] == len(rom) for r in rows), rows)

    def test_gb_inside_noise(self):
        rom = fake_gb()
        rows = scan(os.urandom(4096) + rom + os.urandom(100), "memory.dmp")
        self.assertTrue(any(r["system"] in ("gb", "gbc") for r in rows), rows)

    def test_gcm_rarc_yaz0_nes(self):
        """Animal Crossing layout: disc -> famicom.arc (RARC) -> Yaz0 -> NES."""
        rom = fake_nes(seed=9)
        arc = rarc([("game01.szs", yaz0_literal(rom))])
        disc = gcm([("famicom.arc", arc), ("opening.bnr", os.urandom(6000))])
        rows = scan(disc, "Animal Crossing.iso")
        self.assertTrue(any(r["system"] == "nes" and r["size"] == len(rom) for r in rows), rows)
        self.assertIn("famicom.arc", rows[0]["sources"][0])

    def test_ciso_gamecube(self):
        """Compact ISO: only used blocks stored, unused ones read as zeros."""
        rom = fake_nes(seed=11)
        disc = gcm([("pad.bin", bytes(0x30000)), ("game.nes", rom)])
        bs = 0x8000
        disc += bytes((-len(disc)) % bs)
        blocks = [disc[i:i + bs] for i in range(0, len(disc), bs)]
        used = [any(b) for b in blocks]
        hdr = b"CISO" + struct.pack("<I", bs) + bytes(used) + bytes(0x8000 - 8 - len(used))
        ciso = hdr + b"".join(b for b, u in zip(blocks, used) if u)
        self.assertLess(len(ciso), len(disc) + 0x8000)
        rows = scan(ciso, "game.ciso")
        self.assertTrue(any(r["system"] == "nes" and r["size"] == len(rom) for r in rows), rows)

    def test_rvz_gamecube(self):
        """Dolphin RVZ: raw, packed (filler left out) and empty groups."""
        rom = fake_nes(seed=12)
        disc = bytearray(gcm([("game.nes", rom)]))
        chunk = 0x8000
        disc += bytes((-len(disc)) % chunk) + bytes(chunk)          # a trailing all-zero group
        groups, data = [], bytearray()
        base = 0x48 + 0xDC
        for i in range(0, len(disc), chunk):
            g = bytes(disc[i:i + chunk])
            if not any(g):
                groups.append((0, 0, 0))
                continue
            if i == 0:   # packed: real bytes up to 0x2400, then filler (zeros here)
                packed = struct.pack(">I", 0x2400) + g[:0x2400]
                packed += struct.pack(">I", 0x80000000 | (chunk - 0x2400)) + bytes(68)
                assert not any(g[0x2400:])
                body, psize = packed, len(packed)
            else:
                body, psize = g, 0
            off = base + len(data)
            data += body + bytes((-len(body)) % 4)
            groups.append((off >> 2, len(body), psize))
        raw_tab = struct.pack(">QQII", 0x80, len(disc) - 0x80, 0, len(groups))
        grp_tab = b"".join(struct.pack(">III", *g) for g in groups)
        tables_off = base + len(data)
        h2 = bytearray(0xDC)
        struct.pack_into(">IIiI", h2, 0, 1, 0, 0, chunk)
        h2[16:0x90] = disc[:0x80]
        struct.pack_into(">IQI", h2, 0xB4, 1, tables_off, len(raw_tab))
        struct.pack_into(">IQI", h2, 0xC4, len(groups), tables_off + len(raw_tab), len(grp_tab))
        h1 = bytearray(0x48)
        h1[0:4] = b"RVZ\x01"
        struct.pack_into(">III", h1, 4, 0x01000000, 0x00030000, len(h2))
        struct.pack_into(">QQ", h1, 0x24, len(disc), 0)
        rvz = bytes(h1) + bytes(h2) + bytes(data) + raw_tab + grp_tab
        from romextractor import discs
        img = discs.rvz_image(BytesBlob(rvz, "t.rvz"))
        self.assertEqual(img.read(0, len(disc)), bytes(disc))
        rows = scan(rvz, "game.rvz")
        self.assertTrue(any(r["system"] == "nes" and r["size"] == len(rom) for r in rows), rows)

    def test_sega_cpt_tables_and_roundtrip(self):
        """.CPT: Blowfish tables from pi, 4-round decrypt of 16-round-keyed data."""
        import struct
        from romextractor import sega_cpt
        p, s = sega_cpt._pi_tables()
        self.assertEqual((p[0], p[17], s[0][0], s[3][255]),
                         (0x243F6A88, 0x8979FB1B, 0xD1310BA6, 0x3AC372E6))
        key = bytes(range(16))
        bf = sega_cpt._Blowfish(key)
        plain = struct.unpack("<4I", b"PRS-test-block!!")
        # encrypt with the inverse of decrypt_words (rounds 2..n+1 forwards)
        enc = []
        for k in range(0, 4, 2):
            l, r = plain[k + 1] ^ bf.P[1], plain[k] ^ bf.P[0]
            for i in range(2, bf.n + 2):
                l, r = r, l
                r ^= bf._f(l)
                l ^= bf.P[i]
            enc += [l, r]
        blob = bytes(16) + key + bytes(32) + struct.pack("<4I", *enc) + b"xyz"
        self.assertEqual(sega_cpt.decrypt(blob), b"PRS-test-block!!xyz")

    def test_namco_fc_decoder(self):
        """Star Fox Assault's Famicom packer: prefix code over a 329-byte table."""
        import random
        from romextractor import namco_fc
        rnd = random.Random(5)
        table = bytes(rnd.randrange(256) for _ in range(256))
        want = bytes(rnd.choice(table[:73]) for _ in range(3000))
        bits = []
        for b in want:
            i = table.index(b)
            if i == 0:
                bits += [0, 0, 0]
            elif i < 9:
                bits += [0, 0, 1] + [(i - 1) >> k & 1 for k in (2, 1, 0)]
            else:
                bits += [0, 1] + [(i - 9) >> k & 1 for k in range(5, -1, -1)]
        bits += [0] * (-len(bits) % 8)
        stream = bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))
        seed, u = 0x4C, table[::-1]
        head = bytes([(u[0] - seed) & 255] + [(u[i] - u[i - 1]) & 255 for i in range(1, 256)])
        sec = bytes(7) + head + stream + bytes(80)
        self.assertEqual(namco_fc.decode(sec, 7, len(want), seed, 0, 0), want)

    def test_gb_boot_rom_inside_bigger_file(self):
        """A known GB boot ROM inside another file is saved as BIOS; a dummy
        cartridge header next to it is not reported as a game."""
        from romextractor import bios
        boot = bytes.fromhex("31FEFFAF21FF9F32CB7C20FB") + bytes(244)
        md5 = hashlib.md5(boot).hexdigest()
        bios.KNOWN[md5] = ("test_boot.bin", "gb", "Test GB boot ROM")
        try:
            rows = scan(os.urandom(5000) + boot + os.urandom(3000), "emu.bin")
        finally:
            del bios.KNOWN[md5]
        self.assertTrue(any(r["status"] == "bios" and r["size"] == 256 for r in rows), rows)

    def test_bios_library_finds_embedded_copy(self):
        """A file from a reference BIOS folder is found inside another file."""
        import tempfile
        from romextractor import bios
        ref = os.urandom(4096)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "Nintendo Game Boy"))
            with open(os.path.join(d, "Nintendo Game Boy", "boot.bin"), "wb") as f:
                f.write(ref)
            lib = bios.BiosLibrary.build([d], None)
            self.assertEqual(lib.count, 1)
            for shift in range(4):        # any alignment
                host = os.urandom(1000 + shift) + ref + os.urandom(777)
                hits = list(lib.search(host))
                self.assertEqual([(o, e["system"]) for o, e in hits], [(1000 + shift, "gb")])

    def test_splice_from_module(self):
        """A module's splice table cuts a headerless ROM out of an executable."""
        from romextractor.db import Entry
        prg = os.urandom(0x8000)
        rom = bytes.fromhex("4E45531A020000000000000000000000") + prg
        crc = "%08X" % (zlib.crc32(rom) & 0xFFFFFFFF)
        exe = os.urandom(0x1234) + prg + os.urandom(999)
        coll = modules.Collection({"id": "t", "splices": [{"file": "game.exe", "size": len(exe), "games": [
            {"name": "Test Game (USA)", "system": "nes", "crc": crc, "header": "4E45531A020000000000000000000000",
             "sections": [["0x1234", "0x8000"]]}]}]}, "/x/t.json")
        db = HashDB()
        db.add([Entry(int(crc, 16), len(rom), None, None, "Test Game (USA)", "Test Game (USA).nes", "nes",
                      False, "module t")], "module t")
        sc = Scanner(db, crypto.Keyring(), {"unverified": True}, log=lambda m: None, modules=[coll])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "game.exe")
            with open(p, "wb") as fh:
                fh.write(exe)
            sc.scan_paths([p])
            rows = sc.write(os.path.join(d, "out"), dry_run=True)["results"]
        self.assertIn(("Test Game (USA)", "verified"), [(r["name"], r["status"]) for r in rows])

    def test_m2_marchive_collection(self):
        nes = fake_nes(seed=7)
        rom_m = m2_pack(nes, "contra.nes.m")
        bin_data = bytes(2048) + rom_m
        index = {"system/roms/contra.nes.m": [2048, len(rom_m)]}
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "alldata.psb.m"), "wb") as f:
                f.write(m2_pack(psb_archive(index), "alldata.psb.m"))
            with open(os.path.join(d, "alldata.bin"), "wb") as f:
                f.write(bin_data)
            rows = scan(os.path.join(d, "alldata.psb.m"))
        self.assertTrue(any(r["sha1"] == hashlib.sha1(nes).hexdigest() for r in rows), rows)

    def test_nds_nitrofs(self):
        nes = fake_nes(seed=8)
        rows = scan(nds([("readme.txt", b"hi"), ("game.nes", nes)]), "cart.nds")
        self.assertTrue(any(r["sha1"] == hashlib.sha1(nes).hexdigest() for r in rows), rows)

    def test_patched_bios_restored_mid_file(self):
        from romextractor import bios
        orig = bytes(range(256)) * 64
        patched = bytearray(orig)
        patched[0x340] ^= 0xFF
        pm = hashlib.md5(bytes(patched)).hexdigest()
        bios.PATCHED[pm] = (len(orig), [(0x340, orig[0x340])], hashlib.md5(orig).hexdigest())
        try:
            self.assertEqual(bios.restore_patched(bytes(patched)), orig)
        finally:
            del bios.PATCHED[pm]

    def test_rpf_and_named_blob(self):
        nes = fake_nes(seed=9)
        ent = struct.pack("<I", len(nes)) + bytes(16) + b"game.nes".ljust(64, b"\0")
        body = ent + nes
        rpf = struct.pack("<II", 64 + len(body), 1) + bytes(56) + body
        rows = scan(rpf, "pack.rpf")
        self.assertTrue(any(r["sha1"] == hashlib.sha1(nes).hexdigest() for r in rows), rows)
        name = b"Bomberman.nes"
        wrapped = struct.pack("<I", len(name)) + name.ljust(16, b"\0") + struct.pack("<I", len(nes)) + nes
        from romextractor import containers
        b = BytesBlob(wrapped, "bomb.bin")
        self.assertTrue(containers._named_blob_probe(b, None))
        self.assertEqual(containers._named_blob_open(b, None)[0].read(0, len(nes)), nes)

    def test_unityfs_bundle(self):
        nes = fake_nes(seed=10)
        info = bytes(16) + struct.pack(">i", 1) + struct.pack(">IIH", len(nes), len(nes), 0)
        info += struct.pack(">i", 1) + struct.pack(">qqI", 0, len(nes), 4) + b"CAB-test\0"
        hdr = b"UnityFS\0" + struct.pack(">I", 6) + b"5.x.x\0" + b"2020.3.1f1\0"
        total = len(hdr) + 20 + len(info) + len(nes)
        bundle = hdr + struct.pack(">qIII", total, len(info), len(info), 0) + info + nes
        rows = scan(bundle, "rom.bundle")
        self.assertTrue(any(r["sha1"] == hashlib.sha1(nes).hexdigest() for r in rows), rows)
        self.assertEqual(codecs.lz4_block_decompress(bytes([0x44]) + b"abcd" + bytes([4, 0]), 12), b"abcd" * 3)

    def test_kvq_roundtrip(self):
        from romextractor import containers
        rom = bytearray(os.urandom(0x4000))
        rom[0x100:0x110] = b"SEGA MEGA DRIVE "
        key = containers._KVQ_KEYS[0]
        enc = bytearray(8)
        for i, v in enumerate(rom):
            enc.append((((v + 6 + 3 * i) & 0xFF) ^ key[i % len(key)] ^ 0x80))
        self.assertEqual(containers.kvq_decode(bytes(enc), key), bytes(rom))

    def test_yay0(self):
        # literal "ABC", then a back-reference copying 6 bytes from distance 3
        mask = (0b1110 << 28).to_bytes(4, "big")
        link = ((6 - 2) << 12 | (3 - 1)).to_bytes(2, "big")
        hdr = b"Yay0" + (9).to_bytes(4, "big")
        link_off, chunk_off = 16 + 4, 16 + 4 + 2
        data = hdr + link_off.to_bytes(4, "big") + chunk_off.to_bytes(4, "big") + mask + link + b"ABC"
        self.assertEqual(codecs.yay0_decompress(data), b"ABCABCABC")

    def test_release_and_versioned_coverage(self):
        from romextractor import releases
        hdr = bytearray(0x440)
        hdr[:6] = b"GAFE01"
        hdr[7] = 1
        hdr[0x1C:0x20] = (0xC2339F3D).to_bytes(4, "big")
        r = releases.from_blob(BytesBlob(bytes(hdr), "x.iso"))
        self.assertEqual((r["id"], r["region"], r["rev"]), ("GAFE01", "USA", 1))
        coll = modules.Collection({"id": "ac", "expected": ["A (Europe)"], "versions": [
            {"label": "USA", "ids": ["GAFE01"], "expected": ["A (USA)"], "tested": True}]}, "/x/ac.json")
        cov = modules.coverage(coll, [{"name": "A (USA)", "status": "verified", "sources": []}], [r])
        self.assertEqual((cov["found"], cov["total"], cov["version"]), (1, 1, "USA"))

    def test_update_version_compare(self):
        from romextractor import update
        self.assertEqual(update._ver("v0.0.10"), (0, 0, 10))
        self.assertGreater(update._ver("v0.1.0"), update._ver("v0.0.9"))
        self.assertIsNone(update._ver("nightly"))

    def test_zip_and_bplist(self):
        rom = fake_gb(seed=3)
        pl = plistlib.dumps({"$objects": [{"Aladdin.gb": rom}]}, fmt=plistlib.FMT_BINARY)
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Bundle/game.mbundle", pl)
        rows = scan(zbuf.getvalue(), "pack.zip")
        self.assertTrue(any(r["system"] in ("gb", "gbc") for r in rows), rows)

    def test_zlib_embedded(self):
        rom = fake_nes(seed=4)
        rows = scan(os.urandom(777) + zlib.compress(rom) + os.urandom(55), "data.bin")
        self.assertTrue(any(r["system"] == "nes" and r["size"] == len(rom) for r in rows), rows)

    def test_prs_file(self):
        rom = fake_gb(seed=6)
        rows = scan(prs_literal(rom), "sonic.prs")
        self.assertTrue(any(r["system"] in ("gb", "gbc") for r in rows), rows)


class Modules(unittest.TestCase):
    def test_all_collections_load(self):
        colls = modules.load_collections(log=self.fail)
        ids = {c.id for c in colls}
        for want in ("animal-crossing-gc", "disney-classic-games", "colecovision-flashback",
                     "sonic-mega-collection", "pokemon-channel", "kirby-dream-collection", "bios"):
            self.assertIn(want, ids)
        self.assertNotIn("sega-mega-drive-mini", ids)

    def test_coleco_auto(self):
        modules.load_collections(log=lambda m: None)   # registers the AUTO unpacker
        auto = bytearray(os.urandom(0xB9540))
        rows = scan(bytes(auto), "AUTO")
        self.assertEqual(len(rows), 40)
        self.assertTrue(all(r["system"] == "coleco" for r in rows))

    def test_coverage(self):
        c = next(c for c in modules.load_collections() if c.id == "animal-crossing-gc")
        row = {"name": "Excitebike (Japan, USA) (En) (Animal Crossing)", "status": "verified"}
        cov = modules.coverage(c, [dict(row, sources=["Animal Crossing (USA).iso › famicom.arc"])])
        self.assertTrue(cov["active"])
        self.assertEqual(cov["found"], 1)
        # One shared title from some other input doesn't make the module show up.
        self.assertFalse(modules.coverage(c, [dict(row, sources=["x/famicom.arc"])])["active"])


class Logs(unittest.TestCase):
    def test_scan_log(self):
        import tempfile
        from unittest import mock
        from romextractor import app
        d = tempfile.mkdtemp()
        with mock.patch.object(app, "logs_dir", lambda: d), mock.patch.object(app, "LOGS_KEPT", 3):
            for i in range(5):
                lines = []
                log = app.ScanLog(lines.append)
                home = os.path.expanduser("~")
                log("Scanning %s/Games/a.iso" % home)
                log("Scanning %s-other/b.iso" % home)
                log.close()
                log("after close")          # still shown, never an error
            self.assertEqual(lines[0], "Scanning ~/Games/a.iso")
            self.assertEqual(lines[1], "Scanning %s-other/b.iso" % home)
            self.assertEqual(open(log.path, encoding="utf-8").read().splitlines(), lines[:2])
            self.assertEqual(len(os.listdir(d)), 3)
            self.assertIn(os.path.basename(log.path), os.listdir(d))


class Libraries(unittest.TestCase):
    def _tree(self, layout):
        import tempfile
        root = tempfile.mkdtemp()
        for folder, files in layout.items():
            os.makedirs(os.path.join(root, folder), exist_ok=True)
            for f in files:
                open(os.path.join(root, folder, f), "wb").write(b"x" * 32)
        return root

    def _plan(self, root):
        from romextractor import library
        return library.plan(root, modules.load_collections(log=lambda m: None), log=lambda m: None)

    def test_esde(self):
        r = self._plan(self._tree({"roms/gc": ["Animal Crossing (USA, Canada).rvz", "Other Game (USA).rvz"],
                                   "roms/nes": ["Excitebike (Japan, USA) (En).nes"], "roms/gc/media": []}))
        self.assertEqual(r["kind"], "es-de")
        self.assertEqual([g["collections"] for g in r["games"]], [["animal-crossing-gc"]])
        self.assertEqual(r["skipped"][0]["system"], "nes")

    def test_launchbox(self):
        r = self._plan(self._tree({"Games/Nintendo Wii": ["Kirby's Dream Collection - Special Edition (USA).iso"],
                                   "Games/Nintendo GameCube": []}))
        self.assertEqual(r["kind"], "launchbox")
        self.assertEqual(r["games"][0]["collections"], ["kirby-dream-collection"])

    def test_maker_system(self):
        r = self._plan(self._tree({"Nintendo - Nintendo GameCube": ["Legend of Zelda, The - Collector's Edition (Europe).iso"],
                                   "Sony - PlayStation 2": ["Sonic Mega Collection Plus (Europe).iso"],
                                   "Nintendo - Nintendo DS": ["Metroid Prime - Hunters (Europe).nds"],
                                   "Windows": []}))
        self.assertEqual(r["kind"], "no-intro")
        got = {g["system"]: g["collections"] for g in r["games"]}
        self.assertEqual(got, {"gc": ["zelda-collectors-edition"], "ps2": ["sonic-mega-collection-plus"]})


@unittest.skipUnless(os.path.exists(EMERALD), "real GBA ROM not present")
class RealData(unittest.TestCase):
    def test_gba_in_fake_savestate_is_verified(self):
        with open(EMERALD, "rb") as f:
            rom = f.read()
        rows = scan(os.urandom(0x1234) + rom + os.urandom(0x4321), "emerald.state", db=full_db())
        v = [r for r in rows if r["status"] == "verified"]
        self.assertEqual(len(v), 1, rows)
        self.assertEqual(v[0]["name"], "Pokemon - Emerald Version (USA, Europe)")

    @unittest.skipUnless(os.path.exists(Z64), "real N64 ROM not present")
    def test_n64_byteswapped_in_dol(self):
        with open(Z64, "rb") as f:
            rom = f.read()
        v64 = codecs.byteswap16(rom)
        rows = scan(os.urandom(0x900) + v64, "main.dol", db=full_db())
        self.assertTrue(any(r["status"] == "verified" and r["system"] == "n64" for r in rows), rows)
