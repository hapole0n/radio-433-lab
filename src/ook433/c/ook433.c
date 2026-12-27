#include "ook433.h"
#include <string.h>

/* Right shifts of negative numbers have to round down, as gcc and clang do it. decoder.py counts on the same. */

#define T_MIN 3 /* samples, 150 us */
#define T_MAX 24 /* samples, 1200 us */
#define GOOD 34 /* a frame counts when 34 of its 48 checks are right, tossed coins reach that once in 360 tries */
#define SURE 24 /* checks above GOOD that end the wait for more frames */
#define ENOUGH 8 /* the same when no more frames come */

static uint16_t two_frames(const ook_t *d) /* in samples */
{
    return (uint16_t)(((uint32_t)d->t * (32u + 4u * d->nbits)) >> 7);
}

static uint8_t emit(ook_t *d, const uint8_t *bits, uint8_t frames)
{
    uint8_t same = d->have && d->quiet && memcmp(d->bits, bits, d->nbits) == 0;
    d->quiet = two_frames(d);
    if (same) return 0;
    memcpy(d->bits, bits, d->nbits);
    d->have = 1;
    d->out_frames = frames;
    d->out_t = d->t;
    return 1;
}

static void clear_vote(ook_t *d)
{
    d->frames = d->proof = 0;
    memset(d->vote, 0, sizeof d->vote);
}

/* Says the result of the vote, unless a bit has less than a quarter of the average vote. */
static uint8_t speak(ook_t *d)
{
    uint8_t b[OOK_MAX_BITS], i, n = d->frames;
    int32_t sum = 0, least = INT32_MAX;
    for (i = 0; i < d->nbits; i++) {
        int32_t v = d->vote[i], a = v < 0 ? -v : v;
        b[i] = v > 0;
        sum += a >> 4;
        if (a < least) least = a;
    }
    if ((least >> 4) * 4 < sum / d->nbits) return 0;
    d->sent = 1;
    clear_vote(d);
    return emit(d, b, n);
}

static uint8_t end_press(ook_t *d)
{
    uint8_t r = d->frames && !d->sent && d->proof >= ENOUGH ? speak(d) : 0;
    clear_vote(d);
    d->sent = 0;
    return r;
}

static void start_frame(ook_t *d, uint8_t fly)
{
    d->busy = 1;
    d->fly = fly;
    d->gap = d->cell = d->checks = d->dark = 0;
    d->head = d->mid = d->tail = 0;
}

/* The pause before a frame lasts 31 T and no pause inside a frame lasts more than 3 T, so its length alone gives T. */
static uint16_t sync_unit(uint16_t h, uint16_t l)
{
    uint32_t t = (uint32_t)l * 256 / 31;
    if (l < 31 * T_MIN || l > 31 * T_MAX) return 0;
    if ((uint32_t)h * 1280 < t * 2) return 0; /* the pulse before it was only a spike */
    return (uint16_t)t;
}

/* Looks for the pause before a frame. A pulse much shorter than the pauses on both sides of it is a spike of noise,
 * and the pause goes on behind it. */
static uint16_t pause_ends(ook_t *d, uint16_t h, uint16_t l)
{
    uint16_t t;
    if (h < 1000 && h * 8u <= d->pause && h * 8u <= l && d->pause < 1000) {
        d->pause += h + l;
        t = sync_unit(d->pulse, d->pause);
        if (t) return t;
    }
    d->pulse = h;
    d->pause = l;
    return sync_unit(h, l);
}

/* WIDTHS and TWICE: one pulse and one pause. `open` means that the pause still goes on. */
static uint8_t widths_pair(ook_t *d, uint16_t h, uint16_t l, uint8_t open)
{
    uint32_t c = ((uint32_t)h + l) * 256, h256 = (uint32_t)h * 256, t = d->t;
    uint8_t b[OOK_MAX_BITS], i, equal = d->fresh > 0;
    if (open ? h256 > 4 * t : (c * 4 < 11 * t || c * 4 > 21 * t)) {
        d->busy = 0;
        return 0;
    }
    d->frame[d->cell++] = open ? h256 > 2 * t : h > l;
    if (d->cell < d->nbits) return 0;
    d->busy = 0;
    for (i = 0; i < d->nbits; i++) {
        b[i] = (uint8_t)d->frame[i];
        if (d->vote[i] != d->frame[i]) equal = 0;
        d->vote[i] = d->frame[i];
    }
    d->fresh = two_frames(d);
    if (d->mode == OOK_TWICE && !equal) return 0;
    return emit(d, b, d->mode == OOK_TWICE ? 2 : 1);
}

