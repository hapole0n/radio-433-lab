"""What the bits of a frame mean: EV1527 (20 bits of number, 4 bits of button) and PT2262 (12 symbols with three states).

Both chips send the same pulses. A frame begins with a pulse of one unit T and a pause of 31 T. A zero is a pulse of
1 T and a pause of 3 T, a one is a pulse of 3 T and a pause of 1 T. PT2262 puts two such bits into one symbol.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

SYNC_HIGH, SYNC_LOW, BIT_UNITS = 1, 31, 4
FRAME_UNITS = SYNC_HIGH + SYNC_LOW + 24 * BIT_UNITS
_SYMBOL = {"0": (0, 0), "1": (1, 1), "F": (0, 1)}
_PAIR = {v: k for k, v in _SYMBOL.items()}


def int_to_bits(value: int, n: int) -> tuple[int, ...]:
    """The most significant bit first."""
    if not 0 <= value < 1 << n:
        raise ValueError(f"{value} does not fit into {n} bits")
    return tuple(value >> i & 1 for i in range(n - 1, -1, -1))


def bits_to_int(bits: Sequence[int]) -> int:
    value = 0
    for b in bits:
        value = value << 1 | b
    return value


@dataclass(frozen=True)
class Press:
    """One button of one remote. `buttons` has one bit for each of the four keys."""

    number: int
    buttons: int

    @classmethod
    def from_bits(cls, bits: Sequence[int]) -> Press:
        if len(bits) != 24:
            raise ValueError("an EV1527 frame has 24 bits")
        return cls(bits_to_int(bits[:20]), bits_to_int(bits[20:]))


def ev1527(number: int, buttons: int) -> tuple[int, ...]:
    """24 bits: the number burnt into the chip and the four keys."""
    return int_to_bits(number, 20) + int_to_bits(buttons, 4)


def pt2262(symbols: str) -> tuple[int, ...]:
    """24 bits of a PT2262 word such as '0F1F00FF0101': pins to ground, to the supply, or floating."""
    if len(symbols) != 12 or set(symbols) - set(_SYMBOL):
        raise ValueError("a PT2262 word has 12 symbols: 0, 1 or F")
    return tuple(b for s in symbols for b in _SYMBOL[s])


def pt2262_symbols(bits: Sequence[int]) -> str | None:
    """The way back. None if a pair is (1, 0), which a PT2262 never sends."""
    pairs = list(zip(bits[::2], bits[1::2], strict=True))
    return "".join(_PAIR[p] for p in pairs) if all(p in _PAIR for p in pairs) else None


def pulses(bits: Sequence[int], frames: int = 4) -> list[tuple[int, int]]:
    """Pulse and pause lengths in units of T for one press of a button."""
    one = [(SYNC_HIGH, SYNC_LOW)] + [(3, 1) if b else (1, 3) for b in bits]
    return one * frames
