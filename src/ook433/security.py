"""Why a fixed code is weak and what helps, shown on simulated signals only.

Three pairs of a remote and a receiver:
fixed      24 bits, always the same: number and key
rolling    number, key, counter and a check value (HMAC-SHA256 cut to 32 bits), only a newer counter is accepted
challenge  the receiver asks with a random number and accepts one answer within a quarter of a second after it

The rolling frame is made up for this lesson, it is not the format of any product.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field

from .codes import bits_to_int, ev1527, int_to_bits

TAG_BITS = 32
ROLLING_BITS = 20 + 4 + 32 + TAG_BITS  # number, key, counter, check value
CHALLENGE_BITS = 64
ANSWER_BITS = 20 + 4 + TAG_BITS


def _tag(key: bytes, *fields: tuple[int, int]) -> int:
    """Check value over (value, number of bits) fields."""
    text = b"".join(value.to_bytes((bits + 7) // 8, "big") for value, bits in fields)
    return int.from_bytes(hmac.new(key, text, hashlib.sha256).digest()[: TAG_BITS // 8], "big")


@dataclass
class FixedRemote:
    number: int

    def press(self, button: int) -> tuple[int, ...]:
        return ev1527(self.number, button)


@dataclass
class FixedReceiver:
    """Knows the numbers of its remotes. It cannot tell a press from a recording of a press."""

    known: set[int]

    def accept(self, bits: tuple[int, ...]) -> int | None:
        return bits_to_int(bits[20:]) if len(bits) == 24 and bits_to_int(bits[:20]) in self.known else None


@dataclass
class RollingRemote:
    number: int
    key: bytes
    counter: int = 0

    def press(self, button: int) -> tuple[int, ...]:
        self.counter += 1
        tag = _tag(self.key, (self.number, 20), (button, 4), (self.counter, 32))
        return (
            *int_to_bits(self.number, 20),
            *int_to_bits(button, 4),
            *int_to_bits(self.counter, 32),
            *int_to_bits(tag, TAG_BITS),
        )


@dataclass
class RollingReceiver:
    """Accepts a frame only if its check value is right and its counter is newer than the last one, but not too far."""

    keys: dict[int, bytes]
    window: int = 1000
    last: dict[int, int] = field(default_factory=dict)
    why: str = ""

    def accept(self, bits: tuple[int, ...]) -> int | None:
        if len(bits) != ROLLING_BITS:
            self.why = "wrong length"
            return None
        number, button = bits_to_int(bits[:20]), bits_to_int(bits[20:24])
        counter, tag = bits_to_int(bits[24:56]), bits_to_int(bits[56:])
        key = self.keys.get(number)
        if key is None:
            self.why = "unknown remote"
            return None
        if not hmac.compare_digest(
            _tag(key, (number, 20), (button, 4), (counter, 32)).to_bytes(4, "big"), tag.to_bytes(4, "big")
        ):
            self.why = "wrong check value"
            return None
        last = self.last.get(number, 0)
        if counter <= last:
            self.why = f"old counter {counter}, the last one was {last}"
            return None
        if counter > last + self.window:
            self.why = "counter too far ahead"
            return None
        self.last[number], self.why = counter, "accepted"
        return button


@dataclass
class ChallengeRemote:
    number: int
    key: bytes

    def answer(self, button: int, question: int) -> tuple[int, ...]:
        tag = _tag(self.key, (self.number, 20), (button, 4), (question, CHALLENGE_BITS))
        return (*int_to_bits(self.number, 20), *int_to_bits(button, 4), *int_to_bits(tag, TAG_BITS))


@dataclass
class ChallengeReceiver:
    """Asks first. One question allows one answer, at most `limit` seconds after the end of the question."""

    keys: dict[int, bytes]
    limit: float = 0.25
    random: Callable[[], int] = lambda: secrets.randbits(CHALLENGE_BITS)
    question: int | None = None
    asked: float = 0.0

    def ask(self, now: float) -> int:
        """A new question. `now` is the time at which it ends, in seconds."""
        self.question, self.asked = self.random(), now
        return self.question

    def accept(self, bits: tuple[int, ...], now: float) -> int | None:
        """The button, if this is the answer to the last question. `now` is the time at which it was decoded."""
        question, self.question = self.question, None
        if question is None or len(bits) != ANSWER_BITS or not 0 <= now - self.asked <= self.limit:
            return None
        number, button, tag = bits_to_int(bits[:20]), bits_to_int(bits[20:24]), bits_to_int(bits[24:])
        key = self.keys.get(number)
        if key is None:
            return None
        right = _tag(key, (number, 20), (button, 4), (question, CHALLENGE_BITS))
        return button if hmac.compare_digest(right.to_bytes(4, "big"), tag.to_bytes(4, "big")) else None


def airtime_ms(nbits: int, frames: int = 1, unit_us: float = 350.0) -> float:
    """How long a press takes on the air: 32 T for the start and 4 T for every bit."""
    return (32 + 4 * nbits) * unit_us / 1000 * frames
