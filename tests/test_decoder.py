import shutil
import subprocess

import numpy as np
import pytest

from ook433 import TWICE, VOTE, WIDTHS, Channel, Remote, decode, ev1527, native, receive, transmit
from ook433.signal import press

MODES = (WIDTHS, TWICE, VOTE)
needs_cc = pytest.mark.skipif(native.compiler() is None, reason="no C compiler")
fast = native.decode if native.compiler() else decode


def random_code(rng):
    return ev1527(int(rng.integers(1 << 20)), 1 << int(rng.integers(4)))


def bits_of(found):
    return [f.bits for f in found]


def row(items, rng, snr=14, gap=0):
    """Several presses one after another, items: (bits, frames)."""
    waves, at = [], 0
    for bits, frames in items:
        wave = transmit(Remote(bits, frames), rng)
        waves.append((wave, 0.0, at))
        at += wave.size + gap
    return receive(waves, Channel(snr), rng)


def random_samples(kind, rng):
    if kind == "press":
        return press(random_code(rng), rng.uniform(3, 20), rng, int(rng.integers(1, 5)), rng.uniform(0.4, 3.5))
    if kind == "automatic gain":
        return press(random_code(rng), rng.uniform(3, 20), rng, agc_ms=rng.uniform(20, 200))
    if kind == "two remotes":
        waves = [
            (transmit(Remote(random_code(rng), 3), rng), rng.uniform(-9, 9), int(rng.integers(5000))) for _ in range(2)
        ]
        return receive(waves, Channel(rng.uniform(6, 20)), rng)
    if kind == "noise":
        return receive([], Channel(rng.uniform(0, 20), tail_ms=300), rng)
    if kind == "any numbers":
        return rng.integers(0, 1024, 5000).astype(np.uint16)
    runs = rng.integers(1, 300, 200)  # "blocks": full level and silence in turns
    return np.repeat(np.arange(runs.size) % 2 * 1023, runs).astype(np.uint16)


@needs_cc
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("kind", ["press", "automatic gain", "two remotes", "noise", "any numbers", "blocks"])
def test_c_and_python_give_the_same_answer(kind, mode):
    rng = np.random.default_rng([mode, len(kind)])
    for _ in range(8):
        x = random_samples(kind, rng)
        assert decode(x, mode) == native.decode(x, mode)


@needs_cc
@pytest.mark.parametrize("nbits", [8, 56, 88, 96])
def test_c_and_python_give_the_same_answer_for_other_lengths(nbits):
    rng = np.random.default_rng(nbits)
    for snr in (8, 12, 20):
        bits = tuple(int(b) for b in rng.integers(0, 2, nbits))
        x = press(bits, snr, rng)
        assert decode(x, VOTE, nbits) == native.decode(x, VOTE, nbits)
    assert bits_of(native.decode(x, VOTE, nbits)) == [bits]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("agc_ms", [0, 100])
def test_strong_signal_is_always_decoded(mode, agc_ms):
    rng = np.random.default_rng(10 + mode)
    for _ in range(40):
        bits = random_code(rng)
        found = fast(press(bits, 20, rng, agc_ms=agc_ms), mode)
        assert bits_of(found) == [bits]
        assert found[0].unit == pytest.approx(7, abs=0.25)  # 350 us at 50 us per sample


@pytest.mark.parametrize("bits", [(0,) * 24, (1,) * 24, (0, 1) * 12, (1, 0) * 12])
@pytest.mark.parametrize("mode", MODES)
def test_extreme_codes(mode, bits):
    assert bits_of(fast(press(bits, 20, np.random.default_rng(3)), mode)) == [bits]


@pytest.mark.parametrize("clock", [0.5, 0.7, 1.4, 2.0, 3.2])
def test_slow_and_fast_oscillators(clock):
    rng = np.random.default_rng(11)
    for _ in range(10):
        bits = random_code(rng)
        assert bits_of(fast(press(bits, 18, rng, clock=clock))) == [bits]


def test_one_frame_is_enough_when_the_signal_is_strong():
    rng = np.random.default_rng(12)
    for mode, expected in ((WIDTHS, 1), (TWICE, 0), (VOTE, 1)):
        assert sum(len(fast(press(random_code(rng), 20, rng, frames=1), mode)) for _ in range(20)) == 20 * expected


@pytest.mark.parametrize("mode", MODES)
def test_long_press_is_one_press(mode):
    rng = np.random.default_rng(13)
    bits = random_code(rng)
    assert bits_of(fast(row([(bits, 40)], rng), mode)) == [bits]


@pytest.mark.parametrize("mode", MODES)
def test_the_same_button_again_after_a_pause_is_a_second_press(mode):
    rng = np.random.default_rng(14)
    bits = random_code(rng)
    assert bits_of(fast(row([(bits, 4), (bits, 4)], rng, gap=5000), mode)) == [bits, bits]


def test_a_spike_in_the_long_pause_does_not_hide_the_frame():
    rng = np.random.default_rng(21)
    for mode in (WIDTHS, VOTE):
        bits = random_code(rng)
        samples = press(bits, 25, rng, frames=1)
        samples[700:703] = 200  # the pause lasts from sample 607 to 824
        assert bits_of(decode(samples, mode)) == [bits]


