/*
 * Choose Your Destiny - the interpreter for the web: the screen.
 *
 * Port of src/zxv/screen.c, with its structures: what is seen is VRAM, 4 bpp
 * (a word of 32 bits for 8 pixels, the leftmost in the low nibble); the
 * shadow keeps, for every pixel, whether it is ink or paper (1 bpp) and, for
 * every 8x8 cell, its attribute: the Spectrum's byte and ATTR_INK_HI /
 * ATTR_PAPER_HI for ink or paper 8-15. Cells painted from a picture without
 * colour clash (a PNG) are "native": the attribute commands leave them.
 * The page paints VRAM with PALETTE (table 0, RGB565) and BORDER_COLOUR.
 */

const ATTR_INK_HI = 0x100, ATTR_PAPER_HI = 0x200;
const IMG_SPECTRUM = 0, IMG_NATIVE = 1, IMG_F_PALETTE = 0x01, IMG_HEAD = 40;

let SCR_W = 256, SCR_H = 192, SCR_COLS = 32, SCR_ROWS = 24;
let SCR_MODE = 0;

const VRAM = new Uint32Array(384 * 64);     /* SCR_H rows of SCR_COLS words */
const s_bits = new Uint8Array(384 * 64);
const s_attr = new Uint16Array(48 * 64);
const s_native = new Uint8Array(48 * 64);
const PALETTE = new Uint16Array(16);        /* what the screen shows */
let BORDER_COLOUR = 0;
let SCR_DIRTY = true;                       /* the page repaints when set */

/* The picture store */
const s_img_pix = new Uint32Array(384 * 64);
const s_img_shadow = new Uint8Array(384 * 64 + 48 * 64);
let s_img_bits = s_img_shadow;
let s_img_attr = s_img_shadow;
let s_img_kind = IMG_SPECTRUM;
let s_img_lines = 0, s_img_att_rows = 0, s_img_cols = 32, s_img_flags = 0;
const s_img_palette = new Uint16Array(16);
let s_custom_palette = false;
const s_exp = new Uint32Array(256);         /* bit i of a byte -> nibble i set */
let s_flash_phase = 0;

const STD_PALETTE = [
    0x0000, 0x001B, 0xD800, 0xD81B, 0x06C0, 0x06DB, 0xDEC0, 0xDEDB,
    0x0000, 0x001F, 0xF800, 0xF81F, 0x07E0, 0x07FF, 0xFFE0, 0xFFFF,
];
const s_user = new Uint16Array(STD_PALETTE);
const s_pal = new Uint16Array(STD_PALETTE);
let s_faded = false;

function scr_init(mode) {
    for (let b = 0; b < 256; b++) {
        let w = 0;
        for (let i = 0; i < 8; i++)
            if (b & (0x80 >> i))
                w |= 0xF << (4 * i);
        s_exp[b] = w;
    }
    SCR_MODE = mode;
    if (mode === 1) {
        SCR_W = 512; SCR_H = 384; SCR_COLS = 64; SCR_ROWS = 48;
    } else {
        SCR_W = 256; SCR_H = 192; SCR_COLS = 32; SCR_ROWS = 24;
    }
    PALETTE.set(STD_PALETTE);
    s_bits.fill(0);
    s_attr.fill(0x38);
    s_native.fill(0);
    /* The loading screen (mode 0): shown until the program clears it, as the
     * ROM of ZX-V leaves it. */
    const load = bank("load");
    if ((g_meta.flags & CYD_META_F_LOADSCR) && load && mode === 0)
        show_scr(load);
    else
        VRAM.fill(0x77777777);      /* paper 7, like the cleared Spectrum */
    const sh = SCR_H * SCR_COLS + SCR_ROWS * SCR_COLS;
    s_img_bits = s_img_shadow.subarray(0, sh);
    s_img_attr = s_img_shadow.subarray(SCR_H * SCR_COLS, sh);
    s_img_bits.fill(0);
    s_img_pix.fill(0);
    SCR_DIRTY = true;
}

