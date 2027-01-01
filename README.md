**English** | [Polski](README.pl.md)

![A drawn remote, the pulses of a press on an oscilloscope, 24 bits, and the photo of our stand](docs/assets/banner.webp)

[![CI](https://github.com/hapole0n/radio-433-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/hapole0n/radio-433-lab/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-000080)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-008080)](pyproject.toml)
[![C99](https://img.shields.io/badge/decoder-C99-c47622)](src/ook433/c/ook433.c)

In class our group switched relays and a lamp with a 433 MHz remote. The radio signal itself was not recorded, so all
signals here are **simulated** after the typical pulses of such remotes. The decoder, in C and in Python, lets the four
repeated frames of a press vote. It reads 95% of the presses at a signal to noise ratio of 6.9 dB. The simple way,
to believe the first good frame, needs 8.0 dB. At 8 dB the vote gave no wrong code in 2000 presses, the simple way 64.

![Our stand in class: the lamp, three relays, the radio bridge, the phone, and the remote with eight buttons](docs/assets/stand.webp)

*Photos from class, autumn 2026. The labels of the devices and a sheet of paper are covered.*

## Three weak frames and one answer

![Film: noisy pulses run over an oscilloscope, under them the votes for 24 bits grow with every frame](docs/assets/decode.webp)

A remote says the same thing several times. In this film every frame is damaged by noise. A program that measures single
pulses throws all of them away. The second decoder adds up the signal inside every bit and lets the frames vote. The
film is made from the samples and the state of the decoder in this repository, 70 times slower than the signal. The press
in it is a chosen one: of 10,000 presses of the same button at 7 dB, 29% were read by the vote alone and 0.9% by the
simple way alone.

## Results

All of it is simulation. The signal to noise ratio is the power of the carrier while it is on against the power of the
noise in the band of the samples, 20 kHz. `python tools/measure.py` repeats the table and writes
[`results.json`](results.json).

| What | Frames vote | First good frame | Two equal frames |
|---|---|---|---|
| Signal to noise ratio for 95% of the presses, 4 frames | **6.9 dB** | 8.0 dB | 9.2 dB |
| The same with 2 frames | 8.6 dB | 9.0 dB | 10.7 dB |
| The same with 1 frame | 10.7 dB | 10.7 dB | not possible |
| Wrong codes in 1000 presses at 8 dB, 4 frames | 0 | 32 | 0 |
| Answer after the start of the press at 14 dB, median | 89.8 ms | 44.5 ms | 89.3 ms |
| Presses heard in 120 minutes of noise alone | 0 | 0 | 0 |

![Share of decoded presses against the signal to noise ratio](docs/assets/noise.png)

Every point is 2000 presses. The vote waits for a second frame, so its answer comes after 89.8 ms instead of
44.5 ms. With very weak signals it is sometimes wrong, at most 23 times in 1000 presses, at 4 dB. Two equal
frames were never wrong in this test, but they lose the most weak presses. With a receiver that turns its gain up in
silence, as simple modules usually do, the vote needs 7.9 dB.

![Two remotes at the same time, and remotes with a slow or fast oscillator](docs/assets/others.png)

- **Two remotes at once.** No decoder here separates them. When both are equally strong and the second one starts during
  the first, the vote finds the first press in 79% and the second in 74% of the cases, because parts of both are
  still free. A code that nobody sent came out in at most 22 of 1000 cases, with the first good frame in up to 215.
- **Wrong clock.** The clock of such remotes is usually set by a resistor and is not exact. The decoder measures the unit
  T before every frame, so at 14 dB pulses from 0.45 to 3.4 times the nominal length work. The limits come from the
  range that it searches, 150 to 1200 us.

The C version also runs on an ATmega328P, simulated by simavr: 4672 bytes of flash, 281 bytes of memory, 76% of the
time at 16 MHz. It gave the same answer as Python for 24 of 24 signals. The longest step takes 559 us, so
the converter needs a buffer of 11 samples.

## Why a fixed code is weak

![Film: a press, a recording of it, another press, the recording again, for three kinds of receivers](docs/assets/replay.webp)

The simple remotes send the same 24 bits with every press. A receiver cannot tell a press from a recording of a press.
I put the same questions to three receivers, 1000 times each, over the simulated radio at 14 dB:

| Accepted out of 1000 | Fixed code | Counter and check value | Question and answer |
|---|---|---|---|
| The press of the owner | 1000 | 1000 | 1000 |
| A copy of it, right after it | **1000** | 0 | 0 |
| A press that the receiver missed, played before the next one | 1000 | **1000** | 0 |
| The same, played after the next press | 1000 | 0 | 0 |
| One bit changed on the way | 171 | 0 | 0 |
| Time on the air for one message | 45 ms | 134 ms | 190 ms |

What helps, in this order:

1. **A counter and a check value.** The remote counts its presses and signs number, button and counter with a secret key
   (HMAC-SHA256, 32 bits). The receiver takes only a newer counter. A message that it did not hear stays good until the
   next press, as the third row shows.
2. **A question first.** The receiver sends a random number and accepts one answer within a quarter of a second after
   it. Old messages are worthless. Both sides have to send and receive, and the remote costs more.
3. **No door, gate or alarm on a fixed code.** For a lamp it is fine: the worst that happens is light.

The frame with the counter is made up for this lesson and is not the format of a product. The repository has no program
that listens to a real receiver or sends anything, and no real code.

## The scenes from class

The bridge passes the button on, and the app starts a scene. The table from our report is in
[`scenes.toml`](src/ook433/scenes.toml), and `ook433 scenes` plays it, every press goes through the simulated radio.

| Start | Action |
|---|---|
| Button 1 | switches the first relay |
| Buttons 2 and 3 | channel 1 on and 2 off, and the other way round, on two relays |
| Button 4 | everything off |
| Buttons 5, 6, 7 | lamp: switch, on (`P6`), off (`P7`) |
| `Wp_1min`, `Wp_1min_off` | the lamp goes on or off after one minute |
| `On_30min`, `Off_30min` | the lamp follows the sun |
| Tap | switches the first relay, and the relay switches the lamp |

![The lamp in class shines green next to its app, and two screenshots: sunrise plus 30 minutes switches on, sunset plus 30 minutes switches off](docs/assets/lamp.webp)

*Our lamp and our two scenes of the sun. The app is in Ukrainian: 30 minutes after sunrise the lamp goes on, 30 minutes after sunset off.*

The script found two mistakes. The first one was already in our report: sunrise and sunset were swapped. On 11 December
the lamp would be on for 7.5 hours of daylight and half an hour of darkness, and the task wanted 15 hours of
darkness. The second one we did not see in class. Our report says that the relay starts the scene of the lamp, but not
whether only switching on does it or every change. If it is every change, "everything off" switches the first relay off,
that starts the scene, and **the lamp goes on**, in 32 of the 64 possible states. `ook433 scenes --corrected` plays the
repaired table. All this follows from the table, it was not tried on the devices.

![Hours of light in 2026: as we set it in class, and as the task meant it](docs/assets/sun.png)

## How it works

```mermaid
flowchart TB
  B[button] --> P["24 bits, repeated"] --> A["pulses and noise<br/>signal.py"] --> L["level between<br/>on and off"]
  L --> T["pause of 31 T<br/>gives the unit T"] --> V["sum inside every bit,<br/>frames vote"] --> S[scene]
```

A frame begins with a pulse of one unit T (350 us) and a pause of 31 T. A zero is 1 T on and 3 T off, a one is 3 T on
and 1 T off. EV1527 fills the 24 bits with 20 bits of number and 4 bits of button. PT2262 makes 12 symbols of them, each
0, 1 or F (floating). Which chip was in our remote, I do not know.

**The vote in detail.** The first quarter of a bit is always on and the last one always off. Only the middle half carries
the bit. The decoder uses the two outer quarters as a check: a frame counts when at least 34 of these 48 checks are right.
If every check were a coin toss, that would happen once in 360 tries. The middle half is summed up and becomes a vote
between -1 and 1. One frame has at most one vote, so a loud disturbance cannot outvote the other frames. If a bit ends
with less than a quarter of the average vote, the decoder says nothing.

## What went wrong and what I changed

| Problem | How it showed | Change |
|---|---|---|
| The scenes of the sun had swapped conditions | screenshots in the report | `scenes.toml` keeps both versions, a test counts the hours |
| "Everything off" can leave the lamp on | found by trying all 64 states | the lamp takes the state of the relay instead of switching |
| The first frame after silence was often lost, also with a strong signal | one frame at 14 to 24 dB: 74 to 76% decoded, commit 7817c99 | T comes from the pause alone, the pulse before it was often glued to noise: now 100% |
| One spike of noise in the long pause hid the whole frame | pulses three times as long at 8 dB: 23% decoded, commit 3096cd1 | a pulse much shorter than the pauses around it is ignored: now 94% |
| A second remote right after the first one was not heard | 0 of 300 second presses decoded after a pause of up to 1 ms, commit 7817c99 | the vote starts again after every answer: 300 of 300 |
| A louder remote wrote its bits into the frame of the first one | 12 dB louder, six runs: 41 to 66 wrong codes in 600 presses, commit 21c5092 | one vote per frame, frames with silence inside are dropped: 7 to 11 in 600. It costs weak presses: at 6 dB now 82% are decoded, before 86% |
| The connection to the devices kept breaking in class | commands came late or not at all | we do not know the reason, another access point made it better |

The rows with a commit are measured by `python tools/before.py`. It takes the old decoder out of that commit and gives it
the same signals as the present one.

## Run it

```bash
git clone https://github.com/hapole0n/radio-433-lab.git
cd radio-433-lab
python3 -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ook433 demo --button 6          # one press: pulses, bits, scene
ook433 scenes                   # the scenes from class in a fixed order
ook433 lesson                   # copies of a press against three receivers
pytest                          # 148 tests
```

The fast decoder needs a C compiler (`cc`, `gcc` or `clang`) and is built at the first call. Without one the Python
version does the work and the tests that compare both are skipped. `python tools/avr_bench.py` needs `avr-gcc` and
`simavr`, the charts and films need `pip install -e ".[plots]"`.

```python
import numpy as np
from ook433 import decode, ev1527
from ook433.signal import press

samples = press(ev1527(0x5A3C2, 0b0010), snr_db=8, rng=np.random.default_rng(1))
print(decode(samples))
```

| Path | What |
|---|---|
| [`src/ook433`](src/ook433) | frames, radio path, decoder in Python and in [C](src/ook433/c), lesson, scenes |
| [`firmware`](firmware), [`tools`](tools) | bench for the microcontroller, measurements, charts and films |
| [`notebooks/press.ipynb`](notebooks/press.ipynb) | one press step by step, with pictures |
| [`coursework`](coursework) | the text of our report and the screenshots of the scenes, in Polish |

## Limitations

- No real signal was measured. Pulse lengths, noise and the receiver follow what is typical for such parts, so the
  numbers compare the decoders with each other and say nothing about a real flat or a distance in metres.
- The noise is white. Real disturbances at 433 MHz come in bursts from other devices.
- The beginning of a frame is found by its pause. Below 7 dB this is the weak place, and one frame alone needs 10.7 dB.
- The check value and the counter are a lesson. A product also needs safe storage of keys and a way to pair remotes.
- **Ideas for later:** finding the frame by correlation, bursts of noise, a recording of a remote of my own next to the
  simulated one.

## About

Laboratory 4 of the course *Building management systems* (Systemy zarządzania budynkiem), master's degree at Lublin
University of Technology, autumn 2026. Team in class: Oleh Kropyva, Illia Lipsha, Ihor Paukov, Fedorchuk. The report in
`coursework/` belongs to the whole team. The package, the measurements and the films are from December 2026 and
January 2027.

The files in `coursework/` were put into git in December 2026, each commit carries the date of its file. Everything else
carries the day on which it was written.

See also: [iot-home-lab](https://github.com/hapole0n/iot-home-lab) (laboratory 3, Wi-Fi devices) and
[zigbee-button-lab](https://github.com/hapole0n/zigbee-button-lab) (laboratory 5, ZigBee). Films in full quality are in the
[release](https://github.com/hapole0n/radio-433-lab/releases/latest).

Code: [MIT](LICENSE). The report, the screenshots and the photos belong to the team and are not part of this licence. Fonts
in `tools/style/fonts`: SIL Open Font License.
Contact: mail@kropyva.com