/* VOTE: the frame is over. Its first and last quarters say whether it was a frame at all. */
static uint8_t end_frame(ook_t *d)
{
    uint8_t score = (uint8_t)((uint16_t)d->checks * 24 / d->nbits), i, other = 0;
    int32_t mean = 0;
    d->gap = 1;
    if (score < GOOD) {
        d->busy = 0;
        return end_press(d);
    }
    /* one bit much stronger than the others: another remote has begun to send, the frame is a mixture */
    for (i = 0; i < d->nbits; i++) mean += d->frame[i] < 0 ? -d->frame[i] : d->frame[i];
    mean /= d->nbits;
    for (i = 0; i < d->nbits; i++) {
        int32_t v = d->frame[i];
        if (v > 2 * mean || v < -2 * mean) return 0;
    }
    /* a frame has at most one vote for every bit, and less than one for a weak bit */
    for (i = 0; i < d->nbits; i++) {
        int32_t v = d->frame[i];
        d->vote[i] += v > mean ? mean : v < -mean ? -mean : v;
        other += (v > 0) != d->bits[i];
    }
    /* nearly the code that was said a moment ago: the button is still pressed */
    if (d->quiet && other <= d->nbits / 8) d->quiet = two_frames(d);
    d->frames++;
    d->proof += score - GOOD;
    if (d->frames == 16) return end_press(d);
    return d->proof >= SURE ? speak(d) : 0;
}

/* VOTE: moves the clock by one sample. `above` is its distance from the middle, `rise` says that a pulse begins. */
static uint8_t clock_step(ook_t *d, int16_t above, uint8_t rise)
{
    int32_t t = d->t;
    if (d->gap) {
        d->pos += 256;
        if (d->pos >= 32 * t) {
            d->pos -= 32 * t;
            start_frame(d, 1);
        }
        return 0;
    }
    if (rise && (d->pos || d->cell)) { /* every bit begins with a pulse: pull the clock half way towards it */
        if (d->pos * 4 < 3 * t) d->pos -= d->pos >> 1;
        else if ((4 * t - d->pos) * 4 < 3 * t) d->pos += (4 * t - d->pos) >> 1;
    }
    if (d->pos < t) d->head += above;
    else if (d->pos < 3 * t) d->mid += above;
    else d->tail += above;
    d->pos += 256;
    if (d->pos < 4 * t) return 0;
    d->pos -= 4 * t;
    if (d->head > 0) d->dark = 0;
    else if (++d->dark == 4) { /* every bit begins with a pulse: this is silence and not a frame */
        d->busy = 0;
        return end_press(d);
    }
    d->frame[d->cell++] = d->mid;
    d->checks += (d->head > 0) + (d->tail < 0);
    d->head = d->mid = d->tail = 0;
    return d->cell == d->nbits ? end_frame(d) : 0;
}

uint8_t ook_push(ook_t *d, uint16_t x)
{
    int32_t v, mid, hyst;
    uint8_t rise = 0, r = 0;
    if (d->quiet) d->quiet--;
    if (d->fresh) d->fresh--;
    if (x > 1023) x = 1023;
    d->sum += x - d->last[d->li]; /* the last four samples, a pulse of T = 3 still fills them nearly */
    d->last[d->li] = x;
    d->li = (d->li + 1) & 3;
    v = (int32_t)((uint32_t)d->sum << 8);
    /* automatic level: both sides follow a new extreme quickly and forget it slowly */
    mid = v - d->hi;
    d->hi += mid > 0 ? mid >> 2 : (mid >> 8) >> 2;
    mid = v - d->lo;
    d->lo += mid < 0 ? mid >> 2 : (mid >> 8) >> 2;
    mid = (d->hi + d->lo) >> 1;
    hyst = (d->hi - d->lo) >> 4;
    if (d->run < 60000u) d->run++;
    if (d->level && v < mid - hyst) {
        d->level = 0;
        d->high = d->run;
        d->run = 0;
    } else if (!d->level && v > mid + hyst) {
        uint16_t h = d->high, l = d->run, t = pause_ends(d, h, l);
        d->level = rise = 1;
        d->run = 0;
        if (d->mode != OOK_VOTE) {
            if (t) {
                d->t = t;
                start_frame(d, 0);
            } else if (d->busy) {
                r = widths_pair(d, h, l, 0);
            }
        } else if (t) {
            int32_t off = 32 * (int32_t)d->t - d->pos;
            uint8_t waiting = d->busy && d->gap, just_flew = d->busy && d->fly && !d->cell;
            /* a spike in the pause between two frames is not a new beginning */
            if (!waiting || (off < 2 * (int32_t)d->t && -off < 2 * (int32_t)d->t)) {
                if (d->busy && !waiting && !just_flew) r = end_press(d);
                d->t = t;
                d->pos = 0;
                start_frame(d, 0);
            }
        }
    }
    if (d->mode == OOK_VOTE) return d->busy ? r | clock_step(d, (int16_t)((v - mid) >> 8), rise) : r;
    /* nothing comes after the last frame that would end its last pause */
    if (d->busy && !d->level && d->cell == d->nbits - 1 && (uint32_t)d->run * 512 > 3 * (uint32_t)d->t)
        r = widths_pair(d, d->high, d->run, 1);
    return r;
}

void ook_init(ook_t *d, uint8_t mode, uint8_t nbits)
{
    memset(d, 0, sizeof *d);
    d->mode = mode;
    d->nbits = nbits && nbits <= OOK_MAX_BITS ? nbits : OOK_MAX_BITS;
}
