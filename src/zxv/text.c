/*
 * Choose Your Destiny - runtime for ZX-V: text, windows and menus.
 *
 * Port of text_manager.asm. Positions as in the Z80 code: X in pixels, Y in
 * character rows. The 8-bit limits of the Spectrum (255, 23, 31...) become
 * those of the screen mode (SCR_W - 1, SCR_ROWS - 1, SCR_COLS - 1).
 */
#include "cyd.h"

cyd_win W;
attr_t ATTR_P = 0x38, ATTR_T = 0x38;

uint8_t g_num_options, g_selected_option, g_selected_option_value;
uint8_t g_incr_x_option, g_incr_y_option = 1, g_default_option;
uint8_t g_option_bullet_enabled = 1;
uint8_t g_return_from_choose_ch;
uint8_t g_choose_ch_ret[3];
uint16_t g_prt_interval;
uint8_t g_wait_new_screen, g_skip_spaces, g_charset_offset;
uint8_t g_width_backspace;
uint8_t g_curr_window;
cyd_option g_options[MAXIMUM_OPTIONS];

static int s_max_x_backspace;
static struct { cyd_win w; attr_t attr; } s_windows[MAXWINDOWS];

/* ---------------------------------------------------------- colours -- */

/* INK and PAPER 0-7 as on the Spectrum (with BRIGHT); 8-15, colours of
 * their own for each pixel (the Z80 engine ignores 8, the rest of its
 * transparency, and takes the others AND 7). */
void ink(int a, attr_t *attr)
{
    *attr = (attr_t)((*attr & ~(0x07 | ATTR_INK_HI)) | (a & 7) | ((a & 8) ? ATTR_INK_HI : 0));
}

void paper(int a, attr_t *attr)
{
    *attr = (attr_t)((*attr & ~(0x38 | ATTR_PAPER_HI)) | ((a & 7) << 3)
                     | ((a & 8) ? ATTR_PAPER_HI : 0));
}

void bright(int a, attr_t *attr)
{
    if (a == 8)
        return;
    *attr = (attr_t)((*attr & ~0x40) | (a ? 0x40 : 0));
}

void flash(int a, attr_t *attr)
{
    if (a == 8)
        return;
    *attr = (attr_t)((*attr & ~0x80) | (a ? 0x80 : 0));
}

/* BORDER 0-15: on ZX-V the border is any of the 16 colours of the palette
 * (the Spectrum takes 0-7). Above 15, nothing, as above 7 there. */
void border(int a)
{
    if (a < 16)
        scr_border(a);
}

/* ------------------------------------------------------------ glyphs -- */

int char_width(int c)
{
    return g_charw[c & 0xFF];
}

static const uint8_t *glyph(int c)
{
    return g_charset + (c & 0xFF) * 8;
}

static void put_8x8(const uint8_t *g, int x, int y)
{
    scr_put_8x8(x >> 3, y, g, ATTR_P);
}

void put_8x8_char_at(int c, int x, int y)
{
    put_8x8(glyph(c), x, y);
}

/* --------------------------------------------------------- windows -- */

void set_backspace_margins_width(void)
{
    int c = g_width_backspace ? g_width_backspace : 1;
    int a = W.min_x;
    while (a < W.max_x) {
        a += c;
        if (a >= SCR_W)
            break;
    }
    s_max_x_backspace = a - c;
}

void init_win(void)
{
    g_width_backspace = (uint8_t)char_width(32);
    for (int i = 0; i < MAXWINDOWS; i++) {
        s_windows[i].w = (cyd_win){ 0, 0, 0, 0, SCR_W - 1, SCR_ROWS - 1, 0 };
        s_windows[i].attr = ATTR_P;
    }
    g_num_options = 0;
    g_selected_option = 0;
    g_selected_option_value = 0;
    g_incr_x_option = 0;
    g_incr_y_option = 1;
    g_default_option = 0;
    g_option_bullet_enabled = 1;
    g_return_from_choose_ch = 0;
    for (int i = 0; i < 3; i++)
        g_choose_ch_ret[i] = 0;
    g_prt_interval = 0;
    g_curr_window = 0;
    g_charset_offset = 0;
    W = (cyd_win){ 0, 0, 0, 0, SCR_W - 1, SCR_ROWS - 1, 0 };
    set_backspace_margins_width();
    clear_win();
}

void select_window(int n)
{
    s_windows[g_curr_window].w = W;
    s_windows[g_curr_window].attr = ATTR_P;
    g_curr_window = (uint8_t)(n & 7);
    W = s_windows[g_curr_window].w;
    ATTR_P = s_windows[g_curr_window].attr;
}

void set_margins(int x, int y, int w, int h)
{
    if (x > SCR_COLS - 1) x = SCR_COLS - 1;
    if (y > SCR_ROWS - 1) y = SCR_ROWS - 1;
    if (w > SCR_COLS) w = SCR_COLS;
    if (w == 0) w = 1;
    if (h > SCR_ROWS) h = SCR_ROWS;
    if (h == 0) h = 1;
    int bottom = y + h;
    if (bottom > SCR_ROWS) bottom = SCR_ROWS;
    int right = (x + w) * 8;
    if (right > SCR_W) right = SCR_W;
    W.min_x = x * 8;
    W.min_y = y;
    W.max_x = right - 1;
    W.max_y = bottom - 1;
    W.pos_x = W.min_x;
    W.pos_y = W.min_y;
    W.printed_lines = 0;
}

