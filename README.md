<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/title-dark.svg">
    <img src="docs/title-light.svg" width="500" alt="RomExtract">
  </picture>
</h1>

> [!WARNING]
> **RomExtract is in alpha (0.0.30).** It only reads your files and writes to the output folder you choose, but expect rough edges and formats that aren't handled yet.

Find, verify and extract the original ROMs inside retro game collections you own. You can give it a disc image, a Switch package, an install folder, an archive or a single file. It unpacks whatever it understands, recognises ROMs by their structure, and confirms each one by hash against No-Intro and Redump.

**[See the compatibility tracker](https://github.com/DrRetroMod/RomExtract-Compatibility)** for every game, which regions have been tested and how many ROMs came out.

It isn't limited to the collections listed below. It also works on games nobody has written a module for. A ROM sitting in a save state, a memory dump or a `.dol` executable is found by its header and named by its hash.

## Start it

**Mac app.** Download `RomExtract-<version>-mac.zip` from the [latest release](https://github.com/DrRetroMod/RomExtract/releases), unzip it and move **RomExtract** to Applications. It opens in its own window; no browser is involved. It runs on Apple silicon and Intel Macs with macOS 11 or later, and uses macOS's own Python (if macOS offers to install the Command Line Tools the first time, accept).

The app isn't notarised by Apple yet, so the first time macOS will say it can't check it. Click **Done**, then open System Settings → Privacy & Security, scroll down and click **Open Anyway** next to RomExtract. You only need to do this once.

**From the source.** Double-click **`RomExtract.command`**, or from a terminal:

```bash
/usr/bin/python3 -m romextractor
```

Nothing else has to be installed for most collections. Switch and Wii images also need the `cryptography` library, once:

```bash
/usr/bin/python3 -m pip install --user cryptography
```

Optional tools are found in Homebrew's folders too, even when RomExtract is opened from Finder: `7zz` (`brew install sevenzip`) for 7-Zip archives and installers, and `zstd` for `.wua` files and some RVZ images.

To use it from the command line instead:

```bash
python3 -m romextractor scan "~/Games/Animal Crossing.iso" -o ~/ROMs
python3 -m romextractor scan ~/Games/Sega\ Smash\ Pack --dry-run
python3 -m romextractor match ~/ROMs --apply
python3 -m romextractor dats
python3 -m romextractor collections
```

## Preservation records

Every scan that saves files also writes these next to them:

- `romextract-manifest.json` and `.txt`: for each saved file, where it came from, what was changed in it, its CRC32, MD5 and SHA-1, which known dump it matched, and one of six fixed statuses: **Verified exact**, **Verified after fix**, **Reconstructed**, **Identified by name only**, **Unverified, known differences** and **Unverified**. Games from a collection module nobody has checked against a real copy are marked as such.
- `romextract.dat`: a Logiqx DAT of what was saved, for ROM managers.
- `unmatched.csv`: ROMs that matched no known dump, with the hashes and source a No-Intro or Redump submission needs.

**Preservation mode** (Options, or `--preservation`) turns every fix and conversion off, so each ROM is saved exactly as found. `romextractor verify <folder>` re-hashes a folder against its manifest and reports anything changed, missing or not listed. In the app, each ROM in a game's contents list shows its status, and a note when something was changed or an original was kept; the results screen has a "Show manifest" button for the full record.

## How it works

1. **Unpack.** It recurses through containers until no more layers are left. The supported containers are:
   - **Disc images:** GameCube (ISO, GCM, CISO, Dolphin RVZ, embedded TGC), Wii (ISO or WBFS with encrypted partitions decrypted on the fly, or RVZ, which needs no keys), Wii U (Cemu WUA, which needs no keys, or encrypted WUX/WUD), Nintendo 3DS (decrypted 3DS/CCI, CXI, APP and CIA), ISO9660 (PS2/PC), MAME CHD (v5, CD and DVD) and Xbox/Xbox 360 XDVDFS. RVZ, WBFS, WUA, WUX and CHD are read in place, decoding only the blocks a scan touches, so no space is needed for an unpacked copy.
   - **Switch:** NSP, XCI, NCA, RomFS and executables (NSO, LZ4-compressed). Zip files stored inside an executable are read when a collection asks for it. Switch files are very large, so they are only opened when you add the file itself; ones inside a folder named after the Switch (for example `Nintendo - Switch` or `switch`) are scanned along with the folder; Switch files in any other folder are left alone unless you turn on "Look inside Switch files in folders" (`--switch` on the command line).
   - **Disk images:** FAT12/16/32 volumes, with or without a partition table (flash cartridges such as Evercade).
   - **Dreamcast:** GD-ROM discs through their `.gdi` sheet (absolute sector numbers handled).
   - **Archives:** ZIP, gzip, xz, bzip2 and 7z.
   - **Nintendo formats:** RARC, U8, Yaz0, LZ10/LZ11, LZH8 (Wii Virtual Console), Wii U RPX and the data packs of Super Smash Bros. for Wii U.
   - **SEGA formats:** PRS, Sonic Mega Collection `.dat`, Sonic Classic Collection (DS) `Game.pak`, Mega Drive Classics PSCD `.pak` and PS2 Genesis Collection `.SR`.
   - **Digital Eclipse:** `.mbundle` (Apple binary plist) and `assets.pie`.
   - **Embedded streams:** zlib and Yaz0 data hidden inside other files.
2. **Fingerprint.** It searches every byte for cartridge headers:
   - **Nintendo:** iNES, FDS (including the QuickDisk format, which is converted), SNES, Game Boy/Color, GBA (including multiboot), N64 (in all three byte orders) and Pokémon mini.
   - **SEGA:** Mega Drive (including byte-swapped and interleaved `.smd` dumps), Master System and Game Gear.
   - **Others:** Neo Geo Pocket, Atari 7800 and Lynx.
   - **Headerless systems:** ColecoVision and Intellivision ROMs are found by hash-guided search.
3. **Verify.** It hashes each candidate (CRC32, then SHA-1 or MD5) and checks it against:
   - The daily No-Intro and Redump DATs, which come first for matching and naming.
   - RetroArch's No-Intro databases, which are found automatically.
   - Any DAT files you add.
   - Hash tables built into the collection modules.

   Size is taken from the header where there is one. Where there isn't, it tries every size No-Intro knows for that system.
4. **Write.** Files are sorted into these folders:
   - `<System>/<No-Intro name>` for ROMs that match a hash.
   - `BIOS/<System>/` for BIOS files.
   - Files that match a database keep that database's exact name, BIOS files and boot ROMs included (the report says what emulators call them, such as `gba_bios.bin`). When two games hold different versions under the same name, the second goes in a subfolder named after the game it came from.
   - `_Unverified/<System>/` for ROMs with no hash match, and `_Unverified/BIOS/<System>/` for BIOS files with none. These are optional and named with their CRC.

   Files are saved as soon as each game you added has been scanned, and their memory is freed, so stopping a long scan keeps everything from the games already finished. Nothing is written outside the output folder: only 7-Zip archives need temporary space, in a folder there that's removed after each one.

   **Tested games go straight to their ROMs.** RomExtract keeps a list (`romextractor/locations.json`) of the files that hold the ROMs in games tested on a real copy, with each file's size and CRC. It recognises the game by the list of files on its disc, so the image format and file name don't matter, and opens only those files, even with **Deep scan** on. If anything in your copy is different, all of it is searched. To always search everything, untick **Go straight to known ROMs** (or pass `--search-everything`).

   For any other game, the log has a section called "Where the ROMs were found". Send the log of a Deep scan and the game can be added to the list: `python3 tools/add_locations.py "RomExtract Log.txt"`.

   `RomExtract Log.txt` says in plain English what the last scan did. `extraction-report.json` records the source and checksums of every file.

## Collections

Each collection is a small file in `romextractor/collections/`. It holds the instructions shown in the app, what's needed, and a checklist of expected ROMs, so you can see what was found and what's missing. The checklist follows the output folder: a ROM stays ticked after later scans and restarts for as long as its file is there. Only ROMs that came out of that collection are ticked; when you have the same game from another one, the list says which. Games you've extracted have a green ↓ in the sidebar, separate from how well RomExtract supports them.

The marks mean the same everywhere, in the app and in the log: **✓** is an exact match for a known dump, **≈** was extracted but isn't an exact match, and **○** hasn't been extracted. Verified ROMs that aren't on a game's checklist are listed with the rest as "also in this game", and don't count towards its total. ROMs no database lists are under **No exact match**.

The table is a summary. The [RomExtract Compatibility Tracker](https://github.com/DrRetroMod/RomExtract-Compatibility) has the result for each region and revision, plus the games without a module, and it's where to [send a test report](https://github.com/DrRetroMod/RomExtract-Compatibility/issues/new?template=test-report.yml) or [ask for a game](https://github.com/DrRetroMod/RomExtract-Compatibility/issues/new?template=game-request.yml).

| Collection | Platform | Status |
|---|---|---|
| Animal Crossing (NES/FDS + GBA e+ multiboot, FDS BIOS) | GameCube | Supported (tested on the European RVZ: 34 verified + the FDS BIOS) |
| Pokémon Box: Ruby & Sapphire (GBA games + GBA BIOS) | GameCube | Supported (tested on the European Rev 1 disc: all 20 Ruby/Sapphire ROMs and the GBA BIOS) |
| Animal Forest / Doubutsu no Mori (Famicom games) | N64 | Supported (7 verified, the rest kept as unverified) |
| Atari: 80 Classic Games in One! | PC | Supported (tested: 70 of 71) |
| Disney Classic Games: Aladdin, Lion King, Jungle Book DLC | Switch | Supported (Switch needs your keys; tested on Switch: all listed ROMs verified, plus the sound-test ROM and 3 boot ROMs) |
| Intellivision Lives! | PS2 | Supported (tested on the European disc: all 75 verified, plus 2 BIOS files) |
| Zelda Collector's Edition, OoT & Master Quest | GameCube | Supported (tested: Zelda 1 & 2, OoT, MM, OoT MQ verified) |
| Mega Drive Classic Collection Gold Edition | PC disc | Supported (needs 7-Zip for `SCCGE.exe`; tested on the Australian disc: all 46 verified) |
| Sega Genesis Collection / Mega Drive Collection | PS2/PSP | Supported (tested on the USA discs: 28 of 28, and the European ones: 27 of 27, PS2 and PSP) |
| Sega 3D Classics Collection | 3DS (decrypted) | Supported (tested on the European version: 6 verified) |
| Mega Drive Ultimate Collection | Xbox 360 | Supported (tested on the European disc: all 42 verified) |
| Mega Games 6 | Mega Drive cartridge | Supported (tested on the European cart: all 6 games run on their own, unverified) |
| 2 Games in 1 and Crash & Spyro Super Packs | Game Boy Advance cartridge | Supported (tested on 4 European carts: 1 game verified, the other 7 run on their own, unverified) |
| Sonic Adventure DX (Game Gear games) | GC / PC | Supported (tested: all 14 verified) |
| Sonic Mega Collection | GameCube | Supported (tested on the European disc: 18 verified incl. the S&K lock-on combinations; one Spinball is a modified build) |
| Sonic Mega Collection Plus | PS2 / Xbox / PC | Supported (`.CPT` ROMs decrypted; tested on the European PS2 CHD) |
| Sonic Gems Collection | GameCube | Supported (tested: 23 verified) |
| Sonic Classic Collection | Nintendo DS | Supported (tested on the European cartridge: all 7 verified; SEGA's DS changes are undone and the DS copies kept) |
| Metroid Prime (NES Metroid) | GameCube | Supported (tested on the European disc: Metroid (Europe) and (USA) verified) |
| Star Fox: Assault (Xevious, Battle City, Star Luster) | GameCube | Supported (tested on the European disc: all 3 verified) |
| Super Smash Bros. Brawl Masterpieces | Wii | Supported (needs the Wii common key; tested on the European Rev 1 disc: all 13 verified) |
| NES Remix Pack, Famicom Remix 1 + 2, Ultimate NES Remix | Wii U / 3DS (decrypted) | Supported (tested on the USA, Japanese and European versions: 46 of 47 on Wii U, 21 of 23 on 3DS, plus the FDS BIOS; a `.wux` needs your keys) |
| Super Mario All-Stars 25th Anniversary | Wii | Partial (tested on the European disc: complete with sound, but unverified because the disc's sound data isn't exact) |
| Super Smash Bros. for Wii U Masterpieces | Wii U (decrypted folder; `.wua` and `.wux` untested) | Supported (tested on the European version: all 23 verified, SNES sound put back) |
| Kirby's Dream Collection | Wii | Partial (needs the Wii common key; tested on the USA disc: 5 of 6 verified, Kirby's Dream Land 3 unverified) |
| Pokémon Channel (Pokémon mini games + BIOS) | GameCube | Supported (tested on the European disc: all 12 ROMs, 3 of them in No-Intro, plus the Pokémon mini BIOS; versions 0.0.7 to 0.0.10 miss the other 9) |
| Pokémon Stadium 1 & 2 (Game Boy Pocket boot ROM, and Stadium 2's own Game Boy Color one) | N64 | Supported (tested on both European carts) |
| Fight Night Round 2 (Super Punch-Out!!) | GameCube | Supported (tested on the European disc: verified) |
| Mega Man X Collection (Mega Man X and X2) | GameCube / PS2 | Supported (tested on the USA GameCube disc: both verified; PS2 not tested) |
| Sega Smash Pack 1 & 2 | PC CD-ROM | Not tested yet (`.kvq` files decoded) |
| Activision Anthology | PS2 | Supported (tested on the European version: 50 of 50) |
| Activision Classics | PS1 | Supported (tested on the USA version: 30 of 30) |
| Sega Ages 2500 Vol. 20, 25, 28, 29, 33 | PS2 | Supported (tested on the Japanese discs) |
| Konami Antiques MSX Collection Vol. 1–3, Ultra Pack | PS1 / Saturn | Supported (all 30 games; Konami changed 29 of them, so they stay unverified) |
| Activision Action Pack, Activision Anthology (PC), Intellivision Collection | PC | Not tested yet |

[docs/coverage.md](docs/coverage.md) goes through every game on the preservation master list: what's supported, what the generic scanner should pick up, and why the rest isn't (converted ROMs, reimplementations, arcade sets, firmware).

The Sega Mega Drive Mini is deliberately left out because it's hardware.

**Regions and revisions.** RomExtract reads the release from the disc or cartridge header: the game ID, region and revision (for example `Europe GAFP01` or `Europe NPOP (Rev 1)`). A collection can list its versions separately, each with its own expected ROMs and BIOS, because different regions often hold different games. A version marked as not checked yet shows the default list with a note.

**Unverified ROMs are kept.** A ROM with a valid header but no matching hash goes to `_Unverified/`. That's often a build that No-Intro hasn't catalogued yet (such as Animal Crossing's GBA island programs), so it's saved rather than thrown away. BIOS files and boot ROMs follow the same rule: one a collection edited goes to `_Unverified/BIOS/`, so it can't be mistaken for the console's own, and when it's restored the edited copy is kept in `_As Found/BIOS/`.

**Sonic & Knuckles lock-on.** Some collections store the joined games (Sonic Mega Collection Plus does), and those are used exactly as they are. Where a disc only has S&K and the other games separately, RomExtract rebuilds the combinations from those parts and keeps the ones that match a known dump. The parts are always saved too.

### Checklist decisions

The application calculates extraction and verification separately. Saved outputs
are verified, unverified, or have known differences supported by evidence from
the extraction. Collection descriptions supply expectations and context. They do
not establish whether a particular output is near-exact.

Additional ROMs, BIOS files, boot ROMs and small programs remain visible even
without a database match. They do not increase the expected checklist total.
Original copies belong to their extracted item. Explicit regions and revisions
require matching names or aliases. Previews report discoveries without claiming
saved extraction. Saved records are checked against their recorded hashes before
being reused, and files recognised only by their names do not claim verification.

The shared policy is in `romextractor/checklist.py`. Extractors can provide
`limitations` describing actual unresolved data. The scanner records whether a
file was saved and which reference matched. Old reports remain readable, though
they cannot supply extraction evidence that was never recorded.

### Adding a game

There are two ways to add a game:

- Click **＋ Add collection** in the app.
- Drop a JSON file into `~/Library/Application Support/RomExtract/collections/`.

A collection file looks like this:

```json
{
  "id": "my-collection",
  "title": "My Collection",
  "group": "Publisher",
  "platform": "PC disc",
  "how": "Point at the install folder.",
  "needs": [],
  "status": "supported",
  "match": ["words that appear in its file paths"],
  "expected": ["No-Intro names of the ROMs inside"],
  "known": [{"md5": "…", "size": 524288, "name": "Game (Region).gg", "system": "gg"}]
}
```

A game that needs its own decoder can be added as a `.py` file with `MODULE = {...}` and a `register(api)` function that adds an unpacker. `collections/colecovision_flashback.py` is a working example.

## Game libraries (ES-DE, LaunchBox, No-Intro folders)

Add the root of a game library instead of single games:

- **ES-DE**: `ROMs/gc`, `ROMs/switch`, `ROMs/ps2`… (the short system names)
- **LaunchBox**: `Games/Nintendo GameCube`, `Games/Sony Playstation 2`…
- **Maker - System** folders, as No-Intro and Redump name their sets: `Nintendo - GameCube`, `Sony - Sony PlayStation 2`, `Windows`…

RomExtract recognises each system folder, skips cartridge systems (their games are the ROMs themselves), and by default scans only the games whose name points to a collection (Animal Crossing, Kirby's Dream Collection, Pokémon Stadium…). The results list each game with what was found in it and how it compares with its collection's checklist. To scan every game on systems that can hold collections, tick **Scan every game in a library** (`--all-games` on the command line).

## Preservation

Every ROM is available exactly as it was found. Anything RomExtract changes to reach the No-Intro / Redump dump is a switch, is written in the log as it happens, is listed on the result and in `extraction-report.json`, and the original bytes are kept in `_As Found`. When several games hold differently changed copies of the same ROM, the ROM is saved once and every different original is kept, with the game it came from. File names say the same: an original is named after the ROM plus its game, such as `Super Mario Bros. 2 (Europe) (Super Smash Bros. Brawl).nes`, and so is anything in `_Unverified`.

If the file you scan is itself a ROM (Pokémon Stadium's cartridge, say), it isn't copied to the output folder. Only what's found inside it is saved.

These are the changes it can make:

| Switch | Default |
|---|---|
| Fix NES headers | on |
| Pad trimmed ROMs | on |
| Undo known collection edits | on |
| Put SNES sound back | on |
| Put ROMs in normal byte order | on |
| Build reconstructions (extra files) | on |
| Keep as-found copies | on |
| Restore patched BIOS files | off |
| Derive BIOS files | off |

**Make it match.** A change that was switched off can still be made afterwards. The **Make it match** page lists the saved ROMs and BIOS files that would become an exact No-Intro, Redump or known BIOS dump, and what would change. You can fix one or all of them; BIOS files are always chosen one by one. Each fixed version is saved as an extra file, and the ones you have are left alone. Results link straight to it.

**SNES sound.** Nintendo's Virtual Console stores a SNES game's sound samples decoded, in a separate file. RomExtract encodes them again and puts them back (Super Smash Bros. Brawl, Super Smash Bros. for Wii U, Kirby's Dream Collection, or any folder with a `.rom`, `.pcm` and `.var` file). The quietest samples lose detail when decoded; a small table (`romextractor/data/snes-blocks.bin`) holds those blocks for the games it was checked against. A rebuilt game is only called verified when the whole ROM matches No-Intro.

`--as-found` turns every change off. Names come from No-Intro and Redump first; TOSEC is only used to recognise files.

## BIOS and boot ROMs

BIOS and boot ROMs are listed inside the game that carries them (its "BIOS and boot ROMs" section in the checklist), not on a page of their own. A collection module can name them by hash, or by file name and size when no hash is published (`bios_files`).

Collections often carry the BIOS or boot ROM their emulator needs, such as the Pokémon mini BIOS in Pokémon Channel, the Game Boy Pocket boot ROM in Pokémon Stadium, Stadium 2's own Game Boy Color boot ROM (1,008 bytes, not the console's), or the Sonic & Knuckles patch ROM (`sk2chip.bin` to emulators) in Sonic Mega Collection Plus. RomExtract saves any it finds under `BIOS/<System>/` in the output folder, next to the games. Untick **Save BIOS files and boot ROMs** (or pass `--no-bios`) if you don't want them.

- A few well-known ones are recognised on their own.
- For everything else, add a **BIOS folder** in Settings (or pass `--bios-dir` on the command line): any folder of BIOS files you own. RetroArch's `system` folder is used automatically. RomExtract fingerprints those files and searches every scanned file for exact copies, checking each by MD5. Only the fingerprints are cached; no BIOS data is copied or published.

## Logs

**In the output folder**, `RomExtract Log.txt` is a short, plain-English log of the last scan: what was scanned and saved, what was changed and where the originals are, what isn't verified, and anything that went wrong. A copy of each scan's log, named with its date and time, is kept in `Logs`. Previews don't write one.

**Copy log** in the Extract view copies the whole log of the last scan, ready to paste into a bug report. It starts with the version, the options used and what was scanned, and shows your home folder as `~`. Each scan is also saved to a file in `~/Library/Application Support/RomExtract/logs` (the last 20 are kept; **Show log files** opens the folder). Keys are never written to the log, but it does list your file and folder names.

## Appearance and updates

- **Theme and colour.** Settings → Appearance: Auto, Light or Dark, and an accent colour.
- **Updates.** Once a day, when the app opens, it asks GitHub for the newest release number and sends nothing else. A newer version is downloaded from this repository, checked, and installed, then the app restarts. You can turn off either step in Settings → Updates. Your settings, collections folder, DATs and keys are never touched. A git checkout is not updated this way; use `git pull`. In the Mac app, updates are installed into `~/Library/Application Support/RomExtract/app`, so the app itself never changes; downloading a newer app replaces that copy.

## Hash databases and keys

- **Daily DATs.** When the app opens it asks GitHub for new No-Intro and Redump DATs from [Fresh1G1R](https://github.com/UnluckyForSome/Fresh1G1R) (the unfiltered originals) and downloads only what changed. The Mac app comes with the set from the day it was built, so it works offline from the start. Turn it off in Settings → Hash databases.
- **Disc images.** A whole disc image is compared with Redump, and the result says whether it's an exact copy. This reads the whole disc first; it can be turned off in Settings.
- **Databases.** RetroArch's databases are used automatically. You can add DAT files from No-Intro, Redump or [RED-Project](https://github.com/farmerbb/RED-Project) in Settings. Any DATs in the local `dats/` folder are always loaded; that folder isn't committed because the files belong to their authors.
- **Keys.** These come from your own console and are only read on this Mac. They're never copied into output or logs.
  - Switch `prod.keys`/`title.keys`: picked up automatically from Ryujinx or yuzu.
  - Wii common key: from a keys file or a Wii/Wii U `otp.bin`.
  - Wii U discs (`.wux`, `.wud`) need two keys: the Wii U common key (from a Wii U `otp.bin`, or a keys file with `wiiu_common_key = ...`), and the disc's own key. The disc key is read from a `.key` file with the image's name, or `game.key`, next to the image, or from Cemu's `keys.txt`. A `.wua` needs no keys.

  You don't need either for Dolphin "Extract Entire Disc" folders or PC releases.

## Limitations

- **Disc formats.** WIA and NKit images aren't read. Convert them to ISO, or extract them to a folder with Dolphin first. Wii U `.wux`/`.wud` decryption has only been checked on made-up test discs so far, not on a real disc with its key. `.wua` files and RVZ files compressed with zstd need libzstd (`brew install zstd`) on Python older than 3.14.
- **3DS images** must be decrypted. CIA packages have only been checked on made-up test files.
- **Switch updates.** An update only holds what changed, so add it together with the game it belongs to (both files, or the folder they're in). On its own it can't be searched, and the log says so.
- **SNES Virtual Console sound.** For a game outside the built-in table, a few very quiet samples may not be recoverable, so the rebuilt ROM stays unverified. Kirby's Dream Land 3 is one of these.
- **Compressed save states.** Dolphin states (LZO) and most PCSX2 states (ZIP) are unpacked only if the container is one listed above. Uncompressed states and memory dumps work.
- **Arcade ROMs.** Arcade ROMs (SNK 40th, Cowabunga) need MAME set rebuilding and aren't extracted.
- **Headerless ROMs.** These are saved only when their hash is in a database. Intellivision and ColecoVision ROMs can be found inside larger files; turn on **Deep scan** for very large ones. Atari 2600 ROMs are recognised only as separate files.

## Logo

The logo is made by `docs/make_logo.py`, which writes `docs/logo.svg`, the light and dark titles and the app's copy. Change sizes or colours there and run it again.

## Building the Mac app

```bash
macos/build.sh
```

This makes `dist/RomExtract.app` and `dist/RomExtract-<version>-mac.zip`. It needs Xcode's Command Line Tools. The app is a small native window (`macos/Launcher.swift`) around the same Python engine and interface.

## Tests

```bash
/usr/bin/python3 -m unittest discover -s tests -v
```

The synthetic tests build each container format in memory: a GameCube disc holding a RARC holding Yaz0 holding NES, PRS, the SMC `.dat` format, `assets.pie`, bplist inside ZIP, embedded zlib, the ColecoVision `AUTO` file, and ROMs inside random data. If `~/Games` has real ROMs, two more tests run: a GBA ROM inside a fake save state and a byte-swapped N64 ROM inside a fake `.dol`.

## Credits

- Offsets and checksums for the Mega Man Legacy, Mega Man X Legacy and Disney Afternoon executables, and the Sega Smash Pack `.kvq` cipher, come from [game-extraction-toolbox](https://github.com/shawngmc/game-extraction-toolbox) (MIT) and the [RED-Project](https://github.com/farmerbb/RED-Project) wiki. So do the checklists and hashes for the Battle Network, SaGa and Zombies Ate My Neighbors collections and the RED-Project collection DATs, and the M2 archive keys.
- The M2 `.psb.m` archive format was learned from [MArchiveBatchTool](https://github.com/masible/marchive-batch-tool); RomExtract's reader is written separately (that tool is GPL-3.0).
- The daily DATs are gathered by [Fresh1G1R](https://github.com/UnluckyForSome/Fresh1G1R); the data is the work of [No-Intro](https://no-intro.org) and [Redump](http://redump.org).
- The Unity asset bundle layout follows UnityPy and game-extraction-toolbox's SaGa notes.

Format research came from these projects. The code here is a fresh implementation.

- [RED-Project](https://github.com/farmerbb/RED-Project) and its wiki
- [game-extraction-toolbox](https://github.com/shawngmc/game-extraction-toolbox)
- Seth Larson's Animal Crossing and Sonic Mega Collection write-ups
- PscdPack
- vcromclaim (how the Virtual Console stores SNES sound)
- wiiu-vc-extractor
- ZetTheLegendaryHero's ColecoVision Flashback offsets
- The Cowabunga extractor