@needs_cc
def test_c_and_python_agree_on_very_long_pulses_and_pauses():
    rng = np.random.default_rng(22)
    lengths = [9000, 30, 70_000, 5, 8191, 66_000, 217, 7]
    x = np.concatenate([np.full(n, 900 * (i % 2 == 0)) for i, n in enumerate(lengths)] + [press((1, 0) * 12, 20, rng)])
    x = x.astype(np.uint16)
    for mode in MODES:
        assert decode(x, mode) == native.decode(x, mode)
        assert bits_of(native.decode(x, mode)) == [(1, 0) * 12]


def test_silence_inside_a_frame_is_not_a_row_of_zeros():
    rng = np.random.default_rng(23)
    wave = transmit(Remote((0,) * 24, 1), rng)
    wave[(32 + 4 * 12) * 7 :] = 0  # the remote falls silent after 12 bits
    assert decode(receive([(wave, 0.0, 0)], Channel(25), rng)) == []


def test_two_equal_frames_have_to_belong_to_one_press():
    rng = np.random.default_rng(20)
    bits = random_code(rng)
    assert decode(row([(bits, 1), (bits, 1)], rng, snr=20, gap=5000), TWICE) == []
    assert bits_of(decode(row([(bits, 1), (bits, 1)], rng, snr=20), TWICE)) == [bits]


@pytest.mark.parametrize("mode", MODES)
def test_another_button_without_a_pause(mode):
    rng = np.random.default_rng(15)
    for _ in range(20):
        number = int(rng.integers(1 << 20))
        first, second = ev1527(number, 1), ev1527(number, 2)
        assert bits_of(fast(row([(first, 4), (second, 4)], rng, snr=20), mode)) == [first, second]


def test_a_stronger_remote_in_the_middle_of_a_frame_rarely_makes_a_wrong_code():
    rng = np.random.default_rng(19)
    wrong = 0
    for _ in range(200):
        a, b = random_code(rng), random_code(rng)
        wave_a, wave_b = (transmit(Remote(c, 4, rng.uniform(0.8, 1.2)), rng) for c in (a, b))
        x = receive([(wave_a, 0.0, 0), (wave_b, 12.0, int(rng.integers(wave_a.size)))], Channel(20), rng)
        wrong += sum(f not in (a, b) for f in bits_of(fast(x)))
    assert wrong <= 10  # 1 to 2 in 100, it was 7 to 11 in 100 while a loud frame could outvote the others


@needs_cc
@pytest.mark.parametrize("mode", MODES)
def test_noise_alone_is_never_a_press(mode):
    rng = np.random.default_rng(16)
    for agc_ms in (0, 100):
        assert native.decode(receive([], Channel(10, agc_ms=agc_ms, tail_ms=120_000), rng), mode) == []


def test_votes_help_a_weak_signal():
    rng = np.random.default_rng(17)
    right = {m: 0 for m in MODES}
    for _ in range(60):
        bits = random_code(rng)
        x = press(bits, 7, rng)
        for m in MODES:
            right[m] += bits in bits_of(fast(x, m))
    assert right[VOTE] > 45 > right[WIDTHS] > right[TWICE]


def test_a_bit_that_cannot_be_read_is_not_guessed():
    rng = np.random.default_rng(18)
    bits = ev1527(0x5A3C1, 1)
    samples = press(bits, 40, rng, frames=1)
    assert bits_of(decode(samples)) == [bits]
    start = 600 + (32 + 4 * 10) * 7  # bit 10, its second and third quarter decide
    middle = samples.max() // 2
    samples[start + 7 : start + 21] = np.where(np.arange(14) % 2, middle + 9, middle - 9)
    assert decode(samples, VOTE) == []


@needs_cc
def test_the_size_for_a_microcontroller_compiles_without_warnings(tmp_path):
    subprocess.run(
        [
            native.compiler(),
            "-std=c99",
            "-pedantic",
            "-Wall",
            "-Wextra",
            "-Wshadow",
            "-Werror",
            "-c",
            str(native.C_DIR / "ook433.c"),
            "-o",
            str(tmp_path / "x.o"),
        ],
        check=True,
    )


@needs_cc
def test_no_undefined_behaviour_on_random_samples(tmp_path):
    main = """
#include <stdio.h>
#include "ook433.c"
int main(void) {
    static ook_t d; uint32_t s = 1, found = 0, i; int m;
    for (m = 0; m < 3; m++) {
        ook_init(&d, (uint8_t)m, 24);
        for (i = 0; i < 400000; i++) {
            s ^= s << 13; s ^= s >> 17; s ^= s << 5;
            found += ook_push(&d, i / 50000 % 2 ? (s >> 8) % 1024 : (s >> 24 > 128 ? 65535 : 0));
        }
    }
    return printf("%lu\\n", (unsigned long)found) < 0;
}
"""
    (tmp_path / "main.c").write_text(main)
    exe = tmp_path / "main"
    build = subprocess.run(
        [
            native.compiler(),
            "-O1",
            "-fsanitize=undefined,address",
            "-fno-sanitize-recover=all",
            f"-I{native.C_DIR}",
            str(tmp_path / "main.c"),
            "-o",
            str(exe),
        ],
        capture_output=True,
    )
    if build.returncode or not shutil.which(str(exe)):
        pytest.skip("this compiler has no sanitizers")
    assert int(subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout) >= 0


@pytest.mark.parametrize("settings", [(3, 24), (VOTE, 0), (VOTE, 97)])
def test_wrong_settings(settings):
    for call in (decode, native.decode):
        with pytest.raises(ValueError):
            call(np.zeros(4, np.uint16), *settings)