void set_cursor(int col, int row)
{
    if (col > SCR_COLS - 1) col = SCR_COLS - 1;
    if (row > SCR_ROWS - 1) row = SCR_ROWS - 1;
    int x = col * 8 + W.min_x;
    if (W.max_x < x)
        x = W.min_x;
    int y = row + W.min_y;
    if (W.max_y < y)
        y = W.min_y;
    W.pos_x = x;
    W.pos_y = y;
    W.printed_lines = 0;
}

/* The rectangle of cells of the window (CALCULATE_RECT). */
static void win_rect(int *x, int *y, int *w, int *h)
{
    *x = W.min_x >> 3;
    *y = W.min_y;
    *w = (W.max_x >> 3) - *x + 1;
    *h = W.max_y - W.min_y + 1;
}

void clear_win(void)
{
    int x, y, w, h;
    W.pos_x = W.min_x;
    W.pos_y = W.min_y;
    win_rect(&x, &y, &w, &h);
    scr_clear_rect(x, y, w, h, ATTR_P);
    W.printed_lines = 0;
}

void clear_line(void)
{
    int x, y, w, h;
    win_rect(&x, &y, &w, &h);
    scr_clear_rect(x, W.pos_y, w, 1, ATTR_P);
}

/* UPDATE_OPTIONS_POS: after a scroll, every option one row up; error 8 if
 * one leaves the window (row < MIN_Y) or the screen. Stops at the first one
 * that fails, the rest not moved. (The 1.7.1 fix: before, it compared the
 * row with MIN_X, in pixels.) */
static void update_options_pos(void)
{
    for (int i = 0; i < g_num_options; i++) {
        g_options[i].y--;
        int a = g_options[i].y;
        if (a < 0 || a >= SCR_ROWS || a < W.min_y)
            sys_error(8);
    }
}

static void scroll_win(void)
{
    int x, y, w, h;
    win_rect(&x, &y, &w, &h);
    scr_scroll_up(x, y, w, h);
    scr_clear_rect(x, W.max_y, w, 1, ATTR_P);
    if (g_num_options)
        update_options_pos();
}

void center(void)
{
    W.pos_x = W.min_x + ((W.max_x - W.min_x) >> 1);
}

void crlf(void)
{
    W.pos_x = W.min_x;
    W.pos_y++;
    if (g_wait_new_screen) {
        int lines = W.max_y - W.min_y;
        if (lines != 0) {
            W.printed_lines++;
            if (W.printed_lines >= lines) {
                if (W.max_y < W.pos_y) {
                    W.pos_x = W.min_x;
                    W.pos_y--;
                    scroll_win();
                }
                wait_next_page();
                W.printed_lines = 0;
                W.pos_x = W.min_x;
            }
        }
    }
    if (W.max_y < W.pos_y) {
        W.pos_y--;
        scroll_win();
    }
}

/* UPDATE_POS: advance the cursor by a character of width w; returns in
 * (*x, *y) where that character goes. */
static void update_pos(int w, int *x, int *y)
{
    *x = W.pos_x;
    *y = W.pos_y;
    int nx = W.pos_x + w;
    if (nx > W.max_x) {
        g_skip_spaces = 1;
        crlf();
        *x = W.pos_x;
        *y = W.pos_y;
        nx = W.pos_x + w;
    }
    W.pos_x = nx;
}

void adjust_char_pos(int *x, int *y)
{
    int k = W.pos_x & 7;
    if (k)
        update_pos(8 - k, x, y);
    update_pos(W.pos_x == SCR_W - 8 ? 0 : 8, x, y);
}

/* Aligns the cursor to the 8x8 grid; returns the (aligned) cursor. */
void adjust_char_pos_no_advance(int *x, int *y)
{
    int k = W.pos_x & 7;
    if (k) {
        int px, py;
        update_pos(8 - k, &px, &py);
    }
    *x = W.pos_x;
    *y = W.pos_y;
}

static void typing_pause(void)
{
    if (g_prt_interval)
        busy_wait_us((uint32_t)g_prt_interval * 62u / 7u);  /* 31 T at 3.5 MHz */
}

void put_var_char(int c)
{
    c &= 0xFF;
    const uint8_t *g = glyph(c);
    int w = char_width(c);
    int x, y;
    if (w == 8) {
        adjust_char_pos(&x, &y);
        put_8x8(g, x, y);
        typing_pause();
        return;
    }
    if (w > 8)
        sys_error(4);
    update_pos(w, &x, &y);

    int k = x & 7;
    int cx = x >> 3;
    uint8_t keep = (uint8_t)~(0xFF >> k);   /* the pixels left of x */
    /* The right byte is written only if the character spills into it and
     * fits on the screen and in the window. */
    int write_right = (k + w >= 8) && (x + w < SCR_W) && (x + w <= W.max_x);

    vram_guard();
    scr_set_attr(cx, y, ATTR_P);
    if (write_right)
        scr_set_attr(cx + 1, y, ATTR_P);
    for (int r = 0; r < 8; r++) {
        uint8_t b = g[r];
        uint8_t rot = (uint8_t)(k ? (b >> k) | (b << (8 - k)) : b);
        scr_put_byte(cx, y * 8 + r, rot & (uint8_t)(0xFF >> k), keep, ATTR_P);
        if (write_right)
            scr_put_byte(cx + 1, y * 8 + r, rot & keep, 0, ATTR_P);
    }
    typing_pause();
}

