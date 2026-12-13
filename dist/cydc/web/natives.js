/*
 * Choose Your Destiny - the interpreter for the web: the native routines of
 * lib/.
 *
 * Port of src/zxv/natives.c: the routines that the libraries bring as Z80
 * code on the Spectrum, one per exported name, doing the same on FLAGS and
 * on the screen. The compiler points every CALL at an index of the bank
 * "nat" (the names it needs, NUL after each); natives_init resolves them.
 * A routine of the program itself (IMPORT) doesn't compile for this target.
 */

/* ------------------------------------------------------- math16_32 -- */

const ML_A = 236, ML_B = 240, ML_C = 244, ML_CMP = 253;

function nrd32(a) {
    return (FLAGS[a] | FLAGS[a + 1] << 8 | FLAGS[a + 2] << 16 | FLAGS[a + 3] << 24) >>> 0;
}

function nwr32(a, v) {
    FLAGS[a] = v;
    FLAGS[a + 1] = v >>> 8;
    FLAGS[a + 2] = v >>> 16;
    FLAGS[a + 3] = v >>> 24;
}

function nrd16(a) {
    return FLAGS[a] | FLAGS[a + 1] << 8;
}

function nwr16(a, v) {
    FLAGS[a] = v;
    FLAGS[a + 1] = v >>> 8;
}

function compare(a, b) {
    const r = a < b ? 0 : a === b ? 1 : 2;
    FLAGS[ML_CMP] = r;
    return r;
}

function nat_div32() {
    let a = nrd32(ML_A), c = 0;
    const b = nrd32(ML_B);
    for (let i = 0; i < 32; i++) {
        const top = a >>> 31;
        a = (a << 1) >>> 0;
        c = ((c << 1) | top) >>> 0;
        if (c >= b) {
            c = (c - b) >>> 0;
            a = (a | 1) >>> 0;
        }
    }
    nwr32(ML_A, a);
    nwr32(ML_C, c);
    return 0;
}

async function nat_print32() {
    let n = 0;
    nwr32(ML_B, 10);
    do {
        nat_div32();
        FLAGS[224 + n++] = FLAGS[ML_C];
    } while (nrd32(ML_A));
    FLAGS[234] = n;
    while (n)
        await put_var_char(0x30 + FLAGS[224 + --n]);
    return 0;
}

/* --------------------------------------------------------- strings -- */

const ST_BASE = 216, ST_LEN = 217, ST_B2 = 222, ST_RES = 223;

/* ------------------------------------------------------- sprites -- */

const SPR_P = 200, SPR_SLOTS = 4;
const P = (n) => FLAGS[SPR_P + n];
let s_px = 0;
let s_col = 0, s_shift = 0, s_cols = 0, s_y = 0, s_lines = 0, s_row0 = 0, s_srows = 0;
const s_slot = [];
for (let i = 0; i < SPR_SLOTS; i++)
    s_slot.push({ col: 0, row: 0, cols: 0, rows: 0, cell: [] });

function spr_clip() {
    let w = P(2);
    if (P(6) >= SCR_COLS || !w)
        return false;
    const x = P(6) * 8 + (s_px ? P(12) : 0);
    if (x >= SCR_W)
        return false;
    s_shift = x & 7;
    s_col = x >> 3;
    if (s_shift)
        w = w === 255 ? 255 : w + 1;    /* shifted it takes one more column */
    s_cols = w < SCR_COLS - s_col ? w : SCR_COLS - s_col;
    if (P(7) >= SCR_ROWS)
        return false;
    s_y = P(7) * 8 + P(10);
    if (s_y >= SCR_H)
        return false;
    const h = (P(3) < SCR_ROWS ? P(3) : SCR_ROWS) * 8;
    s_lines = h < SCR_H - s_y ? h : SCR_H - s_y;
    if (!s_lines)
        return false;
    s_row0 = s_y >> 3;
    s_srows = ((s_y + s_lines - 1) >> 3) - s_row0 + 1;
    return true;
}

