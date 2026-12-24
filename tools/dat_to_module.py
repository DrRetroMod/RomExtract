#!/usr/bin/env python3
"""Build drop-in collection modules from RED-Project DATs.

    /usr/bin/python3 tools/dat_to_module.py            # write all modules
    /usr/bin/python3 tools/dat_to_module.py --check    # report only

The DATs stay local (dats/ is not committed). What goes into a module is the
list of expected titles and the hashes the collection's own copies have, which
is the same information RED-Project publishes for each product. Where No-Intro
or Redump already name the same bytes, the expected title uses their name so
the checklist reads the way the rest of the app does.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from romextractor import app, db as dbmod, modules          # noqa: E402

DATS = os.path.join(ROOT, "dats", "RED-Project")
OUT = os.path.join(ROOT, "romextractor", "collections")

SWITCH = "Nintendo Switch, PlayStation 4 or Xbox One (physical or store download)"
PHYS = "Nintendo Switch or PlayStation 5 (physical or store download)"
HOW_CONSOLE = ("Add the game's files: a Switch XCI/NSP (decrypted with your own console keys), or an install "
               "folder from another console that you have already decrypted. RomExtract opens the containers it "
               "knows and matches every ROM by hash. Hashes from RED-Project.")
NEEDS_KEYS = ["Switch: your prod.keys (found automatically in Ryujinx/yuzu folders) and the ticket inside the NSP "
              "or title.keys."]

# id -> metadata. "dats" are files in dats/RED-Project; "skip" are ROM file names the
# module leaves out (saves, arcade boards, anything that is not a console game).
COLLECTIONS = [
    dict(id="castlevania-anniversary", dats=["Castlevania Anniversary Collection"],
         title="Castlevania Anniversary Collection", group="Konami", platform=SWITCH,
         match=["castlevania anniversary", "castlevania_anniversary"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="RED-Project's list also names kid-dracula.sav, which is a save file and is not a ROM. "
               "Two US Game Boy entries carry 'fake_rom' in their file names.",
         skip=[".sav"]),
    dict(id="castlevania-advance", dats=["Castlevania Advance Collection"],
         title="Castlevania Advance Collection", group="Konami", platform=SWITCH,
         match=["castlevania advance", "castlevania_advance"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="Each Game Boy Advance game is listed once per region (EU, JP, US) and carries a patch date in "
               "its file name. Only the regions present on your copy will come out."),
    dict(id="contra-anniversary", dats=["Contra Anniversary Collection"],
         title="Contra Anniversary Collection", group="Konami", platform=SWITCH,
         match=["contra anniversary", "contra_anniversary"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
    dict(id="mega-man-legacy", dats=["Mega Man Legacy Collection"],
         title="Mega Man Legacy Collection", group="Capcom", platform=SWITCH + ", Nintendo 3DS",
         match=["mega man legacy", "megaman legacy", "mega man_legacy"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="The six games are plain slices of Proteus.exe in the Steam build (no compression), which "
               "RomExtract cuts out and gives an iNES header. That layout is for the PC build only; the "
               "console builds are not described yet. RED-Project lists each game as a Japanese and a "
               "'Legacy Collection' US version.",
         splices=True),
    dict(id="ngpc-selection-1", dats=["Neo Geo Pocket Color Selection Vol. 1"],
         title="Neo Geo Pocket Color Selection Vol. 1", group="SNK", platform="Nintendo Switch (store download)",
         match=["neo geo pocket color selection", "ngpc selection"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="Includes the Neo Geo Pocket and Pocket Color boot ROMs, collected as BIOS.",
         skip=[".wram"], bios=["Neo Geo Pocket BIOS", "Neo Geo Pocket Color BIOS"]),
    dict(id="sega-genesis-classics", dats=["Sega Genesis Classics (Set 1)", "Sega Genesis Classics (Set 2)"],
         title="Sega Genesis Classics (Sega Mega Drive & Genesis Classics)", group="Sega", platform=SWITCH,
         match=["genesis classics", "mega drive classics", "megadrive classics", "sega genesis classics"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="RED-Project splits this into two sets because the files are stored in several forms: "
               "plain .bin, .68k, .sgd and .smd. Some compressed variants are not yet extractable."),
    dict(id="bubsy-purrfect-collection", dats=["Bubsy Purrfect Collection"],
         title="Bubsy: The Purrfect Collection", group="Atari", platform=SWITCH,
         match=["purrfect collection", "bubsy purrfect"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="Includes a PlayStation disc image (Bubsy 3D: Furbitten Planet) and an Atari Jaguar ROM."),
    dict(id="bubsy-two-fur", dats=["Bubsy Two-Fur"],
         title="Bubsy Two-Fur", group="Atari", platform=SWITCH,
         match=["bubsy two-fur", "bubsy two fur", "bubsy_two"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="The three games are stored without file extensions (bubsy_0, bubsy_1, bubsy_2)."),
    dict(id="rayman-anniversary", dats=["Rayman Anniversary"],
         title="Rayman 30th Anniversary Edition", group="Ubisoft", platform=SWITCH,
         match=["rayman anniversary", "rayman 30th", "rayman_anniversary"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="Includes a PlayStation disc image that RED-Project marks as patched, so it may not match Redump."),
    dict(id="jurassic-park-classic-games", dats=["Jurassic Park Classic Games Collection"],
         title="Jurassic Park Classic Games Collection", group="Limited Run", platform=PHYS,
         match=["jurassic park classic"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
    dict(id="marvel-maximum-collection", dats=["MARVEL MaXimum Collection"],
         title="Marvel Maximum Collection", group="Limited Run", platform=PHYS,
         match=["marvel maximum", "marvel_maximum"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="RED-Project also lists arcade board files for this product. Arcade sets are outside this "
               "app's scope, so only the console games are expected.",
         console_only=True),
    dict(id="super-bomberman-collection", dats=["Super Bomberman Collection"],
         title="Super Bomberman Collection", group="Konami", platform=SWITCH,
         match=["super bomberman collection"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
    dict(id="gimmick-special-edition", dats=["Gimmick"],
         title="Gimmick! Special Edition", group="Limited Run", platform=SWITCH,
         match=["gimmick"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
    dict(id="boy-and-his-blob", dats=["Boy and His Blob"],
         title="A Boy and His Blob (collection)", group="Limited Run", platform=SWITCH,
         match=["boy and his blob", "boy_and_his_blob"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
    dict(id="jaws-retro-edition", dats=["Jaws"],
         title="JAWS: Retro Edition", group="Limited Run", platform=PHYS,
         match=["jaws retro", "jaws_retro"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
    dict(id="nickelodeon-splat-pack", dats=["Nickelodeon Splat Pack"],
         title="Nickelodeon Splat Pack", group="Limited Run", platform=PHYS,
         match=["splat pack"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
    dict(id="rugrats-retro-rewind", dats=["Rugrats Retro Rewind Collection"],
         title="Rugrats: Retro Rewind Collection", group="Limited Run", platform=PHYS,
         match=["rugrats retro rewind", "retro rewind collection"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS,
         notes="Includes three PlayStation disc images next to the Game Boy, Game Boy Color and GBA games."),
    dict(id="ren-and-stimpy-collection", dats=["Ren and Stimpy"],
         title="Ren & Stimpy: Happy, Happy, Joy, Joy Collection", group="Limited Run", platform=PHYS,
         match=["ren & stimpy", "ren and stimpy", "happy happy joy joy"],
         how=HOW_CONSOLE, needs=NEEDS_KEYS),
]


# Where the six NES games sit inside the Steam build's Proteus.exe (6,083,696 bytes).
# (name, output CRC32 with the 16-byte iNES header put on the front, header bytes,
#  PRG offset, PRG length, CHR offset or None, CHR length). Each game is one or two
# plain slices of the file, so no decoding is involved. The layout is a fact about
# the file, worked out by the RED-Project / game-extraction-toolbox community; this
# table is written out independently from their published description.
PROTEUS_GAMES = [
    ("Rockman 1 (Japan)",    "E0141A24", "4E45531A080021000000000000000000", 0x512230, 0x20000, None, 0),
    ("Rockman 2 (Japan)",    "30B91650", "4E45531A100010000000000000000000", 0x2F20F0, 0x40000, None, 0),
    ("Rockman 3 (Japan)",    "07A6F576", "4E45531A101041000000000000000000", 0x332130, 0x60000, None, 0),
    ("Rockman 4 (Japan)",    "F9EE29F8", "4E45531A200041000000000000000000", 0x392170, 0x80000, None, 0),
    ("Rockman 5 (Japan)",    "9D01E44C", "4E45531A102040000000000000000000", 0x4121B0, 0x80000, None, 0),
    ("Rockman 6 (Japan)",    "AB1D7979", "4E45531A200040000000000000000000", 0x4921F0, 0x80000, None, 0),
    ("Mega Man 1 (USA)",     "2F4E0136", "4E45531A080021000000000000000000", 0x2AEEB0, 0x20000, None, 0),
    ("Mega Man 2 (USA)",     "9EB4A590", "4E45531A100010000000000000000000", 0x08ED70, 0x40000, None, 0),
    ("Mega Man 3 (USA)",     "7C81030B", "4E45531A101040000000000000000000", 0x0CEDB0, 0x40000, 0x10EDB0, 0x20000),
    ("Mega Man 4 (USA)",     "89D1BB93", "4E45531A200040000000000000000000", 0x12EDF0, 0x80000, None, 0),
    ("Mega Man 5 (USA)",     "08669C51", "4E45531A102040000000000000000000", 0x1AEE30, 0x80000, None, 0),
    ("Mega Man 6 (USA)",     "5ABC7A12", "4E45531A200040000000000000000000", 0x22EE70, 0x80000, None, 0),
]


def proteus_splice():
    games = []
    for name, crc, header, prg, plen, chr_, clen in PROTEUS_GAMES:
        sections = [["0x%X" % prg, "0x%X" % plen]]
        if chr_ is not None:
            sections.append(["0x%X" % chr_, "0x%X" % clen])
        games.append({"name": name, "system": "nes", "crc": crc, "size": 16 + plen + clen,
                      "header": header, "sections": sections})
    return [{"file": "Proteus.exe", "size": 6083696, "games": games}]

# A .bin with one of these in its name is a Mega Drive/Genesis ROM.
MD_HINTS = ("gen", "sega_", "genesis", "md")
DISC_MIN = 50 * 1024 * 1024


def system_of(e):
    if e.system:
        return e.system
    rn = (e.rom_name or "").lower()
    if e.size >= DISC_MIN:
        return None                       # a disc image: no system id for it
    if rn.endswith((".j64", ".jag")):
        return "jaguar"
    if rn.endswith(".bin") and any(h in rn for h in MD_HINTS):
        return "md"
    return None


REGION_SUFFIX = {".jp": " (Japan)", ".us": " (USA)", ".eu": " (Europe)"}


def tidy(stem):
    """A readable fallback title for a file name a collection chose itself."""
    for suffix, label in REGION_SUFFIX.items():
        if stem.lower().endswith(suffix):
            return stem[:-len(suffix)] + label
    return stem


def reference_name(D, e):
    cands = [x for x in D.by_crc.get(e.crc, ()) if x.size == e.size and dbmod.is_reference(x)
             and (not (x.sha1 and e.sha1) or x.sha1 == e.sha1)]
    return cands[0].name if cands else None


def build(D, spec):
    ents, seen = [], set()
    for stem in spec["dats"]:
        for e in dbmod.load_dat(os.path.join(DATS, stem + ".dat")):
            key = (e.crc, e.size, e.rom_name)
            if key not in seen:
                seen.add(key)
                ents.append(e)
    expected, known, bios_names = [], [], []
    for e in ents:
        rn = e.rom_name or e.name
        if any(rn.lower().endswith(s) for s in spec.get("skip", [])):
            continue
        sid = system_of(e)
        if spec.get("console_only") and not sid:
            continue
        item = {"name": rn, "crc": "%08X" % e.crc, "size": e.size}
        if e.md5:
            item["md5"] = e.md5.hex()
        if e.sha1:
            item["sha1"] = e.sha1.hex()
        if sid:
            item["system"] = sid
        if e.bios or "boot" in rn.lower() or "bios" in rn.lower():
            item["bios"] = True
            bios_names.append(os.path.splitext(rn)[0])
        known.append(item)
        if not item.get("bios"):
            nm = reference_name(D, e) or tidy(os.path.splitext(rn)[0])
            if nm not in expected:
                expected.append(nm)
    mod = {
        "id": spec["id"], "title": spec["title"], "group": spec["group"], "platform": spec["platform"],
        "source": "Game files (Switch XCI/NSP, or decrypted install folder)",
        "how": spec["how"], "needs": spec["needs"], "status": "untested",
        "match": spec["match"], "expected": expected, "bios": spec.get("bios", []), "known": known,
        "notes": spec.get("notes", "") + (" " if spec.get("notes") else "") +
                 "Not yet checked against a real copy.",
    }
    if spec.get("splices"):
        mod["splices"] = proteus_splice()
    return mod, bios_names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    colls = modules.load_collections(log=lambda *a: None)
    D = app.build_database(app.load_settings(), colls, log=lambda *a: None)
    for spec in COLLECTIONS:
        mod, bios = build(D, spec)
        named = sum(1 for n in mod["expected"] if D.by_name(n) and any(dbmod.is_reference(x) for x in D.by_name(n)))
        print("%-32s expected %2d (%2d named by No-Intro/Redump)  known %2d  bios %d"
              % (spec["id"], len(mod["expected"]), named, len(mod["known"]), len(bios)))
        if not args.check:
            with open(os.path.join(OUT, spec["id"] + ".json"), "w", encoding="utf-8") as f:
                json.dump(mod, f, indent=2, ensure_ascii=False)
                f.write("\n")


if __name__ == "__main__":
    main()
