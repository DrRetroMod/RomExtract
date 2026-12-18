"""BIOS / boot ROM identification by MD5 (well-known emulator BIOS files),
used alongside any BIOS entries in loaded DATs (isbios / resource)."""
from __future__ import annotations

import hashlib

# md5: (emulator filename, system id, description)
KNOWN = {
    "2c66f5911e5b42b8ebe113403548eee7": ("coleco.rom", "coleco", "ColecoVision BIOS"),
    "62e761035cb657903761800f4437b8af": ("exec.bin", "intv", "Intellivision Executive ROM"),
    "0cd5946c6473e42e8e4c2137785e427f": ("grom.bin", "intv", "Intellivision Graphics ROM"),
    "2e72a9a2b897d330a35c8b07a6146c52": ("ecs.bin", "intv", "Intellivision ECS ROM"),
    "a860e8c0b6d573d191e4ec7db1b1e4f6": ("gba_bios.bin", "gba", "Game Boy Advance BIOS"),
    "32fbbd84168d3482956eb3c5051637f5": ("gb_bios.bin", "gb", "Game Boy boot ROM (DMG)"),
    "dbfce9db9deaa2567f6a84fde55f9680": ("gbc_bios.bin", "gbc", "Game Boy Color boot ROM"),
    "71a378e71ff30b2d8a1f02bf5c7896aa": ("mgb_boot.bin", "gb", "Game Boy Pocket boot ROM (MGB)"),
    "a8f84a0ac44da5d3f0ee19f9cea80a8c": ("dmg0_boot.bin", "gb", "Game Boy boot ROM (early DMG0)"),
    "d574d4f9c12f305074798f54c091a8b4": ("sgb_boot.bin", "gb", "Super Game Boy boot ROM"),
    "e0430bca9925fb9882148fd2dc2418c1": ("sgb2_boot.bin", "gb", "Super Game Boy 2 boot ROM"),
    "ca30b50f880eb660a320674ed365ef7a": ("disksys.rom", "fds", "Famicom Disk System BIOS"),
    "1e4fb124a3a886865acb574f388c803d": ("bios.min", "pokemini", "Pokemon mini BIOS"),
    "281f20ea4320404ec820fb7ec0693b38": ("5200.rom", "a5200", "Atari 5200 BIOS"),
    "0763f1ffb006ddbe32e52d497ee848ae": ("7800 BIOS (U).rom", "a7800", "Atari 7800 BIOS (USA)"),
    "672e104c3be3a238301aceffc3b23fd6": ("bios.gg", "gg", "Game Gear BIOS"),
}


def identify(data: bytes):
    if len(data) > 1 << 20:
        return None
    m = hashlib.md5(data).hexdigest()
    k = KNOWN.get(m)
    if k:
        return {"file": k[0], "system": k[1], "name": k[2]}
    return None


def guess_system(name: str, data: bytes = b""):
    n = (name or "").lower()
    for key, sid in (("ngp", "ngp"), ("ngc", "ngpc"), ("neopop", "ngpc"), ("coleco", "coleco"),
                     ("exec", "intv"), ("grom", "intv"), ("cgb", "gbc"), ("dmg", "gb"),
                     ("agb", "gba"), ("gba", "gba"), ("sgb", "gb"), ("disksys", "fds"),
                     ("mini", "pokemini"), ("5200", "a5200"), ("7800", "a7800")):
        if key in n:
            return sid
    return "bios"