/* A .scr straight to VRAM (cydc_zxv.loading_screen), mode 0. */
function show_scr(scr) {
    for (let y = 0; y < 192; y++) {
        const third = y >> 6, rest = y & 63, crow = rest >> 3, prow = rest & 7;
        for (let cx = 0; cx < 32; cx++) {
            const b = scr[third * 2048 + prow * 256 + crow * 32 + cx];
            const a = scr[6144 + (y >> 3) * 32 + cx];
            const br = (a & 0x40) ? 8 : 0;
            const ink = (a & 7) | br, pap = ((a >> 3) & 7) | br;
            const e = s_exp[b];
            VRAM[y * 32 + cx] = (colour_word(ink) & e) | (colour_word(pap) & ~e);
        }
    }
}

function scr_border(c) {
    BORDER_COLOUR = c;
    SCR_DIRTY = true;
}

function attr_ink(a) {
    const i = (a & 7) | ((a & (0x40 | ATTR_INK_HI)) ? 8 : 0);
    const p = ((a >> 3) & 7) | ((a & (0x40 | ATTR_PAPER_HI)) ? 8 : 0);
    return ((a & 0x80) && s_flash_phase) ? p : i;
}

function attr_paper(a) {
    const i = (a & 7) | ((a & (0x40 | ATTR_INK_HI)) ? 8 : 0);
    const p = ((a >> 3) & 7) | ((a & (0x40 | ATTR_PAPER_HI)) ? 8 : 0);
    return ((a & 0x80) && s_flash_phase) ? i : p;
}

function colour_word(c) {
    return Math.imul(c, 0x11111111);
}

/* A shadow byte (8 pixels at column cx, pixel row py): the bits of `keep`
 * stay, the rest take `bits`, in the colours of attr. */
function scr_put_byte(cx, py, bits, keep, attr) {
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return;
    const i = py * SCR_COLS + cx;
    s_bits[i] = (s_bits[i] & keep) | (bits & ~keep);
    const e = s_exp[bits & 0xFF];
    const colour = (colour_word(attr_ink(attr)) & e) | (colour_word(attr_paper(attr)) & ~e);
    const k = s_exp[keep & 0xFF];
    VRAM[i] = (VRAM[i] & k) | (colour & ~k);
    SCR_DIRTY = true;
}

function recolour_cell(cx, cy) {
    if (s_native[cy * SCR_COLS + cx])
        return;
    const a = s_attr[cy * SCR_COLS + cx];
    const ink = colour_word(attr_ink(a)), pap = colour_word(attr_paper(a));
    let i = cy * 8 * SCR_COLS + cx;
    for (let r = 0; r < 8; r++, i += SCR_COLS) {
        const e = s_exp[s_bits[i]];
        VRAM[i] = (ink & e) | (pap & ~e);
    }
    SCR_DIRTY = true;
}

function scr_put_8x8(cx, cy, glyph, at, attr) {
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    s_attr[cy * SCR_COLS + cx] = attr;
    s_native[cy * SCR_COLS + cx] = 0;
    for (let r = 0; r < 8; r++)
        scr_put_byte(cx, cy * 8 + r, glyph[at + r], 0, attr);
}

function scr_set_attr(cx, cy, attr) {
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    s_attr[cy * SCR_COLS + cx] = attr;
}

/* GETATTR: the Spectrum's byte; ink or paper 8-15 count as BRIGHT. */
function scr_get_attr(cx, cy) {
    const a = s_attr[cy * SCR_COLS + cx];
    return (a & 0xFF) | ((a & (ATTR_INK_HI | ATTR_PAPER_HI)) ? 0x40 : 0);
}