void put_var_char_cs(int c)
{
    put_var_char(c + g_charset_offset);
}

/* ------------------------------------------------------------ bullets -- */

void wait_next_page(void)
{
    center();
    int x = W.pos_x, y = W.pos_y;
    for (;;) {
        if (inkey_menu() & KEYPRESS_FIRE)
            break;
        int c = WAIT_TO_KEY_BULLET + g_cycle_option;
        halt();
        put_8x8_char_at(c, x, y);
    }
    while (inkey_menu())
        halt();
    clear_line();
    W.pos_x = W.min_x;
}

void print_selected_option_bullet(int c)
{
    if (!g_option_bullet_enabled)
        return;
    cyd_option *o = &g_options[g_selected_option & (MAXIMUM_OPTIONS - 1)];
    put_8x8_char_at(c, o->x, o->y);
}

void animate_option_bullet(void)
{
    int c = SELECTED_BULLET + g_cycle_option;
    halt();
    print_selected_option_bullet(c);
}

/* ------------------------------------------------------------ strings -- */

static int is_break(int ch)
{
    return ch == 0 || ch == 13 || ch == 10 || ch == 32;
}

/* PRINT_STR: prints a string, wrapping the words that don't fit. */
void print_str(const char *s)
{
    if (!s)
        return;
    const uint8_t *p = (const uint8_t *)s;
    for (;;) {
        int ch = *p;
        if (ch == 0)
            return;
        if (ch == 13 || ch == 10) {
            crlf();
            g_skip_spaces = 0;
            p++;
            continue;
        }
        if (ch == 32) {
            if (!g_skip_spaces) {
                put_var_char_cs(32);
                if (g_skip_spaces)  /* the space made a new line */
                    W.pos_x = W.min_x;
            }
            p++;
            continue;
        }
        int width = 0;
        for (const uint8_t *q = p; !is_break(*q); q++)
            width += char_width(*q + g_charset_offset);
        int room = W.max_x - W.pos_x;
        if (room >= 0 && room < width)
            crlf();
        while (!is_break(*p)) {
            put_var_char_cs(*p);
            g_skip_spaces = 0;
            p++;
        }
    }
}

static char s_buf[512];
static int s_buf_len;

static void flush_buf(void)
{
    s_buf[s_buf_len] = 0;
    print_str(s_buf);
    s_buf_len = 0;
}

static void buf_put(int c)
{
    if (s_buf_len >= (int)sizeof s_buf - 1)
        flush_buf();
    s_buf[s_buf_len++] = (char)c;
}

/* PRINT_TOKEN_STR: TEXT, each byte as 255 - c, 128+n the abbreviation n,
 * ended by 10. Words are printed as they complete. Returns past the end. */
void print_token_str(const uint8_t *p, const uint8_t **end)
{
    s_buf_len = 0;
    for (;;) {
        int c = 255 - *p++;
        if (c & 0x80) {
            const char *t = g_token[c & 0x7F];
            for (; t && *t; t++) {
                buf_put((uint8_t)*t);
                if (*t == 32 || *t == 10 || *t == 13)
                    flush_buf();
            }
            continue;
        }
        if (c != 10)
            buf_put(c);
        if (c == 32 || c == 10)
            flush_buf();
        if (c == 10)
            break;
    }
    if (end)
        *end = p;
}

void print_a_byte(int v)
{
    char b[6];
    int n = v & 0xFFFF;
    b[0] = (char)('0' + n / 10000 % 10);
    b[1] = (char)('0' + n / 1000 % 10);
    b[2] = (char)('0' + n / 100 % 10);
    b[3] = (char)('0' + n / 10 % 10);
    b[4] = (char)('0' + n % 10);
    b[5] = 0;
    int i = 0;
    while (i < 4 && b[i] == '0')
        i++;
    print_str(b + i);
}

void backspace(void)
{
    int l = g_width_backspace;
    int x = W.pos_x, y = W.pos_y;
    int a = x;
    for (;;) {
        a -= l;
        if (a >= 0 && a >= W.min_x) {
            x = a;
            break;
        }
        if (y == 0 || y - 1 < W.min_y)
            break;
        y--;
        if (W.printed_lines)        /* 1.7.1: not below 0 (after AT, CLEAR...) */
            W.printed_lines--;
        a = s_max_x_backspace;
    }
    W.pos_x = x;
    W.pos_y = y;
    put_var_char_cs(32);
    W.pos_x = x;
    W.pos_y = y;
}
