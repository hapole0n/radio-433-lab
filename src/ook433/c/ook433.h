/* Decoder for the pulses of simple 433 MHz remotes (EV1527, PT2262). It takes one sample at a time, uses integers only
 * and no memory outside of ook_t. Samples are the 10 bit envelope of the received signal, taken every 50 us. */
#ifndef OOK433_H
#define OOK433_H
#include <stdint.h>

#ifndef OOK_MAX_BITS
#define OOK_MAX_BITS 24
#endif

enum {
    OOK_WIDTHS = 0, /* measure every pulse, believe the first frame without a wrong one */
    OOK_TWICE = 1,  /* the same, but two equal frames are needed */
    OOK_VOTE = 2    /* add up the signal inside every bit, all frames of a press vote */
};

typedef struct {
    /* settings */
    uint8_t mode, nbits;
    /* slicer */
    uint16_t last[4], sum;
    uint8_t li, level;
    int32_t hi, lo; /* level of the pulses and of the floor, 1/256 of a count */
    uint16_t run, high; /* length of this run and of the last pulse */
    uint16_t pulse, pause; /* the last pulse and pause without spikes */
    /* the frame that is being read */
    uint8_t busy, fly, gap; /* fly: started by the clock and not by a pause that was seen */
    uint8_t cell, checks, dark; /* dark: bits in a row without a pulse */
    uint16_t t;  /* unit T, 1/256 of a sample */
    int32_t pos; /* place inside the cell or the pause, 1/256 of a sample */
    int32_t head, mid, tail;
    int32_t frame[OOK_MAX_BITS];
    /* the press that is being read */
    int32_t vote[OOK_MAX_BITS];
    uint8_t frames, sent, proof;
    /* both count samples down to zero, so they never overflow */
    uint16_t quiet; /* until then the same code belongs to the same press */
    uint16_t fresh; /* TWICE: until then the last good frame may be the first one of two */
    /* result */
    uint8_t have, out_frames;
    uint16_t out_t;
    uint8_t bits[OOK_MAX_BITS];
} ook_t;

/* nbits: length of a frame, at most OOK_MAX_BITS */
void ook_init(ook_t *d, uint8_t mode, uint8_t nbits);

/* Takes one sample, 0 to 1023. Returns 1 when a new press is decoded: bits, out_frames and out_t are valid then. */
uint8_t ook_push(ook_t *d, uint16_t sample);

#endif
