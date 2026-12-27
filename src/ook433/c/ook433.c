#include "ook433.h"
#include <string.h>

/* Right shifts of negative numbers have to round down, as gcc and clang do. decoder.py does the same. */

static uint8_t emit(ook_t *d, const uint8_t *bits, uint8_t frames)
{
    uint8_t same = d->have_last && memcmp(d->bits, bits, d->nbits) == 0 && (int32_t)(d->now - d->quiet) < 0;
    uint32_t len = ((uint32_t)d->t * (32u + 4u * d->nbits)) >> 8;
    d->quiet = d->now + 2 * len;
    if (same) return 0;
    memcpy(d->bits, bits, d->nbits);
    d->have_last = 1;
    d->out_frames = frames;
    d->out_t = d->t;
    return 1;
}

static void start_frame(ook_t *d, uint8_t fly)
{
    d->busy = 1;
    d->fly = fly;
    d->gap = 0;
    d->cell = 0;
    d->checks = 0;
    d->head = d->mid = d->tail = 0;
}

static uint8_t speak(ook_t *d)
{
    uint8_t b[OOK_MAX_BITS], i;
    for (i = 0; i < d->nbits; i++) b[i] = d->vote[i] > 0;
    d->sent = 1;
    return emit(d, b, d->frames);
}

static uint8_t end_press(ook_t *d)
{
    uint8_t r = 0;
    if (d->frames && !d->sent && d->proof >= 8) r = speak(d);
    d->frames = 0;
    d->sent = 0;
    d->proof = 0;
    memset(d->vote, 0, sizeof d->vote);
    return r;
}

/* A short pulse and a pause about 31 times longer: T in 1/256 of a sample, or 0. */
static uint16_t sync_unit(const ook_t *d, uint16_t h, uint16_t l)
{
    uint32_t t = ((uint32_t)h + l) * 8, h256 = (uint32_t)h * 256;
    if (h < 2 || h > 40 || l < 16u * h) return 0;
    if (d->t_fixed) {
        uint32_t f = (uint32_t)d->t_fixed * 256;
        if (t * 4 < f * 3 || t * 4 > f * 5) return 0;
        t = f;
    }
    if (t < 3 * 256 || t > 24 * 256) return 0;
    if (h256 * 5 < t * 2 || h256 * 5 > t * 12) return 0;
    return (uint16_t)t;
}

static uint8_t widths_pair(ook_t *d, uint16_t h, uint16_t l, uint8_t open)
{
    uint32_t c = ((uint32_t)h + l) * 256, t = d->t;
    if (open ? (uint32_t)h * 256 > 4 * t : (c * 4 < 11 * t || c * 4 > 21 * t)) {
        d->busy = 0;
        return 0;
    }
    d->frame[d->cell++] = open ? (uint32_t)h * 256 > 2 * t : h > l;
    if (d->cell < d->nbits) return 0;
    d->busy = 0;
    {
        uint8_t b[OOK_MAX_BITS], i;
        for (i = 0; i < d->nbits; i++) b[i] = (uint8_t)d->frame[i];
        return emit(d, b, 1);
    }
}

static uint8_t end_frame(ook_t *d)
{
    uint8_t score = (uint8_t)((uint16_t)d->checks * 24 / d->nbits), i;
    d->gap = 1;
    if (score < 34) {
        d->busy = 0;
        return end_press(d);
    }
    for (i = 0; i < d->nbits; i++) d->vote[i] += d->frame[i];
    if (d->frames < 255) d->frames++;
    if (d->proof < 1000) d->proof += score - 34;
    if (d->sent) {
        d->quiet = d->now + ((2 * (uint32_t)d->t * (32u + 4u * d->nbits)) >> 8);
        return 0;
    }
    return d->proof >= 24 ? speak(d) : 0;
}

uint8_t ook_push(ook_t *d, uint16_t x)
{
    int32_t v, v256, mid, hyst, t;
    uint8_t i, rise = 0, r = 0;
    d->now++;
    d->last[d->li] = x;
    d->li = (d->li + 1) & 3;
    v = (int32_t)d->last[0] + d->last[1] + d->last[2] + d->last[3];
    v256 = v * 256;
    /* automatic gain: both levels follow a new extreme quickly and forget it slowly */
    d->hi += v256 > d->hi ? (v256 - d->hi) >> 2 : (v256 - d->hi) >> 10;
    d->lo += v256 < d->lo ? (v256 - d->lo) >> 2 : (v256 - d->lo) >> 10;
    mid = (d->hi + d->lo) >> 1;
    hyst = (d->hi - d->lo) >> 4;
    if (d->run < 60000) d->run++;
    if (d->level && v256 < mid - hyst) {
        d->level = 0;
        d->high = d->run;
        d->run = 0;
    } else if (!d->level && v256 > mid + hyst) {
        uint16_t h = d->high, l = d->run, t_new = sync_unit(d, h, l);
        d->level = 1;
        d->run = 0;
        rise = 1;
        if (t_new) {
            int32_t due = 32 * (int32_t)d->t, off = due - d->pos;
            uint8_t follows = d->busy && d->gap && off < 2 * (int32_t)d->t && -off < 2 * (int32_t)d->t;
            if (d->mode == OOK_VOTE && d->busy && !follows) {
                /* a frame that starts one gap ago by the clock alone is the same press as well */
                if (!(d->fly && d->cell == 0)) r = end_press(d);
            }
            d->t = t_new;
            d->pos = 0;
            start_frame(d, 0);
        } else if (d->mode == OOK_WIDTHS && d->busy) {
            r = widths_pair(d, h, l, 0);
        }
    }
    if (d->mode == OOK_WIDTHS) {
        /* nothing comes after the last frame that could close its last pause */
        if (d->busy && !d->level && d->cell == d->nbits - 1 && (uint32_t)d->run * 512 > 3 * (uint32_t)d->t)
            r = widths_pair(d, d->high, d->run, 1);
        return r;
    }
    if (!d->busy) return r;
    t = d->t;
    if (rise && !d->gap && (d->pos || d->cell)) { /* pull the clock towards the edge */
        if (d->pos * 4 < 3 * t) d->pos -= d->pos >> 1;
        else if ((4 * t - d->pos) * 4 < 3 * t) d->pos += (4 * t - d->pos) >> 1;
    }
    if (!d->gap) {
        int32_t s = (v256 - mid) >> 8;
        if (d->pos < t) d->head += s;
        else if (d->pos < 3 * t) d->mid += s;
        else d->tail += s;
    }
    d->pos += 256;
    if (d->gap) {
        if (d->pos >= 32 * t) {
            d->pos -= 32 * t;
            start_frame(d, 1);
        }
    } else if (d->pos >= 4 * t) {
        d->pos -= 4 * t;
        i = d->cell++;
        d->frame[i] = d->mid;
        d->checks += (d->head > 0) + (d->tail < 0);
        d->head = d->mid = d->tail = 0;
        if (d->cell == d->nbits) r |= end_frame(d);
    }
    return r;
}

void ook_init(ook_t *d, uint8_t mode, uint8_t nbits, uint8_t t_fixed)
{
    memset(d, 0, sizeof *d);
    d->mode = mode;
    d->nbits = nbits;
    d->t_fixed = t_fixed;
}
