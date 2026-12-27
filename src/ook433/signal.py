"""The radio path, simulated: remote control, air, receiver with a 10 bit converter.

The receiver sees the envelope |carrier + noise|. The signal to noise ratio is the power of the carrier while it is on
against the power of the noise in the band of the samples (20 kHz). The numbers are typical or assumed, not measured.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .codes import pulses

FS = 20_000  # samples per second, one every 50 us
UNIT_US = 350.0  # typical length of the unit T
ADC_MAX = 1023


@dataclass(frozen=True)
class Remote:
    """A transmitter. `clock` 1.0 is the nominal speed, 1.3 means that every pulse is 30% longer."""

    bits: tuple[int, ...]
    frames: int = 4
    clock: float = 1.0
    jitter: float = 0.03  # standard deviation of the length of a single pulse, share of T


@dataclass(frozen=True)
class Channel:
    snr_db: float = 20.0
    gain: float = 1.0  # signal and noise together, as a more or less sensitive receiver
    agc_ms: float = 0.0  # 0: fixed gain, otherwise the gain follows the signal and comes back with this time constant
    lead_ms: float = 30.0
    tail_ms: float = 80.0


def transmit(remote: Remote, rng: np.random.Generator) -> np.ndarray:
    """Carrier off or on, 0 to 1 for every sample. A sample at an edge gets the share of time the carrier was on."""
    units = np.array(pulses(remote.bits, remote.frames), float).ravel()
    units = np.maximum(units + rng.normal(0, remote.jitter, units.size), 0.2)
    edges = np.concatenate([[0.0], np.cumsum(units * UNIT_US * 1e-6 * FS * remote.clock)])
    on = np.arange(units.size) % 2 == 0
    area = np.concatenate([[0.0], np.cumsum(np.diff(edges) * on)])
    n = int(np.ceil(edges[-1])) + 1
    return np.diff(np.interp(np.arange(n + 1) + rng.random() - 0.5, edges, area))


def _automatic_gain(envelope: np.ndarray, tau: float) -> np.ndarray:
    """Divides by a peak detector that jumps up at once and falls with the time constant tau (in samples)."""
    rise = np.arange(envelope.size) / tau
    peak = np.exp(np.maximum.accumulate(np.log(np.maximum(envelope, 1e-9)) + rise) - rise)
    return envelope / peak


def receive(
    waves: Sequence[tuple[np.ndarray, float, int]], channel: Channel, rng: np.random.Generator
) -> np.ndarray:
    """Adds transmitters and noise and returns the samples of the converter.

    waves: (carrier, level in dB against the wanted remote, first sample) for every transmitter. The frequencies of two
    cheap transmitters differ by some kilohertz, so two of them at the same time beat against each other.
    """
    lead, tail = int(channel.lead_ms * FS / 1000), int(channel.tail_ms * FS / 1000)
    n = lead + tail + max((start + w.size for w, _, start in waves), default=0)
    z = (rng.normal(0, 1, n) + 1j * rng.normal(0, 1, n)) * 10 ** (-channel.snr_db / 20) / np.sqrt(2)
    t = np.arange(n) / FS
    for w, level, start in waves:
        beat = np.exp(2j * np.pi * (rng.uniform(-4000, 4000) * t[: w.size] + rng.random()))
        z[lead + start : lead + start + w.size] += 10 ** (level / 20) * w * beat
    envelope = np.abs(z)
    if channel.agc_ms:
        envelope = _automatic_gain(envelope, channel.agc_ms * FS / 1000) * 4
    return np.clip(np.rint(envelope * 200 * channel.gain), 0, ADC_MAX).astype(np.uint16)


def press(
    bits: Sequence[int], snr_db: float, rng: np.random.Generator, frames: int = 4, clock: float = 1.0, agc_ms: float = 0
) -> np.ndarray:
    """Samples of one press of a button, the short way."""
    wave = transmit(Remote(tuple(bits), frames, clock), rng)
    return receive([(wave, 0.0, 0)], Channel(snr_db, agc_ms=agc_ms), rng)
