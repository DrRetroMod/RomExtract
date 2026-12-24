# Coverage gap report (2026-12-24)

Compares `docs/coverage.md` (and the 29 modules in `romextractor/collections/`) against the
online master list in `docs/embedded-rom-master-list.md`. The check was by title search of
the docs, not by running scans, so "missing" means "not named in coverage.md", not "fails".

## Headline findings
1. **RED-Project is already this project's backbone.** It is https://github.com/farmerbb/RED-Project
   ("ROM Extraction Documentation Project"); README.md and the module JSONs already cite it.
   Its wiki Home lists ~28 items (3 mini consoles, 20 compilations, 3 standalone, 2 other,
   3 rip-from-hardware). The status and method for each lives on per-title subpages that
   were NOT read here (about 17 sidebar pages did not even render).
2. **coverage.md is far more thorough than the online master list** for physical media
   (22 sections, tested results per region). The master list adds little there.
3. **The two disagree in places, which is worth a check against real discs:**
   - Excitebike 64: No-Intro lists an embedded NES ROM; coverage.md says "Needs work"
     (not found in Yay0, Yaz0, MIO0, gzip, deflate).
   - Metroid: Zero Mission: No-Intro notes extraction failed (no header); coverage.md has it as
     an unverified 128 KB rearranged file. Consistent.
   - Donkey Kong 64 / GoldenEye / Sonic Jam / MGS3 Subsistence / Sega Classics Arcade
     Collection (Mega-CD): coverage.md says "Not ROMs" after testing; No-Intro lists DK64 as
     "ports?" and GoldenEye as emulator-only. Consistent with your tests; my earlier chat list
     was wrong to include Sonic Jam, MGS3 and the Mega-CD disc as extractable.

## Scope rules (confirmed 2026-12-24; same list as coverage.md)

1. **In:** games with a physical release (disc, cartridge, CD-ROM) that embeds other games' ROMs.
2. **In:** digital releases sold only on console stores (Nintendo eShop, PlayStation Store, Xbox store/XBLA).
3. **Out:** compilations sold only on PC stores (Steam, Epic, GOG, Amazon, Mac App Store, Battle.net). A title that also has a console or physical release is in scope through that release.
4. **Out:** mini consoles, console firmware, and Virtual Console / online-service catalogues (Switch Online and similar). These are a separate project.
5. **Out:** arcade/MAME sets. Decided 2026-12-24: they belong in the user's separate Neo Geo extractor, which they may expand to arcade later. Console games inside arcade compilations stay in scope.
6. **Kept regardless:** BIOS and boot ROMs found in any in-scope game (listed in that game's own row and module, not on a page of their own), and unverified ROMs with valid headers (they may be builds No-Intro lacks).
7. **Not ROMs:** rewritten ports and reimplementations are listed as such but not extracted.

The table below is filtered by these rules.

## Items on the master list that coverage.md does not name
Physical or physical-capable (worth adding as Generic / Needs work / Out of scope rows):
| Title | Source | Suggested status |
|---|---|---|
| Nintendo Power (1998 CD-ROM, SNES retail ROMs) | No-Intro (Redump link) | Generic, likely easy: ROMs on disc |
| Castlevania Anniversary Collection, Castlevania Advance Collection, Castlevania Dominus Collection | RED-Project, No-Intro | Add. coverage.md only mentions Konami Collector's Series |
| Contra Anniversary Collection | RED-Project | Add (M2 archive family, like Castlevania) |
| Mega Man Legacy 1, Battle Network Legacy 1/2, X Legacy, Zero/ZX Legacy, Star Force Legacy | toolbox, No-Intro | coverage.md names only the 3DS Legacy; README cites offsets for some. Add rows. |
| TMNT: The Cowabunga Collection | No-Intro | Add (Switch/PS4 physical) |
| Rayman 30th Anniversary Edition, Bubsy: The Purrfect Collection, Bubsy Two-Fur | No-Intro, toolbox | Add |
| Double Dragon Trilogy (listed under Switch DD & Kunio-kun only) | RED-Project, toolbox | Add explicit row |
| Neo Geo Pocket Color Selection 1 and 2 | RED-Project, No-Intro | Add (Switch release counts; not arcade) |
| Sega Genesis Classics (Switch, PS4, Xbox One releases of the Steam title) | RED-Project, toolbox 90% | Add via the console releases |
| Namco Museum Archives, SNK 40th, Street Fighter 30th, Samurai Shodown NeoGeo Collection, Psikyo, MK Arcade Kollection | RED-Project, toolbox | Have console releases, so in scope by store; arcade family, decide with the arcade question |
| Evercade cartridges (all) | No-Intro | Missing entirely; "probably emulated ROMs"; needs investigation |
| Rare Collection 1 (Evercade), Hyper Mega Tech Super Pocket Rare Edition | No-Intro | Missing; handheld/Evercade |
| Pac-Man World 2, Gradius III (PS2), Tekken 5 (PS2) | forum snippets | Hidden arcade games, unverified; Out of scope (arcade) |

Removed by rule 3 (PC-store only): Videopac Collection 1, Raiden Legacy, R-Type/R-Type II, Mortal Kombat: Legacy Kollection, Atari Vault, Irem Arcade Hits, the Steam-only builds of Mega Man/Disney/etc. Mini consoles removed by rule 4.

## Open decisions
- **Arcade collections** (Namco Museum, Capcom Classics, Taito Legends, Midway Arcade Treasures, SNK): rule 5. Decided out: they go to the separate Neo Geo extractor.
- **Evercade**: now has a module and checklist; format read by the new FAT reader.
- **coverage.md section 20** and the PC modules: reviewed. The PC-disc modules are physical releases and stay; the PC-store-only Intellivision Collection module was removed.

## Reverse direction: coverage.md has things the online lists lack
Sega Ages 2500 line, PSP PC Engine Best Collection, Kunio-kun / Hudson Best Collection
GBA cart notes, Contra 4, Pokémon Box BIOS patch restoration, Wii U Brawl/Smash sound
restoration, Intellivision Lives! (75 games + 2 BIOS). Those came from your own testing.

## Not done
- No scans were run; nothing here is a test result.
- RED-Project per-title wiki pages and its "DAT Files" / "ROM Extraction" folders were not opened.
- The Emulation General Wiki, fandom wiki and TCRF pages could not be read (403, 402, bad
  content), so those sources' entries are not represented.