function spr_shrow(x, y, shn, out) {
    const lowm = 0xFF >> s_shift;
    let carry = 0, i;
    for (i = 0; i < shn; i++) {
        const b = img_bits_get(x + i, y);
        const r = ((b >> s_shift) | (b << (8 - s_shift))) & 0xFF;
        out[i] = (r & lowm) | carry;
        carry = r & ~lowm & 0xFF;
    }
    out[i] = carry;
}

function spr_line(l, spr, mask, with_mask) {
    const sy = P(1) * 8 + l, my = P(5) * 8 + l;
    if (s_shift) {
        const shn = P(2) < s_cols ? P(2) : s_cols;
        spr_shrow(P(0), sy, shn, spr);
        if (with_mask)
            spr_shrow(P(4), my, shn, mask);
        return;
    }
    for (let c = 0; c < s_cols; c++) {
        spr[c] = img_bits_get(P(0) + c, sy);
        if (with_mask)
            mask[c] = img_bits_get(P(4) + c, my);
    }
}

/* A sheet in a native picture (a PNG): the pixels keep their colours; a
 * pixel of the mask or of the sprite that isn't colour 0 covers. */
function nibbles(w) {
    let m = 0;
    for (let i = 0; i < 8; i++)
        if ((w >>> (4 * i)) & 15)
            m |= 0xF << (4 * i);
    return m;
}

function spr_wrow(x, y, n, out) {
    if (!s_shift) {
        for (let i = 0; i < n; i++)
            out[i] = img_pix_get(x + i, y);
        return;
    }
    const sh = 4 * s_shift;
    let carry = 0, i;
    for (i = 0; i < n; i++) {
        const w = img_pix_get(x + i, y);
        out[i] = (w << sh) | carry;
        carry = w >>> (32 - sh);
    }
    out[i] = carry;
}

function spr_native(with_mask) {
    const spr = new Uint32Array(65), mask = new Uint32Array(65);
    const n = s_shift ? (P(2) < s_cols ? P(2) : s_cols) : s_cols;
    for (let l = 0; l < s_lines; l++) {
        spr_wrow(P(0), P(1) * 8 + l, n, spr);
        if (with_mask)
            spr_wrow(P(4), P(5) * 8 + l, n, mask);
        for (let c = 0; c < s_cols; c++) {
            const cx = s_col + c, py = s_y + l;
            if (with_mask)
                scr_word_set(cx, py, spr[c], nibbles(mask[c]) | nibbles(spr[c]));
            else
                scr_word_set(cx, py, scr_word_get(cx, py) ^ spr[c], 0xFFFFFFFF);
        }
    }
}

function spr_attrs() {
    if (!P(8))
        return;
    const acol = s_col + (s_shift >= 4 ? 1 : 0);
    if (acol >= SCR_COLS)
        return;
    const acnt = P(2) < SCR_COLS - acol ? P(2) : SCR_COLS - acol;
    const arow = (s_y + 4) >> 3;
    if (arow >= SCR_ROWS)
        return;
    const rows = P(3) < SCR_ROWS - arow ? P(3) : SCR_ROWS - arow;
    for (let r = 0; r < rows; r++)
        for (let c = 0; c < acnt; c++) {
            let any = 0;
            for (let k = 0; k < 8; k++)
                any |= img_bits_get(P(4) + c, (P(5) + r) * 8 + k);
            if (any)
                scr_attr_set(acol + c, arow + r, img_attr_get(P(0) + c, P(1) + r));
        }
}

function nat_sprdraw() {
    const spr = new Uint8Array(65), mask = new Uint8Array(65);
    if (!spr_clip())
        return 0;
    if (img_native()) {
        spr_native(true);
        return 0;
    }
    for (let l = 0; l < s_lines; l++) {
        spr_line(l, spr, mask, true);
        for (let c = 0; c < s_cols; c++) {
            const cx = s_col + c, py = s_y + l;
            const v = (scr_bits_get(cx, py) & ~mask[c]) | spr[c];
            scr_bits_set(cx, py, v & 0xFF, ~(mask[c] | spr[c]) & 0xFF);
        }
    }
    spr_attrs();
    return 0;
}

