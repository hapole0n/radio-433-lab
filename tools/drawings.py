"""Small drawings for the films: the remote with eight buttons, a hand, radio waves, a bulb, a row of bits."""

from __future__ import annotations

import math

from okna import BLACK, GOLD, GRAY, NAVY, RED, SHADOW, WHITE, Box, Screen

HAND = """
     ##
    #..#
    #..#
    #..#
    #..#
    #..###
    #..#..###
    #..#..#..##
    #..#..#..#.#
 ## #..#..#..#..#
#..##...........#
#...#...........#
 #..#...........#
  #.............#
  #.............#
   #............#
   #...........#
    #..........#
    #..........#
     #........#
     #........#
     ##########
""".strip("\n").split("\n")
PAPER, CASE = (246, 246, 242), (222, 222, 216)


def hand(s: Screen, x: int, y: int) -> None:
    """A pointing hand, the tip of the finger is at (x, y)."""
    for j, row in enumerate(HAND):
        for i, c in enumerate(row):
            if c != " ":
                s.d.point((x - 5 + i, y + j), fill=BLACK if c == "#" else WHITE)


def button_place(x: int, y: int, button: int) -> tuple[int, int]:
    """Middle of a button of the remote drawn at (x, y): two columns, four rows."""
    row, column = divmod(button - 1, 2)
    return x + 19 + 32 * column, y + 50 + 34 * row


def remote(s: Screen, x: int, y: int, pressed: int | None = None) -> None:
    """The remote, 70 x 184 units."""
    s.d.rounded_rectangle([x + 3, y + 3, x + 72, y + 186], 8, fill=(0, 84, 84))
    s.d.rounded_rectangle([x, y, x + 69, y + 183], 8, fill=CASE, outline=BLACK)
    s.d.rounded_rectangle([x + 2, y + 2, x + 67, y + 179], 7, fill=PAPER)
    s.d.ellipse([x + 31, y + 13, x + 37, y + 19], fill=RED if pressed else (120, 40, 40), outline=BLACK)
    if pressed:
        s.d.point([(x + 33, y + 15), (x + 34, y + 15), (x + 33, y + 16)], fill=WHITE)
    for b in range(1, 9):
        cx, cy = button_place(x, y, b)
        down = b == pressed
        box = [cx - 13, cy - 12, cx + 13, cy + 12]
        s.d.rounded_rectangle(box, 4, fill=GRAY if down else WHITE, outline=BLACK if down else SHADOW)
        if not down:
            s.d.line([(box[0] + 4, box[3] + 1), (box[2] - 3, box[3] + 1)], fill=SHADOW)
        s.text(cx - s.width(str(b), "uib") // 2, cy - 7 + down, str(b), "uib", NAVY)


def waves(s: Screen, x: int, y: int, phase: float, reach: int, colour=GOLD, step: int = 14) -> None:
    """Arcs that leave (x, y) to the right. phase 0 to 1 moves them by one step."""
    r = 6 + phase * step
    while r < reach:
        half = 42
        points = [
            (x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for a in range(-half, half + 1, 4)
        ]
        s.d.line([(round(a), round(b)) for a, b in points], fill=colour, width=2 if r < reach * 0.6 else 1)
        r += step


def bits(s: Screen, x: int, y: int, values, columns: int = 12, size: int = 18, current: int | None = None) -> None:
    """Bits in little boxes. A value of None is not known yet."""
    for i, v in enumerate(values):
        b = Box(x + i % columns * size + i % columns // 4 * 4, y + i // columns * (size + 3), size - 1, size)
        s.sunken(b, WHITE if v is not None else GRAY)
        if i == current:
            s.d.rectangle([b.x + 1, b.y + 1, b.r - 2, b.b - 2], outline=GOLD)
        if v is not None:
            s.text(
                b.x + (b.w - s.width(str(v), "monob")) // 2,
                b.y + (b.h - 13) // 2,
                str(v),
                "monob",
                NAVY if v else BLACK,
            )


def bulb(s: Screen, x: int, y: int, on: bool, colour=(255, 226, 110)) -> None:
    """A bulb of 34 x 52 units, the middle of the glass is at (x, y)."""
    if on:
        for r, c in ((34, 0.25), (28, 0.5), (23, 0.75)):
            shade = tuple(round(192 + (v - 192) * c) for v in colour)
            s.d.ellipse([x - r, y - r, x + r, y + r], fill=shade)
    glass = colour if on else (236, 240, 240)
    s.d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=glass, outline=BLACK)
    s.d.rectangle([x - 8, y + 13, x + 8, y + 19], fill=glass)
    s.d.line([(x - 8, y + 14), (x - 8, y + 19)], fill=BLACK)
    s.d.line([(x + 8, y + 14), (x + 8, y + 19)], fill=BLACK)
    s.d.rectangle([x - 8, y + 20, x + 8, y + 31], fill=GRAY, outline=BLACK)
    for k in (23, 26, 29):
        s.d.line([(x - 7, y + k), (x + 7, y + k)], fill=SHADOW)
    s.d.rectangle([x - 4, y + 32, x + 4, y + 34], fill=BLACK)
    s.d.line(
        [(x - 5, y + 12), (x - 5, y + 2), (x - 2, y + 5), (x, y + 1), (x + 2, y + 5), (x + 5, y + 2), (x + 5, y + 12)],
        fill=RED if on else SHADOW,
    )
    s.d.arc([x - 12, y - 12, x + 12, y + 12], 190, 250, fill=WHITE)
