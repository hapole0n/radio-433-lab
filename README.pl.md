[English](README.md) | **Polski**

![Narysowany pilot, impulsy jednego naciśnięcia na oscyloskopie, 24 bity i zdjęcie naszego stanowiska](docs/assets/banner.webp)

[![CI](https://github.com/hapole0n/radio-433-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/hapole0n/radio-433-lab/actions/workflows/ci.yml)
[![Licencja: MIT](https://img.shields.io/badge/licencja-MIT-000080)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-008080)](pyproject.toml)
[![C99](https://img.shields.io/badge/dekoder-C99-c47622)](src/ook433/c/ook433.c)

Na zajęciach nasza grupa przełączała przekaźniki i żarówkę pilotem 433 MHz. Samego sygnału radiowego nie nagraliśmy,
dlatego wszystkie sygnały są tu **symulowane** według typowych impulsów takich pilotów. Dekoder, w C i w Pythonie, pozwala
głosować czterem powtórzonym ramkom jednego naciśnięcia. Odczytuje 95% naciśnięć przy stosunku sygnału do szumu 6,9 dB.
Prosta metoda, która wierzy pierwszej dobrej ramce, potrzebuje 8,0 dB. Przy 8 dB głosowanie nie podało ani jednego
błędnego kodu na 2000 naciśnięć, a prosta metoda podała ich 64.

![Nasze stanowisko na zajęciach: żarówka, trzy przekaźniki, brama radiowa, telefon i pilot z ośmioma przyciskami](docs/assets/stand.webp)

*Zdjęcia z zajęć, jesień 2026. Etykiety urządzeń i kartka papieru są zasłonięte.*

## Trzy słabe ramki i jedna odpowiedź

![Film: zaszumione impulsy przesuwają się po oscyloskopie, a pod nimi z każdą ramką rosną głosy na 24 bity](docs/assets/decode.webp)

Pilot mówi to samo kilka razy. W tym filmie szum uszkodził każdą ramkę. Program, który mierzy pojedyncze impulsy, wyrzuca
wszystkie trzy. Drugi dekoder sumuje sygnał wewnątrz każdego bitu i pozwala ramkom głosować. Film powstał z próbek i ze
stanu dekodera z tego repozytorium i jest 70 razy wolniejszy od sygnału. Naciśnięcie w filmie jest wybrane: na 10 000
prób z tym samym przyciskiem przy 7 dB w 29% kod odczytało wyłącznie głosowanie, a w 0,9% wyłącznie prosta metoda.

## Wyniki

Wszystko to symulacja. Stosunek sygnału do szumu to moc włączonej nośnej względem mocy szumu w paśmie próbek, czyli
20 kHz. `python tools/measure.py` powtarza tabelę i zapisuje [`results.json`](results.json).

| Co | Ramki głosują | Pierwsza dobra ramka | Dwie takie same ramki |
|---|---|---|---|
| Stosunek sygnału do szumu dla 95% naciśnięć, 4 ramki | **6,9 dB** | 8,0 dB | 9,2 dB |
| To samo przy 2 ramkach | 8,6 dB | 9,0 dB | 10,7 dB |
| To samo przy 1 ramce | 10,7 dB | 10,7 dB | niemożliwe |
| Błędne kody na 1000 naciśnięć przy 8 dB, 4 ramki | 0 | 32 | 0 |
| Odpowiedź od początku naciśnięcia przy 14 dB, mediana | 89,8 ms | 44,5 ms | 89,3 ms |
| Naciśnięcia usłyszane przez 120 minut w samym szumie | 0 | 0 | 0 |

![Odsetek odczytanych naciśnięć w zależności od stosunku sygnału do szumu](docs/assets/noise.png)

Każdy punkt to 2000 naciśnięć. Głosowanie czeka na drugą ramkę, więc odpowiada po 89,8 ms zamiast po 44,5 ms. Przy
bardzo słabym sygnale czasem się myli, najwyżej 23 razy na 1000 naciśnięć, przy 4 dB. Dwie takie same ramki nie
pomyliły się w tym teście ani razu, ale tracą najwięcej słabych naciśnięć. Z odbiornikiem, który w ciszy zwiększa
wzmocnienie, jak to zwykle robią proste moduły, głosowanie potrzebuje 7,9 dB.

![Dwa piloty naraz oraz piloty z wolnym albo szybkim oscylatorem](docs/assets/others.png)

- **Dwa piloty naraz.** Żaden z tych dekoderów ich nie rozdziela. Gdy oba są równie silne, a drugi zaczyna w trakcie
  pierwszego, głosowanie znajduje pierwsze naciśnięcie w 79% przypadków, a drugie w 74%, bo część każdego z nich
  pozostaje wolna. Kod, którego nikt nie wysłał, wyszedł najwyżej w 22 przypadkach na 1000, a przy pierwszej
  dobrej ramce nawet w 215.
- **Zły zegar.** Zegar takich pilotów zwykle ustala rezystor i nie jest on dokładny. Dekoder mierzy jednostkę T przed
  każdą ramką, więc przy 14 dB radzi sobie z impulsami o długości od 0,45 do 3,4 wartości nominalnej.
  Granice wynikają z zakresu, który przeszukuje: od 150 do 1200 us.

Wersja w C działa też na układzie ATmega328P symulowanym przez simavr. Zajmuje 4672 B pamięci programu i 281 B pamięci
RAM, a przy 16 MHz potrzebuje 76% czasu procesora. Dała tę samą odpowiedź co Python dla 24 z 24 sygnałów.
Najdłuższy krok trwa 559 us, więc za przetwornikiem potrzebny jest bufor na 11 próbek.

## Dlaczego stały kod jest słaby

![Film: naciśnięcie, jego nagranie, następne naciśnięcie i znów to samo nagranie dla trzech rodzajów odbiorników](docs/assets/replay.webp)

Proste piloty wysyłają przy każdym naciśnięciu te same 24 bity. Odbiornik nie odróżni naciśnięcia od nagrania.
Trzem odbiornikom zadałem te same pytania, po 1000 razy, przez symulowane radio przy 14 dB:

| Przyjęte na 1000 | Stały kod | Licznik i podpis | Pytanie i odpowiedź |
|---|---|---|---|
| Naciśnięcie właściciela | 1000 | 1000 | 1000 |
| Kopia tego naciśnięcia zaraz po nim | **1000** | 0 | 0 |
| Naciśnięcie, którego odbiornik nie usłyszał, odtworzone przed następnym | 1000 | **1000** | 0 |
| To samo, odtworzone po następnym | 1000 | 0 | 0 |
| Jeden bit zmieniony po drodze | 171 | 0 | 0 |
| Czas jednej wiadomości w eterze | 45 ms | 134 ms | 190 ms |

Co pomaga, po kolei:

1. **Licznik i podpis.** Pilot liczy naciśnięcia i podpisuje numer, przycisk i licznik tajnym kluczem (HMAC-SHA256,
   32 bity). Odbiornik przyjmuje tylko nowszy licznik. Wiadomość, której nie usłyszał, zachowuje ważność do następnego
   naciśnięcia, co widać w trzecim wierszu.
2. **Najpierw pytanie.** Odbiornik wysyła losową liczbę i przyjmuje jedną odpowiedź w ciągu ćwierć sekundy po pytaniu.
   Stare wiadomości nic nie dają. Obie strony muszą jednak nadawać i odbierać, więc pilot kosztuje więcej.
3. **Żadnych drzwi, bram ani alarmów na stałym kodzie.** Do żarówki wystarczy: w najgorszym razie zrobi się jasno.

Ramka z licznikiem jest wymyślona na potrzeby tej lekcji i nie odpowiada formatowi żadnego produktu. W repozytorium nie ma
programu, który słucha prawdziwego odbiornika albo coś nadaje, ani żadnego prawdziwego kodu.

## Sceny z zajęć

Brama przekazuje przycisk dalej, a aplikacja uruchamia scenę. Tabela z naszego sprawozdania jest w pliku
[`scenes.toml`](src/ook433/scenes.toml). Polecenie `ook433 scenes` odtwarza ją, a każde naciśnięcie przechodzi przez
symulowane radio.

| Co uruchamia scenę | Działanie |
|---|---|
| Przycisk 1 | przełącza pierwszy przekaźnik |
| Przyciski 2 i 3 | kanał 1 włączony i 2 wyłączony, potem odwrotnie, na dwóch przekaźnikach |
| Przycisk 4 | wyłącza wszystko |
| Przyciski 5, 6, 7 | żarówka: przełącz, włącz (`P6`), wyłącz (`P7`) |
| `Wp_1min`, `Wp_1min_off` | żarówka włącza się albo wyłącza po minucie |
| `On_30min`, `Off_30min` | żarówka zależy od słońca |
| Dotknięcie | przełącza pierwszy przekaźnik, a przekaźnik przełącza żarówkę |

![Żarówka na zajęciach świeci na zielono obok swojej aplikacji, dalej dwa zrzuty: 30 minut po wschodzie włącza, 30 minut po zachodzie wyłącza](docs/assets/lamp.webp)

*Nasza żarówka i nasze dwie sceny zależne od słońca. Aplikacja jest po ukraińsku: 30 minut po wschodzie żarówka się włącza, 30 minut po zachodzie wyłącza.*

Skrypt znalazł dwa błędy. Pierwszy był już w naszym sprawozdaniu: zamieniliśmy wschód z zachodem. 11 grudnia żarówka
świeciłaby 7,5 godziny w dzień i pół godziny po ciemku, a według zadania miała świecić 15 godzin po ciemku.
Drugiego nie zauważyliśmy na zajęciach. Sprawozdanie mówi, że przekaźnik wyzwala scenę żarówki, ale nie podaje, czy
tylko przy włączeniu, czy przy każdej zmianie. Jeżeli przy każdej, to „wyłącz wszystko” wyłącza pierwszy przekaźnik, ta
zmiana uruchamia scenę i **żarówka się zapala**, w 32 z 64 możliwych stanów. `ook433 scenes --corrected` odtwarza
poprawioną tabelę. Wszystko to wynika z samej tabeli, na urządzeniach tego nie sprawdzałem.

![Godziny świecenia w 2026 roku: tak, jak ustawiliśmy na zajęciach, i tak, jak chciało zadanie](docs/assets/sun.png)

## Jak to działa

```mermaid
flowchart TB
  B[przycisk] --> P["24 bity, powtórzone"] --> A["impulsy i szum<br/>signal.py"] --> L["poziom między<br/>1 a 0"]
  L --> T["pauza 31 T<br/>daje jednostkę T"] --> V["suma w każdym bicie,<br/>ramki głosują"] --> S[scena]
```

Ramka zaczyna się impulsem o długości jednej jednostki T (350 us) i pauzą 31 T. Zero to 1 T sygnału i 3 T ciszy, jedynka
to 3 T sygnału i 1 T ciszy. EV1527 wypełnia 24 bity 20 bitami numeru i 4 bitami przycisku. PT2262 robi z nich 12 symboli,
z których każdy ma wartość 0, 1 albo F (wejście niepodłączone). Jaki układ był w naszym pilocie, nie wiem.

**Głosowanie dokładniej.** W pierwszej ćwiartce bitu sygnał jest zawsze, w ostatniej nigdy. O wartości bitu decyduje
tylko środkowa połowa. Skrajne ćwiartki służą do sprawdzenia: ramka liczy się, gdy zgadza się co najmniej 34 z tych 48
miejsc. Gdyby o każdym miejscu decydował rzut monetą, zdarzałoby się to raz na 360 prób. Suma ze środkowej połowy staje
się głosem od -1 do 1. Ramka ma na każdy bit najwyżej jeden głos, więc głośne zakłócenie nie przegłosuje pozostałych
ramek. Jeżeli któryś bit zbierze mniej niż ćwierć średniej, dekoder nie podaje wyniku.

## Co poszło nie tak i co zmieniłem

| Problem | Po czym było widać | Zmiana |
|---|---|---|
| Sceny zależne od słońca miały zamienione warunki | zrzuty ekranu w sprawozdaniu | `scenes.toml` ma obie wersje, a test liczy godziny świecenia |
| „Wyłącz wszystko” może zostawić włączoną żarówkę | sprawdzenie wszystkich 64 stanów | żarówka przejmuje stan przekaźnika, zamiast się przełączać |
| Pierwsza ramka po ciszy często ginęła, także przy silnym sygnale | jedna ramka przy 14 do 24 dB: odczytane od 74 do 76%, commit 7817c99 | T wynika z samej pauzy, bo impuls przed nią często zlewał się z szumem: teraz 100% |
| Jeden skok szumu w długiej pauzie zasłaniał całą ramkę | impulsy trzy razy dłuższe przy 8 dB: odczytane 23%, commit 3096cd1 | impuls dużo krótszy od sąsiednich pauz jest pomijany: teraz 94% |
| Drugi pilot zaraz po pierwszym nie był słyszany | po przerwie do 1 ms odczytane 0 z 300 drugich naciśnięć, commit 7817c99 | po każdej odpowiedzi głosowanie zaczyna się od nowa: 300 z 300 |
| Głośniejszy pilot wpisywał swoje bity w ramkę pierwszego | o 12 dB głośniejszy, sześć serii: od 41 do 66 błędnych kodów na 600 prób, commit 21c5092 | jeden głos na ramkę, ramki z ciszą w środku odpadają: od 7 do 11 na 600. Tracą na tym słabe naciśnięcia: przy 6 dB teraz odczytane 82%, wcześniej 86% |
| Na zajęciach połączenie z urządzeniami ciągle się zrywało | polecenia działały z opóźnieniem albo wcale | przyczyny nie znamy, pomógł inny punkt dostępu |

Wiersze z numerem commitu mierzy `python tools/before.py`. Skrypt wyjmuje stary dekoder z tego commitu i podaje mu te
same sygnały co obecnemu.

## Uruchomienie

```bash
git clone https://github.com/hapole0n/radio-433-lab.git
cd radio-433-lab
python3 -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ook433 demo --button 6          # jedno naciśnięcie: impulsy, bity, scena
ook433 scenes                   # sceny z zajęć w stałej kolejności
ook433 lesson                   # kopie naciśnięcia i trzy odbiorniki
pytest                          # testy: 148
```

Szybki dekoder potrzebuje kompilatora C (`cc`, `gcc` albo `clang`) i buduje się przy pierwszym użyciu. Bez kompilatora
pracuje wersja w Pythonie, a testy porównujące obie wersje są pomijane. `python tools/avr_bench.py` wymaga `avr-gcc` i
`simavr`, a wykresy i filmy polecenia `pip install -e ".[plots]"`.

```python
import numpy as np
from ook433 import decode, ev1527
from ook433.signal import press

samples = press(ev1527(0x5A3C2, 0b0010), snr_db=8, rng=np.random.default_rng(1))
print(decode(samples))
```

| Ścieżka | Co tam jest |
|---|---|
| [`src/ook433`](src/ook433) | ramki, tor radiowy, dekoder w Pythonie i w [C](src/ook433/c), lekcja o kodach, sceny |
| [`firmware`](firmware), [`tools`](tools) | próba na mikrokontrolerze, pomiary, wykresy i filmy |
| [`notebooks/press.ipynb`](notebooks/press.ipynb) | jedno naciśnięcie krok po kroku, z obrazkami |
| [`coursework`](coursework) | tekst naszego sprawozdania i zrzuty ekranu scen |

## Ograniczenia

- Nie zmierzyłem żadnego prawdziwego sygnału. Długości impulsów, szum i odbiornik są typowe dla takich części, dlatego
  liczby porównują dekodery między sobą, a nie mówią nic o prawdziwym mieszkaniu ani o zasięgu w metrach.
- Szum jest biały. Prawdziwe zakłócenia na 433 MHz przychodzą seriami z innych urządzeń.
- Początek ramki dekoder poznaje po pauzie. Poniżej 7 dB to jego słabe miejsce, a pojedyncza ramka potrzebuje 10,7 dB.
- Podpis i licznik służą tu tylko do nauki. Produkt potrzebuje jeszcze bezpiecznego przechowywania kluczy i sposobu
  parowania pilotów.
- **Pomysły na później:** szukanie ramki przez korelację, zakłócenia seriami, nagranie własnego pilota obok symulacji.

## O projekcie

Laboratorium 4 z przedmiotu *Systemy zarządzania budynkiem*, studia magisterskie na Politechnice Lubelskiej, jesień 2026.
Zespół na zajęciach: Oleh Kropyva, Illia Lipsha, Ihor Paukov, Fedorchuk. Sprawozdanie w `coursework/` jest wspólne dla
całego zespołu. Pakiet, pomiary i filmy powstały w grudniu 2026 i w styczniu 2027.

Pliki z `coursework/` trafiły do gita w grudniu 2026, a każdy commit ma datę swojego pliku. Wszystko inne ma datę dnia,
w którym powstało.

Zobacz też: [iot-home-lab](https://github.com/hapole0n/iot-home-lab) (laboratorium 3, urządzenia Wi-Fi) i
[zigbee-button-lab](https://github.com/hapole0n/zigbee-button-lab) (laboratorium 5, ZigBee). Filmy w pełnej jakości są
w [wydaniu](https://github.com/hapole0n/radio-433-lab/releases/latest).

Kod: [MIT](LICENSE). Sprawozdanie, zrzuty ekranu i zdjęcia należą do zespołu i ta licencja ich nie obejmuje. Czcionki w
`tools/style/fonts`: SIL Open Font License.
Kontakt: mail@kropyva.com