function scr_clear_rect(cx, cy, w, h, attr) {
    const pap = colour_word(attr_paper(attr));
    for (let y = cy; y < cy + h && y < SCR_ROWS; y++)
        for (let x = cx; x < cx + w && x < SCR_COLS; x++) {
            s_attr[y * SCR_COLS + x] = attr;
            s_native[y * SCR_COLS + x] = 0;
            let i = y * 8 * SCR_COLS + x;
            for (let r = 0; r < 8; r++, i += SCR_COLS) {
                s_bits[i] = 0;
                VRAM[i] = pap;
            }
        }
    SCR_DIRTY = true;
}

/* The rectangle of cells one character row up; the last row is left with
 * its pixels cleared (the caller clears it with scr_clear_rect). */
function scr_scroll_up(cx, cy, w, h) {
    if (w <= 0 || h <= 0)
        return;
    if (cx + w > SCR_COLS)
        w = SCR_COLS - cx;
    const py0 = cy * 8, py1 = (cy + h - 1) * 8;
    for (let py = py0; py < py1; py++) {
        const d = py * SCR_COLS + cx, s = d + 8 * SCR_COLS;
        for (let x = 0; x < w; x++) {
            s_bits[d + x] = s_bits[s + x];
            VRAM[d + x] = VRAM[s + x];
        }
    }
    for (let y = cy; y < cy + h - 1; y++)
        for (let x = cx; x < cx + w; x++) {
            s_attr[y * SCR_COLS + x] = s_attr[(y + 1) * SCR_COLS + x];
            s_native[y * SCR_COLS + x] = s_native[(y + 1) * SCR_COLS + x];
        }
    for (let x = cx; x < cx + w; x++) {
        const pap = colour_word(attr_paper(s_attr[(cy + h - 1) * SCR_COLS + x]));
        let i = py1 * SCR_COLS + x;
        for (let r = 0; r < 8; r++, i += SCR_COLS) {
            s_bits[i] = 0;
            VRAM[i] = pap;
        }
    }
    SCR_DIRTY = true;
}

function scr_fill_attr(cx, cy, w, h, attr) {
    for (let y = cy; y < cy + h; y++)
        for (let x = cx; x < cx + w; x++) {
            s_attr[y * SCR_COLS + x] = attr;
            recolour_cell(x, y);
        }
}

function scr_put_attr(cx, cy, attr, mask) {
    /* The Spectrum's byte under the mask; a new ink or paper drops its 8-15. */
    const i = cy * SCR_COLS + cx;
    let hi = s_attr[i] & (ATTR_INK_HI | ATTR_PAPER_HI);
    if (mask & 0x07)
        hi &= ~ATTR_INK_HI;
    if (mask & 0x38)
        hi &= ~ATTR_PAPER_HI;
    s_attr[i] = (s_attr[i] & 0xFF & ~mask) | (attr & mask) | hi;
    recolour_cell(cx, cy);
}

/* One FADEOUT step: INK and PAPER of every cell down by one, if not 0. */
function scr_fade_step(cx, cy, w, h) {
    for (let y = cy; y < cy + h; y++)
        for (let x = cx; x < cx + w; x++) {
            if (s_native[y * SCR_COLS + x])
                continue;
            const c = s_attr[y * SCR_COLS + x];
            let d = 0;
            if (c & 0x07) d |= 0x01;
            if (c & 0x38) d |= 0x08;
            s_attr[y * SCR_COLS + x] = c - d;
            recolour_cell(x, y);
        }
}

/* FLASH: ink and paper swap every 16 frames of 50 Hz, like the ULA. */
function scr_flash_update() {
    const phase = (g_frames >> 4) & 1;
    if (phase === s_flash_phase)
        return;
    s_flash_phase = phase;
    let any = false;
    for (let i = 0; i < SCR_ROWS * SCR_COLS; i++)
        if (s_attr[i] & 0x80) {
            any = true;
            break;
        }
    if (!any)
        return;
    for (let y = 0; y < SCR_ROWS; y++)
        for (let x = 0; x < SCR_COLS; x++)
            if (s_attr[y * SCR_COLS + x] & 0x80)
                recolour_cell(x, y);
}

