"""ook433 demo | scenes | lesson: the three parts of the laboratory in a terminal."""

from __future__ import annotations

import argparse
import datetime as dt

import numpy as np

from . import scenes as sc
from .codes import BIT_UNITS, Press, pulses
from .decoder import VOTE, decode
from .lesson import QUESTIONS, ask_all, hear
from .security import ANSWER_BITS, CHALLENGE_BITS, ROLLING_BITS, airtime_ms
from .signal import FS, press


def demo(args: argparse.Namespace) -> int:
    """One press from the button to the scene."""
    rng = np.random.default_rng(args.seed)
    bits = sc.code_of_button(args.button)
    samples = press(bits, args.snr, rng, args.frames)
    print(f"button {args.button} sends {''.join(map(str, bits))}, {args.frames} times, simulated")
    line = "".join("#" * h + "." * low for h, low in pulses(bits, 1))
    print(f"start  {line[:32]}   (one character is T = 350 us)")
    for i in range(0, 96, 48):
        print(f"bits   {' '.join(line[32 + i + k : 36 + i + k] for k in range(0, 48, BIT_UNITS))}")
    found = decode(samples, VOTE)
    if not found:
        print(f"the decoder found nothing in {samples.size} samples at {args.snr:g} dB")
        return 1
    f = found[0]
    p = Press.from_bits(f.bits)
    print(
        f"decoded after {f.at / FS * 1000:.0f} ms from {f.frames} frame(s), T = {f.unit * 1e6 / FS:.0f} us: "
        f"number {p.number:05x}, key {p.buttons:04b}"
    )
    button = sc.BUTTON_OF_CODE.get(f.bits)
    print("this is " + (f"button {button}" if button else "not a button of this remote"))
    if button:
        house = sc.House(*sc.load())
        house.button(button)
        for _, name, device, on in house.log:
            print(f"scene {name}: {device} {'on' if on else 'off'}")
    return 0


SCRIPT = (
    (0, "button", 1),
    (5, "button", 2),
    (10, "button", 3),
    (15, "button", 6),
    (20, "button", 7),
    (25, "button", 5),
    (30, "tap", "Wp_1min_off"),
    (100, "tap", "Wp_1min"),
    (170, "button", 4),
)


def scenes(args: argparse.Namespace) -> int:
    """The scenes of the laboratory in one fixed order, every press goes through the radio path."""
    rng = np.random.default_rng(args.seed)
    devices, table = sc.load()
    house = sc.House(devices, sc.corrected(table) if args.corrected else table)
    print("time   what               result")
    for at, kind, what in SCRIPT:
        shown = len(house.log)
        house.run(at)
        for t, name, device, on in house.log[shown:]:
            print(f"{t:4.0f} s  {name:18} {device} {'on' if on else 'off'}")
        shown = len(house.log)
        if kind == "button":
            button = sc.BUTTON_OF_CODE.get(hear(press(sc.code_of_button(what), args.snr, rng), 24)[0])
            if button is None:
                print(f"{at:4.0f} s  button {what} was not heard")
                continue
            house.button(button)
        else:
            house.tap(what)
        result = ", ".join(f"{d} {'on' if on else 'off'}" for _, _, d, on in house.log[shown:])
        nothing = "no change" if kind == "button" else "nothing yet"  # the taps of this script wait for a minute
        print(f"{at:4.0f} s  {kind} {what!s:{17 - len(kind)}} {result or nothing}")
    left = [d for d, on in house.state.items() if on]
    print(f"after button 4 (all off) still on: {', '.join(left) or 'nothing'}")
    day = dt.date(2026, 12, 11)
    for name, t in (("as set in class", table), ("as meant", sc.corrected(table))):
        dark, light = sc.lamp_hours(day, t)
        print(f"sun, {day}, {name}: the lamp is on for {dark:.1f} h in the dark and {light:.1f} h in daylight")
    return 0


def lesson(args: argparse.Namespace) -> int:
    """What three receivers say to a press, a copy, a late message and a changed one."""
    count = ask_all(args.trials, args.snr, np.random.default_rng(args.seed))
    print(f"accepted out of {args.trials}, simulated, {args.snr:g} dB")
    print(f"{'':38}" + "".join(f"{n:>11}" for n in count))
    for q in QUESTIONS:
        print(f"{q:38}" + "".join(f"{c[q]:>11}" for c in count.values()))
    air = airtime_ms(24), airtime_ms(ROLLING_BITS), airtime_ms(CHALLENGE_BITS) + airtime_ms(ANSWER_BITS)
    print(f"{'one message on the air, ms':38}" + "".join(f"{a:>11.0f}" for a in air))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ook433", description=__doc__)
    sub = p.add_subparsers(required=True)
    for f in (demo, scenes, lesson):
        s = sub.add_parser(f.__name__, help=f.__doc__, description=f.__doc__)
        s.set_defaults(run=f)
        s.add_argument("--snr", type=float, default=14.0, help="signal to noise ratio in dB, default 14")
        s.add_argument("--seed", type=int, default=4)
        if f is demo:
            s.add_argument("--button", type=int, default=5, choices=range(1, 9))
            s.add_argument("--frames", type=int, default=4, help="how many times the remote repeats the frame")
        elif f is scenes:
            s.add_argument("--corrected", action="store_true", help="with the two mistakes in the table removed")
        else:
            s.add_argument("--trials", type=int, default=100)
    args = p.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
