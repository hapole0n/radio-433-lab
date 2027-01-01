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
from okna import BLACK, GOLD, GREEN, NAVY, RED, SHADOW, WHITE, Box  # noqa: E402

from ook433 import VOTE, WIDTHS, Channel, Decoder, Remote, receive, transmit  # noqa: E402
from ook433 import scenes as sc  # noqa: E402
from ook433.codes import bits_to_int, int_to_bits, pulses  # noqa: E402
from ook433.security import (  # noqa: E402
    ANSWER_BITS,
    CHALLENGE_BITS,
    ChallengeReceiver,
    ChallengeRemote,
    FixedReceiver,
    FixedRemote,
    RollingReceiver,
    RollingRemote,
    airtime_ms,
)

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
        self.found, self.frames = [], []  # frames: (sample at the end, how many of the 48 checks were right)
        n = self.x.size
        self.smooth, self.middle = np.zeros(n), np.zeros(n)
        self.cell, self.part = np.full(n, -1), np.full(n, -1)
        self.votes = np.zeros((n, 24))
        self.count = np.zeros(n, int)
        for i, v in enumerate(self.x):
            last_bit = d.busy and not d.gap and d.cell == 23
            f = d.push(int(v))
            self.smooth[i], self.middle[i] = sum(d.last) / 4, (d.hi + d.lo) / 2048
            if d.busy and not d.gap:
                self.cell[i], self.part[i] = d.cell, min(3, d.pos // max(d.t, 1))
            self.votes[i], self.count[i] = d.vote, d.frames
            if last_bit and d.gap:
                self.frames.append((i, d.checks))
            if f:
                self.found.append(f)
                last = np.array(
                    d.frame
                )  # the decoder has cleared its votes already: the last frame is added here again
                limit = np.abs(last).sum() // 24
                self.votes[i] = self.votes[i - 1] + np.clip(last, -limit, limit)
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
    remote = Image.open(PHOTOS / "remote.jpg")
    base = ostre.Ostry(840, 280)
    c = base.window(
        8,
        8,
        268,
        238,
        "radio-433-lab",
        "radar",
        menu=["File", "View", "Help"],
        status=["Lab 4, 2026", "signals are simulated"],
    )
    base.text(c.x + 9, c.y + 3, "Radio 433", "h1", NAVY)
    base.lines(c.x + 10, c.y + 47, ["One press of a button,", "24 bits on the air,", "one lamp."], "lead", step=18)
    for i, (icon, text) in enumerate(
        (
            ("scope", "decoder in C and in Python"),
            ("lock", "why a fixed code is weak"),
            ("lamp", "scenes from the laboratory"),
        )
    ):
        base.icon(icon, c.x + 10, c.y + 108 + i * 21, 16)
        base.text(c.x + 32, c.y + 110 + i * 21, text, "ui")
    rx, ry = 292, 34
    shots = []
    for button, photo, place, seed, words in (
        (6, blue, (0.36, 0.42, 1.35), 3, "button 6, scene P6: lamp on"),
        (2, remote, (0.5, 0.62, 1.0), 8, "button 2: relays, 1 on and 2 off"),
    ):
        w = Watched(sc.code_of_button(button), 13, seed, 3)
        shots.append((button, w, ostre.kadr(photo, 196, 124, *place), words))
    frames, step, span = [], 52, 420
    last_photo = shots[-1]
    for number, (button, w, photo, words) in enumerate(shots):
        said = w.found[0].at
        steps = [0] * 5 + list(range(step, said + step, step)) + [said + step] * 26
        other = shots[number - 1][0]
        for k, now in enumerate(steps):
            s = base.copy()
            pressed = button if k >= 4 and now < w.x.size - 700 else None
            dr.remote(s, rx, ry, pressed)
            a, b = dr.button_place(rx, ry, other), dr.button_place(rx, ry, button)
            t = min(1.0, k / 4)
            dr.hand(s, round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t) + (5 if pressed else 9))
            on_air = 0 < now <= said
            if on_air:
                dr.waves(s, rx + 70, ry + 16, k % 4 / 4, 62)
            c = s.window(
                404,
                8,
                428,
                150,
                "bridge.scope",
                "scope",
                status=["signal to noise 13 dB", f"{max(0, now) / 20:.0f} ms", "simulated, 35 times slower"],
            )
            screen = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2)
            s.sunken(screen, BLACK)
            scope(s, screen.pad(2), w, max(now, 0), span)
            c = s.window(404, 162, 236, 84, "24 bits", "chart")
            values, current = read_so_far(w, now)
            dr.bits(s, c.x + 3, c.y + 5, values, current=current if on_air else None, size=17)
            done = now > said
            s.text(
                c.x + 4,
                c.y + 45,
                words if done else ("reading" if on_air else "waiting"),
                "uib" if done else "ui",
                NAVY if done else BLACK,
            )
            if done or k < 5:
                picture = photo if done else last_photo[2]
                c = s.window(
                    630, 76, 204, 172, "our stand.jpg", "camera_photo", status="photo from our class, autumn 2026"
                )
                s.foto(Box(c.x, c.y + 1, 196, 124), picture)
            s.taskbar(
                [("radar", "radio-433-lab"), ("scope", "bridge.scope"), ("chart", "24 bits")], "433 MHz", active=1
            )
            frames.append(s.gotowa())
        last_photo = shots[number]
    return frames, 90


