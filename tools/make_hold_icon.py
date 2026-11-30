#!/usr/bin/env python3
"""Draw the Now Playing hold padlock (MacClassic-Dark's hold.bmp, %?mh).

A solid red padlock, 54x27 like the stock one, on Rockbox's transparent
magenta. The shape is drawn 8x larger and reduced with every pixel either
padlock or magenta: a pixel blended with magenta would show as a purple
fringe on the dark theme (the stock icon's problem).

usage: make_hold_icon.py [OUT]   (default: the theme's hold.bmp)
"""
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'themes', 'rockbox', '.rockbox', 'wps', 'MacClassic-Dark',
                   'hold.bmp')
W, H = 54, 27
RED = (255, 32, 32)
CLEAR = (255, 0, 255)  # Rockbox's transparent colour
S = 8                  # supersampling


def padlock():
    """The padlock's mask at S times the size: 255 where it's red."""
    m = Image.new('L', (W * S, H * S), 0)
    d = ImageDraw.Draw(m)
    cx = W * S // 2

    def box(x0, y0, x1, y1, r, fill):
        """x0..x1, y0..y1 as half-open spans, so equal widths stay symmetric"""
        d.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=r, fill=fill)

    # body: 22 x 15, rounded, along the bottom
    bw, bh, by = 22 * S, 15 * S, 12 * S
    body = (cx - bw // 2, by, cx + bw // 2, by + bh)
    # shackle: a 3 px band, 16 wide outside, its legs running straight down
    # into the body
    ow, t = 16 * S, 3 * S
    box(cx - ow // 2, 0, cx + ow // 2, by + bh, ow // 2, 255)
    box(cx - ow // 2 + t, t, cx + ow // 2 - t, by + bh, ow // 2 - t, 0)
    box(*body, 3 * S, 255)
    # keyhole: a round top and a slot, cut out
    ky, r = by + 6 * S, 5 * S // 2
    d.ellipse([cx - r, ky - r, cx + r - 1, ky + r - 1], fill=0)
    d.rectangle([cx - S, ky, cx + S - 1, ky + 5 * S - 1], fill=0)
    return m.resize((W, H), Image.BOX)


def make(out=OUT):
    mask = padlock()
    img = Image.new('RGB', (W, H), CLEAR)
    img.paste(RED, mask=mask.point(lambda v: 255 if v >= 128 else 0))
    img.save(out, 'BMP')
    return img


if __name__ == '__main__':
    make(sys.argv[1] if len(sys.argv) > 1 else OUT)
