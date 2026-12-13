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
 * manual promises. Cells painted from a picture without colour clash (a PNG)
 * are "native": they have no ink and paper, and those commands leave them.
 *
 * The picture store (SCREEN_BUFFER_PXL/ATT of the Z80 engine, the source of
 * DISPLAY and BLIT) holds either a Spectrum picture (bits + attributes) or a
 * native one (4 bpp). In mode 0 it lives in VRAM page 1, which is never
 * shown; in mode 1 the 4 bpp part fills page 1 and the rest is in the pool.
 */
#include "cyd.h"

#define VRAM0       ((volatile uint32_t *)(uintptr_t)ZXV_VRAM0_BASE)
#define REG8(a)     (*(volatile uint8_t *)(uintptr_t)(a))
#define REG32(a)    (*(volatile uint32_t *)(uintptr_t)(a))

int SCR_W = 256, SCR_H = 192, SCR_COLS = 32, SCR_ROWS = 24;

static uint8_t s_bits[384 * 64];    /* 1 bpp shadow, SCR_H rows of SCR_COLS */
static attr_t s_attr[48 * 64];      /* attribute per cell */
static uint8_t s_native[48 * 64];   /* 1: the cell came from a native picture */

#define VRAM1       ((uint8_t *)(uintptr_t)ZXV_VRAM1_BASE)
#define PAGE_SIZE   (96u * 1024u)

/* The picture store */
static uint32_t *s_img_pix;         /* 4 bpp, SCR_H rows of SCR_COLS words */
static uint8_t *s_img_bits;         /* 1 bpp, SCR_H rows of SCR_COLS */
static uint8_t *s_img_attr;         /* attributes, right after the bits */
static uint32_t s_vram1_used;
static int s_img_kind = IMG_SPECTRUM;
static int s_img_lines, s_img_att_rows;
static int s_img_cols;               /* its width in cells: what DISPLAY covers */
static int s_img_flags;
static uint16_t s_img_palette[16];
static int s_custom_palette;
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
    /* With a loading screen the ROM has already set the mode and shows it:
     * leave it until the program clears the screen (INIT_WIN). */
    int keep = (g_meta->flags & CYD_META_F_LOADSCR) && REG8(ZXV_V_MODE) == mode;
    if (!keep) {
        zxv_set_mode(mode);
        zxv_set_page(0);
    }
    for (int i = 0; i < SCR_H * SCR_COLS; i++)
        s_bits[i] = 0;
    for (int i = 0; i < SCR_ROWS * SCR_COLS; i++) {
        s_attr[i] = 0x38;
        s_native[i] = 0;
    }
    if (!keep) {
        vram_guard();
        for (int i = 0; i < SCR_H * SCR_COLS; i++)
            VRAM0[i] = 0x77777777u; /* paper 7, like the cleared Spectrum */
    }
    /* The picture store */
    uint32_t pix = (uint32_t)SCR_H * SCR_COLS * 4u;
    uint32_t sh = (uint32_t)SCR_H * SCR_COLS + (uint32_t)SCR_ROWS * SCR_COLS;
    s_img_pix = (uint32_t *)(void *)VRAM1;
    if (pix + sh <= PAGE_SIZE) {
        s_img_bits = VRAM1 + pix;
        s_vram1_used = (pix + sh + 0x3FFFu) & ~0x3FFFu;     /* 16 KB slots */
    } else {
        s_img_bits = pool_alloc(sh);
        s_vram1_used = PAGE_SIZE;
    }
    s_img_attr = s_img_bits + SCR_H * SCR_COLS;
    for (uint32_t i = 0; i < sh; i++)
        s_img_bits[i] = 0;
    for (int i = 0; i < SCR_H * SCR_COLS; i++)
        s_img_pix[i] = 0;
}

uint8_t *scr_vram1_free(void)
{
    return VRAM1 + s_vram1_used;
}