def lost_frames(x: np.ndarray) -> list[tuple[int, int]]:
    """Where the decoder that measures single pulses gives up: (sample, number of the bit)."""
    d, out = Decoder(WIDTHS), []
    for i, v in enumerate(x):
        before = d.busy, d.cell
        found = d.push(int(v))
        if before[0] and not d.busy and not found:
            out.append((i, before[1] + 1))
    return out


def vote_window(s, b: Box, w: Watched, now: int) -> None:
    """One column for every bit. The longer it is, the surer the decoder is."""
    votes = np.zeros(24) if now <= 0 else w.votes[min(now, w.x.size - 1)]
    if w.found and now >= w.found[0].at - 1:
        votes = w.votes[w.found[0].at - 1]
    s.sunken(b, WHITE)
    middle, room = b.y + b.h // 2, b.h // 2 - 16
    s.d.line([(b.x + 3, middle), (b.r - 4, middle)], fill=SHADOW)
    full = np.abs(w.votes[w.found[0].at - 1]).max()  # as many whole votes as there were frames
    for k in range(1, w.found[0].frames + 1):
        away = round(k / w.found[0].frames * room)
        for x in range(b.x + 4, b.r - 4, 4):
            s.d.point([(x, middle - away), (x, middle + away)], fill=SHADOW)
    step = (b.w - 16) / 24
    for i, v in enumerate(votes):
        x = round(b.x + 9 + i * step)
        size = round(min(1.0, abs(v) / full) * room)
        if v:
            top, bottom = (middle - size, middle - 1) if v > 0 else (middle + 1, middle + size)
            s.d.rectangle([x, top, x + round(step) - 5, bottom], fill=NAVY if v > 0 else (0, 128, 128))
            s.text(
                x + 3, b.y + 3 if v > 0 else b.b - 16, "1" if v > 0 else "0", "monob", NAVY if v > 0 else (0, 104, 106)
            )


