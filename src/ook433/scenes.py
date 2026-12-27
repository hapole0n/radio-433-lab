"""The scenes of the laboratory as a table (scenes.toml) and a small clock that plays them.

A scene starts with a button of the remote, a tap in the app, the sun, or the change of a device. Sunrise and sunset
come from the short formulas of the Astronomical Almanac. They agree with the package astral within a minute.
"""

from __future__ import annotations

import datetime as dt
import heapq
import itertools
import math
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from importlib.resources import files
from zoneinfo import ZoneInfo

from .codes import ev1527

LUBLIN = (51.25, 22.57)
WARSAW_TIME = ZoneInfo("Europe/Warsaw")
J2000 = dt.datetime(2000, 1, 1, 12, tzinfo=dt.UTC)
REMOTES = (0x5A3C1, 0x5A3C2)  # made up. The remote with 8 buttons was programmed as two remotes with 4 buttons


@dataclass(frozen=True)
class Scene:
    name: str
    when: dict
    do: tuple[str, ...]
    after: int = 0  # seconds between the start and the action
    right: dict | None = None  # the condition the task asked for, where the one set in class was wrong


def load() -> tuple[list[str], list[Scene]]:
    """Devices and scenes of the laboratory."""
    data = tomllib.loads(files("ook433").joinpath("scenes.toml").read_text(encoding="utf-8"))
    return data["devices"], [Scene(**{**s, "do": tuple(s["do"])}) for s in data["scene"]]


def corrected(scenes: Iterable[Scene]) -> list[Scene]:
    """The scenes of the sun as they were meant, and a lamp that follows the relay instead of toggling."""
    out = []
    for s in scenes:
        if s.right:
            out.append(Scene(s.name, s.right, s.do, s.after))
        elif "changed" in s.when:
            out += [Scene(f"{s.name}, {to}", {**s.when, "to": to}, (f"lamp {to}",)) for to in ("on", "off")]
        else:
            out.append(s)
    return out


def code_of_button(button: int) -> tuple[int, ...]:
    """The 24 bits that button 1 to 8 sends in the simulation."""
    if not 1 <= button <= 8:
        raise ValueError("the remote has the buttons 1 to 8")
    return ev1527(REMOTES[(button - 1) // 4], 1 << (button - 1) % 4)


BUTTON_OF_CODE = {code_of_button(b): b for b in range(1, 9)}


@dataclass
class House:
    """Devices with their state, scenes, and a clock in seconds."""

    devices: list[str]
    scenes: list[Scene]
    now: float = 0.0
    state: dict[str, bool] = field(default_factory=dict)
    log: list[tuple[float, str, str, bool]] = field(default_factory=list)  # time, scene, device, new state

    def __post_init__(self):
        self.state = {d: self.state.get(d, False) for d in self.devices}
        self._queue: list[tuple[float, int, Scene]] = []
        self._order = itertools.count()

    def _start(self, kind: str, value, at: float | None = None, **more) -> None:
        for s in self.scenes:
            if s.when.get(kind) == value and all(s.when.get(k, v) == v for k, v in more.items()):
                heapq.heappush(self._queue, ((self.now if at is None else at) + s.after, next(self._order), s))

    def button(self, number: int) -> None:
        self._start("button", number)
        self.run(self.now)

    def tap(self, name: str) -> None:
        self._start("tap", name)
        self.run(self.now)

    def run(self, until: float) -> None:
        """Moves the clock and does everything that is due."""
        while self._queue and self._queue[0][0] <= until:
            self.now, _, scene = heapq.heappop(self._queue)
            for order in scene.do:
                self._do(scene, *order.split())
        self.now = until

    def _do(self, scene: Scene, device: str, action: str) -> None:
        for d in self.devices if device == "all" else [device]:
            new = not self.state[d] if action == "toggle" else action == "on"
            if new != self.state[d]:
                self.state[d] = new
                self.log.append((self.now, scene.name, d, new))
                self._start("changed", d, to="on" if new else "off")


def sun(day: dt.date, place: tuple[float, float] = LUBLIN) -> tuple[dt.datetime, dt.datetime]:
    """Sunrise and sunset in the local time of Poland."""
    lat, lon = place
    phi, out = math.radians(lat), []
    midnight = dt.datetime.combine(day, dt.time(), dt.UTC)
    for sign in (-1, 1):
        minutes = 720.0 - 4 * lon
        for _ in range(3):  # the sun moves a little between noon and the evening
            n = (midnight - J2000).total_seconds() / 86400 + minutes / 1440
            mean, g = 280.460 + 0.9856474 * n, math.radians(357.528 + 0.9856003 * n)
            true = math.radians(mean + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
            tilt = math.radians(23.439 - 4e-7 * n)
            ascension = math.degrees(math.atan2(math.cos(tilt) * math.sin(true), math.cos(true)))
            decl = math.asin(math.sin(tilt) * math.sin(true))
            ahead = (mean - ascension + 180) % 360 - 180  # sun against the clock, in degrees
            angle = math.acos((math.cos(math.radians(90.833)) - math.sin(phi) * math.sin(decl))
                              / (math.cos(phi) * math.cos(decl)))
            minutes = 720 - 4 * (lon + ahead - sign * math.degrees(angle))
        out.append((midnight + dt.timedelta(minutes=minutes)).astimezone(WARSAW_TIME))
    return out[0], out[1]


def lamp_hours(day: dt.date, scenes: Iterable[Scene]) -> tuple[float, float]:
    """Hours of light by the scenes of the sun between this noon and the next one: (in the dark, in daylight)."""
    at = {}
    for s in scenes:
        if "sun" in s.when:
            for i in (-1, 0, 1, 2):
                when = sun(day + dt.timedelta(days=i))[s.when["sun"] == "set"] + dt.timedelta(minutes=s.when["minutes"])
                at[when] = s.do[0] == "lamp on"
    noon = dt.datetime.combine(day, dt.time(12), WARSAW_TIME)
    end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(12), WARSAW_TIME)
    dark = (sun(day)[1], sun(day + dt.timedelta(days=1))[0])
    lit = in_dark = 0.0
    times = sorted(at)
    for a, b in itertools.pairwise(times):
        if at[a]:
            a, b = max(a, noon), min(b, end)
            lit += max(0.0, (b - a).total_seconds())
            in_dark += max(0.0, (min(b, dark[1]) - max(a, dark[0])).total_seconds())
    return in_dark / 3600, (lit - in_dark) / 3600


def all_off_fails(devices: list[str], scenes: list[Scene]) -> list[dict[str, bool]]:
    """Tries "all off" from every state of the devices and returns the states after which something is still on."""
    bad = []
    for states in itertools.product((False, True), repeat=len(devices)):
        before = dict(zip(devices, states, strict=True))
        house = House(devices, scenes, state=dict(before))
        house.button(4)
        house.run(3600)
        if any(house.state.values()):
            bad.append(before)
    return bad
