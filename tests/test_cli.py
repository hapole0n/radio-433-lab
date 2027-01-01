import re

import pytest

from ook433.cli import main


def test_demo_goes_from_the_button_to_the_scene(capsys):
    assert main(["demo", "--button", "6"]) == 0
    out = capsys.readouterr().out
    assert "this is button 6" in out and "scene P6: lamp on" in out


def test_demo_without_a_usable_signal(capsys):
    assert main(["demo", "--snr", "-10"]) == 1
    assert "found nothing" in capsys.readouterr().out


def test_scenes_show_the_mistake_and_the_repair(capsys):
    assert main(["scenes"]) == 0
    out = capsys.readouterr().out
    assert "still on: lamp" in out
    assert re.search(r"button 6 +no change", out)  # the lamp was on already
    assert len(re.findall(r"tap Wp_1min\S* +nothing yet", out)) == 2  # both of them wait for a minute
    assert main(["scenes", "--corrected"]) == 0
    assert "still on: nothing" in capsys.readouterr().out


def test_lesson(capsys):
    assert main(["lesson", "--trials", "3", "--snr", "20"]) == 0
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("copy at once"))
    assert line.split()[-3:] == ["3", "0", "0"]


def test_unknown_button():
    with pytest.raises(SystemExit):
        main(["demo", "--button", "9"])