/* ----------------------------------------------------------- palette -- */

/* s_pal is what the screen should show: the adventure's own (s_user, the
 * standard ones changed by PALETTE) or those of the last native picture
 * DISPLAYed with a palette. After FADEOUT of one operand the table stays
 * black (s_faded) until FADEIN, whatever changes. */
function write_palette(pal) {
    PALETTE.set(pal);
    SCR_DIRTY = true;
}

function set_palette(pal) {
    s_pal.set(pal);
    if (!s_faded)
        write_palette(s_pal);
}

/* PALETTE n, r, g, b: a colour of the adventure, on screen at once. */
function scr_palette(n, rgb565) {
    n &= 15;
    s_user[n] = rgb565;
    s_pal[n] = rgb565;
    if (!s_faded)
        write_palette(s_pal);
}

/* a + (b - a) * k / n in each component of RGB565, rounded. */
function mix565(a, b, k, n) {
    const SHIFT = [11, 5, 0], MASK = [31, 63, 31];
    let r = 0;
    for (let c = 0; c < 3; c++) {
        const x = (a >> SHIFT[c]) & MASK[c], y = (b >> SHIFT[c]) & MASK[c];
        const d = (y - x) * k;
        const v = x + (d >= 0 ? Math.trunc((d + (n >> 1)) / n) : -Math.trunc((-d + (n >> 1)) / n));
        r |= v << SHIFT[c];
    }
    return r;
}

/* FADEOUT frames (fade_in false): table 0 to black; FADEIN frames: from
 * black to the colours it should have. One step a frame (50 Hz). */
async function scr_palette_fade(fade_in, frames) {
    const BLACK = new Uint16Array(16);
    const now = new Uint16Array(16);
    if (fade_in && !s_faded)
        return;
    if (!fade_in && s_faded)
        return;
    const from = fade_in ? BLACK : s_pal, to = fade_in ? s_pal : BLACK;
    for (let k = 1; k <= frames; k++) {
        for (let i = 0; i < 16; i++)
            now[i] = mix565(from[i], to[i], k, frames);
        await halt();
        write_palette(now);
    }
    s_faded = !fade_in;
    write_palette(to);
}

/* ----------------------------------------------------------- pictures -- */

/* PICTURE of a native picture (a PNG): its header and its data, in the
 * layout of the store. */
function scr_img_native(head, data) {
    s_img_kind = head[0];
    s_img_lines = head[2] | head[3] << 8;
    s_img_att_rows = head[4] | head[5] << 8;
    s_img_flags = head[6];
    s_img_cols = head[7] && head[7] < SCR_COLS ? head[7] : SCR_COLS;
    for (let i = 0; i < 16; i++)
        s_img_palette[i] = head[8 + 2 * i] | head[9 + 2 * i] << 8;
    if (head[1] !== SCR_COLS)
        sys_error(1);
    s_img_bits.fill(0);
    s_img_pix.fill(0);
    if (s_img_kind === IMG_NATIVE) {
        const max = SCR_H * SCR_COLS * 4;
        if (data.length > max)
            sys_error(1);
        new Uint8Array(s_img_pix.buffer).set(data);
    } else {
        if (data.length > s_img_bits.length)
            sys_error(1);
        s_img_bits.set(data);
    }
}

function rev8(b) {
    b = ((b & 0xF0) >> 4) | ((b & 0x0F) << 4);
    b = ((b & 0xCC) >> 2) | ((b & 0x33) << 2);
    return ((b & 0xAA) >> 1) | ((b & 0x55) << 1);
}

/* PICTURE of a Spectrum picture: IMG_LOAD of screen_manager_tape.asm with
 * the engine's .csc: [size(2)][lines][attribute rows | mirror bit]
 * [ZX0 pixels: 32 bytes per line, linear][ZX0 attributes]. */
