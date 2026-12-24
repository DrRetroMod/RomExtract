#!/usr/bin/env python3
"""Build collection modules from the product tags No-Intro and Redump put in
their names, e.g. "Snake's Revenge (USA) (Metal Gear Solid Collection)".

    /usr/bin/python3 tools/tag_modules.py            # write the modules
    /usr/bin/python3 tools/tag_modules.py --check    # report only

Those tags exist only because someone dumped the game out of that product, so
the list of names carrying a tag is the product's own checklist, named the way
the rest of the app names things. Where a product carries a BIOS or boot ROM,
it goes in the same module (bios / bios_files), not in a module of its own.

Details about how each product stores its games come from public write-ups
(RED-Project issues and wiki, the game-extraction-toolbox); nothing is copied
from their code.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from romextractor import app, modules                       # noqa: E402

OUT = os.path.join(ROOT, "romextractor", "collections")

KEYS = ("Nintendo Switch (and other consoles: the same files are used), cartridge or store download. "
        "Switch packages need your own prod.keys.")
SWITCH_HOW = ("Add the game's XCI or NSP (decrypted with your own console keys), or an install folder you have "
              "already decrypted. RomExtract opens the containers it knows and matches every ROM by hash.")
PIE_HOW = ("Add the game's XCI or NSP, or the PC/console install folder. Digital Eclipse keeps its ROMs in an "
           "assets.pie archive (or loose in the romfs); RomExtract opens it and matches every ROM by hash.")
SWITCH_NEEDS = ["Switch: your prod.keys (found automatically in Ryujinx/yuzu folders) and the ticket inside the "
                "NSP or title.keys."]

# Loose boot ROMs shipped as files by emulator wrappers (SameBoy's open-source boot ROMs).
SAMEBOY = [
    {"file": "dmg_boot.bin", "size": 256, "system": "gb", "name": "Game Boy boot ROM (dmg_boot.bin)"},
    {"file": "cgb_boot.bin", "system": "gbc", "name": "Game Boy Color boot ROM (cgb_boot.bin)"},
    {"file": "agb_boot.bin", "system": "gba", "name": "Game Boy Advance boot ROM (agb_boot.bin)"},
]

SPECS = [
    dict(id="collection-of-mana", tags=["Collection of Mana", "Seiken Densetsu Collection"],
         title="Collection of Mana / Seiken Densetsu Collection", group="Square Enix",
         platform="Nintendo Switch (cartridge or store download)",
         match=["collection of mana", "seiken densetsu collection", "seiken densetsu"],
         how="Add the game's XCI or NSP. The games sit in M2's alldata.bin and alldata.psb.m, which RomExtract "
             "already reads (the same archive as the Castlevania and Contra collections). Europe and Japan "
             "builds are both in the checklist.",
         needs=SWITCH_NEEDS,
         notes="A RED-Project reader reports this works on the Japanese cartridge, using the same archive key "
               "as the Konami collections. A forum post says the Switch release uses Nintendo's own Game Boy "
               "boot ROM; no copy has been found, so none is listed."),
    dict(id="collection-of-saga", tags=["Collection of SaGa"],
         title="Collection of SaGa: Final Fantasy Legend", group="Square Enix",
         platform="Nintendo Switch, PlayStation 4 (store download or cartridge)",
         match=["collection of saga", "sa・ga collection", "saga collection", "romffl", "romjsg"],
         how="Add the install files. The six Game Boy games are stored in Unity asset bundles "
             "(romffl1/2/3 and romjsg1/2/3); RomExtract opens UnityFS bundles and matches the ROMs by hash.",
         needs=SWITCH_NEEDS,
         notes="Bundle names come from a RED-Project guide for the PC build. Not checked on a console copy."),
    dict(id="cowabunga-collection", tags=["Cowabunga Collection, The", "The Cowabunga Collection"],
         title="Teenage Mutant Ninja Turtles: The Cowabunga Collection", group="Konami",
         platform="Nintendo Switch, PlayStation 4/5, Xbox (physical or store download)",
         match=["cowabunga"], how=PIE_HOW, needs=SWITCH_NEEDS,
         notes="Made by Digital Eclipse, so the files are the same kind as Disney Classic Games."),
    dict(id="toy-story-retro-roundup", tags=["Toy Story Retro Roundup!"],
         title="Disney/Pixar Toy Story: Retro Roundup!", group="Disney",
         platform="Nintendo Switch (and other consoles)",
         match=["toy story retro", "retro roundup"], how=PIE_HOW, needs=SWITCH_NEEDS,
         notes="On the Switch the cartridge games are plain files under the program's assets/roms folder and "
               "the four PlayStation discs are .bin/.cue pairs. Digital Eclipse removed mentions of Nintendo and "
               "Sega from the ROMs, so they will not match the original dumps; the names above are the "
               "collection's own versions. 'Toy Story Definitive Edition.sfc' is a new build with no database entry.",
         inexact={}),
    dict(id="yu-gi-oh-early-days", tags=["Early Days Collection"],
         title="Yu-Gi-Oh! Early Days Collection", group="Konami",
         platform="Nintendo Switch (and other consoles)",
         match=["early days collection", "yu-gi-oh! early days", "yugioh early days"], how=PIE_HOW, needs=SWITCH_NEEDS,
         bios_files=[SAMEBOY[0], SAMEBOY[1]],
         notes="About 70 Game Boy, Game Boy Color and Game Boy Advance ROMs in every region the game ships. "
               "Two boot ROMs (dmg_boot.bin and cgb_boot.bin) are in the same folder and are collected as BIOS. "
               "A save file for a GBA game is also there and is not a ROM."),
    dict(id="disney-afternoon-collection", tags=["The Disney Afternoon Collection"],
         title="The Disney Afternoon Collection", group="Disney",
         platform="PlayStation 4, Xbox One (physical or store download)",
         match=["disney afternoon"], how=PIE_HOW, needs=[],
         notes="Digital Eclipse release of the NES Disney games. Untried: the file layout has not been "
               "described anywhere RomExtract's author could read."),
    dict(id="snow-bros-classic-collection", tags=["Snow Bros. Classic Collection"],
         title="Snow Bros. Classic Collection", group="Limited Run",
         platform="Nintendo Switch, PlayStation 4/5 (physical or store download)",
         match=["snow bros"], how=SWITCH_HOW, needs=SWITCH_NEEDS),
    dict(id="ninja-jajamaru-retro-collection", tags=["Ninja JaJaMaru Retro Collection"],
         title="Ninja JaJaMaru Retro Collection", group="City Connection",
         platform="Nintendo Switch (physical or store download)",
         match=["jajamaru"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="NES, Famicom and Game Boy Color games. Some of the ROMs are compressed in a .zak archive "
               "(a zip), which RomExtract opens."),
    dict(id="aleste-collection", tags=["Aleste Collection"],
         title="Aleste Collection", group="M2",
         platform="Nintendo Switch, PlayStation 4 (physical or store download)",
         match=["aleste collection", "aleste"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="M2 release: the ROMs are probably in an alldata.bin / alldata.psb.m archive, which RomExtract "
               "reads. Not tried."),
    dict(id="darius-cozmic-collection", tags=["Darius Cozmic Collection"],
         title="Darius Cozmic Collection (Console)", group="Taito",
         platform="Nintendo Switch, PlayStation 4 (physical or store download)",
         match=["darius cozmic", "cozmic collection"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="The console games only: PC Engine, Mega Drive and SNES versions. The arcade collection is "
               "out of scope."),
    dict(id="mega-man-x-legacy-collection", tags=["Mega Man X Legacy Collection"],
         title="Mega Man X Legacy Collection 1 & 2", group="Capcom",
         platform="Nintendo Switch, PlayStation 4, Xbox One (physical or store download)",
         match=["mega man x legacy", "megaman x legacy", "rockman x anniversary"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="Capcom's own emulation: layout not described yet. The module lists the SNES games No-Intro "
               "has dumped from it so they can be recognised if stored whole."),
    dict(id="mega-man-battle-network-legacy", tags=["Mega Man Battle Network Legacy Collection"],
         title="Mega Man Battle Network Legacy Collection", group="Capcom",
         platform="Nintendo Switch, PlayStation 4 (physical or store download)",
         match=["battle network legacy", "battle network"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="Game Boy Advance games. Only one has a No-Intro entry so far; the rest will be kept as "
               "unverified GBA ROMs."),
    dict(id="namco-museum-archives-console", tags=["Namcot Collection", "Namco Museum Archives Vol 1",
                                                   "Namco Museum Archives Vol 2"],
         title="Namcot Collection / Namco Museum Archives (console games)", group="Namco",
         platform="Nintendo Switch, PlayStation 4 (physical or store download)",
         match=["namcot collection", "namco museum archives", "namco museum"],
         how="Add the game's XCI or NSP. The games are in an M2 archive (alldata.bin / alldata.psb.m); "
             "RomExtract reads it. Only the console (Famicom/NES) games are collected; the arcade games are "
             "out of scope and skipped.",
         needs=SWITCH_NEEDS,
         notes="Namco Museum Archives itself is mostly arcade. The Famicom games in it (and the whole "
               "Namcot Collection) are what this module lists."),
    dict(id="metal-gear-master-collection", tags=["Metal Gear Solid Collection"],
         title="Metal Gear Solid: Master Collection Vol. 1 (NES games)", group="Konami",
         platform="Nintendo Switch, PlayStation 4/5, Xbox (physical or store download)",
         match=["master collection", "metal gear solid master", "metal gear solid collection"],
         how=SWITCH_HOW + " The archive is M2's alldata.bin / alldata.psb.m.", needs=SWITCH_NEEDS,
         notes="Metal Gear and Snake's Revenge (NES). The MSX versions and the PlayStation games are not "
               "listed."),
    dict(id="retro-bit-generations", tags=["Retro-Bit Generations"],
         title="Retro-Bit Generations", group="Retro-Bit", platform="Console release",
         match=["retro-bit generations", "retro bit generations", "generations"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="NES games. Which consoles it is on has not been checked."),
    dict(id="qubyte-classics", tags=["QUByte Classics"],
         title="QUByte Classics", group="QUByte", platform="Nintendo Switch, PlayStation, Xbox (store download)",
         match=["qubyte"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="Individual re-releases of SNES, Mega Drive and Game Boy games. Each is a separate store "
               "listing; the checklist covers them all."),
    dict(id="sega-ages-switch", tags=["Sega Ages"],
         title="SEGA Ages (Switch)", group="Sega", platform="Nintendo Switch (store download)",
         match=["sega ages"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="Mega Drive and Master System games that the Switch Ages releases carry."),
    dict(id="snk-40th-console", tags=["SNK 40th Anniversary Collection"],
         title="SNK 40th Anniversary Collection (console games)", group="SNK",
         platform="Nintendo Switch, PlayStation 4, Xbox One (physical or store download)",
         match=["snk 40th"], how=SWITCH_HOW, needs=SWITCH_NEEDS,
         notes="Only the NES games are listed. The arcade games are out of scope."),
    dict(id="sega-3d-classics-3ds", tags=["Sega 3D Classics"],
         title="Sega 3D Classics (3DS)", group="Sega", platform="Nintendo 3DS (cartridge or eShop)",
         match=["3d classics", "sega 3d"], how="Add a decrypted 3DS install or CIA. The games are compressed "
         "inside the package; RomExtract matches what it can read by hash.", needs=[],
         notes="Master System games inside the 3D remakes. Needs decrypted game files; untried."),
    dict(id="mega-man-x-collection", tags=["Mega Man X Collection"],
         title="Mega Man X Collection", group="Capcom", platform="PlayStation 2, GameCube (disc)",
         match=["mega man x collection", "rockman x collection"], how=SWITCH_HOW.replace("XCI or NSP", "disc image"),
         needs=[], notes="The SNES games Mega Man X and X2 are on the disc as plain files."),
    dict(id="super-mario-all-stars-25th", tags=["Super Mario All-Stars - 25th Anniversary"],
         title="Super Mario All-Stars: 25th Anniversary Edition", group="Nintendo", platform="Wii (disc)",
         match=["super mario all-stars", "super mario all stars", "rmcp01", "rmcj01", "rmce01"],
         how="Add the Wii disc image. The SNES game is on the disc as the same files the Virtual Console "
             "uses, minus the wad. RomExtract rebuilds the SNES sound it keeps separately.",
         needs=[], notes="A RED-Project reply confirms the disc files match the Wii Virtual Console version."),
]


def build(spec, names):
    tags = spec["tags"]
    expected = sorted(n for n in names if any("(%s)" % t in n or n.endswith("(%s)" % t) for t in tags))
    # Disc tracks and the like stay out; a checklist item is one game.
    expected = [n for n in expected if not re.search(r"\((Track|Disc)", n)]
    mod = {"id": spec["id"], "title": spec["title"], "group": spec["group"], "platform": spec["platform"],
           "source": "Console game files", "how": spec["how"], "needs": spec.get("needs", []),
           "status": "untested", "match": spec["match"], "expected": expected}
    if spec.get("bios_files"):
        mod["bios_files"] = spec["bios_files"]
        mod["bios"] = [b["name"] for b in spec["bios_files"]]
    notes = spec.get("notes", "")
    mod["notes"] = (notes + " " if notes else "") + "Not yet checked against a real copy."
    return mod, expected


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    colls = modules.load_collections(log=lambda m: None)
    D = app.build_database(app.load_settings(), colls, log=lambda m: None)
    names = set()
    for es in D.by_crc.values():
        for e in es:
            if (e.source or "").startswith(("No-Intro", "Redump")):
                names.add(e.name)
    for spec in SPECS:
        mod, expected = build(spec, names)
        print("%-34s expected %3d" % (spec["id"], len(expected)))
        if not expected:
            print("   !! nothing carries the tag(s) %s" % spec["tags"])
        if not args.check:
            with open(os.path.join(OUT, spec["id"] + ".json"), "w", encoding="utf-8") as f:
                json.dump(mod, f, indent=2, ensure_ascii=False)
                f.write("\n")


if __name__ == "__main__":
    main()
