"""Draw Front-End/public/favicon.ico from the app's own mark.

WHY THIS EXISTS. `favicon.ico` was the 3,870-byte Create React App default, the
React atom, unchanged since the scaffold on 8 September. It is the one leftover
that could NOT simply be deleted with the others: `index.html` points
`rel="icon"` at `assets/app-mark.svg`, but a browser without SVG-favicon
support, which is Safari before 16.4 among others, ignores that and fetches
`/favicon.ico` by name, and since today the API serves that path from the built
bundle. So the fallback icon is real, it is reached, and it was another
project's logo.

WHAT IT DRAWS. The same mark as `Front-End/public/assets/app-mark.svg`: the
split probability bar the product is about, two sides and the line between
them. Geometry is taken from that file's 64-unit viewBox and scaled, so the SVG
stays the source of truth and this is a rendering of it rather than a second
design that can drift.

DETAIL IS DROPPED AS THE ICON SHRINKS, deliberately. At 16 pixels the dashed
baseline tick and the two 2.5-unit dots are sub-pixel: drawn anyway they turn
into grey mush that reads as a smudge rather than as a mark. So the dots appear
at 48 and above, the tick is dashed only at 128 and above, and the 16-pixel
icon is a plate, a two-colour bar and one clean split. Each size is drawn at
eight times its own scale and downsampled, rather than one large image being
resized, which is what keeps the small ones crisp.

Run it from the repository root with the project interpreter:

    Back-End\\.venv\\Scripts\\python.exe Back-End/scripts/make_favicon.py

It writes one file. It reads no model artifact and does not touch `data/raw` or
`data/processed`.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

#: The mark's own colours, from Front-End/public/assets/app-mark.svg.
PLATE = (29, 53, 87, 255)
AWAY = (232, 163, 61, 255)
HOME = (61, 131, 97, 255)
PAPER = (247, 245, 242, 255)

#: The sizes a browser actually asks for. 16 is the tab, 32 the bookmark bar
#: and the Windows taskbar, 48 the desktop shortcut, and the larger ones are
#: what high-DPI displays and Windows' own shortcut rendering pick up.
SIZES = (16, 32, 48, 64, 128, 256)

#: How far above its final size each icon is drawn before being reduced. Eight
#: is enough that a 16-pixel plate's corners and the split line come out clean.
SUPERSAMPLE = 8

OUT = Path(__file__).resolve().parents[2] / "Front-End" / "public" / "favicon.ico"


def draw_one(size):
    """One icon, drawn at its own scale rather than resized from a big one."""
    s = size * SUPERSAMPLE
    unit = s / 64.0            # the SVG's viewBox is 64 units across
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=14 * unit, fill=PLATE)

    bar = [10 * unit, 26 * unit, 54 * unit, 38 * unit]
    radius = 4 * unit
    split = 38 * unit
    d.rounded_rectangle(bar, radius=radius, fill=AWAY)
    # The home side runs from the left edge of the bar to the split, rounded on
    # its OUTER corners only. Drawn as a plain rounded rectangle it was rounded
    # at the split too, so the amber showed through in a crescent and the two
    # halves of a bar whose whole point is that they meet did not appear to.
    # The SVG squares that edge for the same reason; the second rectangle here
    # is how that is done without a path.
    d.rounded_rectangle([bar[0], bar[1], split, bar[3]], radius=radius, fill=HOME)
    d.rectangle([split - radius, bar[1], split, bar[3]], fill=HOME)

    # The baseline tick, solid at every size. The SVG dashes it, and at icon
    # scale that reduces to a column of detached white blocks that reads as
    # damage rather than as a dashed line: measured at 256, the dash and the
    # gap are both about ten pixels, so it draws squares. A solid tick is the
    # same statement at a size where the dashes cannot be seen as dashes.
    #
    # It also stops at the bar below 48 pixels. Standing proud of the bar, as
    # the SVG has it, a 16-pixel mark reads as a plus sign rather than as a
    # split bar, and the tick is there to show WHERE the split is.
    x = 37 * unit
    width = max(1, int(round(2.5 * unit)))
    top, bottom = (24 * unit, 40 * unit) if size < 48 else (20 * unit, 44 * unit)
    d.line([(x, top), (x, bottom)], fill=PAPER, width=width)

    # The two dots are 2.5 units across, which is under two pixels below 48.
    if size >= 48:
        for cx, fill in ((16 * unit, PAPER), (50 * unit, PLATE)):
            r = 2.5 * unit
            d.ellipse([cx - r, 32 * unit - r, cx + r, 32 * unit + r], fill=fill)

    return img.resize((size, size), Image.LANCZOS)


def verify():
    """Read the file back and refuse a half-written icon.

    A .ico that holds fewer sizes than it was asked for still opens, still
    renders, and still looks correct everywhere the missing sizes are not
    needed, so nothing about it looks wrong until a browser asks for one that
    is not there. The writer dropped five of the six sizes on the first run
    here, in silence. One read-back is the whole guard.
    """
    with Image.open(OUT) as written:
        found = sorted(n for n, _ in written.info.get("sizes", []))
    want = sorted(SIZES)
    if found != want:
        raise SystemExit("favicon.ico holds sizes " + str(found)
                         + " but should hold " + str(want))


def main():
    # LARGEST FIRST, and this is not cosmetic. Pillow's ICO writer filters the
    # requested sizes by the dimensions of the image it is called on, then
    # looks through `append_images` for an exact match per size and resizes the
    # base image for any size it cannot find. Called on the 16-pixel image it
    # therefore wrote a one-entry file holding nothing but the 16, silently.
    # Called on the 256 it finds every size in the appended list and writes the
    # natively drawn one for each. `verify()` below is what refuses to let that
    # go unnoticed again.
    images = [draw_one(n) for n in sorted(SIZES, reverse=True)]
    images[0].save(OUT, format="ICO",
                   sizes=[(n, n) for n in SIZES],
                   append_images=images[1:])
    verify()
    sys.stdout.write("wrote " + str(OUT) + " (" + str(OUT.stat().st_size)
                     + " bytes, sizes " + ", ".join(str(n) for n in SIZES) + ")\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
