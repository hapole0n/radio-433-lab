"""The same questions to three receivers: what happens to a press, to a copy of it, to a late one, to a changed one.

Everything goes through the simulated radio path: bits become pulses, pulses become noisy samples, the decoder makes
bits again. A copy is the same row of samples a second time, which is better than any real recording.
"""

from __future__ import annotations

import numpy as np

from . import native
from .decoder import VOTE
from .decoder import decode as decode_python
from .security import (
    ANSWER_BITS,
    ROLLING_BITS,
    ChallengeReceiver,
    ChallengeRemote,
    FixedReceiver,
    FixedRemote,
    RollingReceiver,
    RollingRemote,
)
from .signal import press

QUESTIONS = (
    "press",
    "copy at once",
    "missed, played before the next press",
    "missed, played after the next press",
    "one bit changed",
)


def hear(samples: np.ndarray, nbits: int) -> tuple[int, ...]:
    """Bits of the first press in the samples, or nothing."""
    run = native.decode if native.compiler() else decode_python
    found = run(samples, VOTE, nbits)
    return found[0].bits if found else ()


def _change(bits: tuple[int, ...], rng: np.random.Generator) -> tuple[int, ...]:
    i = int(rng.integers(len(bits)))
    return (*bits[:i], 1 - bits[i], *bits[i + 1 :])


def ask_all(trials: int, snr_db: float, rng: np.random.Generator) -> dict[str, dict[str, int]]:
    """How many of the trials every receiver accepted."""
    count = {name: dict.fromkeys(QUESTIONS, 0) for name in ("fixed", "rolling", "challenge")}

    def sent(bits: tuple[int, ...]) -> np.ndarray:
        return press(bits, snr_db, rng)

    for _ in range(trials):
        number, key, button = int(rng.integers(1 << 20)), rng.bytes(16), 1 << int(rng.integers(4))
        for name, remote, receiver, n in (
            ("fixed", FixedRemote(number), FixedReceiver({number}), 24),
            ("rolling", RollingRemote(number, key), RollingReceiver({number: key}), ROLLING_BITS),
        ):
            first = sent(remote.press(button))
            missed = [sent(remote.press(button)) for _ in range(2)]
            answers = [
                receiver.accept(hear(first, n)),
                receiver.accept(hear(first, n)),
                receiver.accept(hear(missed[0], n)),
            ]
            receiver.accept(hear(sent(remote.press(button)), n))
            answers.append(receiver.accept(hear(missed[1], n)))
            answers.append(receiver.accept(hear(sent(_change(remote.press(button), rng)), n)))
            for q, a in zip(QUESTIONS, answers, strict=True):
                count[name][q] += a is not None
        remote, receiver, n = ChallengeRemote(number, key), ChallengeReceiver({number: key}), ANSWER_BITS
        receiver.random = lambda: int.from_bytes(rng.bytes(8), "big")
        first = sent(remote.answer(button, receiver.ask(0.0)))
        answers = [receiver.accept(hear(first, n), 0.2), receiver.accept(hear(first, n), 0.4)]
        missed = [sent(remote.answer(button, receiver.ask(1.0 + i))) for i in range(2)]
        for i, m in enumerate(missed):  # a new press asks a new question, the old answer does not fit
            question = receiver.ask(5.0 + i)
            answers.append(receiver.accept(hear(m, n), 5.1 + i))
        question = receiver.ask(9.0)
        answers.append(receiver.accept(hear(sent(_change(remote.answer(button, question), rng)), n), 9.1))
        for q, a in zip(QUESTIONS, answers, strict=True):
            count["challenge"][q] += a is not None
    return count
