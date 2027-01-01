import numpy as np
import pytest

from ook433.codes import ev1527, pulses
from ook433.signal import FS, UNIT_US, Channel, Remote, receive, transmit

BITS = ev1527(0x5A3C1, 2)


@pytest.mark.parametrize("snr", [6, 10, 16])
def test_noise_has_the_power_that_was_asked_for(snr):
    x = receive([], Channel(snr, tail_ms=20_000), np.random.default_rng(1)).astype(float) / 200
    assert 10 * np.log10(1 / np.mean(x**2)) == pytest.approx(snr, abs=0.1)


@pytest.mark.parametrize("clock", [0.7, 1.0, 1.6])
def test_carrier_is_on_for_the_sum_of_the_pulses(clock):
    wave = transmit(Remote(BITS, 3, clock, jitter=0), np.random.default_rng(2))
    on = sum(h for h, _ in pulses(BITS, 3)) * UNIT_US * 1e-6 * FS * clock
    assert wave.sum() == pytest.approx(on, abs=0.01)
    assert wave.min() >= -1e-9 and wave.max() <= 1 + 1e-9


def test_envelope_without_noise_is_the_carrier():
    wave = transmit(Remote(BITS, 1), np.random.default_rng(3))
    x = receive([(wave, 0.0, 0)], Channel(80, lead_ms=0, tail_ms=0), np.random.default_rng(4))
    assert np.abs(x / 200 - wave).max() < 0.01


def test_two_equal_carriers_beat_between_zero_and_twice_the_level():
    flat = np.ones(FS)
    x = receive([(flat, 0.0, 0), (flat, 0.0, 0)], Channel(80, lead_ms=0, tail_ms=0), np.random.default_rng(5)) / 200
    assert x.min() < 0.1 and x.max() > 1.9


def test_automatic_gain_turns_the_noise_up_in_silence_only():
    wave = transmit(Remote(BITS, 4), np.random.default_rng(6))
    channel = Channel(20, agc_ms=100, lead_ms=500, tail_ms=0)
    x = receive([(wave, 0.0, 0)], channel, np.random.default_rng(7)).astype(float)
    silence, press = x[: FS // 2], x[FS // 2 :]
    assert silence.mean() > 0.3 * x.max()
    assert np.median(press[wave < 0.01]) < 0.2 * x.max()
