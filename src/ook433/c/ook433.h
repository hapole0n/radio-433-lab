/* Decoder for simple 433 MHz remotes (EV1527 and PT2262 timing), one sample at a time, integers only.
 * Samples are the 10 bit envelope of the received signal, taken every 50 us. */
#ifndef OOK433_H
#define OOK433_H
#include <stdint.h>

#ifndef OOK_MAX_BITS
#define OOK_MAX_BITS 24
#endif

enum { OOK_WIDTHS = 0, OOK_VOTE = 1 };

typedef struct {
    /* settings */
    uint8_t mode, nbits;
    uint8_t t_fixed; /* 0: measure the unit T in every frame, otherwise T in samples */
    /* slicer */
    uint16_t last[4];
    uint8_t li, level;
    int32_t hi, lo; /* levels of pulse and floor, 1/256 of a count */
    /* widths of the runs */
    uint16_t run, high;
    uint32_t now;
    /* frame */
    uint8_t busy, fly, gap;
    uint16_t t;  /* unit T, 1/256 of a sample */
    int32_t pos; /* place inside the cell or the gap, 1/256 of a sample */
    uint8_t cell, checks;
    int32_t head, mid, tail;
    int32_t frame[OOK_MAX_BITS];
    /* press */
    int32_t vote[OOK_MAX_BITS];
    uint8_t frames, sent;
    uint16_t proof;
    uint32_t quiet; /* the same code before this moment belongs to the same press */
    uint8_t bits[OOK_MAX_BITS], have_last;
    /* result */
    uint8_t out_frames;
    uint16_t out_t;
} ook_t;

void ook_init(ook_t *d, uint8_t mode, uint8_t nbits, uint8_t t_fixed);
/* Takes one sample. Returns 1 when a new press is decoded: d->bits, d->out_frames, d->out_t are valid then. */
uint8_t ook_push(ook_t *d, uint16_t sample);
#endif
