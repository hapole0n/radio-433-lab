"""Compiles the decoder for an ATmega328P, runs it in simavr on simulated presses and compares it with Python."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from ook433 import TWICE, VOTE, WIDTHS, decode, ev1527
from ook433.native import C_DIR
from ook433.signal import FS, press

sys.path.insert(0, str(Path(__file__).parent))
from measure import compact  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLOCK = 16_000_000
FLAGS = ["-mmcu=atmega328p", f"-DF_CPU={CLOCK}UL", "-O2", "-fno-common", "-std=gnu99", "-Wall", "-Wextra", f"-I{C_DIR}"]


def size_of_decoder(folder: Path) -> dict[str, int]:
    """Flash of the decoder alone and memory of its state."""
    (folder / "size.c").write_text('#include "ook433.h"\nook_t d;\n')
    for name, source in (("dec", C_DIR / "ook433.c"), ("size", folder / "size.c")):
        subprocess.run(["avr-gcc", *FLAGS, "-c", str(source), "-o", str(folder / f"{name}.o")], check=True)
    out = [subprocess.run(["avr-size", str(folder / f"{n}.o")], check=True, capture_output=True, text=True).stdout
           for n in ("dec", "size")]
    dec, state = ([int(v) for v in o.splitlines()[1].split()[:3]] for o in out)
    return {"flash_bytes": dec[0] + dec[1], "ram_bytes": dec[1] + dec[2] + state[1] + state[2]}


def run(samples: np.ndarray, mode: int, folder: Path) -> tuple[list[tuple], int, int, int]:
    """Presses found on the microcontroller, mean and largest number of cycles for a sample, largest delay in cycles."""
    numbers = ",".join(map(str, samples))
    settings = {"N_SAMPLES": f"{samples.size}u", "MODE": mode, "PERIOD": CLOCK // FS}
    (folder / "samples.h").write_text("".join(f"#define {k} {v}\n" for k, v in settings.items())
                                      + f"static const uint16_t samples[] PROGMEM = {{{numbers}}};\n")
    elf = folder / "bench.elf"
    subprocess.run(["avr-gcc", *FLAGS, f"-I{folder}", str(ROOT / "firmware/bench.c"), str(C_DIR / "ook433.c"),
                    "-o", str(elf)], check=True)
    r = subprocess.run(["simavr", "-m", "atmega328p", "-f", str(CLOCK), str(elf)],
                       capture_output=True, text=True, timeout=120)
    text = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)
    found = [(int(a), int(f), int(t) / 256, tuple(map(int, bits)))
             for a, f, t, bits in re.findall(r"press (\d+) (\d+) (\d+) ([01]{24})", text)]
    mean, most, late = map(int, re.search(r"cycles (\d+) (\d+) (\d+)", text).groups())
    return found, mean, most, late


def main(presses: int) -> dict:
    rng = np.random.default_rng(328)
    result: dict = {"cpu": "ATmega328P, 16 MHz, simulated by simavr", "cycles_per_sample_period": CLOCK // FS}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        result |= size_of_decoder(folder)
        equal = presses_found = 0
        for name, mode in (("widths", WIDTHS), ("twice", TWICE), ("vote", VOTE)):
            means, worst, latest = [], 0, 0
            for _ in range(presses):
                bits = ev1527(int(rng.integers(1 << 20)), 1 << int(rng.integers(4)))
                x = press(bits, rng.uniform(7, 16), rng, 4)
                found, mean, most, late = run(x, mode, folder)
                equal += found == [(f.at, f.frames, f.unit, f.bits) for f in decode(x, mode)]
                presses_found += len(found)
                means.append(mean)
                worst, latest = max(worst, most), max(latest, late)
            result[name] = {"mean_cycles": round(float(np.mean(means))), "most_cycles": worst,
                            "load_percent": round(100 * float(np.mean(means)) * FS / CLOCK, 1),
                            "most_us": round(worst / CLOCK * 1e6, 1),
                            "buffer_samples": -(-latest // (CLOCK // FS))}
        result |= {"signals": 3 * presses, "same_answer_as_python": equal, "presses_found": presses_found}
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--presses", type=int, default=4, help="signals for each of the three ways to decode")
    p.add_argument("--save", type=Path, help="write the result into this results.json under the name avr")
    args = p.parse_args()
    r = main(args.presses)
    print(json.dumps(r, indent=2))
    if args.save:
        everything = json.loads(args.save.read_text()) if args.save.exists() else {}
        args.save.write_text(compact(everything | {"avr": r}))
    if r["same_answer_as_python"] != r["signals"]:
        sys.exit("the microcontroller and Python do not agree")
    if any(r[m]["load_percent"] > 90 for m in ("widths", "twice", "vote")):
        sys.exit("the decoder is too slow for 20,000 samples per second")
