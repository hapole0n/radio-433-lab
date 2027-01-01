"""Measures everything the README says about the simulation and writes results.json.

python tools/measure.py                 all parts, a few minutes on one core
python tools/measure.py noise --presses 200      one part, smaller
All signals are simulated. Shares come with 95% intervals after Wilson.
"""

from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
import math
import re
from pathlib import Path

import numpy as np

from ook433 import TWICE, VOTE, WIDTHS, Channel, Remote, ev1527, native, receive, transmit
from ook433 import scenes as sc
from ook433.lesson import ask_all
from ook433.security import ANSWER_BITS, CHALLENGE_BITS, ROLLING_BITS, airtime_ms
from ook433.signal import FS

OUT = Path(__file__).resolve().parents[1] / "results.json"
MODES = {"widths": WIDTHS, "twice": TWICE, "vote": VOTE}
LEAD = int(Channel().lead_ms * FS / 1000)


def compact(data: dict) -> str:
    """JSON with one line for every group of plain values."""
    text = json.dumps(data, indent=1)
    for innermost in (r"\[[^\[\]{}]*\]", r"\{[^{}]*\}"):
        text = re.sub(innermost, lambda m: re.sub(r"\s+", " ", m.group()), text)
    return text + "\n"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    middle, half = (p + z * z / 2 / n) / d, z / d * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return round(100 * max(0.0, middle - half), 2), round(100 * min(1.0, middle + half), 2)


def share(k: int, n: int) -> dict:
    return {"percent": round(100 * k / n, 2), "interval": wilson(k, n)}


def random_code(rng: np.random.Generator) -> tuple[int, ...]:
    return ev1527(int(rng.integers(1 << 20)), 1 << int(rng.integers(4)))


def ask(n: int, rng: np.random.Generator, snr: float, frames: int = 4, clock: float = 1.0, agc_ms: float = 0.0) -> dict:
    """The same signals for all three ways to decode."""
    right, wrong, times = dict.fromkeys(MODES, 0), dict.fromkeys(MODES, 0), {m: [] for m in MODES}
    for _ in range(n):
        bits = random_code(rng)
        samples = receive([(transmit(Remote(bits, frames, clock), rng), 0.0, 0)], Channel(snr, agc_ms=agc_ms), rng)
        for name, mode in MODES.items():
            found = native.decode(samples, mode)
            hits = [f for f in found if f.bits == bits]
            right[name] += bool(hits)
            wrong[name] += len(found) - len(hits)
            times[name] += [(f.at - LEAD) / FS * 1000 for f in hits[:1]]
    middle = {m: round(float(np.median(t)), 1) if t else None for m, t in times.items()}
    return {
        m: share(right[m], n) | {"wrong_codes_per_1000": round(1000 * wrong[m] / n, 1), "median_ms": middle[m]}
        for m in MODES
    }


def level_for(points: dict[float, float], percent: float) -> float | None:
    """The signal to noise ratio at which the share crosses the wanted percent, straight line between two points."""
    levels = sorted(points)
    for a, b in itertools.pairwise(levels):
        if points[a] < percent <= points[b]:
            return round(a + (b - a) * (percent - points[a]) / (points[b] - points[a]), 3)
    return None


def noise(n: int, rng: np.random.Generator) -> dict:
    """Decoded presses against noise, for 1, 2 and 4 frames."""
    table = {f"{frames} frames": {str(snr): ask(n, rng, snr, frames) for snr in range(3, 17)} for frames in (1, 2, 4)}
    needs = {
        f: {m: level_for({float(s): r[m]["percent"] for s, r in rows.items()}, 95) for m in MODES}
        for f, rows in table.items()
    }
    return {"presses_per_point": n, "snr_db_for_95_percent": needs, "table": table}


def gain(n: int, rng: np.random.Generator) -> dict:
    """The same with a receiver that turns its gain up in silence, four frames."""
    table = {str(snr): ask(n, rng, snr, 4, agc_ms=100) for snr in range(3, 17)}
    needs = {m: level_for({float(s): r[m]["percent"] for s, r in table.items()}, 95) for m in MODES}
    return {"presses_per_point": n, "time_constant_ms": 100, "snr_db_for_95_percent": needs, "table": table}


def clock(n: int, rng: np.random.Generator) -> dict:
    """Speed of the oscillator in the remote, four frames."""
    speeds = (0.4, 0.45, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2, 1.4, 1.7, 2.0, 2.5, 3.0, 3.2, 3.4, 3.6)
    return {
        "presses_per_point": n,
        "table": {f"{snr} dB": {str(c): ask(n, rng, snr, 4, c) for c in speeds} for snr in (8, 14)},
    }


