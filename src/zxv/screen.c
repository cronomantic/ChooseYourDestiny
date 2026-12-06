/*
 * Choose Your Destiny - runtime for ZX-V: the screen.
 *
 * One surface, with a shadow (doc/dev/ZXV_TARGET_DESIGN.md §5.2):
 *  - what is seen is VRAM page 0, 4 bpp, every pixel with its own colour;
 *  - the shadow keeps, for every pixel, whether it is ink or paper (a 1 bpp
 *    bitmap, linear, 8 pixels per byte, bit 7 the leftmost) and, for every
 *    8x8 cell, its Spectrum attribute (FBPPPIII).
 * Text paints only the pixels it writes, with the current attribute: no
 * colour clash. The attribute commands (FILLATTR, PUTATTR, FADEOUT, FLASH)
 * recolour whole cells from the shadow, without touching the pixels, as the
 * manual promises.
 */
#include "cyd.h"

#define VRAM0       ((volatile uint32_t *)(uintptr_t)ZXV_VRAM0_BASE)
#define REG8(a)     (*(volatile uint8_t *)(uintptr_t)(a))
#define REG32(a)    (*(volatile uint32_t *)(uintptr_t)(a))

int SCR_W = 256, SCR_H = 192, SCR_COLS = 32, SCR_ROWS = 24;

static uint8_t s_bits[384 * 64];    /* 1 bpp shadow, SCR_H rows of SCR_COLS */
static uint8_t s_attr[48 * 64];     /* attribute per cell */
static uint32_t s_exp[256];         /* bit i of a byte -> nibble 7-i set */
static int s_flash_phase;

void scr_init(int mode)
{
    for (int b = 0; b < 256; b++) {
        uint32_t w = 0;
        for (int i = 0; i < 8; i++)
            if (b & (0x80 >> i))
                w |= 0xFu << (4 * i);
        s_exp[b] = w;
    }
    if (mode == 1) {
        SCR_W = 512; SCR_H = 384; SCR_COLS = 64; SCR_ROWS = 48;
    } else {
        SCR_W = 256; SCR_H = 192; SCR_COLS = 32; SCR_ROWS = 24;
    }
    zxv_set_mode(mode);
    zxv_set_page(0);
    for (int i = 0; i < SCR_H * SCR_COLS; i++)
        s_bits[i] = 0;
    for (int i = 0; i < SCR_ROWS * SCR_COLS; i++)
        s_attr[i] = 0x38;
    vram_guard();
    for (int i = 0; i < SCR_H * SCR_COLS; i++)
        VRAM0[i] = 0x77777777u;     /* paper 7, like the cleared Spectrum */
}

/*
 * Don't write to the page while it is being sent (spec §4.8): wait while
 * LINK_BUSY is set, and don't start a write too close to the next VBLANK.
 * Every write operation here is short (well under 1 ms).
 */
void vram_guard(void)
{
    for (;;) {
        if (REG32(ZXV_SV_SYSFLAGS) & ZXV_SYSF_LINK_BUSY)
            continue;
        if ((uint32_t)(zxv_time_us() - g_vbl_us) < 14000u)
            return;
        uint32_t c = g_vbl_count;
        while (c == g_vbl_count)
            (void)zxv_time_us();
    }
}

void scr_border(int c)
{
    REG8(ZXV_V_BORDER) = (uint8_t)c;
}

static inline int attr_ink(uint8_t a)
{
    int i = (a & 7) | ((a >> 3) & 8);
    int p = ((a >> 3) & 7) | ((a >> 3) & 8);
    return ((a & 0x80) && s_flash_phase) ? p : i;
}

static inline int attr_paper(uint8_t a)
{
    int i = (a & 7) | ((a >> 3) & 8);
    int p = ((a >> 3) & 7) | ((a >> 3) & 8);
    return ((a & 0x80) && s_flash_phase) ? i : p;
}

static inline uint32_t colour_word(int c)
{
    return (uint32_t)c * 0x11111111u;
}

/* Write a shadow byte (8 pixels at column cx, pixel row py): the bits of
 * `keep` stay as they were, the rest take `bits`, in the colours of attr. */
void scr_put_byte(int cx, int py, uint8_t bits, uint8_t keep, uint8_t attr)
{
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return;
    int i = py * SCR_COLS + cx;
    s_bits[i] = (uint8_t)((s_bits[i] & keep) | (bits & ~keep));
    uint32_t e = s_exp[bits];
    uint32_t colour = (colour_word(attr_ink(attr)) & e) | (colour_word(attr_paper(attr)) & ~e);
    uint32_t k = s_exp[keep];
    VRAM0[i] = (VRAM0[i] & k) | (colour & ~k);
}

