/*
 * Choose Your Destiny - the interpreter for the web: text, windows, menus.
 *
 * Port of src/zxv/text.c (text_manager.asm). Positions as in the Z80 code:
 * X in pixels, Y in character rows. Strings are arrays of bytes of the
 * engine's charset. The functions that may wait (TYPERATE, the page pause)
 * are async.
 */

const NO_SELECTED_BULLET = 127, SELECTED_BULLET = 128, WAIT_TO_KEY_BULLET = SELECTED_BULLET + 8;
const MAXIMUM_OPTIONS = 32, MAXWINDOWS = 8;

const new_win = () => ({ pos_x: 0, pos_y: 0, min_x: 0, min_y: 0, max_x: SCR_W - 1,
                         max_y: SCR_ROWS - 1, printed_lines: 0 });
let W = { pos_x: 0, pos_y: 0, min_x: 0, min_y: 0, max_x: 255, max_y: 23, printed_lines: 0 };
let ATTR_P = 0x38;

let g_num_options = 0, g_selected_option = 0, g_selected_option_value = 0;
let g_incr_x_option = 0, g_incr_y_option = 1, g_default_option = 0;
let g_option_bullet_enabled = 1;
let g_return_from_choose_ch = 0;
const g_choose_ch_ret = new Uint8Array(3);
let g_prt_interval = 0;
let g_wait_new_screen = 0, g_skip_spaces = 0, g_charset_offset = 0;
let g_width_backspace = 0;
let g_curr_window = 0;
const g_options = [];
for (let i = 0; i < MAXIMUM_OPTIONS; i++)
    g_options.push({ x: 0, y: 0, value: 0, gosub: 0, addr: new Uint8Array(3) });

let s_max_x_backspace = 0;
const s_windows = [];
for (let i = 0; i < MAXWINDOWS; i++)
    s_windows.push({ w: null, attr: 0x38 });

/* ---------------------------------------------------------- colours -- */

/* INK and PAPER 0-7 as on the Spectrum (with BRIGHT); 8-15, colours of
 * their own. They return the new attribute. */
function ink(a, attr) {
    return (attr & ~(0x07 | ATTR_INK_HI)) | (a & 7) | ((a & 8) ? ATTR_INK_HI : 0);
}

function paper(a, attr) {
    return (attr & ~(0x38 | ATTR_PAPER_HI)) | ((a & 7) << 3) | ((a & 8) ? ATTR_PAPER_HI : 0);
}

function bright(a, attr) {
    if (a === 8)
        return attr;
    return (attr & ~0x40) | (a ? 0x40 : 0);
}

function flash(a, attr) {
    if (a === 8)
        return attr;
    return (attr & ~0x80) | (a ? 0x80 : 0);
}

/* BORDER 0-15: any of the 16 colours of the palette; above 15, nothing. */
function border(a) {
    if (a < 16)
        scr_border(a);
}

/* ------------------------------------------------------------ glyphs -- */

function char_width(c) {
    return g_charw[c & 0xFF];
}

function put_8x8_char_at(c, x, y) {
    scr_put_8x8(x >> 3, y, g_charset, (c & 0xFF) * 8, ATTR_P);
}

/* --------------------------------------------------------- windows -- */

function set_backspace_margins_width() {
    const c = g_width_backspace ? g_width_backspace : 1;
    let a = W.min_x;
    while (a < W.max_x) {
        a += c;
        if (a >= SCR_W)
            break;
    }
    s_max_x_backspace = a - c;
}