uint32_t scr_vram1_free_size(void)
{
    return PAGE_SIZE - s_vram1_used;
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

/* The colour index (0-15) of ink and paper: bright as on the Spectrum, or
 * 8-15 of their own (ATTR_INK_HI / ATTR_PAPER_HI). */
static inline int attr_ink(attr_t a)
{
    int i = (a & 7) | ((a & (0x40 | ATTR_INK_HI)) ? 8 : 0);
    int p = ((a >> 3) & 7) | ((a & (0x40 | ATTR_PAPER_HI)) ? 8 : 0);
    return ((a & 0x80) && s_flash_phase) ? p : i;
}

static inline int attr_paper(attr_t a)
{
    int i = (a & 7) | ((a & (0x40 | ATTR_INK_HI)) ? 8 : 0);
    int p = ((a >> 3) & 7) | ((a & (0x40 | ATTR_PAPER_HI)) ? 8 : 0);
    return ((a & 0x80) && s_flash_phase) ? i : p;
}

static inline uint32_t colour_word(int c)
{
    return (uint32_t)c * 0x11111111u;
}

/* Write a shadow byte (8 pixels at column cx, pixel row py): the bits of
 * `keep` stay as they were, the rest take `bits`, in the colours of attr. */
void scr_put_byte(int cx, int py, uint8_t bits, uint8_t keep, attr_t attr)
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
    if (s_native[cy * SCR_COLS + cx])
        return;
    attr_t a = s_attr[cy * SCR_COLS + cx];
    uint32_t ink = colour_word(attr_ink(a)), pap = colour_word(attr_paper(a));
    int i = cy * 8 * SCR_COLS + cx;
    for (int r = 0; r < 8; r++, i += SCR_COLS) {
        uint32_t e = s_exp[s_bits[i]];
        VRAM0[i] = (ink & e) | (pap & ~e);
    }
}

void scr_put_8x8(int cx, int cy, const uint8_t *glyph, attr_t attr)
{
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    vram_guard();
    s_attr[cy * SCR_COLS + cx] = attr;
    s_native[cy * SCR_COLS + cx] = 0;
    for (int r = 0; r < 8; r++)
        scr_put_byte(cx, cy * 8 + r, glyph[r], 0, attr);
}

void scr_set_attr(int cx, int cy, attr_t attr)
{
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    s_attr[cy * SCR_COLS + cx] = attr;
}

/* GETATTR: the Spectrum's byte; ink or paper 8-15 count as BRIGHT. */
uint8_t scr_get_attr(int cx, int cy)
{
    attr_t a = s_attr[cy * SCR_COLS + cx];
    return (uint8_t)((a & 0xFF) | ((a & (ATTR_INK_HI | ATTR_PAPER_HI)) ? 0x40 : 0));
}

