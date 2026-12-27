"""Draws the banner, the films and the charts of the README.

python tools/pictures.py                     everything
python tools/pictures.py banner decode       some of them
python tools/pictures.py banner --mp4 DIR    the films as mp4 too (needs ffmpeg)
python tools/pictures.py banner --stills DIR a few frames as png, to look at them
Signals in the films are made by the package, the decoder that reads them is the one in ook433/decoder.py.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "style"))

import drawings as dr  # noqa: E402
import ostre  # noqa: E402
from okna import BLACK, GOLD, GREEN, NAVY, RED, SCOPE, SHADOW, WHITE, Box  # noqa: E402

from ook433 import VOTE, Channel, Decoder, Remote, receive, transmit  # noqa: E402
from ook433 import scenes as sc  # noqa: E402

ASSETS, PHOTOS = ROOT / "docs" / "assets", ROOT / "docs" / "photos"
TRACE, LEVEL = (120, 255, 170), (255, 196, 64)


class Watched:
    """A signal, the decoder that reads it and everything it thinks after every sample."""

    def __init__(self, bits: tuple[int, ...], snr: float, seed: int, frames: int, clock: float = 1.0):
        self.bits = bits
        rng = np.random.default_rng(seed)
        wave = transmit(Remote(bits, frames, clock), rng)
        self.x = receive([(wave, 0.0, 0)], Channel(snr, lead_ms=15, tail_ms=70), rng)
        d = Decoder(VOTE)
        self.found, self.frames = [], []  # frames: (sample, checks, bits by the vote so far)
        n = self.x.size
        self.smooth, self.middle = np.zeros(n), np.zeros(n)
        self.cell, self.part = np.full(n, -1), np.full(n, -1)
        self.votes = np.zeros((n, 24))
        self.count = np.zeros(n, int)
        for i, v in enumerate(self.x):
            before, sums = d.cell, None
            if d.busy and not d.gap and d.cell == 23:
                sums = d.checks, d.head, d.tail
            f = d.push(int(v))
            self.smooth[i], self.middle[i] = sum(d.last) / 4, (d.hi + d.lo) / 2048
            if d.busy and not d.gap:
                self.cell[i], self.part[i] = d.cell, min(3, d.pos // max(d.t, 1))
            self.votes[i], self.count[i] = d.vote, d.frames
            if before == 23 and d.gap and sums and (not self.frames or i - self.frames[-1][0] > 200):
                self.frames.append((i, sums[0]))
            if f:
                self.found.append(f)
                self.votes[i] = self.votes[i - 1] + np.array(d.frame)
                self.count[i] = f.frames


def scope(s, b: Box, w: Watched, now: int, span: int, cells: bool = False) -> None:
    """The last `span` samples up to `now`, the newest at the right side."""
    s.scope_grid(b, 14, 6)
    first = now - span
    px = b.w / span
    if cells:
        for i in range(max(first, 0), min(now, w.x.size)):
            if w.part[i] >= 0:
                x = b.x + round((i - first) * px)
                colour = {0: (20, 70, 60), 1: (60, 58, 16), 2: (60, 58, 16), 3: (52, 28, 40)}[int(w.part[i])]
                s.d.rectangle([x, b.y, max(x, b.x + round((i + 1 - first) * px) - 1), b.b - 1], fill=colour)
    top = 420.0

    def place(i: int, v: float) -> tuple[int, int]:
        return (min(b.r - 1, b.x + round((i - first) * px)), round(b.b - 5 - min(v, top) / top * (b.h - 10)))

    shown = range(max(first, 0), min(now, w.x.size))
    if len(shown) > 1:
        s.d.line([place(i, w.x[i]) for i in shown], fill=TRACE)
        s.d.line([place(i, w.middle[i]) for i in shown], fill=LEVEL)


def read_so_far(w: Watched, now: int) -> tuple[list[int | None], int | None]:
    """The bits of the frame that is being read, and the place of the current one."""
    now = min(now, w.x.size - 1)
    if w.found and now >= w.found[0].at - 1:
        return list(w.found[0].bits), None
    done = [i for i, _ in w.frames if i <= now]
    if w.cell[now] < 0 and not done:
        return [None] * 24, None
    votes = w.votes[now] if w.count[now] else None
    values = [int(v > 0) for v in votes] if votes is not None else [None] * 24
    if votes is None and w.cell[now] >= 0:
        values = [int(v) if k < w.cell[now] else None for k, v in enumerate(w.bits)]
    return values, int(w.cell[now]) if w.cell[now] >= 0 else None


def banner() -> tuple[list[np.ndarray], int]:
    blue = Image.open(PHOTOS / "stand_blue.jpg")
    green = Image.open(PHOTOS / "lamp_green.jpg")
    base = ostre.Ostry(840, 280)
    c = base.window(8, 8, 268, 238, "radio-433-lab", "radar", menu=["File", "View", "Help"],
                    status=["Lab 4, 2026", "signals are simulated"])
    base.text(c.x + 9, c.y + 3, "Radio 433", "h1", NAVY)
    base.lines(c.x + 10, c.y + 47, ["One press of a button,", "24 bits on the air,", "one lamp."], "lead", step=18)
    for i, (icon, text) in enumerate((("scope", "decoder in C and in Python"), ("lock", "why a fixed code is weak"),
                                      ("lamp", "scenes from the laboratory"))):
        base.icon(icon, c.x + 10, c.y + 108 + i * 21, 16)
        base.text(c.x + 32, c.y + 110 + i * 21, text, "ui")
    rx, ry = 292, 34
    shots = []
    for button, photo, place, seed in ((6, blue, (.36, .42, 1.35), 3), (5, green, (.45, .62, 1.06), 8)):
        w = Watched(sc.code_of_button(button), 13, seed, 3)
        shots.append((button, w, ostre.kadr(photo, 196, 124, *place)))
    frames, step, span = [], 52, 420
    last_photo = shots[-1]
    for number, (button, w, photo) in enumerate(shots):
        said = w.found[0].at
        steps = [0] * 5 + list(range(step, said + step, step)) + [said + step] * 26
        other = shots[number - 1][0]
        for k, now in enumerate(steps):
            s = base.copy()
            pressed = button if 4 <= k and now < w.x.size - 700 else None
            dr.remote(s, rx, ry, pressed)
            a, b = dr.button_place(rx, ry, other), dr.button_place(rx, ry, button)
            t = min(1.0, k / 4)
            dr.hand(s, round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t) + (5 if pressed else 9))
            on_air = 0 < now <= said
            if on_air:
                dr.waves(s, rx + 70, ry + 16, k % 4 / 4, 62)
            c = s.window(404, 8, 428, 150, "bridge.scope", "scope", status=[
                "signal to noise 13 dB", f"{max(0, now) / 20:.0f} ms", "simulated, 35 times slower"])
            screen = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2)
            s.sunken(screen, BLACK)
            scope(s, screen.pad(2), w, max(now, 0), span)
            c = s.window(404, 162, 236, 84, "24 bits", "chart")
            values, current = read_so_far(w, now)
            dr.bits(s, c.x + 3, c.y + 5, values, current=current if on_air else None, size=17)
            done = now > said
            s.text(c.x + 4, c.y + 45, f"button {button}: lamp on" if done else ("reading" if on_air else "waiting"),
                   "uib" if done else "ui", NAVY if done else BLACK)
            if done or k < 5:
                picture = photo if done else last_photo[2]
                c = s.window(630, 76, 204, 172, "our stand.jpg", "camera_photo", status="photo from our class, autumn 2026")
                s.foto(Box(c.x, c.y + 1, 196, 124), picture)
            s.taskbar([("radar", "radio-433-lab"), ("scope", "bridge.scope"), ("chart", "24 bits")], "433 MHz", active=1)
            frames.append(s.gotowa())
        last_photo = shots[number]
    return frames, 90


FILMS = {"banner": banner}


def write_mp4(frames: list[np.ndarray], ms: int, path: Path) -> None:
    h, w = frames[0].shape[:2]
    path.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                          "-r", str(1000 / ms), "-i", "-", "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                          "-threads", "1", "-map_metadata", "-1", "-fflags", "+bitexact", "-movflags", "+faststart",
                          str(path)], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*", help=", ".join(FILMS))
    p.add_argument("--mp4", type=Path)
    p.add_argument("--stills", type=Path)
    args = p.parse_args()
    for name in args.names or FILMS:
        frames, ms = FILMS[name]()
        if args.stills:
            args.stills.mkdir(parents=True, exist_ok=True)
            for i in np.linspace(0, len(frames) - 1, 6).astype(int):
                Image.fromarray(frames[i]).save(args.stills / f"{name}_{i:03}.png")
            print(name, len(frames), "frames")
            continue
        size = ostre.zapisz(frames, ASSETS / f"{name}.webp", ms, quality=80)
        print(name, len(frames), "frames", round(size / 1e6, 2), "MB")
        if args.mp4:
            write_mp4(frames, ms, args.mp4 / f"radio_{name}.mp4")
