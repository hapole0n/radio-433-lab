"""The decoder in Python. It follows c/ook433.c step by step, so both give the same answer for the same samples.

WIDTHS measures every pulse, throws the frame away if one of them is wrong and believes the first good frame. Small
programs for such receivers often work like that. TWICE does the same and waits for two equal frames. VOTE takes only
the unit T from the long pause, adds up the signal inside every bit and lets all frames of a press vote.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

WIDTHS, TWICE, VOTE = 0, 1, 2
T_MIN, T_MAX = 3, 24  # samples, 150 to 1200 us
GOOD, SURE, ENOUGH = 34, 24, 8  # see c/ook433.c


@dataclass(frozen=True)
class Found:
    """One decoded press."""

    bits: tuple[int, ...]
    frames: int  # how many frames it took
    unit: float  # T in samples
    at: int  # number of the sample at which the decoder was sure


class Decoder:
    def __init__(self, mode: int = VOTE, nbits: int = 24):
        if mode not in (WIDTHS, TWICE, VOTE) or not 1 <= nbits <= 96:
            raise ValueError("a mode is WIDTHS, TWICE or VOTE, and a frame has 1 to 96 bits")
        self.mode, self.nbits = mode, nbits
        self.last = [0, 0, 0, 0]
        self.li = self.level = self.hi = self.lo = 0
        self.run = self.high = self.pulse = self.pause = self.now = 0
        self.busy = self.fly = self.gap = self.sent = False
        self.t = self.pos = self.cell = self.checks = self.dark = 0
        self.head = self.mid = self.tail = 0
        self.frame, self.vote = [0] * nbits, [0] * nbits
        self.frames = self.proof = self.quiet = self.fresh = 0
        self.bits: tuple[int, ...] | None = None

    def push(self, x: int) -> Found | None:
        """Takes one sample of the envelope, 0 to 1023."""
        self.now += 1
        self.quiet, self.fresh = max(0, self.quiet - 1), max(0, self.fresh - 1)
        self.last[self.li] = min(x, 1023)
        self.li = (self.li + 1) & 3
        v = sum(self.last) * 256
        self.hi += (v - self.hi) >> (2 if v > self.hi else 10)
        self.lo += (v - self.lo) >> (2 if v < self.lo else 10)
        mid, hyst = (self.hi + self.lo) >> 1, (self.hi - self.lo) >> 4
        found, rise = None, False
        self.run = min(self.run + 1, 60000)
        if self.level and v < mid - hyst:
            self.level, self.high, self.run = 0, self.run, 0
        elif not self.level and v > mid + hyst:
            h, low = self.high, self.run
            self.level, self.run, rise = 1, 0, True
            found = self._pulse(h, low)
        if self.mode == VOTE:
            return (self._clock_step(v - mid, rise) or found) if self.busy else found
        if self.busy and not self.level and self.cell == self.nbits - 1 and self.run * 512 > 3 * self.t:
            found = self._widths_pair(self.high, self.run, True)
        return found

    def _pulse(self, h: int, low: int) -> Found | None:
        """A pulse begins. Before it came a pulse of h samples and a pause of low samples."""
        found, t = None, self._pause_ends(h, low)
        if self.mode != VOTE:
            if t:
                self.t = t
                self._start_frame(False)
            elif self.busy:
                found = self._widths_pair(h, low, False)
        elif t:
            waiting, just_flew = self.busy and self.gap, self.busy and self.fly and not self.cell
            if not waiting or abs(32 * self.t - self.pos) < 2 * self.t:
                if self.busy and not waiting and not just_flew:
                    found = self._end_press()
                self.t, self.pos = t, 0
                self._start_frame(False)
        return found

    def _pause_ends(self, h: int, low: int) -> int:
        if h < 1000 and h * 8 <= self.pause and h * 8 <= low and self.pause < 1000:  # the pulse was a spike of noise
            self.pause += h + low
            if t := self._sync_unit(self.pulse, self.pause):
                return t
        self.pulse, self.pause = h, low
        return self._sync_unit(h, low)

    @staticmethod
    def _sync_unit(h: int, low: int) -> int:
        t = low * 256 // 31
        return t if 31 * T_MIN <= low <= 31 * T_MAX and h * 1280 >= t * 2 else 0

    def _start_frame(self, fly: bool) -> None:
        self.busy, self.fly, self.gap = True, fly, False
        self.cell = self.checks = self.dark = self.head = self.mid = self.tail = 0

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
        equal = self.fresh > 0 and self.vote == self.frame
        self.vote, self.fresh = list(self.frame), self._two_frames()
        if self.mode == TWICE and not equal:
            return None
        return self._emit(tuple(self.frame), 2 if self.mode == TWICE else 1)

    def _clock_step(self, above: int, rise: bool) -> Found | None:
        t = self.t
        if self.gap:
            self.pos += 256
            if self.pos >= 32 * t:
                self.pos -= 32 * t
                self._start_frame(True)
            return None
        if rise and (self.pos or self.cell):
            if self.pos * 4 < 3 * t:
                self.pos -= self.pos >> 1
            elif (4 * t - self.pos) * 4 < 3 * t:
                self.pos += (4 * t - self.pos) >> 1
        if self.pos < t:
            self.head += above >> 8
        elif self.pos < 3 * t:
            self.mid += above >> 8
        else:
            self.tail += above >> 8
        self.pos += 256
        if self.pos < 4 * t:
            return None
        self.pos -= 4 * t
        self.dark = 0 if self.head > 0 else self.dark + 1
        if self.dark == 4:  # every bit begins with a pulse: this is silence and not a frame
            self.busy = False
            return self._end_press()
        self.frame[self.cell] = self.mid
        self.cell += 1
        self.checks += (self.head > 0) + (self.tail < 0)
        self.head = self.mid = self.tail = 0
        return self._end_frame() if self.cell == self.nbits else None

    def _end_frame(self) -> Found | None:
        score = self.checks * 24 // self.nbits
        self.gap = True
        if score < GOOD:
            self.busy = False
            return self._end_press()
        mean = sum(abs(v) for v in self.frame) // self.nbits
        if any(abs(v) > 2 * mean for v in self.frame):  # another remote has begun to send, the frame is a mixture
            return None
        # a frame has at most one vote for every bit, and less than one for a weak bit
        self.vote = [a + max(-mean, min(mean, v)) for a, v in zip(self.vote, self.frame, strict=True)]
        if self.quiet:  # nearly the code that was said a moment ago: the button is still pressed
            other = sum((v > 0) != b for v, b in zip(self.frame, self.bits or (), strict=True))
            if other <= self.nbits // 8:
                self.quiet = self._two_frames()
        self.frames += 1
        self.proof += score - GOOD
        if self.frames == 16:
            return self._end_press()
        return self._speak() if self.proof >= SURE else None

    def _end_press(self) -> Found | None:
        found = self._speak() if self.frames and not self.sent and self.proof >= ENOUGH else None
        self._clear_vote()
        self.sent = False
        return found

    def _clear_vote(self) -> None:
        self.frames = self.proof = 0
        self.vote = [0] * self.nbits

    def _speak(self) -> Found | None:
        size = [abs(v) for v in self.vote]
        if (min(size) >> 4) * 4 < sum(a >> 4 for a in size) // self.nbits:
            return None
        self.sent = True
        bits, n = tuple(int(v > 0) for v in self.vote), self.frames
        self._clear_vote()
        return self._emit(bits, n)

    def _emit(self, bits: tuple[int, ...], frames: int) -> Found | None:
        same = self.quiet > 0 and self.bits == bits
        self.quiet = self._two_frames()
        if same:
            return None
        self.bits = bits
        return Found(bits, frames, self.t / 256, self.now)

    def _two_frames(self) -> int:
        return self.t * (32 + 4 * self.nbits) >> 7


def decode(samples: Iterable[int], mode: int = VOTE, nbits: int = 24) -> list[Found]:
    """All presses in a row of samples."""
    d = Decoder(mode, nbits)
    return [f for x in samples if (f := d.push(int(x)))]
