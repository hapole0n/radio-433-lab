import datetime as dt
from pathlib import Path

import pytest

from ook433 import scenes as sc

REPORT = Path(__file__).parents[1] / "coursework" / "report"


def house(right=False, **state):
    devices, table = sc.load()
    return sc.House(devices, sc.corrected(table) if right else table, state=state)


def on(h):
    return {d for d, s in h.state.items() if s}


@pytest.mark.parametrize(
    "button, before, after",
    [
        (2, {"dualr2.2", "dualr3.2"}, {"dualr2.1", "dualr3.1"}),
        (3, {"dualr2.1", "dualr3.1"}, {"dualr2.2", "dualr3.2"}),
        (4, {"dualr2.1", "dualr3.2", "lamp"}, set()),
        (5, set(), {"lamp"}),
        (5, {"lamp"}, set()),
        (6, set(), {"lamp"}),
        (6, {"lamp"}, {"lamp"}),
        (7, {"lamp"}, set()),
        (8, {"lamp"}, {"lamp"}),
    ],
)
def test_buttons_do_what_the_report_says(button, before, after):
    h = house(**dict.fromkeys(before, True))
    h.button(button)
    assert on(h) == after


def test_the_lamp_waits_for_one_minute():
    h = house()
    h.tap("Wp_1min")
    h.run(59.9)
    assert on(h) == set()
    h.run(60)
    assert on(h) == {"lamp"}
    h.tap("Wp_1min_off")
    h.run(200)
    assert h.log == [(60, "Wp_1min", "lamp", True), (120, "Wp_1min_off", "lamp", False)]


def test_one_scene_starts_the_next_one():
    h = house()
    h.tap("relay")
    assert on(h) == {"powr2", "lamp"}
    h.tap("relay")
    assert on(h) == set()


def test_all_off_leaves_the_lamp_on_when_the_relay_was_on():
    # if every change of the relay starts the scene of the lamp, see the comment in scenes.toml
    devices, table = sc.load()
    bad = sc.all_off_fails(devices, table)
    assert len(bad) == 32
    assert all(state["powr2"] for state in bad)
    assert sc.all_off_fails(devices, sc.corrected(table)) == []


def test_eight_buttons_have_eight_codes_of_two_remotes():
    codes = [sc.code_of_button(b) for b in range(1, 9)]
    assert len(set(codes)) == 8
    assert len({c[:20] for c in codes}) == 2
    assert all(sum(c[20:]) == 1 for c in codes)
    with pytest.raises(ValueError):
        sc.code_of_button(9)


@pytest.mark.parametrize(
    "day, rise, set_",
    [  # package astral 3.2, for 51.25 N 22.57 E
        ((2026, 3, 20), "05:33:01", "17:42:18"),
        ((2026, 6, 21), "04:14:05", "20:48:58"),
        ((2026, 9, 23), "06:17:30", "18:25:46"),
        ((2026, 12, 11), "07:24:10", "15:21:30"),
        ((2026, 12, 21), "07:31:58", "15:23:32"),
    ],
)
def test_sun_against_another_program(day, rise, set_):
    for ours, theirs in zip(sc.sun(dt.date(*day)), (rise, set_), strict=True):
        other = dt.datetime.combine(dt.date(*day), dt.time.fromisoformat(theirs), sc.WARSAW_TIME)
        assert abs((ours - other).total_seconds()) < 30


def test_the_scenes_of_the_sun_were_swapped_in_class():
    _, table = sc.load()
    for month in range(1, 13):
        day = dt.date(2026, month, 11)
        rise, down = sc.sun(day + dt.timedelta(days=1))[0], sc.sun(day)[1]
        night = (rise - down).total_seconds() / 3600
        dark, light = sc.lamp_hours(day, table)
        assert dark == pytest.approx(0.5) and light > 6
        dark, light = sc.lamp_hours(day, sc.corrected(table))
        assert dark == pytest.approx(night - 1) and light == 0


def test_names_of_the_scenes_come_from_the_report():
    text = "".join(p.read_text(encoding="utf-8") for p in REPORT.glob("*.tex"))
    _, table = sc.load()
    for name in ("P6", "P7", "Wp_1min", "Wp_1min_off", "On_30min", "Off_30min"):
        assert "\\kod{" + name + "}" in text
        assert name in {s.name for s in table}