function nat_sprxor() {
    const spr = new Uint8Array(65);
    if (!spr_clip())
        return 0;
    if (img_native()) {
        spr_native(false);
        return 0;
    }
    for (let l = 0; l < s_lines; l++) {
        spr_line(l, spr, null, false);
        for (let c = 0; c < s_cols; c++) {
            const cx = s_col + c, py = s_y + l;
            scr_bits_set(cx, py, scr_bits_get(cx, py) ^ spr[c], ~spr[c] & 0xFF);
        }
    }
    return 0;
}

function spr_slot() {
    if (P(11) >= SPR_SLOTS) {
        FLAGS[SPR_P + 9] = 2;
        return -1;
    }
    return P(11);
}

function nat_sprsave() {
    FLAGS[SPR_P + 9] = 0;
    const n = spr_slot();
    if (n < 0)
        return 0;
    s_slot[n].rows = 0;             /* empty until it is saved */
    if (!spr_clip())
        return 0;
    if (s_cols * s_srows > (s_px ? 12 : 8)) {
        FLAGS[SPR_P + 9] = 1;       /* it doesn't fit */
        return 0;
    }
    const sl = s_slot[n];
    sl.col = s_col;
    sl.row = s_row0;
    sl.cols = s_cols;
    sl.rows = s_srows;
    sl.cell = [];
    for (let r = 0; r < s_srows; r++)
        for (let c = 0; c < s_cols; c++)
            sl.cell.push(scr_cell_save(s_col + c, s_row0 + r));
    return 0;
}

function nat_sprrestore() {
    FLAGS[SPR_P + 9] = 0;
    const n = spr_slot();
    if (n < 0 || !s_slot[n].rows)
        return 0;
    const sl = s_slot[n];
    let e = 0;
    for (let r = 0; r < sl.rows; r++)
        for (let c = 0; c < sl.cols; c++)
            scr_cell_restore(sl.col + c, sl.row + r, sl.cell[e++]);
    return 0;
}

/* ----------------------------------------------------------- table -- */

/* The A each routine leaves is what CALL gives when used as a value. Some
 * print: those return a promise. */
