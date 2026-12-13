/*
 * Choose Your Destiny - runtime for ZX-V: the native routines of lib/.
 *
 * On the Spectrum the libraries bring their core as Z80 code (an ASM block
 * that CALL enters with DE = FLAGS). Here the same routines are written in C,
 * one per exported name, and do the same on FLAGS and on the screen: the
 * compiler (cydc_zxv.resolve_natives) points every CALL at an index of the
 * bank "nat", the list of the names it needs ("lib:routine", NUL after each),
 * and natives_init resolves that list against this table.
 *
 *   math16_32   wide unsigned arithmetic on A = 236..239, B = 240..243,
 *               C = 244..247, the comparisons in 253 (lib/math16_32.cyd)
 *   strings     NUL-ended byte strings in FLAGS (lib/strings.cyd)
 *   sprites     masked sprites from the picture store (lib/sprites.cyd)
 *   sprites_px  the same with the X to the pixel (lib/sprites_px.cyd)
 *
 * Each one follows its Z80 routine step by step, wrap-arounds and truncations
 * included (div32 loses the top bit of the remainder, as the original).
 */
#include "cyd.h"
#include "zxv_bank.h"

typedef uint8_t (*native_fn)(void);

/* ------------------------------------------------------- math16_32 -- */

#define ML_A 236
#define ML_B 240
#define ML_C 244
#define ML_CMP 253

static uint32_t rd32(int a)
{
    return FLAGS[a] | FLAGS[a + 1] << 8 | (uint32_t)FLAGS[a + 2] << 16
           | (uint32_t)FLAGS[a + 3] << 24;
}

static void wr32(int a, uint32_t v)
{
    FLAGS[a] = (uint8_t)v;
    FLAGS[a + 1] = (uint8_t)(v >> 8);
    FLAGS[a + 2] = (uint8_t)(v >> 16);
    FLAGS[a + 3] = (uint8_t)(v >> 24);
}

static uint32_t rd16(int a) { return FLAGS[a] | FLAGS[a + 1] << 8; }

static void wr16(int a, uint32_t v)
{
    FLAGS[a] = (uint8_t)v;
    FLAGS[a + 1] = (uint8_t)(v >> 8);
}

static uint8_t compare(uint32_t a, uint32_t b)
{
    uint8_t r = a < b ? 0 : a == b ? 1 : 2;
    FLAGS[ML_CMP] = r;
    return r;
}

/* The A each routine leaves is what CALL gives when used as a value. */
static uint8_t nat_add16(void) { wr16(ML_A, rd16(ML_A) + rd16(ML_B)); return FLAGS[ML_A + 1]; }
static uint8_t nat_add32(void) { wr32(ML_A, rd32(ML_A) + rd32(ML_B)); return FLAGS[ML_A + 3]; }
static uint8_t nat_sub16(void) { wr16(ML_A, rd16(ML_A) - rd16(ML_B)); return FLAGS[ML_A + 1]; }
static uint8_t nat_sub32(void) { wr32(ML_A, rd32(ML_A) - rd32(ML_B)); return FLAGS[ML_A + 3]; }
static uint8_t nat_cmp16(void) { return compare(rd16(ML_A), rd16(ML_B)); }
static uint8_t nat_cmp32(void) { return compare(rd32(ML_A), rd32(ML_B)); }
static uint8_t nat_shl16(void) { wr16(ML_A, rd16(ML_A) << 1); return 0; }
static uint8_t nat_shl32(void) { wr32(ML_A, rd32(ML_A) << 1); return 0; }
static uint8_t nat_shr16(void) { wr16(ML_A, rd16(ML_A) >> 1); return 0; }
static uint8_t nat_shr32(void) { wr32(ML_A, rd32(ML_A) >> 1); return 0; }

/* C = A * B by shifts: A ends shifted out (0), and B too. */
static uint8_t nat_mul32(void)
{
    wr32(ML_C, rd32(ML_A) * rd32(ML_B));
    wr32(ML_A, 0);
    wr32(ML_B, 0);
    return 0;
}

