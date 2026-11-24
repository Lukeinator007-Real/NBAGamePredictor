"""Draw the Open Graph preview card for Front-End/public/assets/og-card.png.

WHY A SCRIPT AND NOT A HAND-MADE IMAGE. A link preview is read by people who
never open the page, so it is the one place in the product where a sentence
reaches someone with no caveat available anywhere near it. The old card had
`og:title` and `og:description` and no image at all, which is a text card; this
one carries the same words the page carries, including the betting line, in an
image. If those words change, the image has to change with them, and that is a
thing a script can do and a hand-made PNG cannot.

No league, club or player artwork is in it. The repository has no licence to
redistribute any of that, and the application does not use any either: the mark
drawn here is the app's own, which is the split probability bar the product is
actually about.

Run it from the repository root with the project interpreter:

    Back-End\\.venv\\Scripts\\python.exe Back-End/scripts/make_og_card.py

It writes one file and nothing else. It does not touch `data/raw` or
`data/processed`, and it reads no model artifact: the card states what the
product IS, never a measured figure, precisely so it cannot go stale against a
retrain and quote a number nothing checks.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

#: 1200x630 is the size every major previewer crops to, so drawing at it is how
#: the words stay inside the frame.
WIDTH, HEIGHT = 1200, 630

#: The app's own palette: theme.js dark page, and the three mark colours from
#: Front-End/public/assets/app-mark.svg.
PAGE = (15, 19, 25)
MARK_PLATE = (29, 53, 87)
MARK_AWAY = (232, 163, 61)
MARK_HOME = (61, 131, 97)
PAPER = (247, 245, 242)
MUTED = (166, 176, 191)
RULE = (45, 54, 68)

#: Three lines about what the product is. The third is the one that has to be
#: here: a preview reaches people who will never see the page it links to.
LINES = (
    "Nine inputs, every one of them shown.",
    "Scored on games the model never saw, one season at a time.",
    "No injury or lineup news is in it. Nothing here is betting advice.",
)

OUT = Path(__file__).resolve().parents[2] / "Front-End" / "public" / "assets" / "og-card.png"


def _font(size, bold=False):
    """A readable face, falling back rather than failing on a bare machine."""
    names = ("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw():
    img = Image.new("RGB", (WIDTH, HEIGHT), PAGE)
    d = ImageDraw.Draw(img)

    # The mark: a rounded plate, the two-sided probability bar, the split.
    mx, my, size = 80, 96, 150
    d.rounded_rectangle([mx, my, mx + size, my + size], radius=33, fill=MARK_PLATE)
    bar = [mx + 23, my + 61, mx + 127, my + 89]
    d.rounded_rectangle(bar, radius=9, fill=MARK_AWAY)
    d.rounded_rectangle([bar[0], bar[1], bar[0] + 66, bar[3]], radius=9, fill=MARK_HOME)
    d.line([(mx + 87, my + 47), (mx + 87, my + 103)], fill=PAPER, width=6)

    d.text((262, 112), "NBA Game Predictor", font=_font(62, bold=True), fill=PAPER)
    d.text((262, 192), "Calibrated win probability with the reasoning shown",
           font=_font(32), fill=MUTED)

    y = 330
    for i, line in enumerate(LINES):
        d.text((80, y), line, font=_font(30), fill=PAPER if i == 0 else MUTED)
        y += 54

    d.line([(80, 540), (WIDTH - 80, 540)], fill=RULE, width=2)
    d.text((80, 562), "A statistical estimate, not a forecast of what will happen.",
           font=_font(26), fill=MUTED)
    return img


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    draw().save(OUT, "PNG", optimize=True)
    sys.stdout.write("wrote " + str(OUT) + " (" + str(OUT.stat().st_size) + " bytes)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
