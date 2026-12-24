# Games and products that contain extractable ROMs: sourced master list

Compiled 2026-12-24 from online sources. Status tags in section 1 were corrected after review: only rows with an explicit note in the source say DUMPED; the rest are simply listed on No-Intro's page, whose per-row catalogued column was not captured. Official/licensed products only (no bootlegs).
Entries marked [DUMPED] are documented by a source as having been extracted. [LEAD] means
a source names it but the extraction is unconfirmed, unfinished, or "maybe a port".

**Scope note:** this file is an unfiltered snapshot. It includes PC-store-only and mini-console entries that the project's scope rules exclude. Use docs/coverage-gap-report.md for the filtered view.

## Sources actually read
- No-Intro wiki, "Official ROM dumps" (rev. 2 Dec 2026): https://wiki.no-intro.org/index.php?title=Official_ROM_dumps
  Primary source for sections 1-8. Its own To-do section says it is incomplete.
- No-Intro wiki, "List of licensed miscellaneous system ROM images" (rev. 30 Mar 2026):
  https://wiki.no-intro.org/index.php?title=List_of_licensed_miscellaneous_system_ROM_images
- game-extraction-toolbox (shawngmc), README status tables: https://github.com/shawngmc/game-extraction-toolbox
- vcromclaim (Wii Virtual Console extractor): https://github.com/Plombo/vcromclaim
- Seth Larson, GameCube SEGA collections (stub only; full post at
  https://sethmlarson.dev/extracting-genesis-and-game-gear-roms-from-sega-gamecube-collections, not fetched)
- Web-search snippets only (page bodies not read): Hidden Palace "Sega ROM Archive", TCRF pages,
  shmups.system11 "Games with secret hidden games" thread.

## Sources that could not be read (gaps to retry by hand in a browser)
- Emulation General Wiki, "Emulators inside games": HTTP 403
- Emulation fandom, "Emulators in Games": HTTP 402
- forum.system11.org hidden-games thread: DNS failure
- TCRF "List of Games with Overdump Data or Leftovers": returned a block of text aimed at AI agents
  instead of the article; it was ignored. TCRF may also be offline per a search snippet.
- RED-Project (https://github.com/farmerbb/RED-Project) was found later and its wiki Home was read; its per-title wiki subpages were not (see docs/coverage-gap-report.md).

## 1. Nintendo hosts

| Host | Embedded | Status / note |
|---|---|---|
| Animal Crossing (GC) / Animal Crossing e+ | NES (e+: multiboot GBA files containing NES) | DUMPED |
| Metroid Prime (GC) | NES Metroid | DUMPED; encrypted in NESemu.rel, plain in memory at runtime |
| Metroid: Zero Mission (GBA) | NES Metroid | LEAD: no header, extraction failed |
| Zelda: Collector's Edition (GC) | NES, N64 | listed |
| Ocarina of Time / Master Quest (GC) | N64 | listed |
| Nintendo Puzzle Collection (GC) | NES | listed |
| Star Fox: Assault (GC) | NES (Star Luster, Xevious, Battle City) as .rel files | DUMPED |
| Pokemon Channel (GC) | Pokemon Mini | listed |
| Pokemon Box: Ruby and Sapphire (GC) | GBA | listed |
| Pokemon Stadium / Stadium 2 (N64) | GB / GB, GBC | listed |
| Excitebike 64 (N64) | NES | listed |
| Doubutsu no Mori (N64) | NES | listed |
| Kirby's Dream Collection: Special Edition (Wii) | NES, GB, SNES, N64 | listed by No-Intro (cataloged) |
| Super Smash Bros. Brawl (Wii) | NES, SNES, N64 | listed |
| Super Mario All-Stars (Wii) | SNES | listed |
| Super Smash Bros. for Wii U | NES, FDS, GB | listed |
| Amiibo Tap: Nintendo's Greatest Bits (Wii U) | NES, SNES | listed |
| Super Mario 3D World (Wii U) | NES | listed |
| NES Remix / NES Remix 2 (Wii U), Ultimate NES Remix (3DS) | NES | listed |
| Super Mario 3D All-Stars (Switch) | N64, GC | listed |
| Animal Crossing: New Horizons (Switch) | NES (uses FDS BIOS rev 01) | listed |
| Nintendo World Championships: NES Edition (Switch) | NES | listed |
| Fire Emblem: Shadow Dragon and the Blade of Light (Switch) | NES | listed |
| Pokemon FireRed / LeafGreen (Switch) | GBA | listed, with per-language hashes |
| Nintendo Switch System Software | NES | listed |
| Nintendo Power 1998 internal disc | SNES retail ROMs | DUMPED (Redump link on page) |
| Metal Gear Solid: The Twin Snakes, Special Disc (GC) | NES | listed |
| Fight Night Round 2 (GC) | SNES | listed |
| Naruto Collection (GC) | GBA | listed |
| Tower of Druaga (GC) | NES | listed (datomatic 2356) |
| Balloon Fight, Clu Clu Land (Sharp Zaurus) | NES | LEAD: host undumped, maybe ports |

## 2. Nintendo platforms that carry other systems (Virtual Console and subscription)

| Platform | Systems inside | Notes |
|---|---|---|
| Wii Virtual Console | NES, FDS, SNES, N64, Arcade, PC Engine, SMS, Mega Drive, Neo Geo AES, C64, MSX, MSX2 | vcromclaim extracts NES, SNES, TG-16, Genesis, SMS, N64 from a NAND dump. Neo Geo, C64 and VC Arcade are not extractable by it. |
| New 3DS Virtual Console | NES, GB, SNES, GBC, GBA, GG, PC Engine, MSX, MSX2 | listed |
| Wii U Virtual Console | NES, FDS, SNES, N64, Wii, GBA, DS, PC Engine | listed |
| Nintendo Switch Online / Nintendo Classics | NES, SNES, GB, GBC, GBA, N64, Mega Drive, Virtual Boy | listed; FDS BIOS rev 01 |
| Switch 2 Nintendo Classics (GameCube) | GC | cannot be dumped yet |
| Contra 4 (DS) | NES Contra, Super C | DUMPED; Contra copy does not match the US retail ROM (footer and trailing zeros differ) |

## 3. Sega hosts

| Host | Embedded | Status |
|---|---|---|
| Sonic Adventure DX (GC, Director's Cut) | Game Gear games (also SNES ROMs per one source snippet) | DUMPED (toolbox 100%) |
| Sonic Mega Collection / Plus | Genesis, Game Gear | DUMPED (Seth Larson) |
| Sonic Gems Collection (GC, PS2) | Game Gear, Mega Drive; Sonic R and Sonic CD are Windows-based ports | DUMPED for GG/MD; 6 Game Gear titles not in Mega Collection Plus |
| Sonic's Ultimate Genesis Collection (PS3, 360) | Mega Drive | listed |
| Sega Genesis Collection (PS2, PSP; Digital Eclipse) | Mega Drive, Arcade | listed |
| SEGA Mega Drive and Genesis Classics (PC) | Mega Drive | toolbox 90% (some compressed variants outstanding) |
| Sega Smash Pack 1 and 2 (PC/DC) | Genesis | toolbox 100% (Pack 2 except Sega Swirl) |
| Sonic Classic Collection (DS), Sonic Generations, Sonic Origins, Sega Forever | Mega Drive / Game Gear | listed |
| Sega Genesis Mini 1 and 2, Game Gear Micro, Astro City Mini | dedicated hardware | listed |
| Sega Genesis Flashback (AtGames) | Mega Drive, SMS, GG | listed |
| GameTap (defunct) | Mega Drive, GG, Neo Geo, Arcade, Intellivision, 2600 | listed with archive links |
| Makai Toushi Saga (WonderSwan) | original GB version | noted |

## 4. Capcom, Konami, Namco, SNK, Atari, other publishers

| Host | Embedded | Status |
|---|---|---|
| Mega Man Legacy Collection 1 | NES | DUMPED (toolbox 100%) |
| Mega Man Legacy Collection 2 | NES/SNES/PS1/Wii (PS1, Wii probably ports) | LEAD |
| Mega Man Anniversary Collection | NES, SNES, Arcade, PS1 (PS1 probably ported) | LEAD |
| Mega Man X Legacy Collection 1 / 2 | SNES (X4 not ROM-based) | toolbox 75% |
| Mega Man X Collection (PS2, GC) | SNES | listed, details blank |
| Mega Man Battle Network Legacy Collection 1 and 2 | GBA | DUMPED (toolbox 100%) |
| Mega Man Zero/ZX Legacy, Star Force Legacy | GBA, DS (DS possibly ports) | listed |
| Rockman Complete Works (PS1) | NES | listed |
| Capcom Arcade Stadium 1 and 2 | Arcade | toolbox: 0-95%, conflicting rows; Steam depot needed for 95% |
| Capcom Beat 'Em Up Bundle | Arcade | toolbox 95% |
| Capcom Fighting Collection | Arcade (CPS2/CP3) | toolbox 90% |
| Marvel vs. Capcom Fighting Collection | Arcade | toolbox 71% (Punisher, MVC2 not done) |
| Street Fighter 30th Anniversary Collection | Arcade | toolbox 90% |
| Disney Afternoon Collection | NES | DUMPED (toolbox 100%) |
| Disney Classic Games (Aladdin, Lion King, Jungle Book DLC) | Genesis/SNES | toolbox 100% |
| Castlevania Anniversary Collection | NES, SNES, GB, Mega Drive | listed |
| Castlevania Advance Collection | GBA (may be ports) | LEAD |
| Castlevania Dominus Collection | Arcade, DS (DS possibly ports) | LEAD |
| Konami Collector's Series: Castlevania & Contra (PC) | NES | listed |
| Metal Gear Solid: Master Collection Vol. 1 | MSX2, NES, PS1 | listed |
| Metal Gear Solid: Master Collection Vol. 2 | GBC, others | LEAD |
| Konami Classics Vol. 1 and 2 (XBLA) | Arcade (may be ports) | LEAD |
| TurboGrafx-16 Mini | dedicated | listed |
| Teenage Mutant Ninja Turtles: Cowabunga Collection | Arcade, NES, GB, SNES, Mega Drive | listed |
| TMNT 3: Mutant Nightmare | possibly Turtles in Time arcade | LEAD |
| Double Dragon & Kunio-kun: Retro Brawler Bundle | NES + more | listed |
| Double Dragon Trilogy | NES | toolbox 100% |
| Kunio-kun Nekketsu Collection 1 and 2 (GBA) | NES | listed |
| Jajamaru Jr. Denshouki, Jaleco Memorial (GBA) | NES | listed |
| Hudson Best Collection Vol.1-6 (GBA) | NES | listed |
| Atari Vault | Atari arcade, 2600 | toolbox 90% (some arcade ROMs incomplete) |
| Atari 50 | Arcade, 2600, 5200, 7800, Lynx, Jaguar | listed |
| Golden Tee Arcade Classics | Arcade | listed |
| Bubsy Two-Fur, Bubsy: The Purrfect Collection | SNES (+ GB, MD, JAG, PS1) | toolbox 100% for Two-Fur |
| Namco Museum Archives Vol.1 and 2 | various | listed |
| Namco Arcade Game Series (Dig Dug, Galaga, Ms. Pac-Man, Pac-Man) | Arcade | toolbox 100% each |
| Pac-Man Museum Plus | Arcade | toolbox 40% |
| Arcade Collection Anniversary Classics (Konami) | Arcade | toolbox 88% (not Scramble) |
| SNK 40th Anniversary Collection | Arcade, NES | toolbox 100% |
| Samurai Shodown Neo Geo Collection, NeoGeo Classics by SNK, KOF '97 Global Match | Neo Geo | toolbox 100% (KOF97 needs Neo Geo BIOS) |
| Neo Geo Pocket Color Selection Vol.1 and 2 | NGPC | listed |
| Neo Geo Mini | dedicated | listed |
| IREM Arcade Classics, Breakers Collection, Blizzard Arcade Collection | Arcade/SNES/MD/DOS | toolbox 100% |
| Zombies Ate My Neighbors and Ghoul Patrol, Wonder Boy: The Dragon's Trap | various | toolbox 100% |
| Psikyo Shooter Collector's Bundle, Mortal Kombat Arcade Kollection | Arcade | toolbox 1% (audio ROMs stripped / missing) |
| Collection of SaGa: Final Fantasy Legend | GB | toolbox: extractor removed, 0%, needs reimplementing |
| Mortal Kombat: Legacy Kollection | Arcade, SNES, MD, GB, GG, 32X, PS1, GBA | listed |
| The Making of Karateka | Apple II, GB, NES, Atari 8-bit | listed |
| Worms Armageddon: Anniversary Edition | NES, SNES, GBC, GBA, MD | listed |
| Tetris Forever | Electronika 60, DOS, Apple II, NES, GB, GBC, SNES | listed |
| Rayman 30th Anniversary Edition | PS1, Jaguar, DOS, GBC, GBA, SNES | listed |
| Llamasoft: The Jeff Minter Story | ZX81, VIC-20, C64, Spectrum, Atari 8-bit, Konix, ST, Jaguar | listed |
| Yu-Gi-Oh! Early Days Collection | GB, GBC, GBA | listed |
| Medarots Classics (3DS), Medarot Classics Plus (Switch) | GB, GBC, GBA | listed |
| Lost Heroes, PachiPara 3D (3DS) | NES | listed |
| Ninja Gaiden Trilogy-in-Black (Xbox) | SNES, Arcade | listed |
| Dragon Quest 25th Anniversary (Wii) | NES, SNES | listed |
| Darius Cozmic Collection Arcade, Sagaia | Arcade, GB | listed |
| Videopac Collection 1 | Odyssey 2 | listed |
| X-COM: UFO Defense, Terror from the Deep, Apocalypse (PC) | DOS | listed |
| Bomberman Collection (Vol.1/2, PC disc) | PC Engine, SNES, PS1 (maybe ports) | LEAD |
| Piko titles (Super 3D Noah's Ark, Jim Power, Legend, Iron Commando, Dorke and Ymp) | SNES | listed |
| Dragonview (Kotobuki System) | SNES | listed |
| Retro-Bit Generations | NES, SNES, GB | listed |
| Evercade cartridges (Namco 1+2, Sunsoft 1+2, Turrican, Rare Collection 1 and others) | NES, GB, GBC, SNES and more | listed; page says Evercade probably holds emulated ROMs |
| Dedicated: NES Classic, SNES Classic, PlayStation Classic, Game & Watch Mario / Zelda | NES/FDS/SNES/GB/PS1 | listed |

## 5. Rare / UK-computer cases

| Host | Embedded | Status |
|---|---|---|
| GoldenEye 007 (N64) | ZX Spectrum emulator, test ROM and game list, no usable ROM images | DUMPED as emulator and test code only |
| Donkey Kong 64 | Jetpac / DK Arcade | LEAD: "ports?" |
| Jetpac Refuelled (360) | ZX Spectrum | listed |
| Rare Replay (Xbox One) | ZX Spectrum, NES, Arcade, N64, Xbox 360 | listed; page notes Xbox One cannot be datamined yet |
| Hyper Mega Tech Super Pocket Rare Edition | GBC, NES, N64 and more (14 Rare games) | listed |

## 6. Hidden-game leads from forum snippets (unverified, page bodies not read)
- Pac-Man World 2 (Xbox, PS2, GC): unlockable Pac-Man, Pac-Attack, Pac-Mania
- Gradius III (PS2): hidden early levels of Gradius and Salamander
- Tekken 5 (PS2): Starblade
- Atari Greatest Hits (DS): listed on No-Intro misc page, no description
- Jetpac / Metal Wolf Chaos DX debug build on disc: No-Intro to-do notes

## 7. No-Intro's own to-do list (known gaps)
More Evercade, Sega, Digital Eclipse, Namco, Piko, dedicated consoles, Project EGG-like, Nintendo leaks, Sega Ages,
Sega Smash Pack, Capcom titles; some GameCube multi-game demo discs; Classic NES Series and e-Reader;
DOSBox on Steam; "emulators inside games"; more Hyper Mega Tech; Wonder Boy Anniversary Collection;
Turrican Anthology Vol. I; Metal Slug Ultimate Collection; PicoPico; au Smart Pass Premium Classic Game.

## 8. Platforms covered by dedicated tooling today
- game-extraction-toolbox: 33 "playable" collections + 4 "unplayable", mostly PC/Steam builds. Run
  `gextoolbox tasks list` to get the exact task names (README tables have no platform column).
- vcromclaim: Wii NAND dumps only; Python 2.