function init_win() {
    g_width_backspace = char_width(32);
    for (let i = 0; i < MAXWINDOWS; i++) {
        s_windows[i].w = new_win();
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
    g_choose_ch_ret.fill(0);
    g_prt_interval = 0;
    g_curr_window = 0;
    g_charset_offset = 0;
    W = new_win();
    set_backspace_margins_width();
    clear_win();
}

function select_window(n) {
    s_windows[g_curr_window].w = W;
    s_windows[g_curr_window].attr = ATTR_P;
    g_curr_window = n & 7;
    W = Object.assign({}, s_windows[g_curr_window].w);
    ATTR_P = s_windows[g_curr_window].attr;
}

function set_margins(x, y, w, h) {
    if (x > SCR_COLS - 1) x = SCR_COLS - 1;
    if (y > SCR_ROWS - 1) y = SCR_ROWS - 1;
    if (w > SCR_COLS) w = SCR_COLS;
    if (w === 0) w = 1;
    if (h > SCR_ROWS) h = SCR_ROWS;
    if (h === 0) h = 1;
    let bottom = y + h;
    if (bottom > SCR_ROWS) bottom = SCR_ROWS;
    let right = (x + w) * 8;
    if (right > SCR_W) right = SCR_W;
    W.min_x = x * 8;
    W.min_y = y;
    W.max_x = right - 1;
    W.max_y = bottom - 1;
    W.pos_x = W.min_x;
    W.pos_y = W.min_y;
    W.printed_lines = 0;
}

function set_cursor(col, row) {
    if (col > SCR_COLS - 1) col = SCR_COLS - 1;
    if (row > SCR_ROWS - 1) row = SCR_ROWS - 1;
    let x = col * 8 + W.min_x;
    if (W.max_x < x)
        x = W.min_x;
    let y = row + W.min_y;
    if (W.max_y < y)
        y = W.min_y;
    W.pos_x = x;
    W.pos_y = y;
    W.printed_lines = 0;
}

/* The rectangle of cells of the window (CALCULATE_RECT): [x, y, w, h]. */
function win_rect() {
    const x = W.min_x >> 3, y = W.min_y;
    return [x, y, (W.max_x >> 3) - x + 1, W.max_y - W.min_y + 1];
}

function clear_win() {
    W.pos_x = W.min_x;
    W.pos_y = W.min_y;
    const [x, y, w, h] = win_rect();
    scr_clear_rect(x, y, w, h, ATTR_P);
    W.printed_lines = 0;
}

function clear_line() {
    const [x, , w] = win_rect();
    scr_clear_rect(x, W.pos_y, w, 1, ATTR_P);
}

/* UPDATE_OPTIONS_POS: after a scroll, every option one row up; error 8 if
 * one leaves the window or the screen. */
function update_options_pos() {
    for (let i = 0; i < g_num_options; i++) {
        g_options[i].y--;
        const a = g_options[i].y;
        if (a < 0 || a >= SCR_ROWS || a < W.min_y)
            sys_error(8);
    }
}

function scroll_win() {
    const [x, y, w, h] = win_rect();
    scr_scroll_up(x, y, w, h);
    scr_clear_rect(x, W.max_y, w, 1, ATTR_P);
    if (g_num_options)
        update_options_pos();
}

function center() {
    W.pos_x = W.min_x + ((W.max_x - W.min_x) >> 1);
}

async function crlf() {
    W.pos_x = W.min_x;
    W.pos_y++;
    if (g_wait_new_screen) {
        const lines = W.max_y - W.min_y;
        if (lines !== 0) {
            W.printed_lines++;
            if (W.printed_lines >= lines) {
                if (W.max_y < W.pos_y) {
                    W.pos_x = W.min_x;
                    W.pos_y--;
                    scroll_win();
                }
                await wait_next_page();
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

/* UPDATE_POS: advance the cursor by a character of width w; returns [x, y],
 * where that character goes. */
async function update_pos(w) {
    let x = W.pos_x, y = W.pos_y;
    let nx = W.pos_x + w;
    if (nx > W.max_x) {
        g_skip_spaces = 1;
        await crlf();
        x = W.pos_x;
        y = W.pos_y;
        nx = W.pos_x + w;
    }
    W.pos_x = nx;
    return [x, y];
}

async function adjust_char_pos() {
    const k = W.pos_x & 7;
    if (k)
        await update_pos(8 - k);
    return update_pos(W.pos_x === SCR_W - 8 ? 0 : 8);
}

/* Aligns the cursor to the 8x8 grid; returns the (aligned) cursor. */
async function adjust_char_pos_no_advance() {
    const k = W.pos_x & 7;
    if (k)
        await update_pos(8 - k);
    return [W.pos_x, W.pos_y];
}

/* TYPERATE: 31 T-states at 3.5 MHz per unit. The pauses add up, so a short
 * interval keeps its average rate though the page wakes up less often. */
let s_type_due = 0;

async function typing_pause() {
    if (!g_prt_interval)
        return;
    const t = now_us();
    if (s_type_due < t - 50000)
        s_type_due = t;
    s_type_due += g_prt_interval * 62 / 7;
    if (s_type_due > t)
        await sleep_until(s_type_due);
}

async function put_var_char(c) {
    c &= 0xFF;
    const g = c * 8;
    const w = char_width(c);
    if (w === 8) {
        const [x, y] = await adjust_char_pos();
        scr_put_8x8(x >> 3, y, g_charset, g, ATTR_P);
        await typing_pause();
        return;
    }
    if (w > 8)
        sys_error(4);
    const [x, y] = await update_pos(w);

    const k = x & 7;
    const cx = x >> 3;
    const keep = ~(0xFF >> k) & 0xFF;       /* the pixels left of x */
    /* The right byte only if the character spills into it and fits on the
     * screen and in the window. */
    const write_right = (k + w >= 8) && (x + w < SCR_W) && (x + w <= W.max_x);

    scr_set_attr(cx, y, ATTR_P);
    if (write_right)
        scr_set_attr(cx + 1, y, ATTR_P);
    for (let r = 0; r < 8; r++) {
        const b = g_charset[g + r];
        const rot = (k ? (b >> k) | (b << (8 - k)) : b) & 0xFF;
        scr_put_byte(cx, y * 8 + r, rot & (0xFF >> k), keep, ATTR_P);
        if (write_right)
            scr_put_byte(cx + 1, y * 8 + r, rot & keep, 0, ATTR_P);
    }
    await typing_pause();
}

function put_var_char_cs(c) {
    return put_var_char(c + g_charset_offset);
}

/* ------------------------------------------------------------ bullets -- */

async function wait_next_page() {
    center();
    const x = W.pos_x, y = W.pos_y;
    for (;;) {
        if (inkey_menu() & KEYPRESS_FIRE)
            break;
        const c = WAIT_TO_KEY_BULLET + g_cycle_option;
        await halt();
        put_8x8_char_at(c, x, y);
    }
    while (inkey_menu())
        await halt();
    clear_line();
    W.pos_x = W.min_x;
}

function print_selected_option_bullet(c) {
    if (!g_option_bullet_enabled)
        return;
    const o = g_options[g_selected_option & (MAXIMUM_OPTIONS - 1)];
    put_8x8_char_at(c, o.x, o.y);
}

async function animate_option_bullet() {
    const c = SELECTED_BULLET + g_cycle_option;
    await halt();
    print_selected_option_bullet(c);
}

/* ------------------------------------------------------------ strings -- */

function is_break(ch) {
    return ch === 0 || ch === 13 || ch === 10 || ch === 32 || ch === undefined;
}

/* PRINT_STR: prints the bytes of s, wrapping the words that don't fit. */
async function print_str(s) {
    let p = 0;
    for (;;) {
        const ch = s[p];
        if (ch === undefined || ch === 0)
            return;
        if (ch === 13 || ch === 10) {
            await crlf();
            g_skip_spaces = 0;
            p++;
            continue;
        }
        if (ch === 32) {
            if (!g_skip_spaces) {
                await put_var_char_cs(32);
                if (g_skip_spaces)  /* the space made a new line */
                    W.pos_x = W.min_x;
            }
            p++;
            continue;
        }
        let width = 0;
        for (let q = p; !is_break(s[q]); q++)
            width += char_width(s[q] + g_charset_offset);
        const room = W.max_x - W.pos_x;
        if (room >= 0 && room < width)
            await crlf();
        while (!is_break(s[p])) {
            await put_var_char_cs(s[p]);
            g_skip_spaces = 0;
            p++;
        }
    }
}

/* PRINT_TOKEN_STR: TEXT at p of code, each byte as 255 - c, 128+n the
 * abbreviation n, ended by 10. Words are printed as they complete. Returns
 * the position past the end. */
async function print_token_str(code, p) {
    let buf = [];
    const flush = async () => {
        const b = buf;
        buf = [];
        await print_str(b);
    };
    const put = async (ch) => {         /* the C buffer: 511 at most */
        if (buf.length >= 511)
            await flush();
        buf.push(ch);
    };
    for (;;) {
        const c = 255 - code[p++];
        if (c & 0x80) {
            const t = g_token[c & 0x7F];
            if (t)
                for (const ch of t) {
                    await put(ch);
                    if (ch === 32 || ch === 10 || ch === 13)
                        await flush();
                }
            continue;
        }
        if (c !== 10)
            await put(c);
        if (c === 32 || c === 10)
            await flush();
        if (c === 10)
            break;
    }
    return p;
}

function digits(v) {
    const n = v & 0xFFFF;
    const s = String(n);
    return Array.from(s, (ch) => ch.charCodeAt(0));
}

function print_a_byte(v) {
    return print_str(digits(v));
}

async function backspace() {
    const l = g_width_backspace;
    let x = W.pos_x, y = W.pos_y;
    let a = x;
    for (;;) {
        a -= l;
        if (a >= 0 && a >= W.min_x) {
            x = a;
            break;
        }
        if (y === 0 || y - 1 < W.min_y)
            break;
        y--;
        if (W.printed_lines)        /* 1.7.1: not below 0 */
            W.printed_lines--;
        a = s_max_x_backspace;
    }
    W.pos_x = x;
    W.pos_y = y;
    await put_var_char_cs(32);
    W.pos_x = x;
    W.pos_y = y;
}