static void recolour_cell(int cx, int cy)
{
    uint8_t a = s_attr[cy * SCR_COLS + cx];
    uint32_t ink = colour_word(attr_ink(a)), pap = colour_word(attr_paper(a));
    int i = cy * 8 * SCR_COLS + cx;
    for (int r = 0; r < 8; r++, i += SCR_COLS) {
        uint32_t e = s_exp[s_bits[i]];
        VRAM0[i] = (ink & e) | (pap & ~e);
    }
}

void scr_put_8x8(int cx, int cy, const uint8_t *glyph, uint8_t attr)
{
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    vram_guard();
    s_attr[cy * SCR_COLS + cx] = attr;
    for (int r = 0; r < 8; r++)
        scr_put_byte(cx, cy * 8 + r, glyph[r], 0, attr);
}

void scr_set_attr(int cx, int cy, uint8_t attr)
{
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    s_attr[cy * SCR_COLS + cx] = attr;
}

uint8_t scr_get_attr(int cx, int cy)
{
    return s_attr[cy * SCR_COLS + cx];
}

void scr_clear_rect(int cx, int cy, int w, int h, uint8_t attr)
{
    uint32_t pap = colour_word(attr_paper(attr));
    vram_guard();
    for (int y = cy; y < cy + h && y < SCR_ROWS; y++)
        for (int x = cx; x < cx + w && x < SCR_COLS; x++) {
            s_attr[y * SCR_COLS + x] = attr;
            int i = y * 8 * SCR_COLS + x;
            for (int r = 0; r < 8; r++, i += SCR_COLS) {
                s_bits[i] = 0;
                VRAM0[i] = pap;
            }
        }
}

/* Scrolls the rectangle of cells one character row up; the last row is left
 * with its pixels cleared (SCROLL_UP: the caller clears it with CLEAR_RECT). */
void scr_scroll_up(int cx, int cy, int w, int h)
{
    if (w <= 0 || h <= 0)
        return;
    if (cx + w > SCR_COLS)
        w = SCR_COLS - cx;
    vram_guard();
    int py0 = cy * 8, py1 = (cy + h - 1) * 8;
    for (int py = py0; py < py1; py++) {
        int d = py * SCR_COLS + cx, s = d + 8 * SCR_COLS;
        for (int x = 0; x < w; x++) {
            s_bits[d + x] = s_bits[s + x];
            VRAM0[d + x] = VRAM0[s + x];
        }
    }
    for (int y = cy; y < cy + h - 1; y++)
        for (int x = cx; x < cx + w; x++)
            s_attr[y * SCR_COLS + x] = s_attr[(y + 1) * SCR_COLS + x];
    for (int x = cx; x < cx + w; x++) {
        uint32_t pap = colour_word(attr_paper(s_attr[(cy + h - 1) * SCR_COLS + x]));
        int i = py1 * SCR_COLS + x;
        for (int r = 0; r < 8; r++, i += SCR_COLS) {
            s_bits[i] = 0;
            VRAM0[i] = pap;
        }
    }
}

void scr_fill_attr(int cx, int cy, int w, int h, uint8_t attr)
{
    vram_guard();
    for (int y = cy; y < cy + h; y++)
        for (int x = cx; x < cx + w; x++) {
            s_attr[y * SCR_COLS + x] = attr;
            recolour_cell(x, y);
        }
}

void scr_put_attr(int cx, int cy, uint8_t attr, uint8_t mask)
{
    uint8_t *p = &s_attr[cy * SCR_COLS + cx];
    *p = (uint8_t)((*p & ~mask) | (attr & mask));
    vram_guard();
    recolour_cell(cx, cy);
}

/* One FADEOUT step: INK and PAPER of every cell down by one, if not 0. */
void scr_fade_step(int cx, int cy, int w, int h)
{
    vram_guard();
    for (int y = cy; y < cy + h; y++)
        for (int x = cx; x < cx + w; x++) {
            uint8_t *p = &s_attr[y * SCR_COLS + x];
            uint8_t c = *p, d = 0;
            if (c & 0x07) d |= 0x01;
            if (c & 0x38) d |= 0x08;
            *p = (uint8_t)(c - d);
            recolour_cell(x, y);
        }
}

/* FLASH: ink and paper swap every 16 frames of 50 Hz, like the ULA. */
void scr_flash_update(void)
{
    int phase = (g_frames >> 4) & 1;
    if (phase == s_flash_phase)
        return;
    s_flash_phase = phase;
    int any = 0;
    for (int i = 0; i < SCR_ROWS * SCR_COLS; i++)
        if (s_attr[i] & 0x80) {
            any = 1;
            break;
        }
    if (!any)
        return;
    vram_guard();
    for (int y = 0; y < SCR_ROWS; y++)
        for (int x = 0; x < SCR_COLS; x++)
            if (s_attr[y * SCR_COLS + x] & 0x80)
                recolour_cell(x, y);
}