const NATIVES = {
    "math16_32:nat_add16": () => { nwr16(ML_A, nrd16(ML_A) + nrd16(ML_B)); return FLAGS[ML_A + 1]; },
    "math16_32:nat_add32": () => { nwr32(ML_A, nrd32(ML_A) + nrd32(ML_B)); return FLAGS[ML_A + 3]; },
    "math16_32:nat_sub16": () => { nwr16(ML_A, nrd16(ML_A) - nrd16(ML_B)); return FLAGS[ML_A + 1]; },
    "math16_32:nat_sub32": () => { nwr32(ML_A, nrd32(ML_A) - nrd32(ML_B)); return FLAGS[ML_A + 3]; },
    "math16_32:nat_cmp16": () => compare(nrd16(ML_A), nrd16(ML_B)),
    "math16_32:nat_cmp32": () => compare(nrd32(ML_A), nrd32(ML_B)),
    "math16_32:nat_shl16": () => { nwr16(ML_A, nrd16(ML_A) << 1); return 0; },
    "math16_32:nat_shl32": () => { nwr32(ML_A, nrd32(ML_A) << 1); return 0; },
    "math16_32:nat_shr16": () => { nwr16(ML_A, nrd16(ML_A) >>> 1); return 0; },
    "math16_32:nat_shr32": () => { nwr32(ML_A, nrd32(ML_A) >>> 1); return 0; },
    /* C = A * B by shifts: A ends shifted out (0), and B too. */
    "math16_32:nat_mul32": () => {
        nwr32(ML_C, Math.imul(nrd32(ML_A), nrd32(ML_B)));
        nwr32(ML_A, 0);
        nwr32(ML_B, 0);
        return 0;
    },
    /* C = A(16) * B(16): A2, A3 cleared, A shifted 16 left, B's low half 0. */
    "math16_32:nat_mul1632": () => {
        const a = nrd16(ML_A);
        nwr32(ML_C, Math.imul(a, nrd16(ML_B)));
        nwr32(ML_A, a << 16);
        nwr16(ML_B, 0);
        return 0;
    },
    "math16_32:nat_div32": nat_div32,
    "math16_32:nat_print16": () => {
        FLAGS[ML_A + 2] = FLAGS[ML_A + 3] = 0;
        return nat_print32();
    },
    "math16_32:nat_print32": nat_print32,
    /* A string that runs past FLAGS+255 stops at the end of FLAGS. */
    "strings:nat_strClear": () => {
        for (let i = FLAGS[ST_BASE], n = FLAGS[ST_LEN]; n && i < 256; n--)
            FLAGS[i++] = 0;
        return 0;
    },
    "strings:nat_strLen": () => {
        let i = FLAGS[ST_BASE], n = FLAGS[ST_LEN], c = 0;
        while (n-- && i < 256 && FLAGS[i]) {
            c++;
            i++;
        }
        FLAGS[ST_RES] = c;
        return c;
    },
    "strings:nat_strPrint": async () => {
        for (let i = FLAGS[ST_BASE], n = FLAGS[ST_LEN]; n && i < 256 && FLAGS[i]; n--)
            await put_var_char(FLAGS[i++]);
        return 0;
    },
    /* LDIR: forwards, byte by byte (an overlap repeats, as on the Z80). */
    "strings:nat_strCopy": () => {
        for (let s = FLAGS[ST_BASE], d = FLAGS[ST_B2], n = FLAGS[ST_LEN]; n && s < 256 && d < 256; n--)
            FLAGS[d++] = FLAGS[s++];
        return 0;
    },
    "strings:nat_strCmp": () => {
        let a = FLAGS[ST_BASE], b = FLAGS[ST_B2], n = FLAGS[ST_LEN];
        let r = 1;
        for (; n && a < 256 && b < 256; n--, a++, b++) {
            if (FLAGS[a] !== FLAGS[b]) {
                r = FLAGS[a] < FLAGS[b] ? 0 : 2;
                break;
            }
            if (!FLAGS[a])
                break;
        }
        FLAGS[ST_RES] = r;
        return r;
    },
    "sprites:nat_sprdraw": () => { s_px = 0; return nat_sprdraw(); },
    "sprites:nat_sprxor": () => { s_px = 0; return nat_sprxor(); },
    "sprites:nat_sprsave": () => { s_px = 0; return nat_sprsave(); },
    "sprites:nat_sprrestore": () => { s_px = 0; return nat_sprrestore(); },
    "sprites_px:nat_sprdraw": () => { s_px = 1; return nat_sprdraw(); },
    "sprites_px:nat_sprxor": () => { s_px = 1; return nat_sprxor(); },
    "sprites_px:nat_sprsave": () => { s_px = 1; return nat_sprsave(); },
    "sprites_px:nat_sprrestore": () => { s_px = 1; return nat_sprrestore(); },
};

const s_fn = [];

/* The names the adventure uses (bank "nat"), each to its routine. A name
 * this interpreter doesn't have: error 6, as an unknown opcode. */
function natives_init() {
    const names = bank("nat");
    if (!names)
        return;
    let name = "";
    for (const b of names) {
        if (b) {
            name += String.fromCharCode(b);
            continue;
        }
        const fn = NATIVES[name];
        if (!fn)
            sys_error(6);
        s_fn.push(fn);
        name = "";
    }
}

async function native_call(index) {
    if (index < 0 || index >= s_fn.length)
        sys_error(6);
    return (await s_fn[index]()) & 0xFF;
}
