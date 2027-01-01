"""Both README files have to say what results.json says, and their links have to lead somewhere."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
R = json.loads((ROOT / "results.json").read_text())
MODES = ("vote", "widths", "twice")
KINDS = ("fixed", "rolling", "challenge")
FOUR = R["noise"]["table"]["4 frames"]
ACCEPTED = R["lesson"]["accepted"]


def need(frames):
    return [R["noise"]["snr_db_for_95_percent"][frames][m] for m in MODES]


ROWS = [
    ("Signal to noise ratio for 95%", "Stosunek sygnału do szumu dla 95%", need("4 frames")),
    ("The same with 2 frames", "To samo przy 2 ramkach", need("2 frames")),
    ("The same with 1 frame", "To samo przy 1 ramce", need("1 frames")[:2]),
    ("Wrong codes in 1000 presses", "Błędne kody na 1000", [FOUR["8"][m]["wrong_codes_per_1000"] for m in MODES]),
    ("Answer after the start", "Odpowiedź od początku", [FOUR["14"][m]["median_ms"] for m in MODES]),
    ("Presses heard in", "Naciśnięcia usłyszane", [sum(R["silence"]["false_presses"][m].values()) for m in MODES]),
    ("The press of the owner", "Naciśnięcie właściciela", [ACCEPTED[k]["press"] for k in KINDS]),
    ("A copy of it", "Kopia tego naciśnięcia", [ACCEPTED[k]["copy at once"] for k in KINDS]),
    ("One bit changed", "Jeden bit zmieniony", [ACCEPTED[k]["one bit changed"] for k in KINDS]),
    ("Time on the air", "Czas jednej wiadomości", [R["lesson"]["airtime_ms"][k] for k in KINDS]),
]


def readme(name):
    return (ROOT / name).read_text(encoding="utf-8")


def number(cell):
    """The first number of a cell and the size of its last digit, with a comma or a point."""
    text = re.search(r"\d[\d,. ]*", cell).group().rstrip(" .,").replace(",", ".")
    return float(text), 10.0 ** -len(text.partition(".")[2])


@pytest.mark.parametrize("file, column", [("README.md", 0), ("README.pl.md", 1)])
@pytest.mark.parametrize("row", ROWS, ids=lambda row: row[0])
def test_rows_of_the_tables(file, column, row):
    line = next(x for x in readme(file).splitlines() if x.startswith("| " + row[column]))
    cells = line.strip("|").split("|")[1:]
    for cell, expected in zip(cells, row[2], strict=False):
        value, digit = number(cell)
        assert abs(value - expected) <= 0.5001 * digit, line


def mistakes():
    """Rows about older versions: how they begin in both languages, the commit, every number that has to be there."""
    one, spike, second, loud = (
        R["before"][name]
        for name in (
            "one frame after silence",
            "noise in the long pause",
            "second remote right after the first",
            "louder remote",
        )
    )
    levels = [int(k.split()[0]) for k in one["table"]]
    frame = {v: [round(r[v]["percent"]) for r in one["table"].values()] for v in ("before", "now")}
    long = [round(spike["length_of_a_pulse"]["3.0"][v]["percent"]) for v in ("before", "now")]
    n, pauses = second["presses_per_point"], second["decoded_after_a_pause_of"]
    longest = max(float(k.split()[0]) for k, v in pauses.items() if v["before"] == 0)
    runs, m = loud["wrong_codes_in_six_runs"], loud["presses_per_run"]
    weak = [round(loud["one_weak_remote_3000_presses"]["6 dB"][v]["percent"]) for v in ("before", "now")]
    return [
        (
            "The first frame after",
            "Pierwsza ramka po",
            one,
            [levels[0], levels[-1], *span(frame["before"]), min(frame["now"])],
        ),
        ("One spike of noise", "Jeden skok szumu", spike, [spike["snr_db"], *long]),
        (
            "A second remote right",
            "Drugi pilot zaraz",
            second,
            [longest, 0, n, min(v["now"] for v in pauses.values()), n],
        ),
        ("A louder remote", "Głośniejszy pilot", loud, [12, *span(runs["before"]), m, *span(runs["now"]), m, 6, *weak]),
    ]


def span(values):
    return min(values), max(values)


@pytest.mark.parametrize("file, column", [("README.md", 0), ("README.pl.md", 1)])
def test_rows_about_older_versions(file, column):
    for row in mistakes():
        line = next(x for x in readme(file).splitlines() if x.startswith("| " + row[column]))
        assert f"commit {row[2]['commit']} " in line
        assert sorted(map(int, re.findall(r"\b\d+\b", line))) == sorted(row[3]), line


@pytest.mark.parametrize("file", ["README.md", "README.pl.md"])
def test_first_paragraph(file):
    first = " ".join(readme(file).split("](docs/assets/stand.webp)")[0].split()).replace(",", ".")
    vote, widths, _ = need("4 frames")
    assert f"{vote:.1f} dB" in first and f"{widths:.1f} dB" in first
    presses = R["noise"]["presses_per_point"]
    assert f"{presses} " in first
    assert re.search(rf"\b{FOUR['8']['widths']['wrong_codes_per_1000'] * presses / 1000:.0f}\.", first)
    assert FOUR["8"]["vote"]["wrong_codes_per_1000"] == 0


@pytest.mark.parametrize("file", ["README.md", "README.pl.md"])
def test_the_press_of_the_film_is_a_chosen_one(file):
    vote, widths = (R["film"]["read_by_one_alone"][mode]["percent"] for mode in ("vote", "widths"))
    text = " ".join(readme(file).split()).replace(",", ".")
    assert re.search(rf"{R['film']['snr_db']} dB.{{,10}} {vote:.0f}% .{{,50}} {widths:.1f}% ", text)


@pytest.mark.parametrize("file", ["README.md", "README.pl.md"])
def test_links_and_pictures_exist(file):
    links = re.findall(r"\]\(([^)#]+)\)", readme(file))
    assert len(links) > 15
    for link in links:
        if "://" not in link:
            assert (ROOT / link).exists(), link