/* C = A(16) * B(16): A2, A3 cleared, A shifted 16 left, B's low half to 0. */
static uint8_t nat_mul1632(void)
{
    uint32_t a = rd16(ML_A);
    wr32(ML_C, a * rd16(ML_B));
    wr32(ML_A, a << 16);
    wr16(ML_B, 0);
    return 0;
}

/* Restoring division, 32 steps: A = quotient, C = remainder. By 0: A all
 * ones, C = A. */
static uint8_t nat_div32(void)
{
    uint32_t a = rd32(ML_A), b = rd32(ML_B), c = 0;
    for (int i = 0; i < 32; i++) {
        uint32_t top = a >> 31;
        a <<= 1;
        c = c << 1 | top;
        if (c >= b) {
            c -= b;
            a |= 1;
        }
    }
    wr32(ML_A, a);
    wr32(ML_C, c);
    return 0;
}

/* The digits of A in 224.. (least significant first), how many in 234;
 * B = 10 and C the last remainder, as the Z80 leaves them. */
static uint8_t nat_print32(void)
{
    int n = 0;
    wr32(ML_B, 10);
    do {
        nat_div32();
        FLAGS[224 + n++] = FLAGS[ML_C];
    } while (rd32(ML_A));
    FLAGS[234] = (uint8_t)n;
    while (n)
        put_var_char('0' + FLAGS[224 + --n]);
    return 0;
}

static uint8_t nat_print16(void)
{
    FLAGS[ML_A + 2] = FLAGS[ML_A + 3] = 0;
    return nat_print32();
}

/* --------------------------------------------------------- strings -- */

#define ST_BASE 216
#define ST_LEN 217
#define ST_B2 222
#define ST_RES 223

/* On the Z80 a string that runs past FLAGS+255 goes on into the engine's
 * memory; here it stops at the end of FLAGS. */
static uint8_t nat_strClear(void)
{
    for (int i = FLAGS[ST_BASE], n = FLAGS[ST_LEN]; n && i < 256; n--)
        FLAGS[i++] = 0;
    return 0;
}

static uint8_t nat_strLen(void)
{
    int i = FLAGS[ST_BASE], n = FLAGS[ST_LEN], c = 0;
    while (n-- && i < 256 && FLAGS[i]) {
        c++;
        i++;
    }
    FLAGS[ST_RES] = (uint8_t)c;
    return (uint8_t)c;
}

static uint8_t nat_strPrint(void)
{
    for (int i = FLAGS[ST_BASE], n = FLAGS[ST_LEN]; n && i < 256 && FLAGS[i]; n--)
        put_var_char(FLAGS[i++]);
    return 0;
}

/* LDIR: forwards, byte by byte (an overlap repeats, as on the Z80). */
static uint8_t nat_strCopy(void)
{
    for (int s = FLAGS[ST_BASE], d = FLAGS[ST_B2], n = FLAGS[ST_LEN];
         n && s < 256 && d < 256; n--)
        FLAGS[d++] = FLAGS[s++];
    return 0;
}

static uint8_t nat_strCmp(void)
{
    int a = FLAGS[ST_BASE], b = FLAGS[ST_B2], n = FLAGS[ST_LEN];
    uint8_t r = 1;
    for (; n && a < 256 && b < 256; n--, a++, b++) {
        if (FLAGS[a] != FLAGS[b]) {
            r = FLAGS[a] < FLAGS[b] ? 0 : 2;
            break;
        }
        if (!FLAGS[a])
            break;
    }
    FLAGS[ST_RES] = r;
    return r;
}

/* --------------------------------------------------------- sprites -- */

/* Parameters: sprX..sprSlot (200..211) and sprPX (212, sprites_px only). */
#define SPR_P 200
#define P(n) FLAGS[SPR_P + (n)]
#define SPR_SLOTS 4
#define SPR_SLOT_MAX 12         /* 8 for sprites, 12 for sprites_px */
#define SCR_COLS_MAX 64         /* mode 1 */

static int s_px;                /* the running routine is of sprites_px */
static int s_col, s_shift, s_cols, s_y, s_lines, s_row0, s_srows;

typedef struct {
    uint32_t words[8];          /* the 8 lines as they are seen */
    uint8_t bits[8];
    attr_t attr;
    uint8_t native;
} spr_cell;

