import pytest

from ook433.codes import FRAME_UNITS, Press, bits_to_int, ev1527, int_to_bits, pt2262, pt2262_symbols, pulses


def test_public_example_of_a_pt2262_word():
    # the example in the README of the library rc-switch: the same word as a number, as bits and as symbols
    bits = pt2262("00000FFF0F0F")
    assert "".join(map(str, bits)) == "000000000001010100010001"
    assert bits_to_int(bits) == 5393
    assert pt2262_symbols(bits) == "00000FFF0F0F"


def test_pair_that_a_pt2262_never_sends():
    assert pt2262_symbols((1, 0) + (0, 0) * 11) is None


def test_ev1527_puts_the_number_first():
    bits = ev1527(0x5A3C1, 0b1000)
    assert "".join(map(str, bits)) == "010110100011110000011000"
    assert Press.from_bits(bits) == Press(0x5A3C1, 0b1000)


def test_every_frame_lasts_128_units():
    for bits in (ev1527(0, 1), ev1527(0xFFFFF, 15), pt2262("F" * 12)):
        one = pulses(bits, 1)
        assert len(one) == 25
        assert sum(h + low for h, low in one) == FRAME_UNITS == 128


@pytest.mark.parametrize(
    "call",
    [
        lambda: int_to_bits(16, 4),
        lambda: ev1527(1 << 20, 1),
        lambda: pt2262("01"),
        lambda: pt2262("0" * 11 + "X"),
        lambda: Press.from_bits((1, 0)),
    ],
)
def test_wrong_input_is_an_error(call):
    with pytest.raises(ValueError):
        call()
