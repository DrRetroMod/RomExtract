"""Glue between settings, databases, keys, collection modules and the scanner.
Used by both the command line and the desktop UI."""
from __future__ import annotations

import json
import os
import platform
import re
import threading
import time
import traceback

from . import bios as bios_mod
from typing import Callable, Optional

from . import crypto, db as dbmod, library, modules
from .scanner import Scanner

APP_NAME = "RomExtract"


def support_dir():
    home = os.path.expanduser("~")
    if os.path.isdir(os.path.join(home, "Library")):
        d = os.path.join(home, "Library/Application Support", APP_NAME)
        old = os.path.join(home, "Library/Application Support", "ROM Extractor")
        if os.path.isdir(old) and not os.path.exists(d):
            os.rename(old, d)          # keep settings from before the rename
    else:
        d = os.path.join(home, ".config", "romextract")
    os.makedirs(d, exist_ok=True)
    return d


PROJECT_DATS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dats")

ACCENTS = ("blue", "orange", "green", "teal", "purple", "pink", "red", "graphite")

DEFAULTS = {
    "inputs": [],
    "output": os.path.join(os.path.expanduser("~"), "RomExtract Output"),
    "dat_paths": [],            # extra DAT files/folders
    "key_files": [],            # prod.keys, title.keys, keys.txt, otp.bin ...
    "auto_keys": True,          # look in Ryujinx/yuzu/Dolphin folders
    "use_retroarch": True,
    "rdb_dirs": [],             # extra RetroArch rdb folders
    "bios_dirs": [],            # folders of BIOS files you own, used as fingerprints
    "deep": False,
    "unverified": True,
    # Preservation: what RomExtract may change to reach the No-Intro / Redump dump.
    # Every change is listed on the result; as-found copies keep the original bytes.
    "fix_headers": True,        # rebuild NES headers the way No-Intro has them
    "fix_padding": True,        # pad trimmed cartridge ROMs back to full size
    "fix_bios": False,          # put back BIOS bytes a collection changed (opt-in)
    "derive_bios": False,       # make another BIOS by a known edit, e.g. DMG from Pocket (opt-in)
    "fix_edits": True,          # put back game bytes a collection is known to have changed
    "reconstruct": True,        # extra files: lock-on combinations, disk conversions
    "keep_as_found": True,      # also save the original bytes of anything changed (_As Found)
    "dry_run": False,
    # A library root (ES-DE roms/, LaunchBox Games/, or "Maker - System" folders):
    # "matched" scans only games whose name points to a collection; "all" scans
    # every game on systems that can hold collections.
    "library_games": "matched",
    "pie_key": "",
    "theme": "system",          # system | light | dark
    "accent": "blue",           # one of ACCENTS
    "update_check": True,       # ask GitHub once a day for a newer version
    "update_auto": True,        # install it and restart when nothing is running
    "update_last": 0,
}


def settings_path():
    return os.path.join(support_dir(), "settings.json")


def load_settings() -> dict:
    s = dict(DEFAULTS)
    try:
        with open(settings_path(), encoding="utf-8") as f:
            s.update(json.load(f))
    except (OSError, ValueError):
        pass
    return s