static struct {
    uint8_t col, row, cols, rows;
    spr_cell cell[SPR_SLOT_MAX];
} s_slot[SPR_SLOTS];

/* Clipping to the screen (spr_clip): 0 if nothing is left. */
static int spr_clip(void)
{
    int w = P(2);
    if (P(6) >= SCR_COLS || !w)
        return 0;
    int x = P(6) * 8 + (s_px ? P(12) : 0);
    if (x >= SCR_W)
        return 0;
    s_shift = x & 7;
    s_col = x >> 3;
    if (s_shift)
        w = w == 255 ? 255 : w + 1;     /* shifted it takes one more column */
    s_cols = w < SCR_COLS - s_col ? w : SCR_COLS - s_col;
    if (P(7) >= SCR_ROWS)
        return 0;
    s_y = P(7) * 8 + P(10);
    if (s_y >= SCR_H)
        return 0;
    int h = (P(3) < SCR_ROWS ? P(3) : SCR_ROWS) * 8;
    s_lines = h < SCR_H - s_y ? h : SCR_H - s_y;
    if (!s_lines)
        return 0;
    s_row0 = s_y >> 3;
    s_srows = ((s_y + s_lines - 1) >> 3) - s_row0 + 1;
    return 1;
}

/* A row of the store `s` pixels to the right (spr_shrow): shn bytes in,
 * shn + 1 out. */
static void spr_shrow(int x, int y, int shn, uint8_t *out)
{
    uint8_t lowm = (uint8_t)(0xFF >> s_shift), carry = 0;
    int i;
    for (i = 0; i < shn; i++) {
        uint8_t b = img_bits_get(x + i, y);
        uint8_t r = (uint8_t)(b >> s_shift | b << (8 - s_shift));
        out[i] = (uint8_t)((r & lowm) | carry);
        carry = (uint8_t)(r & ~lowm);
    }
    out[i] = carry;
}

/* One line of the sprite and its mask as they go on the screen. */
static void spr_line(int l, uint8_t *spr, uint8_t *mask, int with_mask)
{
    int sy = P(1) * 8 + l, my = P(5) * 8 + l;
    if (s_shift) {
        int shn = P(2) < s_cols ? P(2) : s_cols;
        spr_shrow(P(0), sy, shn, spr);
        if (with_mask)
            spr_shrow(P(4), my, shn, mask);
        return;
    }
    for (int c = 0; c < s_cols; c++) {
        spr[c] = img_bits_get(P(0) + c, sy);
        if (with_mask)
            mask[c] = img_bits_get(P(4) + c, my);
    }
}

/*
 * A sprite sheet in a native picture (a PNG) on ZX-V: the sprite's pixels
 * keep their colours. A pixel of the mask that isn't colour 0 covers, and so
 * does one of the sprite that isn't 0 (as its ink does on the Spectrum):
 * those take the sprite's pixel; the rest keep the screen's. XOR goes on the
 * colour indexes (twice, nothing). No attributes: sprAttr does nothing.
 */
static uint32_t nibbles(uint32_t w)
{
    uint32_t m = 0;
    for (int i = 0; i < 8; i++)
        if ((w >> (4 * i)) & 15)
            m |= 0xFu << (4 * i);
    return m;
}

/* A row of words of the picture, s_shift pixels to the right as spr_shrow:
 * n words in, n + 1 out when shifted. */
static void spr_wrow(int x, int y, int n, uint32_t *out)
{
    if (!s_shift) {
        for (int i = 0; i < n; i++)
            out[i] = img_pix_get(x + i, y);
        return;
    }
    int sh = 4 * s_shift;
    uint32_t carry = 0;
    int i;
    for (i = 0; i < n; i++) {
        uint32_t w = img_pix_get(x + i, y);
        out[i] = (w << sh) | carry;
        carry = w >> (32 - sh);
    }
    out[i] = carry;
}

