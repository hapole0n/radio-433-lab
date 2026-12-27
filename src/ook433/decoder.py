"""The decoder in Python. It follows c/ook433.c line by line, so both give the same answer for the same samples.

WIDTHS is what small programs for such receivers usually do: measure every pulse, throw the frame away if one of them is
wrong, believe the first good frame. VOTE uses only the first pulse and the long pause to find T, then it adds up the
signal inside every bit and lets all frames of a press vote.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

WIDTHS, VOTE = 0, 1


@dataclass(frozen=True)
class Found:
    """One decoded press."""

    bits: tuple[int, ...]
    frames: int
    unit: float  # T in samples
    at: int  # number of the sample at which the decoder was sure


class Decoder:
    def __init__(self, mode: int = VOTE, nbits: int = 24, t_fixed: int = 0):
        self.mode, self.nbits, self.t_fixed = mode, nbits, t_fixed
        self.last = [0, 0, 0, 0]
        self.li = self.level = 0
        self.hi = self.lo = 0
        self.run = self.high = self.now = 0
        self.busy = self.fly = self.gap = False
        self.t = self.pos = self.cell = self.checks = 0
        self.head = self.mid = self.tail = 0
        self.frame = [0] * nbits
        self.vote = [0] * nbits
        self.frames = self.proof = 0
        self.sent = False
        self.quiet = 0
        self.bits: tuple[int, ...] | None = None
        self.trace: list[tuple[int, int, int]] | None = None  # (cell, vote, sample), only for pictures

    def _two_frames(self) -> int:
        return self.t * (32 + 4 * self.nbits)

    def _emit(self, bits: tuple[int, ...], frames: int) -> Found | None:
        same = self.bits == bits and self.now < self.quiet
        self.quiet = self.now + 2 * (self._two_frames() >> 8)
        if same:
            return None
        self.bits = bits
        return Found(bits, frames, self.t / 256, self.now)

    def _speak(self) -> Found | None:
        self.sent = True
        return self._emit(tuple(int(v > 0) for v in self.vote), self.frames)

    def _end_press(self) -> Found | None:
        found = self._speak() if self.frames and not self.sent and self.proof >= 8 else None
        self.frames = self.proof = 0
        self.sent = False
        self.vote = [0] * self.nbits
        return found

    def _start_frame(self, fly: bool) -> None:
        self.busy, self.fly, self.gap = True, fly, False
        self.cell = self.checks = self.head = self.mid = self.tail = 0

    def _sync_unit(self, h: int, low: int) -> int:
        t = (h + low) * 8
        if h < 2 or h > 40 or low < 16 * h:
            return 0
        if self.t_fixed:
            f = self.t_fixed * 256
            if t * 4 < f * 3 or t * 4 > f * 5:
                return 0
            t = f
        if t < 3 * 256 or t > 24 * 256 or h * 256 * 5 < t * 2 or h * 256 * 5 > t * 12:
            return 0
        return t

    def _widths_pair(self, h: int, low: int, still_low: bool) -> Found | None:
        c, t = (h + low) * 256, self.t
        if (h * 256 > 4 * t) if still_low else (c * 4 < 11 * t or c * 4 > 21 * t):
            self.busy = False
            return None
        self.frame[self.cell] = int(h * 256 > 2 * t if still_low else h > low)
        self.cell += 1
        if self.cell < self.nbits:
            return None
        self.busy = False
        return self._emit(tuple(self.frame), 1)

    def _end_frame(self) -> Found | None:
        score = self.checks * 24 // self.nbits
        self.gap = True
        if score < 34:
            self.busy = False
            return self._end_press()
        self.vote = [a + b for a, b in zip(self.vote, self.frame, strict=True)]
        self.frames = min(self.frames + 1, 255)
        if self.proof < 1000:
            self.proof += score - 34
        if self.sent:
            self.quiet = self.now + ((2 * self._two_frames()) >> 8)
            return None
        return self._speak() if self.proof >= 24 else None

    def push(self, x: int) -> Found | None:
        """Takes one sample of the envelope, 0 to 1023."""
        self.now += 1
        self.last[self.li] = x
        self.li = (self.li + 1) & 3
        v256 = sum(self.last) * 256
        self.hi += (v256 - self.hi) >> (2 if v256 > self.hi else 10)
        self.lo += (v256 - self.lo) >> (2 if v256 < self.lo else 10)
        mid, hyst = (self.hi + self.lo) >> 1, (self.hi - self.lo) >> 4
        found, rise = None, False
        if self.run < 60000:
            self.run += 1
        if self.level and v256 < mid - hyst:
            self.level, self.high, self.run = 0, self.run, 0
        elif not self.level and v256 > mid + hyst:
            h, low = self.high, self.run
            t_new = self._sync_unit(h, low)
            self.level, self.run, rise = 1, 0, True
            if t_new:
                follows = self.busy and self.gap and abs(32 * self.t - self.pos) < 2 * self.t
                if self.mode == VOTE and self.busy and not follows and not (self.fly and self.cell == 0):
                    found = self._end_press()
                self.t, self.pos = t_new, 0
                self._start_frame(False)
            elif self.mode == WIDTHS and self.busy:
                found = self._widths_pair(h, low, False)
        if self.mode == WIDTHS:
            if self.busy and not self.level and self.cell == self.nbits - 1 and self.run * 512 > 3 * self.t:
                found = self._widths_pair(self.high, self.run, True)
            return found
        return (self._clock(v256 - mid, rise) or found) if self.busy else found

    def _clock(self, above: int, rise: bool) -> Found | None:
        t = self.t
        if rise and not self.gap and (self.pos or self.cell):
            if self.pos * 4 < 3 * t:
                self.pos -= self.pos >> 1
            elif (4 * t - self.pos) * 4 < 3 * t:
                self.pos += (4 * t - self.pos) >> 1
        if not self.gap:
            if self.pos < t:
                self.head += above >> 8
            elif self.pos < 3 * t:
                self.mid += above >> 8
            else:
                self.tail += above >> 8
        self.pos += 256
        if self.gap:
            if self.pos >= 32 * t:
                self.pos -= 32 * t
                self._start_frame(True)
        elif self.pos >= 4 * t:
            self.pos -= 4 * t
            self.frame[self.cell] = self.mid
            self.checks += (self.head > 0) + (self.tail < 0)
            if self.trace is not None:
                self.trace.append((self.cell, self.mid, self.now))
            self.cell += 1
            self.head = self.mid = self.tail = 0
            if self.cell == self.nbits:
                return self._end_frame()
        return None


def decode(samples: Iterable[int], mode: int = VOTE, nbits: int = 24, t_fixed: int = 0) -> list[Found]:
    """All presses in a row of samples."""
    d = Decoder(mode, nbits, t_fixed)
    return [f for x in samples if (f := d.push(int(x)))]