def two(n: int, rng: np.random.Generator) -> dict:
    """Two remotes, the second one begins somewhere during the press of the first one."""
    table = {}
    for level in (-24, -18, -15, -12, -9, -6, -3, 0, 3, 6, 9, 12):
        count = {m: [0, 0, 0] for m in MODES}
        for _ in range(n):
            a, b = random_code(rng), random_code(rng)
            wa, wb = (transmit(Remote(c, 4, float(rng.uniform(0.8, 1.2))), rng) for c in (a, b))
            samples = receive([(wa, 0.0, 0), (wb, float(level), int(rng.integers(wa.size)))], Channel(20), rng)
            for name, mode in MODES.items():
                found = [f.bits for f in native.decode(samples, mode)]
                count[name][0] += a in found
                count[name][1] += b in found
                count[name][2] += sum(f not in (a, b) for f in found)
        table[str(level)] = {
            m: {"first": share(c[0], n), "second": share(c[1], n), "wrong_codes_per_1000": round(1000 * c[2] / n, 1)}
            for m, c in count.items()
        }
    return {"presses_per_point": n, "snr_db": 20, "table": table}


def silence(minutes: int, rng: np.random.Generator) -> dict:
    """Noise and nothing else. How often does a decoder hear a press that is not there?"""
    count = {m: {"fixed gain": 0, "automatic gain": 0} for m in MODES}
    for i in range(minutes):
        agc = i % 2 * 100.0
        samples = receive([], Channel(10, agc_ms=agc, tail_ms=60_000), rng)
        for name, mode in MODES.items():
            count[name]["automatic gain" if agc else "fixed gain"] += len(native.decode(samples, mode))
    return {"minutes": minutes, "false_presses": count}


def lesson(n: int, rng: np.random.Generator) -> dict:
    """Three receivers and five questions, see ook433/lesson.py."""
    return {
        "trials": n,
        "snr_db": 14,
        "accepted": ask_all(n, 14, rng),
        "airtime_ms": {
            "fixed": airtime_ms(24),
            "rolling": airtime_ms(ROLLING_BITS),
            "challenge": airtime_ms(CHALLENGE_BITS) + airtime_ms(ANSWER_BITS),
        },
    }


def scenes(*_) -> dict:
    """The two mistakes in the table of scenes."""
    devices, table = sc.load()
    right = sc.corrected(table)
    days = [dt.date(2026, 1, 1) + dt.timedelta(days=i) for i in range(365)]
    hours = {name: np.array([sc.lamp_hours(d, t) for d in days]) for name, t in (("in class", table), ("meant", right))}
    one = {
        name: [round(v, 2) for v in sc.lamp_hours(dt.date(2026, 12, 11), t)]
        for name, t in (("in class", table), ("meant", right))
    }
    return {
        "states": 2 ** len(devices),
        "all_off_fails": len(sc.all_off_fails(devices, table)),
        "all_off_fails_corrected": len(sc.all_off_fails(devices, right)),
        "lamp_hours_dark_and_day_2026_12_11": one,
        "lamp_hours_dark_and_day_mean_2026": {k: [round(float(x), 2) for x in v.mean(0)] for k, v in hours.items()},
    }


def film(n: int, rng: np.random.Generator) -> dict:
    """The film decode.webp shows a chosen press. How often does one decoder read this button and the other one not?"""
    bits, channel = sc.code_of_button(6), Channel(7, lead_ms=15, tail_ms=70)
    alone = {"vote": 0, "widths": 0}
    for _ in range(n):
        samples = receive([(transmit(Remote(bits), rng), 0.0, 0)], channel, rng)
        vote, widths = (any(f.bits == bits for f in native.decode(samples, mode)) for mode in (VOTE, WIDTHS))
        alone["vote"] += vote and not widths
        alone["widths"] += widths and not vote
    return {"presses": n, "snr_db": channel.snr_db, "read_by_one_alone": {m: share(k, n) for m, k in alone.items()}}


PARTS = {
    "noise": (noise, 2000),
    "gain": (gain, 1000),
    "clock": (clock, 500),
    "two": (two, 1000),
    "silence": (silence, 120),
    "lesson": (lesson, 1000),
    "scenes": (scenes, 0),
    "film": (film, 10_000),
}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("parts", nargs="*", help=", ".join(PARTS))
    p.add_argument("--presses", type=int, help="presses for each point (minutes for the part silence)")
    args = p.parse_args()
    if unknown := set(args.parts) - set(PARTS):
        p.error(f"unknown part: {', '.join(unknown)}")
    for number, (part, (work, presses)) in enumerate(PARTS.items()):
        if args.parts and part not in args.parts:
            continue
        r = work(args.presses or presses, np.random.default_rng([433, number]))
        everything = json.loads(OUT.read_text()) if OUT.exists() else {}
        everything[part] = r
        OUT.write_text(compact(everything))
        print(part, "done", flush=True)