def decode() -> tuple[list[np.ndarray], int]:
    """Three weak frames, one after another. None of them is clean, together they are."""
    button, snr, step, span = 6, 7, 26, 640
    w = Watched(sc.code_of_button(button), snr, 376, 4)
    lost, said = lost_frames(w.x), w.found[0]
    frames = []
    for now in [*range(520, said.at + step, step)] + [said.at + step] * 34:
        s = ostre.Ostry(840, 448)
        c = s.window(
            8,
            8,
            824,
            214,
            "bridge.scope",
            "scope",
            status=[
                f"signal to noise {snr} dB",
                f"{now / 20:.0f} ms",
                "in every bit green is on, yellow is the bit, red is off",
                "simulated, 70 times slower",
            ],
        )
        screen = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2)
        s.sunken(screen, BLACK)
        scope(s, screen.pad(2), w, now, span, cells=True)
        c = s.window(
            8,
            230,
            520,
            182,
            "votes of the frames, bit by bit",
            "chart",
            status=["up: one, down: zero, a dotted line for every vote", f"frames: {w.count[min(now, said.at - 1)]}"],
        )
        vote_window(s, Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2), w, now)
        c = s.window(536, 230, 296, 182, "two decoders", "term")
        b = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2)
        s.sunken(b, BLACK)
        rows = [("measuring every pulse:", WHITE)]
        gone = [(i, k) for i, k in lost if i <= now]
        rows += [(f" frame {n + 1} dropped at bit {k}", (255, 120, 110)) for n, (i, k) in enumerate(gone[:3])]
        rows += [("", WHITE)] * (4 - len(rows)) + [("letting the frames vote:", WHITE)]
        rows += [
            (f" frame {n + 1}: {k} of 48 checks right", GREEN) for n, (i, k) in enumerate(w.frames[:3]) if i <= now
        ]
        for i, (row, colour) in enumerate(rows):
            s.text(b.x + 6, b.y + 3 + i * 16, row, "term", colour)
        if now > said.at:
            s.text(b.x + 6, b.y + 3 + 8 * 16, f" button {button}, scene P6: lamp on", "term", GOLD)
        s.taskbar([("scope", "bridge.scope"), ("chart", "votes"), ("term", "two decoders")], "433 MHz", active=0)
        frames.append(s.gotowa())
    return frames, 90


