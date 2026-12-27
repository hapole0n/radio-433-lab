/* Runs the decoder on an ATmega328P over simulated samples that lie in the flash and counts the clock cycles.
 * There is no radio in this program: it does not listen to a receiver and it does not send. */
#include <avr/interrupt.h>
#include <avr/io.h>
#include <avr/pgmspace.h>
#include <avr/sleep.h>
#include <stdio.h>
#include "ook433.h"
#include "samples.h" /* made by tools/avr_bench.py: const uint16_t samples[] PROGMEM, N_SAMPLES, MODE, PERIOD */

static int put(char c, FILE *f)
{
    (void)f;
    while (!(UCSR0A & (1 << UDRE0))) {}
    UDR0 = c;
    return 0;
}

static FILE out = FDEV_SETUP_STREAM(put, NULL, _FDEV_SETUP_WRITE);
static ook_t d;

int main(void)
{
    uint32_t sum = 0;
    int32_t late = 0, latest = 0; /* cycles that the program is behind the converter */
    uint16_t most = 0, i, empty;
    uint8_t k;
    UCSR0B = 1 << TXEN0;
    stdout = &out;
    TCCR1B = 1 << CS10; /* one count for every clock cycle */
    TCNT1 = 0;
    empty = TCNT1;
    ook_init(&d, MODE, 24);
    for (i = 0; i < N_SAMPLES; i++) {
        uint16_t x = pgm_read_word(&samples[i]), used;
        uint8_t found;
        TCNT1 = 0;
        found = ook_push(&d, x);
        used = TCNT1 - empty;
        sum += used;
        if (used > most) most = used;
        late += (int32_t)used - PERIOD;
        if (late < 0) late = 0;
        if (late > latest) latest = late;
        if (found) {
            printf("press %u %u %u ", i + 1, d.out_frames, d.out_t);
            for (k = 0; k < 24; k++) putchar('0' + d.bits[k]);
            putchar('\n');
        }
    }
    printf("cycles %lu %u %ld\n", sum / N_SAMPLES, most, latest);
    while (!(UCSR0A & (1 << TXC0))) {}
    cli();
    sleep_mode(); /* ends the simulation */
    return 0;
}