static void spr_native(int with_mask)
{
    uint32_t spr[SCR_COLS_MAX + 1], mask[SCR_COLS_MAX + 1];
    int n = s_shift ? (P(2) < s_cols ? P(2) : s_cols) : s_cols;
    for (int l = 0; l < s_lines; l++) {
        spr_wrow(P(0), P(1) * 8 + l, n, spr);
        if (with_mask)
            spr_wrow(P(4), P(5) * 8 + l, n, mask);
        for (int c = 0; c < s_cols; c++) {
            int cx = s_col + c, py = s_y + l;
            if (with_mask)
                scr_word_set(cx, py, spr[c], nibbles(mask[c]) | nibbles(spr[c]));
            else
                scr_word_set(cx, py, scr_word_get(cx, py) ^ spr[c], 0xFFFFFFFFu);
        }
    }
}

/* sprAttr = 1: the colours of each cell of the sprite whose mask isn't empty
 * to the screen cell where most of it falls (spr_attrs). */
static void spr_attrs(void)
{
    if (!P(8))
        return;
    int acol = s_col + (s_shift >= 4);
    if (acol >= SCR_COLS)
        return;
    int acnt = P(2) < SCR_COLS - acol ? P(2) : SCR_COLS - acol;
    int arow = (s_y + 4) >> 3;
    if (arow >= SCR_ROWS)
        return;
    int rows = P(3) < SCR_ROWS - arow ? P(3) : SCR_ROWS - arow;
    for (int r = 0; r < rows; r++)
        for (int c = 0; c < acnt; c++) {
            uint8_t any = 0;
            for (int k = 0; k < 8; k++)
                any |= img_bits_get(P(4) + c, (P(5) + r) * 8 + k);
            if (any)
                scr_attr_set(acol + c, arow + r, img_attr_get(P(0) + c, P(1) + r));
        }
}

static uint8_t nat_sprdraw(void)
{
    uint8_t spr[SCR_COLS_MAX + 1], mask[SCR_COLS_MAX + 1];
    if (!spr_clip())
        return 0;
    vram_guard();
    if (img_native()) {
        spr_native(1);
        return 0;
    }
    for (int l = 0; l < s_lines; l++) {
        spr_line(l, spr, mask, 1);
        for (int c = 0; c < s_cols; c++) {
            int cx = s_col + c, py = s_y + l;
            uint8_t v = (uint8_t)((scr_bits_get(cx, py) & ~mask[c]) | spr[c]);
            scr_bits_set(cx, py, v, (uint8_t)~(mask[c] | spr[c]));
        }
    }
    spr_attrs();
    return 0;
}

static uint8_t nat_sprxor(void)
{
    uint8_t spr[SCR_COLS_MAX + 1];
    if (!spr_clip())
        return 0;
    vram_guard();
    if (img_native()) {
        spr_native(0);
        return 0;
    }
    for (int l = 0; l < s_lines; l++) {
        spr_line(l, spr, 0, 0);
        for (int c = 0; c < s_cols; c++) {
            int cx = s_col + c, py = s_y + l;
            scr_bits_set(cx, py, scr_bits_get(cx, py) ^ spr[c], (uint8_t)~spr[c]);
        }
    }
    return 0;
}

/* The slot sprSlot, or sprErr = 2. */
static int spr_slot(void)
{
    if (P(11) >= SPR_SLOTS) {
        P(9) = 2;
        return -1;
    }
    return P(11);
}

static uint8_t nat_sprsave(void)
{
    P(9) = 0;
    int n = spr_slot();
    if (n < 0)
        return 0;
    s_slot[n].rows = 0;             /* empty until it is saved */
    if (!spr_clip())
        return 0;
    if (s_cols * s_srows > (s_px ? 12 : 8)) {
        P(9) = 1;                   /* it doesn't fit */
        return 0;
    }
    s_slot[n].col = (uint8_t)s_col;
    s_slot[n].row = (uint8_t)s_row0;
    s_slot[n].cols = (uint8_t)s_cols;
    s_slot[n].rows = (uint8_t)s_srows;
    spr_cell *e = s_slot[n].cell;
    for (int r = 0; r < s_srows; r++)
        for (int c = 0; c < s_cols; c++, e++)
            scr_cell_save(s_col + c, s_row0 + r, e->words, e->bits, &e->attr, &e->native);
    return 0;
}