def replay() -> tuple[list[np.ndarray], int]:
    """A press, its copy, another press, the copy again, for three kinds of receivers."""
    number, key, button = 0x5A3C1, b"a key for the film", 1
    fixed, fixed_receiver = FixedRemote(number), FixedReceiver({number})
    rolling, rolling_receiver = RollingRemote(number, key, counter=6), RollingReceiver({number: key}, last={number: 6})
    questions = iter((0x3F81C0D27A5516E9, 0x90B2E4417C0D8A33, 0xC7025D9E61F4B80A, 0x18AD3370F2C96B54))
    asking = ChallengeRemote(number, key)
    asking_receiver = ChallengeReceiver({number: key}, random=lambda: next(questions))
    titles = (
        "1. The owner presses the button.",
        "2. A recording of step 1 is played.",
        "3. The owner presses the button again.",
        "4. The recording of step 1 is played again.",
    )
    kept, steps, lamps = {}, [], [False] * 3
    for n, title in enumerate(titles):
        question = asking_receiver.ask(float(n))
        if n % 2 == 0:
            sent = [fixed.press(button), rolling.press(button), asking.answer(button, question)]
            kept = kept or dict(enumerate(sent))
        else:
            sent = [kept[k] for k in range(3)]
        good = [
            fixed_receiver.accept(sent[0]),
            rolling_receiver.accept(sent[1]),
            asking_receiver.accept(sent[2], n + airtime_ms(ANSWER_BITS) / 1000),
        ]
        why = [
            "accepted, it is the right code",
            rolling_receiver.why,
            "accepted, it fits the question" if good[2] else "refused, it fits an old question",
        ]
        if not good[1]:
            why[1] = "refused, old counter"
        before = list(lamps)
        lamps = [lamp ^ (g is not None) for lamp, g in zip(lamps, good, strict=True)]
        steps.append((title, question, sent, [g is not None for g in good], why, before, list(lamps)))
    frames = []
    for n, (title, question, sent, good, why, before, after) in enumerate(steps):
        copy = n % 2 == 1
        for k in range(34 if n < 3 else 40):
            ms = min(200, k * 14)
            s = ostre.Ostry(840, 404)
            for i, name in enumerate(("fixed code", "counter and check value", "question and answer")):
                bits = sent[i]
                asked = airtime_ms(CHALLENGE_BITS) if i == 2 else 0.0
                over = asked + airtime_ms(len(bits))
                done = ms >= min(over, 199)
                x = 8 + i * 277
                verdict = why[i] if done else ("the receiver asks" if ms < asked else "on the air")
                c = s.window(x, 8, 270, 276, name, ("key", "clock", "question")[i], status=verdict)
                b = Box(c.x + 1, c.y + 1, c.w - 2, 58)
                s.sunken(b, BLACK)
                s.scope_grid(b.pad(2), 10, 4)
                t = 0.0
                rows = [("ask", int_to_bits(question, CHALLENGE_BITS), (110, 190, 255))] if i == 2 else []
                rows.append(("say", bits, (255, 120, 110) if copy else TRACE))
                for _, values, colour in rows:
                    points = []
                    for high, low in pulses(values, 1):
                        for units, level in ((high, 1), (low, 0)):
                            for edge in (t, t + units * 0.35):
                                if edge <= ms:
                                    points.append((b.x + 3 + round(edge / 200 * (b.w - 7)), b.b - 8 - level * 36))
                            t += units * 0.35
                    if len(points) > 1:
                        s.d.line(points, fill=colour)
                s.text(c.x + 4, c.y + 62, "0", "small")
                s.text(c.r - 40, c.y + 62, "200 ms", "small")
                fields = [("number", f"{bits_to_int(bits[:20]):05x}"), ("button", f"{bits_to_int(bits[20:24]):04b}")]
                if i == 1:
                    fields += [("counter", f"{bits_to_int(bits[24:56])}"), ("check", f"{bits_to_int(bits[56:]):08x}")]
                if i == 2:
                    check = f"{bits_to_int(bits[24:]):08x}"
                    fields = [("question", f"{question:016x}"[:8] + "..."), *fields, ("check", check)]
                for j, (label, value) in enumerate(fields):
                    s.text(c.x + 8, c.y + 84 + j * 19, label, "ui")
                    s.text(c.x + 66, c.y + 84 + j * 19, value, "monob", NAVY)
                lamp = (after if done else before)[i]
                dr.bulb(s, c.x + 216, c.y + 122, lamp)
                if done:
                    good_one = good[i] and not copy
                    colour = (0, 120, 60) if good_one or not good[i] else RED
                    word = "lamp switched" if good_one else ("a copy is enough" if good[i] else "refused")
                    s.d.rectangle([c.x + 6, c.y + 178, c.r - 7, c.y + 203], fill=colour)
                    s.text(c.x + 6 + (c.w - 13 - s.width(word, "leadb")) // 2, c.y + 181, word, "leadb", WHITE)
            c = s.window(8, 292, 824, 76, "what happens", "notepad")
            s.text(c.x + 10, c.y + 3, title, "h2", RED if copy else NAVY)
            s.text(
                c.x + 11,
                c.y + 31,
                "Three lamps, three kinds of receivers. Every message here is made up by the "
                "program, no real remote was recorded.",
                "ui",
            )
            s.taskbar([("key", "fixed code"), ("clock", "counter"), ("question", "question")], "433 MHz", active=n % 3)
            frames.append(s.gotowa())
    return frames, 110


FILMS = {"banner": banner, "decode": decode, "replay": replay}


def write_mp4(frames: list[np.ndarray], ms: int, path: Path) -> None:
    h, w = frames[0].shape[:2]
    path.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(1000 / ms),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "1",
            "-map_metadata",
            "-1",
            "-fflags",
            "+bitexact",
            "-movflags",
            "+faststart",
            str(path),
        ],
        stdin=subprocess.PIPE,
    )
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
