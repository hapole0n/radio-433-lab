"""Simulated 433 MHz remote control. Nothing in this package was recorded from a real transmitter."""

from .codes import Press, ev1527, pt2262, pt2262_symbols
from .decoder import TWICE, VOTE, WIDTHS, Decoder, Found, decode
from .signal import Channel, Remote, receive, transmit

__version__ = "1.0.0"
__all__ = [
    "TWICE",
    "VOTE",
    "WIDTHS",
    "Channel",
    "Decoder",
    "Found",
    "Press",
    "Remote",
    "decode",
    "ev1527",
    "pt2262",
    "pt2262_symbols",
    "receive",
    "transmit",
]