static uint8_t nat_sprrestore(void)
{
    P(9) = 0;
    int n = spr_slot();
    if (n < 0 || !s_slot[n].rows)
        return 0;
    vram_guard();
    spr_cell *e = s_slot[n].cell;
    for (int r = 0; r < s_slot[n].rows; r++)
        for (int c = 0; c < s_slot[n].cols; c++, e++)
            scr_cell_restore(s_slot[n].col + c, s_slot[n].row + r, e->words, e->bits, e->attr,
                             e->native);
    return 0;
}

static uint8_t spr_draw(void) { s_px = 0; return nat_sprdraw(); }
static uint8_t spr_xor(void) { s_px = 0; return nat_sprxor(); }
static uint8_t spr_save(void) { s_px = 0; return nat_sprsave(); }
static uint8_t spr_restore(void) { s_px = 0; return nat_sprrestore(); }
static uint8_t px_draw(void) { s_px = 1; return nat_sprdraw(); }
static uint8_t px_xor(void) { s_px = 1; return nat_sprxor(); }
static uint8_t px_save(void) { s_px = 1; return nat_sprsave(); }
static uint8_t px_restore(void) { s_px = 1; return nat_sprrestore(); }

/* ----------------------------------------------------------- table -- */

static const struct { const char *name; native_fn fn; } TABLE[] = {
    { "math16_32:nat_add16", nat_add16 },     { "math16_32:nat_add32", nat_add32 },
    { "math16_32:nat_sub16", nat_sub16 },     { "math16_32:nat_sub32", nat_sub32 },
    { "math16_32:nat_cmp16", nat_cmp16 },     { "math16_32:nat_cmp32", nat_cmp32 },
    { "math16_32:nat_shl16", nat_shl16 },     { "math16_32:nat_shl32", nat_shl32 },
    { "math16_32:nat_shr16", nat_shr16 },     { "math16_32:nat_shr32", nat_shr32 },
    { "math16_32:nat_mul32", nat_mul32 },     { "math16_32:nat_mul1632", nat_mul1632 },
    { "math16_32:nat_div32", nat_div32 },     { "math16_32:nat_print16", nat_print16 },
    { "math16_32:nat_print32", nat_print32 },
    { "strings:nat_strClear", nat_strClear }, { "strings:nat_strLen", nat_strLen },
    { "strings:nat_strPrint", nat_strPrint }, { "strings:nat_strCopy", nat_strCopy },
    { "strings:nat_strCmp", nat_strCmp },
    { "sprites:nat_sprdraw", spr_draw },      { "sprites:nat_sprxor", spr_xor },
    { "sprites:nat_sprsave", spr_save },      { "sprites:nat_sprrestore", spr_restore },
    { "sprites_px:nat_sprdraw", px_draw },    { "sprites_px:nat_sprxor", px_xor },
    { "sprites_px:nat_sprsave", px_save },    { "sprites_px:nat_sprrestore", px_restore },
};

#define MAX_NATIVES 64
static native_fn s_fn[MAX_NATIVES];
static int s_count;

static int same(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return *a == *b;
}

/* The names the adventure uses (bank "nat"), each to its routine. A name
 * this runtime doesn't have is a compiler/runtime mismatch: error 6, as an
 * unknown opcode. */
void natives_init(void)
{
    int size = zxv_bank_size("nat");
    if (size <= 0)
        return;
    char *names = pool_alloc((uint32_t)size + 1);
    if (zxv_bank_load("nat", names, (uint32_t)size) != size)
        sys_error(6);
    names[size] = 0;
    for (char *p = names; p < names + size;) {
        native_fn fn = 0;
        for (unsigned i = 0; i < sizeof TABLE / sizeof TABLE[0]; i++)
            if (same(TABLE[i].name, p))
                fn = TABLE[i].fn;
        if (!fn || s_count >= MAX_NATIVES)
            sys_error(6);
        s_fn[s_count++] = fn;
        while (*p++)
            ;
    }
}

uint8_t native_call(int index)
{
    if (index < 0 || index >= s_count)
        sys_error(6);
    return s_fn[index]();
}