void scr_clear_rect(int cx, int cy, int w, int h, attr_t attr)
{
    uint32_t pap = colour_word(attr_paper(attr));
    vram_guard();
    for (int y = cy; y < cy + h && y < SCR_ROWS; y++)
        for (int x = cx; x < cx + w && x < SCR_COLS; x++) {
            s_attr[y * SCR_COLS + x] = attr;
            s_native[y * SCR_COLS + x] = 0;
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
        for (int x = cx; x < cx + w; x++) {
            s_attr[y * SCR_COLS + x] = s_attr[(y + 1) * SCR_COLS + x];
            s_native[y * SCR_COLS + x] = s_native[(y + 1) * SCR_COLS + x];
        }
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
    /* The Spectrum's byte under the mask; a new ink or paper drops its 8-15. */
    attr_t *p = &s_attr[cy * SCR_COLS + cx];
    attr_t hi = *p & (ATTR_INK_HI | ATTR_PAPER_HI);
    if (mask & 0x07)
        hi &= ~ATTR_INK_HI;
    if (mask & 0x38)
        hi &= ~ATTR_PAPER_HI;
    *p = (attr_t)((*p & 0xFF & ~mask) | (attr & mask) | hi);
    vram_guard();
    recolour_cell(cx, cy);
}

/* One FADEOUT step: INK and PAPER of every cell down by one, if not 0. */
void scr_fade_step(int cx, int cy, int w, int h)
{
    vram_guard();
    for (int y = cy; y < cy + h; y++)
        for (int x = cx; x < cx + w; x++) {
            if (s_native[y * SCR_COLS + x])
                continue;
            attr_t *p = &s_attr[y * SCR_COLS + x];
            attr_t c = *p, d = 0;
            if (c & 0x07) d |= 0x01;
            if (c & 0x38) d |= 0x08;
            *p = (attr_t)(c - d);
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

/* ----------------------------------------------------------- pictures -- */

/*
 * The colours of table 0. s_pal is what the screen should show: the
 * adventure's own (s_user, the standard ones changed by PALETTE) or those of
 * the last native picture DISPLAYed with a palette. After FADEOUT of one
 * operand the table stays black (s_faded) until FADEIN, whatever changes.
 */
static uint16_t s_user[16] = {
    0x0000, 0x001B, 0xD800, 0xD81B, 0x06C0, 0x06DB, 0xDEC0, 0xDEDB,
    0x0000, 0x001F, 0xF800, 0xF81F, 0x07E0, 0x07FF, 0xFFE0, 0xFFFF,
};
static uint16_t s_pal[16] = {
    0x0000, 0x001B, 0xD800, 0xD81B, 0x06C0, 0x06DB, 0xDEC0, 0xDEDB,
    0x0000, 0x001F, 0xF800, 0xF81F, 0x07E0, 0x07FF, 0xFFE0, 0xFFFF,
};
static int s_faded;

static void write_palette(const uint16_t *pal)
{
    volatile uint16_t *p = (volatile uint16_t *)(uintptr_t)ZXV_PALETTE(0);
    for (int i = 0; i < 16; i++)
        p[i] = pal[i];
}

static void set_palette(const uint16_t *pal)
{
    for (int i = 0; i < 16; i++)
        s_pal[i] = pal[i];
    if (!s_faded)
        write_palette(s_pal);
}

/* PALETTE n, r, g, b: a colour of the adventure, on screen at once. */
void scr_palette(int n, uint16_t rgb565)
{
    n &= 15;
    s_user[n] = rgb565;
    s_pal[n] = rgb565;
    if (!s_faded)
        write_palette(s_pal);
}

/* a + (b - a) * k / n in each component of RGB565, rounded. */
static uint16_t mix565(uint16_t a, uint16_t b, int k, int n)
{
    static const int SHIFT[3] = { 11, 5, 0 }, MASK[3] = { 31, 63, 31 };
    uint16_t r = 0;
    for (int c = 0; c < 3; c++) {
        int x = (a >> SHIFT[c]) & MASK[c], y = (b >> SHIFT[c]) & MASK[c];
        int d = (y - x) * k;
        int v = x + (d >= 0 ? (d + n / 2) / n : -((-d + n / 2) / n));
        r |= (uint16_t)(v << SHIFT[c]);
    }
    return r;
}

/* FADEOUT frames (in = 0): table 0 to black; FADEIN frames (in = 1): from
 * black to the colours it should have. One step a frame (50 Hz); waits for
 * the end, as the Spectrum's FADEOUT. */
void scr_palette_fade(int in, int frames)
{
    static const uint16_t BLACK[16];
    uint16_t now[16];
    if (in && !s_faded)
        return;
    if (!in && s_faded)
        return;
    const uint16_t *from = in ? BLACK : s_pal, *to = in ? s_pal : BLACK;
    for (int k = 1; k <= frames; k++) {
        for (int i = 0; i < 16; i++)
            now[i] = mix565(from[i], to[i], k, frames);
        halt();
        write_palette(now);
    }
    s_faded = !in;
    write_palette(to);
}

/* PICTURE of a native picture (a PNG), first half: its header; clears the
 * store and says where its data goes and how much room it has. */
uint8_t *scr_img_prepare(const uint8_t *head, uint32_t *max)
{
    s_img_kind = head[0];
    s_img_lines = head[2] | head[3] << 8;
    s_img_att_rows = head[4] | head[5] << 8;
    s_img_flags = head[6];
    /* Its width in cells (0 in the .zxv of before: the whole store). */
    s_img_cols = head[7] && head[7] < SCR_COLS ? head[7] : SCR_COLS;
    for (int i = 0; i < 16; i++)
        s_img_palette[i] = (uint16_t)(head[8 + 2 * i] | head[9 + 2 * i] << 8);
    if (head[1] != SCR_COLS)
        sys_error(1);
    uint32_t sh = (uint32_t)SCR_H * SCR_COLS + (uint32_t)SCR_ROWS * SCR_COLS;
    for (uint32_t i = 0; i < sh; i++)
        s_img_bits[i] = 0;
    for (int i = 0; i < SCR_H * SCR_COLS; i++)
        s_img_pix[i] = 0;
    if (s_img_kind == IMG_NATIVE) {
        *max = (uint32_t)SCR_H * SCR_COLS * 4u;
        return (uint8_t *)s_img_pix;
    }
    *max = sh;
    return s_img_bits;
}

static uint8_t rev8(uint8_t b)
{
    b = (uint8_t)((b & 0xF0) >> 4 | (b & 0x0F) << 4);
    b = (uint8_t)((b & 0xCC) >> 2 | (b & 0x33) << 2);
    return (uint8_t)((b & 0xAA) >> 1 | (b & 0x55) << 1);
}

/* PICTURE of a Spectrum picture: IMG_LOAD of screen_manager_tape.asm with
 * the engine's .csc as it is: [size(2)][lines][attribute rows | mirror bit]
 * [ZX0 pixels: 32 bytes per line, linear][ZX0 attributes]. Clears the store
 * (CLS_BUFFER), decompresses, and rebuilds the right half of a mirrored one. */
int scr_img_csc(const uint8_t *csc, uint32_t len)
{
    if (len < 6)
        return -1;
    int lines = csc[2], att = csc[3];
    int rows = att & 0x7F;
    uint32_t sh = (uint32_t)SCR_H * SCR_COLS + (uint32_t)SCR_ROWS * SCR_COLS;
    for (uint32_t i = 0; i < sh; i++)
        s_img_bits[i] = 0;
    /* Decompress into the (unused) 4 bpp part of the store, then place it
     * with the store's width: 32 columns in mode 0, 64 in mode 1. */
    uint8_t *tmp = (uint8_t *)s_img_pix;
    for (int i = 0; i < 32 * 192 + 32 * 24; i++)
        tmp[i] = 0;
    uint32_t used;
    if (zx0_decompress(csc + 4, len - 4, tmp, 32 * 192, &used) < 0)
        return -1;
    if (zx0_decompress(csc + 4 + used, len - 4 - used, tmp + 32 * 192, 32 * 24, NULL) < 0)
        return -1;
    uint8_t *pix = tmp, *attrs = tmp + 32 * 192;
    if (att & 0x80) {
        for (int y = 0; y < lines && y < 192; y++)
            for (int i = 0; i < 16; i++)
                pix[y * 32 + 31 - i] = rev8(pix[y * 32 + i]);
        for (int y = 0; y < rows && y < 24; y++)
            for (int i = 0; i < 16; i++)
                attrs[y * 32 + 31 - i] = attrs[y * 32 + i];
    }
    for (int y = 0; y < 192; y++)
        for (int x = 0; x < 32; x++)
            s_img_bits[y * SCR_COLS + x] = pix[y * 32 + x];
    for (int y = 0; y < 24; y++)
        for (int x = 0; x < 32; x++)
            s_img_attr[y * SCR_COLS + x] = attrs[y * 32 + x];
    for (int i = 0; i < SCR_H * SCR_COLS; i++)
        s_img_pix[i] = 0;
    s_img_kind = IMG_SPECTRUM;
    s_img_cols = SCR_COLS < 32 ? SCR_COLS : 32;     /* a .scr: 32 columns */
    s_img_lines = lines;
    s_img_att_rows = rows;
    s_img_flags = 0;
    return 0;
}

/* The colours of a native picture: its own palette, or back to those of
 * the adventure (the standard ones and its PALETTE) if another picture had
 * changed them. */
static void native_palette(void)
{
    if (s_img_kind != IMG_NATIVE)
        return;
    if (s_img_flags & IMG_F_PALETTE) {
        set_palette(s_img_palette);
        s_custom_palette = 1;
    } else if (s_custom_palette) {
        set_palette(s_user);
        s_custom_palette = 0;
    }
}

/* Copies the cells (sx, sy, w, h) of the store to (dx, dy) of the screen. */
static void copy_cells(int sx, int sy, int w, int h, int dx, int dy, int max_line)
{
    for (int y = 0; y < h; y++)
        for (int r = 0; r < 8; r++) {
            int sl = (sy + y) * 8 + r, dl = (dy + y) * 8 + r;
            if (sl >= max_line)
                continue;
            for (int x = 0; x < w; x++) {
                int si = sl * SCR_COLS + sx + x, di = dl * SCR_COLS + dx + x;
                if (s_img_kind == IMG_NATIVE) {
                    s_bits[di] = 0;
                    VRAM0[di] = s_img_pix[si];
                } else {
                    s_bits[di] = s_img_bits[si];
                }
            }
        }
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            int di = (dy + y) * SCR_COLS + dx + x;
            if (s_img_kind == IMG_NATIVE) {
                s_native[di] = 1;
                s_attr[di] = ATTR_P;
            } else {
                s_native[di] = 0;
                s_attr[di] = s_img_attr[(sy + y) * SCR_COLS + sx + x];
                recolour_cell(dx + x, dy + y);
            }
        }
}

/* DISPLAY (COPY_SCREEN): the picture's lines and its attribute rows. The
 * pixel lines of those rows beyond the picture keep what the screen had, in
 * the picture's colours, as on the Spectrum. */
void scr_display(void)
{
    int rows = s_img_att_rows;
    if (rows > SCR_ROWS)
        rows = SCR_ROWS;
    int lines = s_img_lines < SCR_H ? s_img_lines : SCR_H;
    vram_guard();
    native_palette();
    /* Only the picture's columns: in mode 1 a .scr (32 columns) or a narrower
     * PNG leaves the rest of the screen as it was. */
    int cols = s_img_cols;
    if (s_img_kind == IMG_NATIVE) {
        copy_cells(0, 0, cols, rows, 0, 0, lines);
        return;
    }
    for (int y = 0; y < lines; y++)
        for (int x = 0; x < cols; x++)
            s_bits[y * SCR_COLS + x] = s_img_bits[y * SCR_COLS + x];
    for (int y = 0; y < rows; y++)
        for (int x = 0; x < cols; x++) {
            s_attr[y * SCR_COLS + x] = s_img_attr[y * SCR_COLS + x];
            s_native[y * SCR_COLS + x] = 0;
        }
    for (int y = 0; y < rows; y++)
        for (int x = 0; x < cols; x++)
            recolour_cell(x, y);
}

/* BLIT: copies a rectangle of cells of the store to the screen (the caller
 * has clipped it like POS_ADJUST/RECT_ADJUST). The whole store is copied
 * from, not only the picture's lines: the Z80 engine keeps all 192. */
void scr_blit(int sx, int sy, int w, int h, int dx, int dy)
{
    if (sx + w > SCR_COLS) w = SCR_COLS - sx;
    if (sy + h > SCR_ROWS) h = SCR_ROWS - sy;
    if (w <= 0 || h <= 0)
        return;
    vram_guard();
    native_palette();
    copy_cells(sx, sy, w, h, dx, dy, SCR_H);
}

/* ------------------------------------------------- for the libraries -- */

/* The sprites of lib/ (natives.c) work on the Spectrum's screen: these give
 * them its bytes of 8 pixels and its cells, on the shadow. */
uint8_t scr_bits_get(int cx, int py)
{
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return 0;
    return s_bits[py * SCR_COLS + cx];
}

/* New bits for the pixels not in `keep`, in the colours of their cell. */
void scr_bits_set(int cx, int py, uint8_t v, uint8_t keep)
{
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return;
    scr_put_byte(cx, py, v, keep, s_attr[(py >> 3) * SCR_COLS + cx]);
}

/* An attribute for a cell, the whole cell in its colours (as the ULA). */
void scr_attr_set(int cx, int cy, uint8_t a)
{
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    s_attr[cy * SCR_COLS + cx] = a;
    s_native[cy * SCR_COLS + cx] = 0;
    recolour_cell(cx, cy);
}

/* What sprSave keeps of a cell row, to put it back exactly: the 8 lines of
 * pixels as they are seen (4 bpp), their bits, the attribute and the flag. */
void scr_cell_save(int cx, int cy, uint32_t *words, uint8_t *bits, attr_t *attr, uint8_t *native)
{
    int i = cy * 8 * SCR_COLS + cx;
    for (int r = 0; r < 8; r++, i += SCR_COLS) {
        words[r] = VRAM0[i];
        bits[r] = s_bits[i];
    }
    *attr = s_attr[cy * SCR_COLS + cx];
    *native = s_native[cy * SCR_COLS + cx];
}

void scr_cell_restore(int cx, int cy, const uint32_t *words, const uint8_t *bits, attr_t attr,
                      uint8_t native)
{
    int i = cy * 8 * SCR_COLS + cx;
    for (int r = 0; r < 8; r++, i += SCR_COLS) {
        VRAM0[i] = words[r];
        s_bits[i] = bits[r];
    }
    s_attr[cy * SCR_COLS + cx] = attr;
    s_native[cy * SCR_COLS + cx] = native;
}

/* The picture store as the Spectrum's SCREEN_BUFFER: a byte of pixels at
 * line y, column x (linear, SCR_COLS per line), and an attribute. */
uint8_t img_bits_get(int x, int y)
{
    int i = y * SCR_COLS + x;
    if (i < 0 || i >= SCR_H * SCR_COLS)
        return 0;
    return s_img_kind == IMG_SPECTRUM ? s_img_bits[i] : 0;
}

uint8_t img_attr_get(int x, int y)
{
    int i = y * SCR_COLS + x;
    if (i < 0 || i >= SCR_ROWS * SCR_COLS)
        return 0;
    return s_img_attr[i];
}

/* Sprites from a native picture (a PNG): its pixels as they are, 8 to a
 * word of 4 bpp (pixel x in the nibble 4 * (x % 8)). */
int img_native(void)
{
    return s_img_kind == IMG_NATIVE;
}

uint32_t img_pix_get(int x, int y)
{
    int i = y * SCR_COLS + x;
    if (s_img_kind != IMG_NATIVE || i < 0 || i >= SCR_H * SCR_COLS)
        return 0;
    return s_img_pix[i];
}

uint32_t scr_word_get(int cx, int py)
{
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return 0;
    return VRAM0[py * SCR_COLS + cx];
}

/* The pixels of `mask` (whole nibbles) take those of w; the cell becomes
 * native, as one a PNG drew: the attribute commands leave it alone. */
void scr_word_set(int cx, int py, uint32_t w, uint32_t mask)
{
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return;
    int i = py * SCR_COLS + cx;
    VRAM0[i] = (VRAM0[i] & ~mask) | (w & mask);
    s_native[(py >> 3) * SCR_COLS + cx] = 1;
}
