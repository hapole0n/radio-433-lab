"""Charts of the README out of results.json, and the photos of the stand in windows. python tools/charts.py"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "style"))

import ostre  # noqa: E402
from okna import Box  # noqa: E402
from wykres import GOLD, NAVY, RED, TEAL, okno, plt  # noqa: E402

from ook433 import scenes as sc  # noqa: E402

ASSETS, PHOTOS = ROOT / "docs" / "assets", ROOT / "docs" / "photos"
R = json.loads((ROOT / "results.json").read_text())
NAMES = {
    "vote": "frames vote (this decoder)",
    "widths": "first frame without a wrong pulse",
    "twice": "two equal frames without a wrong pulse",
}
COLOURS = {"vote": NAVY, "widths": "#c47622", "twice": TEAL}


def band(ax, rows: dict, pick, colour: str, label: str, **line) -> None:
    """A line with its 95% interval."""
    x = [float(k) for k in rows]
    points = [pick(v) for v in rows.values()]
    ax.fill_between(
        x, [p["interval"][0] for p in points], [p["interval"][1] for p in points], color=colour, alpha=0.18, lw=0
    )
    ax.plot(x, [p["percent"] for p in points], color=colour, label=label, marker="o", ms=3.5, **line)


def noise() -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4.1), sharey=True)
    table = R["noise"]["table"]
    for m, name in NAMES.items():
        band(a, table["4 frames"], lambda v, m=m: v[m], COLOURS[m], name)
    a.set(
        title="Three ways to decode four frames",
        xlabel="signal to noise ratio, dB",
        ylabel="decoded presses, %",
        xlim=(3, 16),
    )
    for frames, style in ((4, "-"), (2, "--"), (1, ":")):
        band(b, table[f"{frames} frames"], lambda v: v["vote"], NAVY, f"{frames} frame{'s' * (frames > 1)}", ls=style)
    b.set(
        title="Why a remote repeats itself: votes of 1, 2 and 4 frames",
        xlabel="signal to noise ratio, dB",
        xlim=(3, 16),
    )
    a.legend(loc="lower right", fontsize=9)
    b.legend(loc="lower right", fontsize=9)
    okno(
        fig,
        ASSETS / "noise.png",
        "decoded presses.csv",
        "chart",
        status=[f"{R['noise']['presses_per_point']} simulated presses per point", "bands: 95% intervals"],
    )


def others() -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4.1), sharey=True)
    table = R["two"]["table"]
    band(a, table, lambda v: v["vote"]["first"], NAVY, "remote A, frames vote")
    band(a, table, lambda v: v["vote"]["second"], NAVY, "remote B, frames vote", ls="--")
    band(a, table, lambda v: v["widths"]["first"], "#c47622", "remote A, first good frame")
    band(a, table, lambda v: v["widths"]["second"], "#c47622", "remote B, first good frame", ls="--")
    a.set(
        title="Two remotes at once: B starts while A is sending",
        xlabel="level of B against A, dB",
        ylabel="decoded presses, %",
        ylim=(-3, 103),
    )
    a.legend(loc="lower right", fontsize=9)
    for snr, style in (("14 dB", "-"), ("8 dB", "--")):
        for m in ("vote", "widths"):
            band(
                b,
                R["clock"]["table"][snr],
                lambda v, m=m: v[m],
                COLOURS[m],
                f"{'frames vote' if m == 'vote' else 'first good frame'}, {snr}",
                ls=style,
            )
    b.set(
        title="A slow or fast oscillator in the remote",
        xlabel="length of a pulse, 1 = 350 us (short pulses at the left)",
    )
    b.legend(loc="lower center", bbox_to_anchor=(0.43, 0), fontsize=9)
    okno(
        fig,
        ASSETS / "others.png",
        "two remotes, wrong clock.csv",
        "chart",
        status=[
            f"{R['two']['presses_per_point']} and {R['clock']['presses_per_point']} simulated presses per point",
            "bands: 95% intervals",
        ],
    )


def sun() -> None:
    """Light and dark of every day of 2026 and the hours in which the lamp was meant to be on."""
    days = [dt.date(2026, 1, 1) + dt.timedelta(days=i) for i in range(365)]
    hour = np.array(
        [
            [(t.replace(tzinfo=None) - dt.datetime.combine(d, dt.time())).total_seconds() / 3600 for t in sc.sun(d)]
            for d in days
        ]
    )
    x = np.arange(365)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.1), sharey=True)
    for ax, title, wrong in zip(axes, ("As we set it in class", "As the task meant it"), (True, False), strict=True):
        ax.set_facecolor("#c9d3e6")
        ax.fill_between(x, hour[:, 0], hour[:, 1], color="#fff6cf", lw=0)
        if wrong:
            ax.fill_between(x, hour[:, 0] + 0.5, hour[:, 1] + 0.5, color=GOLD, alpha=0.75, lw=0, label="lamp on")
        else:
            ax.fill_between(x, 0, hour[:, 0] - 0.5, color=GOLD, alpha=0.75, lw=0, label="lamp on")
            ax.fill_between(x, hour[:, 1] + 0.5, 24, color=GOLD, alpha=0.75, lw=0)
        ax.plot(x, hour[:, 0], color=NAVY, lw=1.2, label="sunrise and sunset")
        ax.plot(x, hour[:, 1], color=NAVY, lw=1.2)
        ax.axvline((dt.date(2026, 12, 11) - days[0]).days, color=RED, lw=1, ls="--", label="day of the report")
        ax.set(title=title, xlim=(0, 364), ylim=(0, 24), yticks=range(0, 25, 4))
        ax.set_xticks(
            [(dt.date(2026, m, 1) - days[0]).days for m in (1, 3, 5, 7, 9, 11)],
            ["Jan", "Mar", "May", "Jul", "Sep", "Nov"],
        )
        ax.grid(False)
    axes[0].set_ylabel("hour of the day")
    axes[0].legend(loc="lower left", fontsize=9)
    okno(
        fig,
        ASSETS / "sun.png",
        "scenes On_30min and Off_30min",
        "sun",
        status=["Lublin, 2026", "blue: night, light yellow: day"],
    )


def stand() -> None:
    """The photos from class next to each other."""
    s = ostre.Ostry(840, 392)
    for x, w, name, title, note, place in (
        (8, 412, "stand_blue.jpg", "stand.jpg", "lamp, relays, radio bridge and the app", (0.5, 0.5, 1.0)),
        (428, 404, "remote.jpg", "remote.jpg", "relay, radio bridge and the remote with 8 buttons", (0.5, 0.62, 1.0)),
    ):
        c = s.window(x, 8, w, 376, title, "camera_photo", status=note)
        b = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2)
        s.foto(b, ostre.kadr(Image.open(PHOTOS / name), b.w, b.h, *place))
    ostre.zapisz([s.gotowa()], ASSETS / "stand.webp", 1000, quality=86)


def lamp() -> None:
    """The lamp in class and the two scenes of the sun with the wrong conditions."""
    s = ostre.Ostry(840, 392)
    screens = ROOT / "coursework" / "screens"
    for x, w, path, title, note, place in (
        (8, 424, PHOTOS / "lamp_green.jpg", "lamp.jpg", "the lamp and its colour in the app", (0.42, 0.6, 1.0)),
        (440, 194, screens / "r08a_scena_on_30min.jpg", "On_30min", "sunrise + 30 min: on", (0.5, 0.42, 1.0)),
        (640, 194, screens / "r08b_scena_off_30min.jpg", "Off_30min", "sunset + 30 min: off", (0.5, 0.42, 1.0)),
    ):
        c = s.window(x, 8, w, 376, title, "camera_photo", status=note)
        b = Box(c.x + 1, c.y + 1, c.w - 2, c.h - 2)
        s.foto(b, ostre.kadr(Image.open(path), b.w, b.h, *place))
    ostre.zapisz([s.gotowa()], ASSETS / "lamp.webp", 1000, quality=86)


if __name__ == "__main__":
    for f in (noise, others, sun, stand, lamp):
        f()
        print(f.__name__)