function scr_img_csc(csc) {
    if (csc.length < 6)
        return false;
    const lines = csc[2], att = csc[3];
    const rows = att & 0x7F;
    s_img_bits.fill(0);
    const tmp = new Uint8Array(32 * 192 + 32 * 24);
    const r1 = zx0_decompress(csc.subarray(4), tmp, 32 * 192);
    if (!r1)
        return false;
    const attrs = tmp.subarray(32 * 192);
    if (!zx0_decompress(csc.subarray(4 + r1.used), attrs, 32 * 24))
        return false;
    const pix = tmp;
    if (att & 0x80) {
        for (let y = 0; y < lines && y < 192; y++)
            for (let i = 0; i < 16; i++)
                pix[y * 32 + 31 - i] = rev8(pix[y * 32 + i]);
        for (let y = 0; y < rows && y < 24; y++)
            for (let i = 0; i < 16; i++)
                attrs[y * 32 + 31 - i] = attrs[y * 32 + i];
    }
    for (let y = 0; y < 192; y++)
        for (let x = 0; x < 32; x++)
            s_img_bits[y * SCR_COLS + x] = pix[y * 32 + x];
    for (let y = 0; y < 24; y++)
        for (let x = 0; x < 32; x++)
            s_img_attr[y * SCR_COLS + x] = attrs[y * 32 + x];
    s_img_pix.fill(0);
    s_img_kind = IMG_SPECTRUM;
    s_img_cols = SCR_COLS < 32 ? SCR_COLS : 32;     /* a .scr: 32 columns */
    s_img_lines = lines;
    s_img_att_rows = rows;
    s_img_flags = 0;
    return true;
}

/* The colours of a native picture: its own palette, or back to those of the
 * adventure if another picture had changed them. */
function native_palette() {
    if (s_img_kind !== IMG_NATIVE)
        return;
    if (s_img_flags & IMG_F_PALETTE) {
        set_palette(s_img_palette);
        s_custom_palette = true;
    } else if (s_custom_palette) {
        set_palette(s_user);
        s_custom_palette = false;
    }
}

/* Copies the cells (sx, sy, w, h) of the store to (dx, dy) of the screen. */
function copy_cells(sx, sy, w, h, dx, dy, max_line) {
    for (let y = 0; y < h; y++)
        for (let r = 0; r < 8; r++) {
            const sl = (sy + y) * 8 + r, dl = (dy + y) * 8 + r;
            if (sl >= max_line)
                continue;
            for (let x = 0; x < w; x++) {
                const si = sl * SCR_COLS + sx + x, di = dl * SCR_COLS + dx + x;
                if (s_img_kind === IMG_NATIVE) {
                    s_bits[di] = 0;
                    VRAM[di] = s_img_pix[si];
                } else {
                    s_bits[di] = s_img_bits[si];
                }
            }
        }
    for (let y = 0; y < h; y++)
        for (let x = 0; x < w; x++) {
            const di = (dy + y) * SCR_COLS + dx + x;
            if (s_img_kind === IMG_NATIVE) {
                s_native[di] = 1;
                s_attr[di] = ATTR_P;
            } else {
                s_native[di] = 0;
                s_attr[di] = s_img_attr[(sy + y) * SCR_COLS + sx + x];
                recolour_cell(dx + x, dy + y);
            }
        }
    SCR_DIRTY = true;
}

/* DISPLAY (COPY_SCREEN): the picture's lines and its attribute rows, only
 * its columns. */
function scr_display() {
    let rows = s_img_att_rows;
    if (rows > SCR_ROWS)
        rows = SCR_ROWS;
    const lines = s_img_lines < SCR_H ? s_img_lines : SCR_H;
    native_palette();
    const cols = s_img_cols;
    if (s_img_kind === IMG_NATIVE) {
        copy_cells(0, 0, cols, rows, 0, 0, lines);
        return;
    }
    for (let y = 0; y < lines; y++)
        for (let x = 0; x < cols; x++)
            s_bits[y * SCR_COLS + x] = s_img_bits[y * SCR_COLS + x];
    for (let y = 0; y < rows; y++)
        for (let x = 0; x < cols; x++) {
            s_attr[y * SCR_COLS + x] = s_img_attr[y * SCR_COLS + x];
            s_native[y * SCR_COLS + x] = 0;
        }
    for (let y = 0; y < rows; y++)
        for (let x = 0; x < cols; x++)
            recolour_cell(x, y);
}