def save_settings(s: dict):
    clean = {k: s.get(k, v) for k, v in DEFAULTS.items()}
    with open(settings_path(), "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)


def build_keyring(settings) -> crypto.Keyring:
    kr = crypto.Keyring()
    if settings.get("auto_keys", True):
        kr.autodetect()
    for p in settings.get("key_files", []):
        p = os.path.expanduser(p)
        if os.path.isdir(p):
            for fn in os.listdir(p):
                kr.load_file(os.path.join(p, fn))
        elif os.path.isfile(p):
            kr.load_file(p)
    return kr


def build_database(settings, colls, log=print):
    rdb_dirs = list(settings.get("rdb_dirs", []))
    if settings.get("use_retroarch", True):
        rdb_dirs = dbmod.default_rdb_dirs() + rdb_dirs
    dats = list(settings.get("dat_paths", []))
    if os.path.isdir(PROJECT_DATS):
        dats.insert(0, PROJECT_DATS)
    return dbmod.build_db(rdb_dirs, [os.path.expanduser(d) for d in dats],
                          modules.known_tables(colls), log=log)


def environment(settings, log=print) -> dict:
    """What the UI shows in its status panel before a scan."""
    colls = modules.load_collections(log=log)
    kr = build_keyring(settings)
    return {
        "retroarch_dirs": dbmod.default_rdb_dirs(),
        "project_dats": PROJECT_DATS if os.path.isdir(PROJECT_DATS) else None,
        "keys": kr.summary(),
        "crypto": crypto.available(),
        "sevenzip": bool(__import__("romextractor.tools", fromlist=["which"]).which("7zz", "7z", "7za")),
        "collections": [c.to_dict() for c in colls],
        "user_collections_dir": modules.user_dir(),
        "settings_path": settings_path(),
    }


def _library_report(libs, colls, report) -> list:
    """Per game: what was found in it and how it measures up to its collection."""
    byid = {c.id: c for c in colls}
    out = []
    for lp in libs:
        for g in lp["games"]:
            base = os.path.basename(g["path"].rstrip("/"))
            inside = lambda src: base in src.split(" › ")[0].split("/")
            rows = [r for r in report["results"] if any(inside(s) for s in r["sources"])]
            rels = [r for r in report.get("releases", []) if inside(r.get("input") or "")]
            covs = []
            for cid in g["collections"] or [c.id for c in colls]:
                c = byid.get(cid)
                if not c:
                    continue
                cv = modules.coverage(c, rows, rels)
                if g["collections"] or cv.get("claim"):
                    covs.append({"id": c.id, "title": c.title, "found": cv["found"], "total": cv["total"],
                                 "release": cv.get("release"),
                                 "missing": [i["name"] for i in cv["items"] if not i["found"]]})
            out.append({"game": g["name"], "system": g["system"], "system_name": g["system_name"],
                        "library": lp["kind"], "roms": len(rows),
                        "verified": sum(1 for r in rows if r["status"] == "verified"),
                        "bios": sum(1 for r in rows if r["status"] == "bios"), "collections": covs})
    return out


LOGS_KEPT = 20


def logs_dir():
    return os.path.join(support_dir(), "logs")


class ScanLog:
    """Passes each log line on and saves it to a file of its own per scan, kept
    on this computer (never next to the scanned files). The home folder is
    shown as ~ so a shared log doesn't give away the user name."""

    def __init__(self, out: Callable[[str], None]):
        self.out, self.path, self.fh = out, None, None
        self.lock = threading.Lock()
        home = os.path.expanduser("~")
        self.home = re.compile(re.escape(home) + r"(?=/|$|[^\w.-])") if len(home) > 1 else None
        try:
            d = logs_dir()
            os.makedirs(d, exist_ok=True)
            base = os.path.join(d, time.strftime("scan-%Y-%m-%d-%H%M%S"))
            path, n = base + ".log", 2
            while os.path.exists(path):
                path, n = "%s-%d.log" % (base, n), n + 1
            self.fh = open(path, "w", encoding="utf-8", errors="replace", buffering=1)
            self.path = path
            old = sorted((f for f in os.listdir(d) if f.startswith("scan-") and f.endswith(".log")),
                         key=lambda f: os.path.getmtime(os.path.join(d, f)))
            for f in old[:-LOGS_KEPT]:
                os.remove(os.path.join(d, f))
        except OSError:
            pass                        # the scan matters more than its log

    def __call__(self, msg):
        msg = str(msg)
        if self.home:
            msg = self.home.sub("~", msg)
        with self.lock:
            if self.fh:
                try:
                    self.fh.write(msg + "\n")
                except (OSError, ValueError):
                    self.fh = None
        self.out(msg)

    def close(self):
        if self.fh:
            try:
                self.fh.close()
            except OSError:
                pass
            self.fh = None


def _log_header(settings, log):
    from . import VERSION_LABEL
    log("RomExtract %s · %s · Python %s · %s" % (VERSION_LABEL, platform.platform(),
                                                platform.python_version(), time.strftime("%Y-%m-%d %H:%M:%S")))
    for p in settings.get("inputs", []):
        log("Input: %s" % p)
    log("Output: %s%s" % (settings.get("output"), " (preview only)" if settings.get("dry_run") else ""))
    names = ("deep", "unverified", "library_games", "fix_headers", "fix_padding", "fix_edits", "reconstruct",
             "keep_as_found", "fix_bios", "derive_bios")
    show = lambda v: "on" if v is True else "off" if v in (False, None) else v
    log("Options: " + ", ".join("%s %s" % (k, show(settings.get(k, DEFAULTS.get(k)))) for k in names))


def run_scan(settings: dict, log: Callable[[str], None] = print,
             progress: Optional[Callable[[dict], None]] = None, scanner_holder=None) -> dict:
    slog = ScanLog(log)
    try:
        _log_header(settings, slog)
        report = _run_scan(settings, slog, progress, scanner_holder)
        report["log_file"] = slog.path
        return report
    except Exception as e:
        slog("Error: %s" % e)
        slog(traceback.format_exc())
        raise
    finally:
        slog.close()


def _run_scan(settings: dict, log: Callable[[str], None],
              progress: Optional[Callable[[dict], None]] = None, scanner_holder=None) -> dict:
    t0 = time.time()
    colls = modules.load_collections(log=log)
    log("Loading hash databases…")
    db = build_database(settings, colls, log)
    log("  %d entries from %d sources" % (db.count, len(db.sources)))
    kr = build_keyring(settings)
    ks = kr.summary()
    if ks["switch_keys"] or ks["wii_common_keys"]:
        log("Keys: %d Switch, %d title, %d Wii common key candidate(s)"
            % (ks["switch_keys"], ks["title_keys"], ks["wii_common_keys"]))
    bdirs = [os.path.expanduser(d) for d in settings.get("bios_dirs", [])]
    if settings.get("use_retroarch", True):
        bdirs = bios_mod.default_system_dirs() + bdirs
    lib = bios_mod.BiosLibrary.build([d for d in bdirs if os.path.isdir(d)],
                                     os.path.join(support_dir(), "bios-fingerprints.json"), log=log)
    if lib.count:
        log("  %d reference BIOS files to look for" % lib.count)
    opts = {"deep": settings.get("deep"), "unverified": settings.get("unverified", True),
            **{k: settings.get(k, k not in ("fix_bios", "derive_bios"))
               for k in ("fix_headers", "fix_padding", "fix_bios", "derive_bios", "fix_edits",
                         "reconstruct", "keep_as_found")},
            "pie_key": settings.get("pie_key") or None, "bios_lib": lib}
    inputs, libs = [], []
    for p in settings.get("inputs", []):
        lp = library.plan(p, colls, every_game=settings.get("library_games") == "all", log=log) \
            if os.path.isdir(os.path.expanduser(p)) else None
        if lp:
            libs.append(lp)
            inputs += lp["inputs"]
            log("  %d game(s) to scan" % len(lp["inputs"]))
        else:
            inputs.append(p)
    sc = Scanner(db, kr, opts, log=log, progress=progress, modules=colls)
    if scanner_holder is not None:
        scanner_holder.append(sc)
    sc.scan_paths(inputs)
    report = sc.write(settings["output"], dry_run=bool(settings.get("dry_run")))
    cov = [modules.coverage(c, report["results"], report.get("releases")) for c in colls]
    if any(c.get("claim") in ("release", "name") and c["total"] for c in cov):
        # Another collection that only shares titles isn't what was scanned.
        for c in cov:
            if c.get("claim") == "titles":
                c["active"] = False
    report["coverage"] = cov
    if libs:
        report["library"] = _library_report(libs, colls, report)
    report["cancelled"] = sc.cancelled.is_set()
    report["elapsed"] = round(time.time() - t0, 1)
    report["stats"] = {k: v for k, v in sc.stats.items() if k != "start"}
    c = report["counts"]
    log("Done in %.1fs: %d verified, %d BIOS, %d unverified%s"
        % (report["elapsed"], c["verified"], c["bios"], c["unverified"],
           " (preview only, nothing written)" if report["dry_run"] else " → " + settings["output"]))
    return report
