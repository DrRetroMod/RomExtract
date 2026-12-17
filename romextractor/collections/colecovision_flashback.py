"""ColecoVision Flashback (Steam): the 40 cartridges are stored back-to-back
in a single file called AUTO. This module shows the Python module format: it
adds an unpacker that cuts the file at known offsets. The generic scanner then
verifies each piece by hash (No-Intro, or the RED-Project DAT for the [b]
dumps), and falls back to the names below for pieces no DAT knows.

Offsets from the community extractor by ZetTheLegendaryHero.
"""

MODULE = {
    "id": "colecovision-flashback",
    "title": "ColecoVision Flashback",
    "group": "Coleco",
    "platform": "Steam",
    "source": "Steam install folder (contains the file AUTO)",
    "how": "Point at the Steam install folder. The 40 cartridges are packed back-to-back in the file AUTO; "
           "they are cut out at known offsets and verified. The collection ships some bad dumps ([b]); "
           "add the RED-Project DAT to name those exactly.",
    "needs": [],
    "status": "supported",
    "match": ["colecovision flashback", "coleco"],
    "expected": [],  # filled below
}

_PIECES = [
    (0x01740, 0x0573F, "Antarctic Adventure"), (0x05740, 0x0973F, "Aquattack"),
    (0x09740, 0x0D73F, "Brain Strainers"), (0x0D740, 0x1373F, "Bump 'n' Jump"),
    (0x13740, 0x1773F, "Choplifter!"), (0x17740, 0x1B73F, "Cosmic Avenger"),
    (0x1B740, 0x1F73F, "Evolution"), (0x1F740, 0x2373F, "Fathom"),
    (0x23740, 0x2773F, "Flipper Slipper"), (0x27740, 0x2F73F, "Fortune Builder"),
    (0x2F740, 0x3373F, "Frantic Freddy"), (0x33740, 0x3973F, "Frenzy"),
    (0x39740, 0x3D73F, "Gateway to Apshai"), (0x3D740, 0x4173F, "Gust Buster"),
    (0x41740, 0x4573F, "Jumpman Junior"), (0x45740, 0x4B73F, "Jungle Hunt"),
    (0x4B740, 0x5173F, "Miner 2049er Starring Bounty Bob"), (0x51740, 0x5573F, "Moonsweeper"),
    (0x55740, 0x5973F, "Mountain King"), (0x59740, 0x6153F, "Ms. Space Fury"),
    (0x61540, 0x6553F, "Nova Blast"), (0x65540, 0x6953F, "Oil's Well"),
    (0x69540, 0x6D53F, "Omega Race"), (0x6D540, 0x7153F, "Pepper II"),
    (0x71540, 0x7553F, "Quest for Quintana Roo"), (0x75540, 0x7953F, "Rolloverture"),
    (0x79540, 0x7D53F, "Sammy Lightfoot"), (0x7D540, 0x8153F, "Sir Lancelot"),
    (0x81540, 0x8753F, "Slurpy"), (0x87540, 0x8B53F, "Space Fury"),
    (0x8B540, 0x8F53F, "Space Panic"), (0x8F540, 0x9353F, "Squish'em Featuring Sam"),
    (0x93540, 0x9753F, "Super Cross Force"), (0x97540, 0x9D53F, "The Heist"),
    (0x9D540, 0xA153F, "Threshold"), (0xA1540, 0xA553F, "Tournament Tennis"),
    (0xA5540, 0xA953F, "Venture"), (0xA9540, 0xAF53F, "War Room"),
    (0xAF540, 0xB353F, "Wing War"), (0xB3540, 0xB953F, "Zaxxon"),
]

MODULE["expected"] = [
    "Antarctic Adventure (USA, Europe)", "Aquattack (USA)", "Brain Strainers (USA)",
    "Bump 'n' Jump (USA, Europe)", "Choplifter! (USA)", "Cosmic Avenger (USA, Europe)",
    "Evolution (Canada)", "Fathom (USA)", "Flipper Slipper (USA, Europe)", "Fortune Builder (USA)",
    "Frantic Freddy (USA)", "Frenzy (USA, Europe)", "Gateway to Apshai (USA, Europe)",
    "Gust Buster (USA)", "Heist, The (USA)", "Jumpman Junior (USA, Europe)", "Jungle Hunt (USA)",
    "Miner 2049er Starring Bounty Bob (USA, Europe) (v1.1)", "Moonsweeper (USA, Europe)",
    "Mountain King (USA)", "Ms. Space Fury", "Nova Blast (USA, Europe)", "Oil's Well (USA)",
    "Omega Race (USA, Europe)", "Pepper II (USA, Europe)", "Quest for Quintana Roo (USA)",
    "Rolloverture (USA)", "Sammy Lightfoot (USA)", "Sir Lancelot (USA)", "Slurpy (USA)",
    "Space Fury (USA, Europe)", "Space Panic (USA, Europe)", "Squish'em Featuring Sam (USA)",
    "Super Cross Force (USA, Europe)", "Threshold (USA)", "Tournament Tennis (USA)",
    "Venture (USA, Europe)", "War Room (USA)", "Wing War (USA)", "Zaxxon (USA, Europe)",
]


def register(api):
    def probe(blob, ctx):
        return blob.basename == "AUTO" and 0xB9540 <= blob.size <= 0xC0000

    def open_(blob, ctx):
        out = []
        for start, end, name in _PIECES:
            piece = blob.slice(start, end - start + 1, "%s (AUTO @0x%X)" % (name, start))
            piece.assumed_system = "coleco"
            piece.assumed_name = name + " (ColecoVision Flashback)"
            out.append(piece)
        return out

    api.register_unpacker(api.Unpacker("coleco-flashback-auto", probe, open_,
                                       description="ColecoVision Flashback AUTO file"), first=True)