/* BLIT: a rectangle of cells of the store to the screen (already clipped). */
function scr_blit(sx, sy, w, h, dx, dy) {
    if (sx + w > SCR_COLS) w = SCR_COLS - sx;
    if (sy + h > SCR_ROWS) h = SCR_ROWS - sy;
    if (w <= 0 || h <= 0)
        return;
    native_palette();
    copy_cells(sx, sy, w, h, dx, dy, SCR_H);
}

/* ------------------------------------------------- for the libraries -- */

function scr_bits_get(cx, py) {
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return 0;
    return s_bits[py * SCR_COLS + cx];
}

function scr_bits_set(cx, py, v, keep) {
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return;
    scr_put_byte(cx, py, v, keep, s_attr[(py >> 3) * SCR_COLS + cx]);
}

function scr_attr_set(cx, cy, a) {
    if (cx < 0 || cx >= SCR_COLS || cy < 0 || cy >= SCR_ROWS)
        return;
    s_attr[cy * SCR_COLS + cx] = a;
    s_native[cy * SCR_COLS + cx] = 0;
    recolour_cell(cx, cy);
}

/* What sprSave keeps of a cell: its 8 lines as seen, their bits, the
 * attribute and the native flag. */
function scr_cell_save(cx, cy) {
    const words = new Uint32Array(8), bits = new Uint8Array(8);
    let i = cy * 8 * SCR_COLS + cx;
    for (let r = 0; r < 8; r++, i += SCR_COLS) {
        words[r] = VRAM[i];
        bits[r] = s_bits[i];
    }
    return { words, bits, attr: s_attr[cy * SCR_COLS + cx], native: s_native[cy * SCR_COLS + cx] };
}

function scr_cell_restore(cx, cy, c) {
    let i = cy * 8 * SCR_COLS + cx;
    for (let r = 0; r < 8; r++, i += SCR_COLS) {
        VRAM[i] = c.words[r];
        s_bits[i] = c.bits[r];
    }
    s_attr[cy * SCR_COLS + cx] = c.attr;
    s_native[cy * SCR_COLS + cx] = c.native;
    SCR_DIRTY = true;
}

function img_bits_get(x, y) {
    const i = y * SCR_COLS + x;
    if (i < 0 || i >= SCR_H * SCR_COLS)
        return 0;
    return s_img_kind === IMG_SPECTRUM ? s_img_bits[i] : 0;
}

function img_attr_get(x, y) {
    const i = y * SCR_COLS + x;
    if (i < 0 || i >= SCR_ROWS * SCR_COLS)
        return 0;
    return s_img_attr[i];
}

function img_native() {
    return s_img_kind === IMG_NATIVE;
}

function img_pix_get(x, y) {
    const i = y * SCR_COLS + x;
    if (s_img_kind !== IMG_NATIVE || i < 0 || i >= SCR_H * SCR_COLS)
        return 0;
    return s_img_pix[i];
}

function scr_word_get(cx, py) {
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return 0;
    return VRAM[py * SCR_COLS + cx];
}

/* The pixels of `mask` take those of w; the cell becomes native. */
function scr_word_set(cx, py, w, mask) {
    if (cx < 0 || cx >= SCR_COLS || py < 0 || py >= SCR_H)
        return;
    const i = py * SCR_COLS + cx;
    VRAM[i] = (VRAM[i] & ~mask) | (w & mask);
    s_native[(py >> 3) * SCR_COLS + cx] = 1;
    SCR_DIRTY = true;
}
