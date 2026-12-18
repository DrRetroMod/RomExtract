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
from . import containers, detect
from .blob import Blob, BytesBlob, FileBlob
from .crypto import Keyring
from .db import Entry, HashDB
from .systems import HEADERLESS, SYSTEMS, system_ext, system_name

WHOLE_LIMIT = 96 << 20        # whole-blob hash check up to this size
RAW_SCAN_LIMIT = 8 << 30      # signature scan blobs up to this size
WEAK_LIMIT = 64 << 20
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
        self.crc = zlib.crc32(data) & 0xFFFFFFFF
        self.sha1 = hashlib.sha1(data).hexdigest()
        self.md5 = hashlib.md5(data).hexdigest()
        self.path = None
        self.module = None

    @property
    def size(self):
        return len(self.data)

    def filename(self) -> str:
        if self.entry is not None:
            fn = self.entry.filename(system_ext(self.system or ""))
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
                "db": self.entry.source if self.entry else None, "module": self.module}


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
                        self._emit(combo, e.system or "md", "verified", e, blob, note="lock-on combination rebuilt")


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
            if got:
                fixed, _ = got
                b = bios_mod.identify(fixed)
                e = self.db.lookup(fixed) or Entry(None, len(fixed), None, None, b["name"], b["file"],
                                                   b["system"], True, "built-in BIOS list")
                self._emit(fixed, (b or {}).get("system") or e.system, "bios", e, blob,
                           note="emulator patches undone")
        # A module already knows what this piece is (e.g. a cut-out cartridge).
        assumed = getattr(blob, "assumed_system", None)
        if assumed:
            if self.include_unverified:
                self._emit(blob.data(), assumed, "unverified", None, blob,
                           getattr(blob, "assumed_name", "") or blob.basename,
                           "named by collection module (no hash match)")
            return

        # 2. Containers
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
    def _identify_whole(self, blob: Blob) -> bool:
        data = blob.data()
        e = self.db.lookup(data)
        if e is None and data[:4] == b"NES\x1a":
            e = self.db.lookup(data[16:])
        if e is None:
            b = bios_mod.identify(data)
            if b:
                self._emit(data, b["system"], "bios", Entry(None, len(data), None, None, b["name"],
                                                            b["file"], b["system"], True,
                                                            "built-in BIOS list"), blob)
                return True
            return False
        status = "bios" if e.bios or e.system == "bios" else "verified"
        system = e.system if e.system and e.system != "bios" else bios_mod.guess_system(
            e.rom_name or "", data)
        self._emit(data, system, status, e, blob)
        return True

    def _bios_search(self, blob: Blob):
        """Reference BIOS files (from the BIOS folders) embedded in this blob."""
        if not self.bios_lib or not self.bios_lib.count or blob.size > BIOS_SEARCH_LIMIT:
            return
        data = blob.read(0, blob.size)
        for base, ref in self.bios_lib.search(data):
            chunk = data[base:base + ref["size"]]
            chunk = bios_mod.restore_patched(chunk) or chunk   # emulator-patched copy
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
            self._emit(chunk, system, "bios", e, blob)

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
            e, data = hit
            sysid = e.system if e.system and e.system != "bios" else systems[0]
            self._emit(data, sysid, "bios" if e.bios else "verified", e, blob, note=cand.note)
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
        if not cand.convert:
            return
        for note, cdata, _ext in cand.convert(data):
            e = self.db.lookup(cdata)
            if e:
                self._emit(cdata, e.system or cand.systems[0], "verified", e, blob, note=note)
            elif self.include_unverified:
                self._emit(cdata, cand.systems[0], "unverified", None, blob, cand.title, note)

    # ------------------------------------------------------------ output ---
    def _emit(self, data: bytes, system, status, entry, blob: Blob, title="", note=""):
        f = Found(bytes(data), system, status, entry, blob.display_path(), title, note)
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
