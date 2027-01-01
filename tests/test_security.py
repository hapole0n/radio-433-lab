import math

import numpy as np
import pytest

from ook433.codes import bits_to_int, int_to_bits
from ook433.lesson import QUESTIONS, ask_all, hear
from ook433.security import (
    ANSWER_BITS,
    CHALLENGE_BITS,
    ROLLING_BITS,
    ChallengeReceiver,
    ChallengeRemote,
    FixedReceiver,
    FixedRemote,
    RollingReceiver,
    RollingRemote,
    airtime_ms,
)
from ook433.signal import press

NUMBER, KEY = 0x5A3C1, b"\x0b" * 16


def rolling():
    return RollingRemote(NUMBER, KEY), RollingReceiver({NUMBER: KEY})


def test_check_value_against_openssl():
    # printf '05a3c1080000002a' | xxd -r -p | openssl dgst -sha256 -mac HMAC -macopt hexkey:0b0b...0b (16 bytes)
    bits = RollingRemote(NUMBER, KEY, counter=41).press(8)
    assert len(bits) == ROLLING_BITS == 88
    assert bits_to_int(bits[:24]) == 0x5A3C18 and bits_to_int(bits[24:56]) == 42
    assert f"{bits_to_int(bits[56:]):08x}" == "d6e15c0e"


def test_fixed_code_is_the_same_every_time():
    remote, receiver = FixedRemote(NUMBER), FixedReceiver({NUMBER})
    assert remote.press(4) == remote.press(4)
    assert [receiver.accept(remote.press(4)) for _ in range(3)] == [4, 4, 4]
    assert receiver.accept(FixedRemote(NUMBER + 1).press(4)) is None


def test_rolling_code_is_accepted_once():
    remote, receiver = rolling()
    first, second = remote.press(1), remote.press(2)
    assert first != second
    assert receiver.accept(first) == 1
    assert receiver.accept(first) is None and "old counter" in receiver.why
    assert receiver.accept(second) == 2
    assert receiver.accept(first) is None


def test_presses_out_of_range_do_not_lock_the_owner_out():
    remote, receiver = rolling()
    receiver.accept(remote.press(1))
    for _ in range(999):
        remote.press(1)
    assert receiver.accept(remote.press(1)) == 1
    remote.counter += 1000
    assert receiver.accept(remote.press(1)) is None and "too far" in receiver.why


def test_every_changed_bit_is_noticed():
    remote, _ = rolling()
    bits = remote.press(1)
    for i in range(len(bits)):
        receiver = RollingReceiver({NUMBER: KEY})
        assert receiver.accept((*bits[:i], 1 - bits[i], *bits[i + 1 :])) is None
        assert receiver.accept(bits) == 1  # and the wrong frame did no harm


def test_another_key_and_an_unknown_remote():
    receiver = RollingReceiver({NUMBER: KEY})
    assert receiver.accept(RollingRemote(NUMBER, b"other").press(1)) is None and receiver.why == "wrong check value"
    assert receiver.accept(RollingRemote(1, KEY).press(1)) is None and receiver.why == "unknown remote"
    assert receiver.accept((1,) * 24) is None and receiver.why == "wrong length"


def test_challenge_allows_one_answer_in_time():
    remote, receiver = ChallengeRemote(NUMBER, KEY), ChallengeReceiver({NUMBER: KEY})
    answer = remote.answer(8, receiver.ask(now=10.0))
    assert len(answer) == ANSWER_BITS
    assert receiver.accept(answer, now=10.2) == 8
    assert receiver.accept(answer, now=10.2) is None
    late = remote.answer(8, receiver.ask(now=20.0))
    assert receiver.accept(late, now=20.3) is None
    receiver.ask(now=30.0)
    assert receiver.accept(answer, now=30.1) is None
    assert receiver.accept(remote.answer(8, 0), now=30.1) is None


def test_the_limit_fits_the_decoder_only_from_the_end_of_the_question():
    answer = ChallengeRemote(NUMBER, KEY).answer(8, 1)
    bits, late = hear(press(answer, 14, np.random.default_rng(7)), ANSWER_BITS)
    assert bits == answer
    assert late == pytest.approx(2 * airtime_ms(ANSWER_BITS) / 1000, abs=0.002)  # the vote waits for two frames
    assert late < ChallengeReceiver({}).limit < airtime_ms(CHALLENGE_BITS) / 1000 + late
    assert hear(np.zeros(3000, np.uint16), ANSWER_BITS) == ((), math.inf)


def test_random_check_values_are_refused():
    rng = np.random.default_rng(5)
    receiver = RollingReceiver({NUMBER: KEY})
    head = int_to_bits(NUMBER, 20) + int_to_bits(1, 4) + int_to_bits(1, 32)
    assert all(receiver.accept(head + int_to_bits(int(t), 32)) is None for t in rng.integers(0, 1 << 32, 20_000))


def test_the_lesson_over_the_simulated_radio():
    n = 25
    count = ask_all(n, 16, np.random.default_rng(6))
    assert [count["fixed"][q] for q in QUESTIONS[:4]] == [n] * 4
    assert 0 < count["fixed"]["one bit changed"] < n / 2  # a changed key bit is another button
    assert [count["rolling"][q] for q in QUESTIONS] == [n, 0, n, 0, 0]
    assert [count["challenge"][q] for q in QUESTIONS] == [n, 0, 0, 0, 0]


@pytest.mark.parametrize("nbits, ms", [(24, 44.8), (ROLLING_BITS, 134.4)])
def test_time_on_the_air(nbits, ms):
    assert airtime_ms(nbits) == pytest.approx(ms)
