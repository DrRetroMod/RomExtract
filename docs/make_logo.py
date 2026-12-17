"""RomExtract logo: a ROM chip inside a disc (the ROM inside the game).

Family system shared with SaveSwap, CoverRelay, DropRelay and FolderTree:
96-unit #1B1A1F tile (rx 21), white and #FF8A1F shapes, and the title lockup
with the text at x=118, system font 72 bold, letter spacing -1.44, plus the
#37363E edge on dark pages.

    /usr/bin/python3 docs/make_logo.py    # rewrites the SVGs here and the app's copy
"""
import os

DARK, ORANGE, WHITE, EDGE_GREY = "#1B1A1F", "#FF8A1F", "#FFFFFF", "#37363E"
NAME, TEXT_LEN = "RomExtract", 389
MID, RO, RI = 48, 40, 31                       # disc: centre, outer and inner radius
CHIP_X, CHIP_Y, CHIP_W, CHIP_H = 31, 36, 34, 24
LEGS, LEG_W, LEG_H = 4, 4, 7
EDGE = f'<rect class="edge" x=".5" y=".5" width="95" height="95" rx="20.5" fill="none" stroke="{EDGE_GREY}"/>'


def f(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def disc():
    return (f"M{MID - RO} {MID}a{RO} {RO} 0 1 0 {2 * RO} 0a{RO} {RO} 0 1 0 {-2 * RO} 0Z"
            f"M{MID - RI} {MID}a{RI} {RI} 0 1 1 {2 * RI} 0a{RI} {RI} 0 1 1 {-2 * RI} 0Z")


def legs():
    gap = (CHIP_W - LEGS * LEG_W) / (LEGS + 1)
    d = ""
    for i in range(LEGS):
        x = CHIP_X + gap + i * (LEG_W + gap)
        d += f"M{f(x)} {CHIP_Y - LEG_H}h{LEG_W}v{LEG_H}h{-LEG_W}Z"
        d += f"M{f(x)} {CHIP_Y + CHIP_H}h{LEG_W}v{LEG_H}h{-LEG_W}Z"
    return d


def mark(edge=False):
    dot_x, dot_y, dot_r = CHIP_X + CHIP_W * 0.2, CHIP_Y + CHIP_H * 0.27, CHIP_W * 0.07
    return (f'<rect width="96" height="96" rx="21" fill="{DARK}"/>'
            f'<path fill="{WHITE}" fill-rule="evenodd" d="{disc()}{legs()}"/>'
            f'<rect x="{CHIP_X}" y="{CHIP_Y}" width="{CHIP_W}" height="{CHIP_H}" rx="3" fill="{ORANGE}"/>'
            f'<circle cx="{f(dot_x)}" cy="{f(dot_y)}" r="{f(dot_r)}" fill="{DARK}"/>' + (EDGE if edge else ""))


def logo():
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 96 96">'
            f'<title>{NAME}</title>{mark()}</svg>\n')


def title(dark):
    width = 20 + 118 + TEXT_LEN + 20
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(width * 4 / 3)}" height="128" viewBox="0 0 {width} 96">'
            f'<title>{NAME}</title><g transform="translate(20 0)">{mark(edge=dark)}'
            f'<text x="118" y="73" fill="{WHITE if dark else DARK}" '
            f"font-family=\"-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif\" "
            f'font-size="72" font-weight="700" letter-spacing="-1.44" textLength="{TEXT_LEN}" '
            f'lengthAdjust="spacingAndGlyphs">{NAME}</text></g></svg>\n')


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    ui = os.path.join(here, "..", "romextractor", "ui", "static")
    for path, svg in ((os.path.join(here, "logo.svg"), logo()),
                      (os.path.join(here, "title-light.svg"), title(False)),
                      (os.path.join(here, "title-dark.svg"), title(True)),
                      (os.path.join(ui, "logo.svg"), logo())):
        with open(path, "w") as fh:
            fh.write(svg)
        print("wrote", os.path.relpath(path, os.path.join(here, "..")))
