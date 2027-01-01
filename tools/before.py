"""Measures four mistakes of older versions again, next to the present decoder and on the same signals.

python tools/before.py            some seconds, writes results.json under the name before
The old decoder comes out of its commit with git archive. That needs git, a clone with the whole history (no --depth)
and a C compiler. The signals are simulated, by the present package for both.
"""

from __future__ import annotations

import importlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ook433 import VOTE, Channel, Remote, native, receive, transmit
from ook433.signal import FS, press

sys.path.insert(0, str(Path(__file__).parent))
from measure import OUT, compact, random_code, share

FIRST, SPIKE, LOUD = "7817c99", "3096cd1", "21c5092"  # the last versions that had the mistake
Read = Callable[[np.ndarray], list[tuple[int, ...]]]


def now(samples: np.ndarray) -> list[tuple[int, ...]]:
    return [f.bits for f in native.decode(samples, VOTE)]


def version(commit: str, folder: Path) -> Read:
    """The voting decoder as it was in this commit."""
    packed = subprocess.run(["git", "archive", commit, "src/ook433"], cwd=OUT.parent, capture_output=True)
    if packed.returncode:
        sys.exit(f"{packed.stderr.decode().strip()}\ncommit {commit}: this needs a clone with the whole history")
    name = f"ook433_{commit}"
    with tarfile.open(fileobj=io.BytesIO(packed.stdout)) as archive:
        archive.extractall(folder / commit, filter="data")
    (folder / commit / "src" / "ook433").rename(folder / name)
    sys.path.insert(0, str(folder))
    old = importlib.import_module(f"{name}.native")
    return lambda samples: [f.bits for f in old.decode(samples, old.VOTE)]


def decoded(old: Read, rng: np.random.Generator, n: int, snr: float, frames: int = 4, clock: float = 1.0) -> dict:
    """Share of the presses that the old and the present decoder read, the same samples for both."""
    right = [0, 0]
    for _ in range(n):
        bits = random_code(rng)
        samples = press(bits, snr, rng, frames, clock)
        for i, read in enumerate((old, now)):
            right[i] += bits in read(samples)
    return {"before": share(right[0], n), "now": share(right[1], n)}


def one_frame(old: Read, rng: np.random.Generator, n: int = 1000) -> dict:
    """A strong signal, but only one frame after the silence."""
    table = {f"{snr} dB": decoded(old, rng, n, snr, frames=1) for snr in range(14, 25, 2)}
    return {"commit": FIRST, "presses_per_point": n, "table": table}


def long_pulses(old: Read, rng: np.random.Generator, n: int = 1000) -> dict:
    """A weak signal from a remote with normal and with long pulses. In a longer pause there is more noise."""
    table = {str(clock): decoded(old, rng, n, 8, clock=clock) for clock in (1.0, 3.0)}
    return {"commit": SPIKE, "snr_db": 8, "presses_per_point": n, "length_of_a_pulse": table}


def second_remote(old: Read, rng: np.random.Generator, n: int = 300) -> dict:
    """Four frames of one remote, a pause, four frames of another one. How many of the second presses are decoded?"""
    table = {}
    for pause_ms in (0, 0.5, 1, 2, 5):
        heard = [0, 0]
        for _ in range(n):
            a, b = random_code(rng), random_code(rng)
            wa, wb = (transmit(Remote(c, 4), rng) for c in (a, b))
            samples = receive([(wa, 0.0, 0), (wb, 0.0, wa.size + int(pause_ms * FS / 1000))], Channel(20), rng)
            for i, read in enumerate((old, now)):
                heard[i] += b in read(samples)
        table[f"{pause_ms} ms"] = {"before": heard[0], "now": heard[1]}
    return {"commit": FIRST, "snr_db": 20, "presses_per_point": n, "decoded_after_a_pause_of": table}


def louder_remote(old: Read, rng: np.random.Generator, n: int = 600, level_db: float = 12) -> dict:
    """The second remote is stronger and begins during the press of the first one. Codes that nobody sent.

    The repair has a disadvantage, it loses some weak presses of a remote that is alone. They are counted too.
    """
    weak = {"6 dB": decoded(old, rng, 3000, 6), "8 dB, pulses half as long": decoded(old, rng, 3000, 8, clock=0.5)}
    wrong = {"before": [], "now": []}
    for seed in range(19, 25):
        rng, count = np.random.default_rng(seed), [0, 0]
        for _ in range(n):
            a, b = random_code(rng), random_code(rng)
            wa, wb = (transmit(Remote(c, 4, rng.uniform(0.8, 1.2)), rng) for c in (a, b))
            samples = receive([(wa, 0.0, 0), (wb, level_db, int(rng.integers(wa.size)))], Channel(20), rng)
            for i, read in enumerate((old, now)):
                count[i] += sum(f not in (a, b) for f in read(samples))
        for name, c in zip(wrong, count, strict=True):
            wrong[name].append(c)
    return {
        "commit": LOUD,
        "snr_db": 20,
        "second_remote_louder_by_db": level_db,
        "presses_per_run": n,
        "wrong_codes_in_six_runs": wrong,
        "one_weak_remote_3000_presses": weak,
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        first, spike, loud = (version(commit, Path(tmp)) for commit in (FIRST, SPIKE, LOUD))
        result = {
            "one frame after silence": one_frame(first, np.random.default_rng([433, 100])),
            "noise in the long pause": long_pulses(spike, np.random.default_rng([433, 102])),
            "second remote right after the first": second_remote(first, np.random.default_rng([433, 101])),
            "louder remote": louder_remote(loud, np.random.default_rng([433, 103])),
        }
    print(compact(result), end="")
    OUT.write_text(compact(json.loads(OUT.read_text()) | {"before": result}))
