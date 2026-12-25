# Coverage

What RomExtract does for each game on the preservation master list. Test results for each region and revision are in the [RomExtract Compatibility Tracker](https://github.com/DrRetroMod/RomExtract-Compatibility). Statuses:

| Status | Meaning |
|---|---|
| **Tested** | Has a module and was checked against a real copy. Results listed. |
| **Module** | Has a module with a checklist and hashes from RED-Project or game-extraction-toolbox, but no real copy has been scanned yet. |
| **Generic** | No module. The scanner still finds ROMs if they are stored whole, or inside a container it can open (zip, 7z, Yaz0/Yay0, RARC, U8, CPK, AFS, NitroFS, UnityFS, M2 archives and more), and names them by No-Intro hash. Untried. |
| **Needs work** | The ROMs are stored in a converted or custom-compressed form that nobody has documented yet. |
| **Not ROMs** | The games are rewritten ports or reimplementations; there is no original ROM inside. |
| **Not covered yet** | In scope, but no module and no known extraction method. Needs investigation. |
| **Out of scope** | Anything excluded by the Scope rules below (arcade/MAME sets, mini consoles and firmware, Virtual Console and online-service catalogues, PC-storefront-only releases). |

## Where we are (0.0.30, 2026-12-25)

87 collection modules ship with the app: 30 marked supported, 4 partial, 2 with no ROMs inside, 51 untested. Only the rows marked **Tested** (and Classic NES Series, listed as "Works") have been run on a real copy; every other module is untried, because no copy of those games was available to scan.

Real copies scanned since 0.0.22: a Mega Drive folder (Mega Games 6 splits into its six games, all unverified; lock-on dumps give only the BIOS), and a GBA folder (the Classic NES Series carts and the first Scooby-Doo game verified exact; the Crash & Spyro Super Packs and Scooby-Doo's second game unverified). Five modules were added in 0.0.24 (Konami Antiques MSX, Activision Classics PS1, Mega Man Zero Collection DS, Nintendo 3D Classics, Castlevania Dracula X Chronicles), and MSX became a known system. In 0.0.28: Fight Night Round 2, Mega Man X Collection, the NES Remix and Famicom Remix packs, Ultimate NES Remix, Super Mario All-Stars (Wii), Mega Man Zero Collection, Sega 3D Classics, Activision Anthology and Classics, five Sega Ages discs, the Konami MSX collections, the Mega Drive Collection discs, Castlevania: The Dracula X Chronicles and Sonic Jam.

| Status | Rows below |
|---|---|
| Tested (incl. Works) | 35 |
| Module | 28 |
| Generic | 40 |
| Needs work | 5 |
| Needs a dump to test | 1 |
| Not ROMs | 14 |
| Not covered yet | 4 |
| Out of scope | 18 |

## Scope

1. **In:** games with a physical release (disc, cartridge, CD-ROM) that embeds other games' ROMs.
2. **In:** digital releases sold only on console stores (Nintendo eShop, PlayStation Store, Xbox store/XBLA).
3. **Out:** games whose only source is a digital PC storefront: files installed by Steam, Epic, GOG, Amazon, the Mac App Store or Battle.net. It is the store that rules a game out, not the PC. A PC disc or disc image (Sega Mega Drive Classic Collection – Gold Edition, Atari: 80 Classic Games, Sega Smash Pack) is in scope. A game that also has a console or physical release is in scope through that release, and only that release. If RomExtract would be reading the store's build, it's out even when you own a boxed copy (Atari Vault).
4. **Out:** mini consoles, console firmware, and Virtual Console / online-service catalogues (Switch Online and similar). These are a separate project.
5. **Out:** arcade/MAME sets. Decided 2026-12-24: they belong in the user's separate Neo Geo extractor, which they may expand to arcade later. Console games inside arcade compilations stay in scope.
6. **Kept regardless:** BIOS and boot ROMs found in any in-scope game (listed in that game's own row and module, not on a page of their own), and unverified ROMs with valid headers (they may be builds No-Intro lacks).
7. **Not ROMs:** rewritten ports and reimplementations are listed as such but not extracted.

The scanner may still pick up ROMs stored whole in any folder you give it, whatever the source.

Anything RomExtract finds but cannot verify is still kept, in `_Unverified/`, since it may be a version No-Intro hasn't catalogued.

## 1. Nintendo GameCube

| Game | Status | Notes |
|---|---|---|
| Animal Crossing | **Tested** (Europe, USA) | 34 NES games and the FDS BIOS. Other FDS BIOS variants (CRCs `1C7AE5D5`, `5E607DCF`, `4DF24A6C`, `0BA8D953`, `6C1BCC70`, `17E30673`, `34E2B2C7`, `7D8F0C3C`) are recognised wherever they turn up. Australia is in the module, untested. |
| Doubutsu no Mori+ / e+ (Japan) | **Module** | Japanese versions are in the Animal Crossing module, untested. |
| Zelda: Collector's Edition | **Tested** (Europe) | Zelda I & II, Ocarina of Time, Majora's Mask. USA and Japan untested. |
| Zelda: Ocarina of Time / Master Quest | **Tested** (Europe) | USA and Japan (Toki no Ocarina GC) are in the module, untested. |
| Sonic Mega Collection | **Tested** (Europe) | |
| Sonic Gems Collection | **Tested** (Europe) | |
| Sonic Adventure DX: Director's Cut | **Tested** (Europe Rev 1) | All 12 Game Gear games. |
| Pokémon Box: Ruby & Sapphire | **Tested** (Europe Rev 1) | 20 Ruby/Sapphire ROMs and the GBA BIOS. The BIOS has two instructions patched on disc; RomExtract restores the original bytes, so it matches the real BIOS. |
| Pokémon Channel | **Tested** (Europe) | 12 Pokémon mini ROMs (3 in No-Intro, 9 kept as unverified) and the BIOS. Versions 0.0.7 to 0.0.10 miss the 9. |
| Fight Night Round 2 | **Tested** (Europe) | GameCube version. Super Punch-Out!! verified. |
| Metroid Prime | **Tested** (Europe) | NES Metroid. |
| Star Fox: Assault | **Tested** (Europe) | Xevious, Battle City, Star Luster. |
| Nintendo Puzzle Collection (Japan) | Generic | GBA multiboot programs are picked up by header. |
| Naruto Collection, Tower of Druaga (JP), MGS: The Twin Snakes special disc | Generic | |
| Mega Man Anniversary Collection | Not ROMs | Re-built ports, per the list's own notes. |
| Mega Man X Collection (PS2, GameCube) | **Tested** (USA, GameCube) | Mega Man X and X2 verified; the other games are rebuilt ports. PS2 version untested. |
| Midway Arcade Treasures 1–3, Namco Museum 50th | Out of scope | Arcade. |
| Intellivision Lives! | Generic | Intellivision ROMs have no header; turn on Deep scan. |
| Other GBA multiboot targets (Crash Blast!, Dakar 2, PSO NiGHTS, demo discs) | Generic | Multiboot programs are found by header and kept as unverified when No-Intro doesn't list them. |

## 2. Nintendo 64

| Game | Status | Notes |
|---|---|---|
| Doubutsu no Mori | Generic | Tested: 7 Famicom games verified, the rest kept as unverified. |
| Excitebike 64 | Needs work | NES Excitebike isn't stored whole or in any known N64 compression (checked: Yay0, Yaz0, MIO0, gzip, deflate). |
| Pokémon Stadium (JP), Stadium 2, Stadium Gold & Silver | **Tested** (Europe) | Game Boy and Game Boy Color boot ROMs. |
| Donkey Kong 64 | Not ROMs | Jetpac and Donkey Kong are N64 reimplementations. |
| GoldenEye 007 | Not ROMs | The leftover ZX Spectrum emulator has no game ROMs. |

## 3. Nintendo Wii

| Game | Status | Notes |
|---|---|---|
| Kirby's Dream Collection | **Tested** (USA), partial | 5 of 6 from the whole disc (needs the Wii common key). Kirby Super Star is verified with its sound put back; Kirby's Dream Land 3 can't be made exact. |
| Super Smash Bros. Brawl / Dairantou Smash Bros. X | **Tested** (Europe Rev 1) | All 13 Masterpieces, SNES sound put back. Needs the Wii common key. |
| Super Mario All-Stars 25th Anniversary (Wii) | **Tested** (Europe), partial | The SNES game is complete and its sound is put back, but it stays unverified: the disc's sound data dropped the lowest bit of the 174 quietest sample blocks. |
| Dragon Quest 25th Anniversary (JP) | Generic | |
| Metal Slug Anthology, SNK Arcade Classics, Data East, Namco Museum Megamix/Remix, Milestone Shooting | Out of scope | Arcade / Neo Geo. |
| Wii Virtual Console | Out of scope | |

## 4. Nintendo Wii U

| Game | Status | Notes |
|---|---|---|
| Super Smash Bros. for Wii U | **Tested** (Europe) | All 23 Masterpieces from the game's data packs, SNES sound put back. |
| NES Remix Pack, Famicom Remix 1 + 2, Ultimate NES Remix | **Tested** (USA, Japan, Europe 3DS) | Wii U packs: 46 of 47 base ROMs verified in each, as `.wua` and as `.wux` with the disc's key. 3DS: 18 NES games and 3 disk games verified. All include the FDS BIOS. The disk version of Kid Icarus matches no known dump. Remix patches are not in the files. |
| amiibo Touch & Play | Module | 32 NES and SNES games in .szs files; the FDS BIOS is inside the Lost Levels file. Untried. |
| amiibo Tap, Super Mario 3D World | Generic | Reads decrypted installs, Cemu `.wua` files, and encrypted `.wux`/`.wud` discs when you have the keys. |
| Wii U Virtual Console | Out of scope | |

## 5. Game Boy Advance

| Game | Status | Notes |
|---|---|---|
| Classic NES Series | Works | All 12 carts tested (each a No-Intro verified dump), each giving its complete NES program; module `classic-nes-series`. Start, end and size are read from the cart's own loader record. The six two-player carts hold three program images and only the last contains the game. Zelda II keeps its CHR apart, uncompressed, as two sets of GBA tiles; both are converted back without loss and saved. The programs are GBA editions, not the NES dumps: graphics redrawn for the 160-line screen, new copyright text, and in Bomberman, Castlevania, Metroid, Zelda and Zelda II some instructions replaced by opcode `$42`, a call into the cart's emulator. The iNES header is added (mapper and mirroring from the original NES board). In Mesen all boot; Castlevania's title is garbled and Super Mario Bros. freezes on its title, because its sprite 0 now points at a blank tile. FCEUmm stops at `$42`. `python3 -m romextractor gba-nes --extract DIR CART.gba` does the same on its own. |
| 2 Games in 1 – Scooby-Doo! Mystery Mayhem + Cyber Chase (Europe) | **Tested** | Module `gba-2-games-in-1`. Mystery Mayhem: exact No-Intro match once the header the menu replaced is put back. Cyber Chase: its 4,415 addresses are moved back by 4 MB. On its own it gave the same picture and sound in mGBA as on the cart, into the first level, but it isn't an exact dump, so it's saved unverified. |
| Crash & Spyro Super Pack Volumes 1–3 (Europe) | **Tested** | All six games run on their own in mGBA, saved unverified. The Spyro games keep the compilation's header, because their original title isn't on the cart. The Crash games have their addresses moved back, and the calls the publisher added to the save code taken out. Compared with the cart for 50 seconds: Crash 2 identical; Nitro Kart differs in single picture frames; Crash Fusion in single picture frames and about 12 frames of sound, cause not found. Later parts weren't played. |
| Other multi-game GBA carts | Generic | Split the same way. The first game is set to start itself; the others are kept as found until a module marks them as confirmed. Untried. |
| Famicom Mini series (incl. the Disk System titles) | Needs a dump to test | Expected to use the Classic NES Series loader, so the cartridge titles (01–20) should extract, with a guessed mapper for titles not in the Classic NES Series. The Disk System titles (21–30) probably hold disk data and need their own work. The Famicom Mini FDS BIOS (CRC `6C1BCC70`) is recognised when found. |
| Hudson Best Collection 1–6, Kunio-kun Nekketsu Collection 1–2, Jajamaru Jr. Denshouki | Generic | Vaiski's romextract has extraction scripts for these (GPL-3.0, not used here). Not yet a module. |
| Metroid: Zero Mission | Needs work | The NES Metroid is in the cart but rearranged; RomExtract keeps it as an unverified 128 KB file. |
| Phantasy Star Collection, Sonic the Hedgehog Genesis | Not ROMs | Conversions. |
| Activision Anthology (GBA) | Generic | |

## 6. Nintendo DS

| Game | Status | Notes |
|---|---|---|
| Sonic Classic Collection | **Tested** (Europe) | All 7 ROMs. SEGA's DS changes are undone and the DS copies kept. |
| Contra 4 / Contra Dual Spirits | Generic | NES Contra and Super C; the cart's files are unpacked and searched. |
| Atari Greatest Hits 1–2, Intellivision Lives! (DS) | Generic | 2600 and Intellivision ROMs have no header; turn on Deep scan. |
| Namco Museum DS | Out of scope | Arcade. |
| Retro Game Challenge, Dragon Ball DS 2, Ganbare Goemon Toukai Douchuu | Generic | |
| Mega Man Zero Collection | Not ROMs | Tested (Europe): rebuilt as DS programs, with each game's graphics, stages and music in DS files. No Game Boy Advance ROM or header inside. |

## 7. Nintendo 3DS

| Game | Status | Notes |
|---|---|---|
| Mega Man Legacy Collection 3DS, Kunio-kun Famicom-Hen, J Legend Retsuden, Medarot Classics, Lost Heroes, PachiPara 3D, Fukkoku Archives | Generic | Needs decrypted game files. |
| Sega 3D Classics Collection | **Tested** (Europe) | 6 ROMs verified: Altered Beast (2), Sonic The Hedgehog (2), Fantasy Zone II and Maze Walker. Two Fantasy Zone builds with FM sound match no known dump and are kept as unverified. Needs a decrypted image. The separate eShop 3D Classics are untried. |
| Nintendo 3D Classics (Excitebike, Kirby's Adventure, Kid Icarus, Urban Champion, TwinBee, Xevious) | Module | eShop NES/Famicom games. Needs decrypted game files; untried. |
| 3DS Virtual Console | Out of scope | The 3DS VC FDS BIOS variants are recognised when found. |

## 8. PlayStation

| Game | Status | Notes |
|---|---|---|
| PS1 Namco Anthology Vol. 1 & 2 | Not ROMs | Famicom games are stored with their instructions changed for the PlayStation port (only Star Luster is intact), and the Mega Drive games are native ports, so the CRCs never match the cartridges. |
| Chrono Trigger (JP), Final Fantasy Chronicles, Rockman Complete Works 1–6, Sonata, Memorial Series Sunsoft 1–6, Jaleco Collection, Tantei Jinguuji Saburou, Namco Anthology 1–2 | Generic | PlayStation disc images are read; nothing tried on a real disc yet. |
| Konami Antiques MSX Collection Vol. 1–3, Ultra Pack (Saturn) | **Tested** (Japan, all four discs) | All 30 MSX games unpack. Konami changed them for the discs, so 29 are kept as unverified; Konami's Billiards is verified. |
| A Collection of Activision Classic Games for the Atari 2600 | **Tested** (USA) | All 30 Atari 2600 games verified. |
| Zanac X Zanac | Needs work | Reported as not extractable. |
| Namco Museum 1–5/Encore, Capcom Generations, Atari/Williams Arcade collections | Out of scope | Arcade. |

## 9. PlayStation 2

| Game | Status | Notes |
|---|---|---|
| Sega Genesis Collection / Sega Mega Drive Collection (PS2, PSP) | **Tested** (USA and Europe, PS2 and PSP) | All 28 Genesis games on the USA discs and all 27 on the European ones. Arcade games are out of scope. |
| Sonic Mega Collection Plus | **Tested** (Europe) | |
| Sonic Gems Collection (PS2) | Generic | |
| Activision Anthology | **Tested** (Europe) | 50 Atari 2600 games verified, one in each RPF pack. |
| Intellivision Lives! | **Tested** (Europe) | All 75 games and 2 BIOS files. |
| Sega Ages 2500: Vol. 20 Space Harrier, 25 Gunstar Heroes, 28 Tetris, 29 Monster World, 33 Fantasy Zone | **Tested** (Japan) | 3, 7, 2, 13 and 38 console games verified. Vol. 20 and 33 also hold a Japanese Master System boot ROM (collected as shipped). Games Sega changed are kept as unverified. System 16 and other arcade ROMs are out of scope. |
| Sega Ages 2500 (the rest: Hokuto no Ken, Phantasy Star, others) | Module | The same BIN.PAK or CCF packs are read. Untried. |
| Kinnikuman Muscle Grand Prix 2 Tokumori | Generic | |
| Atari Anthology, Capcom Classics, Midway Arcade Treasures, Taito Legends/Memories, Namco Museum 50th, Metal Slug, Oretachi Geasen Zoku, SNK collections | Out of scope | Arcade / Neo Geo. |
| Mega Man Anniversary | Not ROMs | |
| Metal Gear Solid 3: Subsistence | Not ROMs | MSX2 games are modified and reported as not extractable. |

## 10. PSP

| Game | Status | Notes |
|---|---|---|
| EA Replay (PSP) | Needs work | ROMs are in `roms.viv`, each starting with the bytes C7 82 and smaller than the cartridges: an unknown extra compression, and the games were edited for Sony's button rules. |
| Sega Genesis / Mega Drive Collection (PSP) | Not covered yet | Games are `.PRX` files; no method found. |
| Sega Genesis / Mega Drive Collection | Module | Same as PS2. |
| Castlevania: The Dracula X Chronicles | Not ROMs | Tested (Europe): the original Rondo of Blood is only a shortened data track with re-encoded music, not a copy of the PC Engine disc. |
| TwinBee Portable, Activision Hits Remixed, Capcom Classics Reloaded (SNES parts), Atari Classics Evolved | Generic | |
| PC Engine Best Collection (Soldier, Tengai Makyou, Ginga Ojousama) | Generic | HuCard `.pce` files and the Super System Card are picked up by hash. CD games use re-encoded audio, so they can't match the original discs. |
| Salamander Portable, Gradius, Parodius, Capcom Puzzle World, Midway, Namco, SNK collections | Out of scope | Arcade. |
| PSP digital releases (PlayStation Store) | Not covered yet | In scope under rule 2; no module. |

## 11. PlayStation 3 and 13. Xbox 360

| Game | Status | Notes |
|---|---|---|
| Sega Mega Drive Ultimate Collection / Sonic's Ultimate Genesis Collection | **Tested** (Europe, Xbox 360) | All 42 ROMs. |
| Sonic Generations, Splatterhouse (2010), Ecco and Comix Zone (XBLA), Sega Vintage Collection | Generic | Needs the extracted game files. |
| Jetpac Refuelled | Generic | ZX Spectrum isn't a system RomExtract names yet; found files stay unverified. |
| Arcade collections, PS1/PS2/PC Engine Classics catalogues | Out of scope | |

## 12. Original Xbox

| Game | Status | Notes |
|---|---|---|
| Ninja Gaiden (2004) | Generic | |
| Sonic Mega Collection Plus | Generic | Same data as the tested PS2 version. |
| Intellivision Lives! | Generic | |
| Mega Man Anniversary | Not ROMs | |
| Ninja Gaiden Black, TMNT 3, arcade collections | Out of scope | Arcade. |

## 14. Sega Saturn, 15. Dreamcast, 16. Mega-CD

| Game | Status | Notes |
|---|---|---|
| Sega Ages Phantasy Star Collection, I Love Mickey/Donald, Thunder Force Gold Packs | Generic | |
| Sega Smash Pack Vol. 1 (DC), Dream Passport 3 | Generic | |
| Sonic Jam | Not ROMs | Tested (Europe): nothing found; the games are modified Saturn ports. |
| Shenmue I/II | Not ROMs | Disc 1 (Europe) scanned deep through its .gdi: no ROMs found. Hang-On is Dreamcast code (`HANGON.BIN`, `HANGON.EMU`), Space Harrier a packed `HARRIER.PKS`. Arcade games are also out of scope (rule 5). |
| Sega Classics Arcade Collection (Mega-CD) | Not ROMs | Tested: nothing inside. |
| Yu Suzuki Game Works, arcade collections, Bang Bang Busters | Out of scope | |

## 17. Other consoles

| Game | Status | Notes |
|---|---|---|
| Mega Games 6 (Europe, Mega Drive) | **Tested** | Module `mega-games`. All six games (Super Hang-On, Columns, World Cup Italia '90, Golden Axe, Streets of Rage, The Revenge of Shinobi) run on their own, saved unverified: none is an exact dump. Addresses, video copy commands and sound banks are moved back to the start of a cartridge; three games get their start-up table, and two of those a header, made again. In Genesis Plus GX each matched the cart in picture and sound for 90 seconds at several button timings. Later parts weren't played. Golden Axe's address list was checked against a separate dump of the original. |
| Other Mega Games carts | Generic | Split the same way if their menu works alike; only the first game is made to run, the others are kept as found. Untried. |
| Makai Toushi SaGa (WonderSwan Color) | Generic | |
| Neo Geo CD | Out of scope | |
| Nintendo Power (Japan, 1998 internal CD-ROM; SNES retail ROMs) | Module | Module with no checklist (no database names the contents). The disc's file system is read by the ISO9660 unpacker. Untried on a real disc. |
| Evercade cartridges (Namco, Sunsoft, Turrican, Rare Collection 1, Atari Lynx Collection 1 and others) | Module | A cartridge dump is a FAT disk; the new FAT/MBR unpacker reads it (checked against a macOS-made FAT16 image, not a real cartridge). Arcade sets on a cartridge are out of scope. |
| PS Vita, PS4/PS5/Xbox One/Series (Rare Replay, MediEvil, Cotton Saturn Tribute and others) | Generic | Only once the game files are decrypted. |

## 18. Nintendo Switch

| Game | Status | Notes |
|---|---|---|
| Disney Classic Games Collection (with Jungle Book) | **Tested** (Switch) | Every listed ROM, plus the three Game Boy boot ROMs. The Jungle Book sound-test ROM has no No-Intro entry, so it's unverified. |
| Animal Crossing: New Horizons | Generic | The FDS BIOS variants are recognised by CRC if found. |
| Super Mario 3D All-Stars, NWC: NES Edition, Fire Emblem Shadow Dragon, Pokémon FireRed/LeafGreen | Generic | |
| Capcom Arcade Stadium, fighting collections, Arcade Archives, ACA Neo Geo, Toaplan, S-Tributes, Street Fighter 30th Anniversary, Samurai Shodown NeoGeo Collection, Psikyo and other arcade collections | Out of scope | Arcade (scope rule 5). |
| Atari 50, Tetris Forever, Llamasoft, Karateka, Blizzard Arcade, Double Dragon & Kunio-kun, Medarot Classics Plus, Turrican, Worms, Clock Tower, Last Ninja, Wonder Boy collections, Sonic Origins, Pac-Man Museum+, Namcot Collection, Yu-Gi-Oh! Early Days, MGS Master Collection | Generic | MGS Master Collection uses the same M2 archive as Castlevania, so it is unpacked; its MSX and NES games may match, its PS1 discs probably won't match Redump. |
| Castlevania Anniversary Collection, Castlevania Advance Collection, Contra Anniversary Collection | Module | Switch, PS4 and Xbox One releases. Checklists and hashes from RED-Project; the M2 archive reader already covers `alldata.bin`. The Advance ROMs come out without sound, and restoring it needs third-party patches that can't be shipped. Untried on a real copy. |
| Castlevania Dominus Collection | Not covered yet | The M2 archive key used by the other Konami collections does not work and no key has been found; it may not be ROM-based. |
| Mega Man Legacy Collection 1 (Steam build) | Module | `Proteus.exe` is cut into six NES games (Japanese and US) with iNES headers added; the table is checked for size and overlap by tests. Not checked against a real executable. |
| Mega Man X Legacy Collection 1–2, Battle Network Legacy Collection | Module | Capcom's own emulation, layout not described; the module lists the dumps No-Intro has so stored-whole copies are recognised. Untried. |
| Mega Man Legacy Collection 2, Star Force Legacy Collection | Generic | Switch and PS4 releases. Mega Man 7 has two 2.3 MB `rm07_common.lzs` files that might hold a ROM; the format is unknown. Untried. |
| Mega Man Zero/ZX Legacy Collection | Not ROMs | A RED-Project reply says the games are native ports. |
| Rayman 30th Anniversary Edition, Bubsy: The Purrfect Collection, Bubsy Two-Fur | Module | Checklists and hashes from RED-Project. Jaguar ROMs are now recognised by hash (new Atari Jaguar system). Untried on a real copy. |
| TMNT: The Cowabunga Collection, Toy Story Retro Roundup!, Yu-Gi-Oh! Early Days Collection, The Disney Afternoon Collection | Module | Digital Eclipse releases; assets.pie is already read. Early Days also ships two boot ROMs (collected as BIOS). Toy Story's ROMs have Nintendo and Sega mentions removed, so they will not match the original dumps. Cowabunga's PC files gave every listed ROM; no console copy tried. |
| Double Dragon Trilogy | Generic | On No-Intro and the extraction toolbox. Untried. |
| Neo Geo Pocket Color Selection Vol. 1 | Module | Plain files. The PC files gave all but The Match of the Millennium (sold separately there) and both boot ROMs; no console copy tried. |
| Neo Geo Pocket Color Selection Vol. 2 | Module | No checklist (no DAT yet); carries the same two boot ROMs as Volume 1. The PC files read correctly; no console copy tried. |
| Assault Suits Valken Declassified | Module | Two SNES games in the M2 archive (same key as Konami's). Untried. |
| Sega Genesis Classics (Sega Mega Drive & Genesis Classics) | Module | Set 1 is plain files and Set 2 is `.pak`, which the existing PSCD reader handles. Hashes and checklist from RED-Project; Gold Edition variants may need more work. Untried on a real copy. |
| Collection of Mana / Seiken Densetsu Collection, Collection of SaGa | Module | Mana: M2 archive (the same reader as Castlevania). SaGa: Unity bundles. Untried. |
| Namcot Collection and Namco Museum Archives (the console games only) | Module | M2 archive, already read. The arcade games in the Archives are out of scope. Untried. |
| Snow Bros. Classic Collection, Ninja JaJaMaru Retro Collection, Aleste Collection, Darius Cozmic Collection (console), SNK 40th Anniversary (NES games only), Metal Gear Solid Master Collection Vol. 1 (NES games), QUByte Classics, SEGA Ages (Switch), Retro-Bit Generations | Module | Checklists from No-Intro's own product tags. File layouts for most are not described yet. Untried. |
| Zombies Ate My Neighbors and Ghoul Patrol | Module | Both SNES games sit whole in ZAMN_GP.exe on the PC builds (offsets for Steam and GOG, versions 1.0 and 1.1 are in the module); console builds are searched for SNES headers. Untried. |
| Tomba! Special Edition | Module | Disc images stored as plain .car files; no BIOS is shipped. Untried. |
| Gleylancer (Ratalaika) | Module | Mega Drive ROM as a plain file in the NSP; translation is patched in at run time so it will not match the original. Untried. |
| Yakuza Kiwami 3 & Dark Ties, Lost Judgment, Like a Dragon Gaiden | Module | Master System boot ROMs are cut out of the emulator libraries. The games are in .par archives, which are not opened yet. |
| Sonic Origins Plus (12 Game Gear games) | Needs work | The ROMs are in an encrypted bindata archive; the cipher is described by third-party scripts and not implemented here. |
| SUNSOFT is Back! | Module | Unity text assets with a 24-byte wrapper; the ROM is found by its iNES header. Untried. |
| Turrican Anthology Vol. I & II | Module | Zips inside the LZ4-compressed `main` executable, now read (new NSO and embedded-zip readers). Reported results were incomplete, so anything extracted is unverified. Untried. |
| Earthion, Rocket Knight Adventures: Re-Sparked, Super Double Dragon / Double Dragon Advance | Not covered yet | Earthion's `game.bin` is a compressed archive of seven ROMs with a custom vector table (the community unpacker is a script, not a format description). Rocket Knight is loose files on PC only. Double Dragon: no method found. |
| Nintendo Classics / Switch Online | Out of scope | |

## 19. Older PC and Mac releases

| Game | Status | Notes |
|---|---|---|
| Activision's Atari 2600 Action Pack 1 | Module | Packs 2 and 3: Generic. |
| Activision Anthology Remix Edition | Module | |
| Atari: 80 Classic Games in One | **Tested** (Europe), partial | 70 of 71. |
| Sega Smash Pack 1 and 2 (PC) | Module | |
| Sonic Adventure DX (PC) | **Tested** | Same Game Gear set as the GameCube. |
| Konami Collector's Series: Castlevania & Contra | Generic | |
| Intellivision Lives! / Intellivision Rocks (PC) | Generic | The Executive and Graphics ROMs are recognised by your BIOS folder. |
| Ys Complete Works (JP), MediaKite, Sega Game Honpo, MSX Magazine editions | Generic | |
| Atari's Greatest Hits, Atari Game Vault | Generic | |
| Taito Legends, Bubble Bobble & Rainbow Islands, Midway, Irem | Out of scope | Arcade. |

## 20. Modern PC releases

Under scope rule 3, rows here are in scope only where the game also has a console or physical release. Reviewed 2026-12-24: the PC-disc modules (Activision Action Pack, Atari 80, Sega Classic Gold, Smash Pack 1 and 2) are physical releases and stay; the PC-store-only Intellivision Collection module was removed. For the list below, the generic scan works on any copy, but a title counts as covered only where it also has a console release.

| Game | Status | Notes |
|---|---|---|
| Intellivision Collection of Classic Games | Out of scope | PC-store only (the same games are in Intellivision Lives!, which is covered). Module removed. |
| Super 3D Noah's Ark, Jim Power, Legend, Iron Commando, Dorke and Ymp, River City Girls Zero, Demons of Asteborg, Astebros, Snow Bros, Earnest Evans, Clock Tower Rewind, Rendering Ranger R2, Return of Double Dragon, Double Dragon Advance, Glover, Justice Ninja Casey, Feudal Bros, Psycho Dream, Griffin, Scurge: Hive, Dino Land, Final Zone, Traysia, Marron's Day, Sunsoft Is Back!, Route-16 Turbo, Abarenbou Tengu & Zombie Nation, Gargoyles Remastered, Top Racer | Generic | Most of these ship the ROM as a plain file. |
| Tomba! 2 | Generic | PS1 disc image. |
| Arcade releases and individual Neo Geo releases | Out of scope | |

## 21. Mini consoles

All out of scope.
