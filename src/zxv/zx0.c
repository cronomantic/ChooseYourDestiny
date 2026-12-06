/*
 * Choose Your Destiny - runtime for ZX-V: ZX0 decompression.
 *
 * The format of the engine's pictures (.csc) and of dzx0_turbo.asm: ZX0 as
 * pyZX0 writes it (not the classic one). Decompresses straight into the
 * destination, like the Z80 routine.
 */
#include "cyd.h"

typedef struct {
    const uint8_t *in, *end;
    uint8_t mask, value, last;
    int backtrack;
} zx0_reader;

static int rd_byte(zx0_reader *r)
{
    if (r->in >= r->end)
        return -1;
    r->last = *r->in++;
    return r->last;
}

static int rd_bit(zx0_reader *r)
{
    if (r->backtrack) {
        r->backtrack = 0;
        return r->last & 1;
    }
    r->mask >>= 1;
    if (!r->mask) {
        r->mask = 0x80;
        int b = rd_byte(r);
        if (b < 0)
            return -1;
        r->value = (uint8_t)b;
    }
    return (r->value & r->mask) ? 1 : 0;
}

/* Interlaced Elias gamma; -1 if the stream ends. */
static int rd_elias(zx0_reader *r, int inverted)
{
    int value = 1;
    for (;;) {
        int b = rd_bit(r);
        if (b < 0)
            return -1;
        if (b)
            return value;
        b = rd_bit(r);
        if (b < 0 || value > 0x7FFFFF)
            return -1;
        value = (value << 1) | (b ^ inverted);
    }
}

/* Decompresses the stream at in (in_len bytes at most) into out (out_max
 * bytes at most). Returns the bytes written, or -1 if the stream is broken;
 * *used, if not NULL, gets the compressed bytes it took. */
int zx0_decompress(const uint8_t *in, uint32_t in_len, uint8_t *out, uint32_t out_max,
                   uint32_t *used)
{
    zx0_reader r = { in, in + in_len, 0, 0, 0, 0 };
    uint32_t n = 0, last_offset = 1;
    enum { LITERALS, LAST, NEW } state = LITERALS;
    for (;;) {
        int len;
        if (state == LITERALS) {
            len = rd_elias(&r, 0);
            if (len < 0 || n + (uint32_t)len > out_max)
                return -1;
            while (len--) {
                int b = rd_byte(&r);
                if (b < 0)
                    return -1;
                out[n++] = (uint8_t)b;
            }
            int b = rd_bit(&r);
            if (b < 0)
                return -1;
            state = b ? NEW : LAST;
            continue;
        }
        if (state == NEW) {
            int msb = rd_elias(&r, 1);
            if (msb < 0)
                return -1;
            if (msb == 256) {
                if (used)
                    *used = (uint32_t)(r.in - in);
                return (int)n;
            }
            int lsb = rd_byte(&r);
            if (lsb < 0)
                return -1;
            last_offset = (uint32_t)msb * 128u - (uint32_t)(lsb >> 1);
            r.backtrack = 1;
            len = rd_elias(&r, 0);
            if (len < 0)
                return -1;
            len++;
        } else {
            len = rd_elias(&r, 0);
            if (len < 0)
                return -1;
        }
        if (last_offset == 0 || last_offset > n || n + (uint32_t)len > out_max)
            return -1;
        while (len--) {
            out[n] = out[n - last_offset];
            n++;
        }
        int b = rd_bit(&r);
        if (b < 0)
            return -1;
        state = b ? NEW : LITERALS;
    }
}
