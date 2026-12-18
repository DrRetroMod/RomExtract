"""The scan engine: recursively unpack inputs, fingerprint ROMs, confirm them
by hash, and write verified files (plus clearly-labelled unverified ones)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import zlib
from typing import Callable, Dict, List, Optional

from . import bios as bios_mod
from . import releases
from . import containers, detect, nesheader
from .blob import Blob, BytesBlob, FileBlob
from .crypto import Keyring
from .db import Entry, HashDB, is_reference, not_no_intro as _not_no_intro
from .systems import HEADERLESS, SYSTEMS, system_ext, system_name

WHOLE_LIMIT = 96 << 20        # whole-blob hash check up to this size
RAW_SCAN_LIMIT = 8 << 30      # signature scan blobs up to this size
WEAK_LIMIT = 64 << 20
FIX_OPTIONS = {
    "fix_headers": "header fixes",
    "fix_padding": "padding of trimmed ROMs",
    "fix_bios": "BIOS restores",
    "fix_edits": "undoing known collection edits",
    "derive_bios": "derived BIOS files",
    "reconstruct": "reconstructions",
    "keep_as_found": "as-found copies",
}
# Editing a BIOS is strictly opt-in: as found unless switched on.
FIX_DEFAULTS = {"fix_bios": False, "derive_bios": False}
BIG_UNPACKED = 64 << 20      # unpacked archives above this skip the raw byte search
MAX_DEPTH = 14
SKIP_EXT = {"png", "jpg", "jpeg", "gif", "bmp", "tga", "dds", "ogg", "wav", "mp3", "mp4",
            "webm", "bik", "usm", "avi", "mov", "ttf", "otf", "txt", "xml", "json", "ini",
            "cfg", "html", "htm", "css", "js", "pdf", "dll", "pdb", "manifest", "plist",
            "icns", "ico", "lnk", "url", "md", "log", "csv", "sh", "bat", "py", "lua"}


BIOS_SEARCH_LIMIT = 64 << 20




class Found:
    def __init__(self, data: bytes, system: Optional[str], status: str, entry: Optional[Entry],
                 source: str, title: str = "", note: str = ""):
        self.data = data
        self.system = system
        self.status = status            # verified | unverified | bios
        self.entry = entry
        self.sources = [source]
        self.title = title
        self.notes = [note] if note else []
        self.changes: List[str] = []    # what RomExtract changed, in plain words
        self.original = None            # the bytes as found, when they were changed
        self.crc = zlib.crc32(data) & 0xFFFFFFFF
        self.sha1 = hashlib.sha1(data).hexdigest()
        self.md5 = hashlib.md5(data).hexdigest()
        self.path = None
        self.original_path = None
        self.module = None

    @property
    def size(self):
        return len(self.data)

    def filename(self) -> str:
        if self.entry is not None:
            fn = self.entry.filename(system_ext(self.system or ""))
            if not is_reference(self.entry) and self.status != "bios" and self.system:
                # A collection's DAT may use its own extension (.rom, .68K):
                # use the system's usual one.
                fn = os.path.splitext(fn)[0] + "." + system_ext(self.system)
        else:
            ext = system_ext(self.system or "bios")
            t = self.title or "Unknown"
            where = self.source_label()
            if where and where.lower() != t.lower():
                t = "%s [%s]" % (t, where)
            fn = "%s (unverified %08X).%s" % (t, self.crc, ext)
        return _safe(fn)

    def source_label(self) -> str:
        """Short 'where it came from' tag, e.g. 'en-pch-Rom2' for
        'disc.iso › en/pch/Rom2.bin'."""
        inner = self.sources[0].split(" › ")[-1] if self.sources else ""
        inner = re.sub(r"\s*\[[^\]]*\]$", "", inner)        # drop '[yaz0]' style suffixes
        inner = os.path.splitext(inner)[0].replace("\\", "/")
        parts = [p for p in inner.split("/") if p][-3:]
        return "-".join(parts)[:60]

    def folder(self) -> str:
        if self.status == "bios":
            return os.path.join("BIOS", _safe(system_name(self.system) if self.system and
                                              self.system != "bios" else "Other"))
        sysn = _safe(system_name(self.system or "unknown"))
        if self.status == "unverified":
            return os.path.join("_Unverified", sysn)
        return sysn

    def display_name(self):
        if self.entry is not None:
            return self.entry.name
        return self.title or "Unknown %s ROM" % system_name(self.system or "")

    def to_dict(self):
        return {"name": self.display_name(), "file": self.filename(), "system": self.system,
                "system_name": system_name(self.system or "bios"), "status": self.status,
                "size": self.size, "crc32": "%08x" % self.crc, "md5": self.md5, "sha1": self.sha1,
                "sources": self.sources, "notes": self.notes, "path": self.path,
                "db": self.entry.source if self.entry else None, "module": self.module,
                "changes": self.changes,
                "as_found": ({"size": len(self.original), "crc32": "%08x" % (zlib.crc32(self.original) & 0xFFFFFFFF),
                              "sha1": hashlib.sha1(self.original).hexdigest(), "path": self.original_path}
                             if self.original is not None else None)}


def _safe(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip().rstrip(".")
    return name[:200] or "unnamed"


class Scanner:
    def __init__(self, db: HashDB, keyring: Keyring, options: Optional[dict] = None,
                 log: Callable[[str], None] = print, progress: Callable[[dict], None] = None,
                 modules=None):
        self.db = db
        self.keyring = keyring
        self.options = dict(options or {})
        self.log = log
        self.progress = progress or (lambda d: None)
        self.found: Dict[str, Found] = {}
        self.cancelled = threading.Event()
        self.modules = modules or []
        self.tmpdir = tempfile.mkdtemp(prefix="romextractor_")
        self.ctx = containers.Context(keyring, self.tmpdir, log, self.options)
        self.ctx.splices = [sp for m in self.modules for sp in getattr(m, "splices", [])]
        self.stats = {"files": 0, "blobs": 0, "bytes": 0, "start": time.time()}
        self._current = ""
        self.releases = {}              # input path -> release info (ID, region, revision)
        self.deep = bool(self.options.get("deep"))
        self.bios_lib = self.options.get("bios_lib")
        self.include_unverified = self.options.get("unverified", True)
        # Preservation first: each change RomExtract can make is a switch, and
        # every change made is recorded on the result.
        self.fix = {k: bool(self.options.get(k, FIX_DEFAULTS.get(k, True))) for k in FIX_OPTIONS}
        self._originals = set()        # sha1 of as-found bytes that were fixed
        self.repairs = {}
        for m in self.modules:
            for r in getattr(m, "repairs", []):
                self.repairs[int(str(r["crc"]), 16)] = dict(r, module=m.title)

    # ---------------------------------------------------------- inputs ---
    def scan_paths(self, paths: List[str]):
        try:
            for p in paths:
                if self.cancelled.is_set():
                    break
                p = os.path.expanduser(p)
                if os.path.isdir(p):
                    for root, dirs, files in os.walk(p):
                        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                        for fn in sorted(files):
                            if self.cancelled.is_set():
                                return
                            # M2 packages: alldata.bin is read through its alldata.psb.m index
                            if fn.lower().endswith(".bin") and (fn[:-4] + ".psb.m") in files:
                                continue
                            self._scan_file(os.path.join(root, fn), p)
                elif os.path.isfile(p):
                    self._scan_file(p, os.path.dirname(p))
                else:
                    self.log("Not found: %s" % p)
        finally:
            shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _scan_file(self, path: str, root: str):
        name = os.path.relpath(path, os.path.dirname(root.rstrip("/")) or "/")
        ext = path.rsplit(".", 1)[-1].lower() if "." in os.path.basename(path) else ""
        if ext in SKIP_EXT or os.path.basename(path).startswith("."):
            return
        try:
            if os.path.getsize(path) < 16:
                return
            fb = FileBlob(path, name)
        except OSError as e:
            self.log("Cannot read %s: %s" % (path, e))
            return
        self.stats["files"] += 1
        self._current = name
        self.progress({"file": name, "files": self.stats["files"], "found": len(self.found)})
        self.log("Scanning %s (%s)" % (name, _human(fb.size)))
        self.ctx.hints = self._hints_for(path)
        before = set(self.found)
        try:
            self.process(fb, 0)
            self._lock_on(fb, [self.found[k] for k in self.found if k not in before])
        except Exception as e:  # keep going on corrupt input
            self.log("  error in %s: %s: %s" % (name, type(e).__name__, e))
        finally:
            fb.close()
            for extra in self.ctx.open_files:
                extra.close()
            self.ctx.open_files = []

    def _lock_on(self, blob: Blob, new: List[Found]):
        """Sonic & Knuckles lock-on: emulators join S&K with the cartridge on
        top at run time, so collections only hold the parts. Rebuild each
        combination (S&K + game [+ S&K's 256 KB Sonic 2 patch ROM]) and keep it
        when it matches a known dump."""
        if not self.fix["reconstruct"]:
            return
        md = [f for f in new if f.system == "md" or (f.data[0x100:0x104] == b"SEGA" and len(f.data) >= 0x40000)]
        sk = [f for f in md if b"SONIC & KNUCKLES" in f.data[0x120:0x1D0].upper() and len(f.data) >= 0x200000]
        if not sk:
            return
        patches = [f.data for f in md if len(f.data) == 0x40000] + \
            [k.data[0x200000:0x240000] for k in sk if len(k.data) == 0x240000]
        for k in sk:
            base = k.data[:0x200000]
            for g in md:
                if g is k or b"SONIC & KNUCKLES" in g.data[0x120:0x1D0].upper() or len(g.data) < 0x80000:
                    continue
                for tail in [b""] + patches:
                    combo = base + g.data + tail
                    e = self.db.lookup(combo)
                    if e is not None:
                        self._emit(combo, e.system or "md", "verified", e, blob, note="lock-on combination rebuilt",
                                   changes=["Rebuilt: %s joined to %s the way the lock-on cartridge does "
                                            "(an extra file; the parts are saved too)" % (k.display_name(), g.display_name())])


    def _hints_for(self, path: str) -> dict:
        """Module hints apply only to inputs that module claims, judged by its
        keywords in the input's path (e.g. a disc's game ID 'g5se8p')."""
        low = path.lower()
        hints = {}
        for m in self.modules:
            if m.hints and any(k and k in low for k in m.match):
                hints.update(m.hints)
        return hints

    # ---------------------------------------------------------- engine ---
    def process(self, blob: Blob, depth: int):
        if self.cancelled.is_set() or depth > MAX_DEPTH or blob.size < 16:
            return
        self.stats["blobs"] += 1
        if depth and blob.ext in SKIP_EXT:
            return
        before = len(self.found)

        # 0. Note which release this input is (disc ID / cartridge ID / serial).
        if depth <= 2 and self._current not in self.releases:
            r = None
            if blob.basename.upper() == "SYSTEM.CNF" and blob.size < 4096:
                r = releases.from_system_cnf(blob.read(0, blob.size).decode("latin-1"))
            elif depth <= 1 or blob.ext in ("iso", "gcm", "z64", "n64", "v64"):
                r = releases.from_blob(blob)
            if r:
                r["input"] = self._current
                self.releases[self._current] = r
                self.log("  Release: %s %s" % (releases.label(r), ("· " + r["title"]) if r.get("title") else ""))
        # 1. The whole blob may already be a ROM / BIOS.
        if blob.size <= WHOLE_LIMIT and self._identify_whole(blob):
            # Big cartridges can carry other ROMs (e.g. Pokemon Stadium holds
            # a Game Boy boot ROM for its emulator), so still look inside.
            if blob.size >= 1 << 20:
                self._fingerprint(blob)
                # Compressed data inside a verified cartridge (N64 Yay0 streams).
                for u in containers.REGISTRY:
                    if u.name == "n64-yay0" and u.probe(blob, self.ctx):
                        for c in u.open(blob, self.ctx):
                            if self.cancelled.is_set():
                                return
                            self.process(c, depth + 1)
            return
        # A known emulator-patched BIOS at the start of the blob: restore it.
        if bios_mod.PATCHED and blob.size >= 256:
            got = bios_mod.unpatch_at_start(blob.read)
            if got and not self.fix["fix_bios"]:
                fixed, _ = got
                b = bios_mod.identify(fixed)
                as_found = blob.read(0, len(fixed))
                self._emit(as_found, b["system"], "bios",
                           Entry(None, len(as_found), None, None, b["name"] + " (as found, edited by the collection)",
                                 b["file"], b["system"], True, "built-in BIOS list"), blob,
                           changes=["Kept as found: %d byte(s) differ from the console's %s, changed by the "
                                    "collection (Restore patched BIOS files is off)" % (_diff_count(as_found, fixed), b["name"])])
                if blob.size == len(fixed):
                    return
                got = None
            if got:
                fixed, _ = got
                b = bios_mod.identify(fixed)
                e = self.db.lookup(fixed) or Entry(None, len(fixed), None, None, b["name"], b["file"],
                                                   b["system"], True, "built-in BIOS list")
                as_found = blob.read(0, len(fixed))
                self._emit(fixed, (b or {}).get("system") or e.system, "bios", e, blob,
                           note="emulator patches undone",
                           changes=["%d byte(s) the collection's emulator patched were put back to the "
                                    "original BIOS values" % _diff_count(as_found, fixed)],
                           original=as_found)
                if blob.size == len(fixed):
                    return          # the as-found bytes are kept with it (_As Found)
        # A module already knows what this piece is (e.g. a cut-out cartridge).
        assumed = getattr(blob, "assumed_system", None)
        if assumed:
            if self.include_unverified:
                self._emit(blob.data(), assumed, "unverified", None, blob,
                           getattr(blob, "assumed_name", "") or blob.basename,
                           "named by collection module (no hash match)")
            return

        # 2. Containers
        unpacked = False
        for u in containers.REGISTRY:
            try:
                if not u.probe(blob, self.ctx):
                    continue
                children = u.open(blob, self.ctx)
            except Exception as e:
                self.log("  %s: %s reader failed (%s)" % (blob.basename, u.name, e))
                continue
            if not children:
                continue
            unpacked = True
            if depth < 3:
                self.log("  %s → %s: %d item(s)" % (blob.basename or "(data)", u.name, len(children)))
            for c in children:
                if self.cancelled.is_set():
                    return
                if c.parent is None:
                    c.parent = blob
                self.process(c, depth + 1)
            if u.exclusive:
                return

        # 3. Fingerprint ROMs inside the raw bytes. Multi-GB blobs that no
        #    reader understood (e.g. an encrypted disc without keys) are only
        #    scanned in deep mode.
        #    A big archive a reader already unpacked (a 500 MB .mbundle) isn't
        #    searched again byte by byte: that only repeats the work and holds
        #    the whole thing in memory.
        if unpacked and blob.size > BIG_UNPACKED and not self.deep:
            return
        if blob.size <= (RAW_SCAN_LIMIT if self.deep else 1 << 30):
            self._fingerprint(blob)

        # 4. Compressed streams hidden inside.
        if blob.size <= 256 << 20 and not blob.name.startswith(("Yaz0@", "zlib@")):
            for c in containers.find_embedded_yaz0(blob, self.ctx):
                self.process(c, depth + 1)
            if self.deep or blob.ext in ("dol", "rel", "elf", "bin", "dat", "rpx", "rpl", "exe"):
                if blob.size <= 64 << 20:
                    for c in containers.find_embedded_zlib(blob, self.ctx):
                        self.process(c, depth + 1)

        # 5. A file literally called *bios* that nothing else claimed.
        if len(self.found) == before and "bios" in blob.basename.lower() and blob.size <= 4 << 20:
            data = blob.data()
            self._emit(data, bios_mod.guess_system(blob.basename, data), "bios", None, blob,
                       title=os.path.splitext(blob.basename)[0], note="named BIOS (no hash match)")

    # ------------------------------------------------------ identification ---
    def _padded(self, data: bytes):
        """Collections often store cartridge ROMs with the unused end cut off
        (Shining Force in Mega Drive Ultimate Collection). Pad back to the
        next power of two with FF or 00 and look again."""
        n = len(data)
        if n < 0x1000 or n & (n - 1) == 0 or n > 16 << 20:
            return None
        target = 1 << n.bit_length()
        for fill in (b"\xff", b"\x00"):
            d = data + fill * (target - n)
            e = self.db.lookup(d)
            if e is not None:
                return e, d, "padded with %02X from %s to %s (stored trimmed; the cartridge dump is full size)" % (
                    fill[0], _human(n), _human(target))
        return None

    def _nes_canonical(self, data: bytes, e: Optional[Entry]):
        """Prefer No-Intro's headered NES dump: match the data without its header,
        then rebuild the header No-Intro uses. Only the 16-byte header changes."""
        hdr = data[:4] == b"NES\x1a"
        body = data[16:] if hdr else data
        eb = self.db.lookup(body) if hdr else e
        if eb is None:
            return e, data, "", None
        r = nesheader.rebuild(body, self.db.by_name(eb.name), data[:16] if hdr else None)
        if r and r[1] != data:
            what = "replaced with" if hdr else "added:"
            return r[0], r[1], "NES header %s the one No-Intro uses (ROM data unchanged)" % what, eb
        if r:
            return r[0], r[1], "", eb
        if e is None or not is_reference(e):
            return eb, data, "", eb
        return e, data, "", eb

    def _normalise(self, data: bytes, e: Optional[Entry]):
        """Bring a match to the No-Intro / Redump reference dump where the
        switches allow it. Returns (data, entry, changes, original, title):
        original is the as-found bytes when they were changed; with a switch
        off, entry may be None and title names what it would match."""
        orig, changes, title = data, [], ""
        rep = self.repairs.get(zlib.crc32(data) & 0xFFFFFFFF) if (e is None or not is_reference(e)) else None
        if rep:
            fixed = bytearray(data)
            for off, val in rep.get("patch", []):
                if off < len(fixed):
                    fixed[off] = val
            for start, end, val in rep.get("fill", []):     # inclusive byte ranges
                start, end, val = int(str(start), 0), int(str(end), 0), int(str(val), 0)
                if end < len(fixed):
                    fixed[start:end + 1] = bytes([val]) * (end - start + 1)
            fixed = bytes(fixed)
            er = self.db.lookup(fixed)
            if er is not None and is_reference(er):
                n = _diff_count(data, fixed)
                why = rep.get("why") or "edited by the collection"
                if self.fix["fix_edits"]:
                    e, data = er, fixed
                    changes.append("%d byte(s) put back to the original cartridge's values (%s; from the %s module)"
                                   % (n, why, rep["module"]))
                else:
                    changes.append("Kept as found: %d byte(s) differ from %s (%s; undoing known edits is off)"
                                   % (n, er.name, why))
        if e is None or not is_reference(e):
            p = self._padded(data)
            if p and (e is None or is_reference(p[0])):
                if self.fix["fix_padding"]:
                    e, data = p[0], p[1]
                    changes.append(p[2][0].upper() + p[2][1:])
                else:
                    changes.append("Kept as found. Matches %s if %s; padding is off" % (p[0].name, p[2]))
                    title = title or p[0].name
        if data[:4] == b"NES\x1a" or (e is not None and e.system == "nes"):
            e2, d2, what, eb = self._nes_canonical(data, e)
            if d2 != data:
                if self.fix["fix_headers"]:
                    e, data = e2, d2
                    changes.append(what)
                else:
                    changes.append("Kept as found. The ROM data matches %s; its header differs from "
                                   "No-Intro's (header fixes are off)" % eb.name)
                    e, title = None, eb.name
            else:
                e = e2
        return data, e, changes, (orig if data != orig else None), title

    def _identify_whole(self, blob: Blob) -> bool:
        data = blob.data()
        e = self.db.lookup(data)
        data, e, changes, original, title = self._normalise(data, e)
        if e is None and title:
            if self.include_unverified:
                self._emit(data, None, "unverified", None, blob, title, changes=changes)
            return True
        if e is None:
            b = bios_mod.identify(data)
            if b:
                self._emit(data, b["system"], "bios", Entry(None, len(data), None, None, b["name"],
                                                            b["file"], b["system"], True,
                                                            "built-in BIOS list"), blob)
                return True
            return False
        if not is_reference(e) and not e.bios:
            # Only a collection's own list knows it (e.g. "coleco"); the
            # built-in BIOS list gives the proper name.
            known = bios_mod.identify(data)
            if known:
                e = Entry(None, len(data), None, None, known["name"], known["file"], known["system"],
                          True, "built-in BIOS list")
            elif re.search(r"bios|boot ?rom", (e.rom_name or e.name).lower()):
                # A collection DAT that names its BIOS file (ngpcbios.rom) but doesn't flag it.
                e = Entry(e.crc, e.size, e.md5, e.sha1, e.name, e.rom_name,
                          e.system or getattr(blob, "assumed_system", None) or bios_mod.guess_system(e.rom_name or "", data),
                          True, e.source)
        status = "bios" if e.bios or e.system == "bios" else "verified"
        system = e.system if e.system and e.system != "bios" else (
            None if status == "bios" else getattr(blob, "assumed_system", None)) or bios_mod.guess_system(
            e.rom_name or "", data)
        self._emit(data, system, status, e, blob, changes=changes, original=original)
        return True

    def _bios_search(self, blob: Blob):
        """Reference BIOS files (from the BIOS folders) embedded in this blob."""
        if not self.bios_lib or not self.bios_lib.count or blob.size > BIOS_SEARCH_LIMIT:
            return
        data = blob.read(0, blob.size)
        for base, ref in self.bios_lib.search(data):
            chunk = data[base:base + ref["size"]]
            as_found, changes = chunk, []
            fixed = bios_mod.restore_patched(chunk)            # emulator-patched copy
            if fixed:
                if self.fix["fix_bios"]:
                    chunk = fixed
                    changes = ["%d byte(s) the collection's emulator patched were put back to the "
                               "original BIOS values" % _diff_count(as_found, fixed)]
                else:
                    changes = ["Kept as found: %d byte(s) differ from the original BIOS, patched by the "
                               "collection's emulator (BIOS restores are off)" % _diff_count(as_found, fixed)]
            e = self.db.lookup(chunk)
            known = bios_mod.identify(chunk)
            if e is not None and not e.bios and e.system != "bios" and not known:
                # A game that sits in the BIOS folder (e.g. a lock-on combination): keep it as a game.
                self._emit(chunk, e.system, "verified", e, blob)
                continue
            if e is None:
                stem = ref["name"].rsplit(".", 1)[0]
                e = Entry(None, len(chunk), None, None, known["name"] if known else stem,
                          known["file"] if known else ref["name"], known["system"] if known else ref["system"],
                          True, "your BIOS folder")
            system = (known or {}).get("system") or (e.system if e.system and e.system != "bios" else ref["system"])
            self._emit(chunk, system, "bios", e, blob, changes=changes,
                       original=as_found if chunk is not as_found else None)

    def _fingerprint(self, blob: Blob):
        self._bios_search(blob)
        dets = list(detect.DETECTORS)
        # Headerless systems (Intellivision, ColecoVision) can only be found by
        # trial hashing, which is slow; run it in deep scan or when a collection
        # module for this input asks for it (hint "weak_scan").
        if self.deep or (self.ctx.hints.get("weak_scan") and blob.size <= WEAK_LIMIT):
            dets += detect.WEAK_DETECTORS
        for det in dets:
            if self.cancelled.is_set():
                return
            try:
                for cand in det(blob, 4096):
                    self._verify(blob, cand)
            except Exception as e:
                self.log("  detector %s failed on %s: %s" % (det.__name__, blob.basename, e))

    def _verify(self, blob: Blob, cand: detect.Candidate):
        systems = cand.systems
        if cand.base == -1 and cand.convert:
            for note, data, _ext in cand.convert(None):
                e = self.db.lookup(data)
                if e:
                    self._emit(data, e.system or systems[0], "verified", e, blob, note=note)
                elif cand.strong and self.include_unverified:
                    self._emit(data, systems[0], "unverified", None, blob, cand.title, note)
            return
        remaining = blob.size - cand.base
        if remaining <= 0:
            return
        if cand.exact and cand.size_hint:
            sizes = [cand.size_hint]
        else:
            sizes = set(s for s in self.db.sizes_for(systems) if s <= remaining)
            if cand.size_hint and cand.size_hint <= remaining:
                sizes.add(cand.size_hint)
            if cand.base == 0 and blob.size <= WHOLE_LIMIT:
                sizes.add(blob.size)
            sizes = sorted(sizes)
        if not sizes:
            return
        top = min(sizes[-1], 128 << 20)
        window = blob.read(cand.base, top)
        if cand.transform:
            window = cand.transform(window)

        hit = None
        crc, prev = 0, 0
        for s in sizes:
            if s > len(window):
                break
            crc = zlib.crc32(window[prev:s], crc)
            prev = s
            ents = self.db.by_crc.get(crc & 0xFFFFFFFF)
            if ents and any(x.size == s for x in ents):
                e = self.db.lookup(window[:s], crc & 0xFFFFFFFF, systems)
                if e:
                    hit = (e, window[:s])
                    break
        if hit is None and cand.size_hint and cand.size_hint <= len(window):
            d = window[:cand.size_hint]
            e = self.db.lookup(d)
            if e is None and "nes" in systems and d[:4] == b"NES\x1a":
                e = self.db.lookup(d[16:])
            if e is None and "fds" in systems and d[:4] == b"FDS\x1a":
                e = self.db.lookup(d[16:])
            if e:
                hit = (e, d)
        if hit is None and cand.exact and cand.size_hint and cand.size_hint <= len(window):
            b = bios_mod.identify(window[:cand.size_hint])
            if b:
                self._emit(window[:cand.size_hint], b["system"], "bios",
                           Entry(None, cand.size_hint, None, None, b["name"], b["file"],
                                 b["system"], True, "built-in BIOS list"), blob)
                return
        if hit:
            data, e, changes, original, title = self._normalise(hit[1], hit[0])
            if e is None:
                if self.include_unverified:
                    self._emit(data, systems[0], "unverified", None, blob, title, cand.note, changes=changes)
                return
            sysid = e.system if e.system and e.system != "bios" else systems[0]
            self._emit(data, sysid, "bios" if e.bios else "verified", e, blob, note=cand.note,
                       changes=changes, original=original)
            self._converted(cand, data, blob)
            return
        if not cand.strong or not self.include_unverified or systems[0] in HEADERLESS:
            return
        size = cand.size_hint if cand.size_hint and cand.size_hint <= len(window) else \
            _fallback_size(window, cand.base == 0)
        data = window[:size]
        if len(data) < 1024:
            return
        self._emit(data, systems[0], "unverified", None, blob, cand.title, cand.note)
        self._converted(cand, data, blob)

    def _converted(self, cand, data, blob):
        if not cand.convert or not self.fix["reconstruct"]:
            return
        for note, cdata, _ext in cand.convert(data):
            e = self.db.lookup(cdata)
            what = ["Converted: %s (an extra file; the original is saved too)" % note]
            if e:
                self._emit(cdata, e.system or cand.systems[0], "verified", e, blob, note=note, changes=what)
            elif self.include_unverified:
                self._emit(cdata, cand.systems[0], "unverified", None, blob, cand.title, note, changes=what)

    # ------------------------------------------------------------ output ---
    def _emit(self, data: bytes, system, status, entry, blob: Blob, title="", note="",
              changes=None, original=None):
        f = Found(bytes(data), system, status, entry, blob.display_path(), title, note)
        f.changes = [c for c in (changes or []) if c]
        if original is not None:
            self._originals.add(hashlib.sha1(original).hexdigest())
        elif status == "unverified" and f.sha1 in self._originals:
            return      # the as-found bytes of something already fixed: kept with it, not twice
        if original is not None and self.fix["keep_as_found"]:
            f.original = bytes(original)
        old = self.found.get(f.sha1)
        if old:
            src = blob.display_path()
            if src not in old.sources:
                old.sources.append(src)
            # Prefer a verified identity over an unverified one
            if (old.status == "unverified" and status != "unverified") or \
                    (old.status == "bios" and status == "verified" and entry is not None and not entry.bios):
                self.found[f.sha1] = f
                f.sources = old.sources
            return
        self.found[f.sha1] = f
        self.log("  ✓ %s [%s] %s" % (f.display_name(), system_name(system or "bios"), status))
        for c in f.changes:
            self.log("      %s %s" % ("as found:" if c.startswith("Kept as found") else "changed:", c))
        if status == "bios" and self.fix["derive_bios"]:
            for d, how in bios_mod.derive(f.data):
                k = bios_mod.identify(d)
                self._emit(d, k["system"], "bios", Entry(None, len(d), None, None, k["name"], k["file"], k["system"],
                                                         True, "built-in BIOS list"), blob,
                           note="derived from %s" % f.display_name(),
                           changes=["Derived (an extra file; the BIOS as found is saved too): %s" % how])
        self.progress({"file": self._current, "files": self.stats["files"],
                       "found": len(self.found), "last": f.to_dict()})

    def results(self) -> List[Found]:
        order = {"verified": 0, "bios": 1, "unverified": 2}
        return sorted(self.found.values(), key=lambda f: (order.get(f.status, 9),
                                                          system_name(f.system or "zz"),
                                                          f.display_name().lower()))

    def write(self, out_dir: str, dry_run: bool = False) -> dict:
        out_dir = os.path.expanduser(out_dir)
        used: Dict[str, str] = {}
        rows = []
        for f in self.results():
            folder = os.path.join(out_dir, f.folder())
            name = f.filename()
            target = os.path.join(folder, name)
            if target in used and used[target] != f.sha1:
                stem, ext = os.path.splitext(name)
                target = os.path.join(folder, "%s (%08X)%s" % (stem, f.crc, ext))
            used[target] = f.sha1
            f.path = target
            if not dry_run:
                os.makedirs(folder, exist_ok=True)
                if not (os.path.exists(target) and _same_file(target, f.sha1)):
                    tmp = target + ".part"
                    with open(tmp, "wb") as fh:
                        fh.write(f.data)
                    os.replace(tmp, target)
            if f.original is not None:
                orig_target = os.path.join(out_dir, "_As Found", f.folder(), name)
                f.original_path = orig_target
                if not dry_run:
                    os.makedirs(os.path.dirname(orig_target), exist_ok=True)
                    with open(orig_target + ".part", "wb") as fh:
                        fh.write(f.original)
                    os.replace(orig_target + ".part", orig_target)
            rows.append(f.to_dict())
        report = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
                  "output": out_dir, "dry_run": dry_run,
                  "counts": {k: sum(1 for r in rows if r["status"] == k)
                             for k in ("verified", "bios", "unverified")},
                  "warnings": self.ctx.warnings, "results": rows,
                  "releases": list(self.releases.values()),
                  "databases": self.db.sources[:200]}
        if not dry_run:
            os.makedirs(out_dir, exist_ok=True)
            with open(os.path.join(out_dir, "extraction-report.json"), "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2, ensure_ascii=False)
        return report


def _diff_count(a: bytes, b: bytes) -> int:
    return sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))


def _same_file(path, sha1):
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest() == sha1
    except OSError:
        return False


def _fallback_size(window: bytes, whole: bool) -> int:
    if whole:
        return len(window)
    end = len(window)
    while end > 1024 and window[end - 1] in (0x00, 0xFF):
        end -= 1
    size = 1024
    while size < end:
        size <<= 1
    return min(size, len(window))


def _human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%.1f %s" % (n, u)) if u != "B" else "%d B" % n
        n /= 1024.0
