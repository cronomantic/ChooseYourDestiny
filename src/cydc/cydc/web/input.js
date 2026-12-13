/*
 * Choose Your Destiny - the interpreter for the web: keyboard and joystick.
 *
 * Port of src/zxv/input.c. The page keeps the Spectrum keyboard matrix
 * (PLAT.keyrows, as port $FE) with the PC keys mapped onto it, so INKEY is
 * the Spectrum ROM's KEY_SCAN, K_TEST and K_DECODE in 'L' mode, as
 * inkey.asm does: the same codes as on the Spectrum.
 */

const KEYPRESS_RIGHT = 0x01, KEYPRESS_LEFT = 0x02, KEYPRESS_DOWN = 0x04;
const KEYPRESS_UP = 0x08, KEYPRESS_FIRE = 0x10;
const CONFIG_SIZE = 6;

/* MENUJOY (0 none, 1 Sinclair 1, 2 Sinclair 2, 3 cursor) and MENUKEY. */
const g_config = new Uint8Array([0, 0x71, 0x61, 0x6F, 0x70, 0x20]);     /* q a o p space */

const KEYTABLE_A = [
    0x42, 0x48, 0x59, 0x36, 0x35, 0x54, 0x47, 0x56,
    0x4E, 0x4A, 0x55, 0x37, 0x34, 0x52, 0x46, 0x43,
    0x4D, 0x4B, 0x49, 0x38, 0x33, 0x45, 0x44, 0x58,
    0x0E, 0x4C, 0x4F, 0x39, 0x32, 0x57, 0x53, 0x5A,
    0x20, 0x0D, 0x50, 0x30, 0x31, 0x51, 0x41,
];
const KEYTABLE_D = [0x0C, 0x07, 0x06, 0x04, 0x05, 0x08, 0x0A, 0x0B, 0x09, 0x0F];
const KEYTABLE_E = [
    0xE2, 0x2A, 0x3F, 0xCD, 0xC8, 0xCC, 0xCB, 0x5E,
    0xAC, 0x2D, 0x2B, 0x3D, 0x2E, 0x2C, 0x3B, 0x22,
    0xC7, 0x3C, 0xC3, 0x3E, 0xC5, 0x2F, 0xC9, 0x60,
    0xC6, 0x3A,
];

/* KEY_SCAN (ROM $028E): [d, e] if the keys make a valid combination (D the
 * shift key, $27 CAPS, $18 SYMBOL, $FF none; E the other key), else null. */
function key_scan() {
    const rows = PLAT.keyrows;
    let l = 0x2F, d = 0xFF, e = 0xFF;
    for (let row = 0; row < 8; row++, l--) {
        let h = (~rows[row]) & 0x1F;
        if (!h)
            continue;
        let a = l;
        for (;;) {
            d = (d + 1) & 0xFF;
            if (d !== 0)
                return null;            /* three keys */
            let carry;
            do {
                a = (a - 8) & 0xFF;
                carry = h & 1;
                h >>= 1;
            } while (!carry);
            d = e;
            e = a;
            if (!h)
                break;
        }
    }
    if (d === 0xFF || d === 0x27 || d === 0x18)
        return [d, e];
    return e === 0x18 ? [e, d] : null;
}

function inkey() {
    const k = key_scan();
    if (!k)
        return 0;
    const b = k[0], e = k[1];
    /* K_TEST (ROM $031E) */
    if (e >= 0x27)
        return 0;
    if (e === 0x18 && (b & 0x80))
        return 0;
    let a = KEYTABLE_A[e];
    /* K_DECODE (ROM $0333), mode 'L', CAPS LOCK off */
    if (a < 0x3A) {
        if (a < 0x30)
            return a;
        if (b === 0xFF)
            return a;
        if (b === 0x27)                 /* CAPS SHIFT */
            return KEYTABLE_D[a - 0x30];
        a -= 0x10;                      /* SYMBOL SHIFT */
        if (a === 0x22)
            return 0x40;                /* @ */
        if (a === 0x20)
            return 0x5F;                /* _ */
        return a;
    }
    if (b === 0x18)                     /* SYMBOL SHIFT */
        return KEYTABLE_E[a - 0x41];
    if (b === 0x27)                     /* CAPS SHIFT: capital */
        return a;
    return a + 0x20;
}

/* The ten equal readings of the Z80 code always agree here: the matrix
 * doesn't change while the interpreter runs without waiting. */
/* INKEY is waiting for a key: the page may show its keyboard. */
let g_wants_key = false;

async function inkey_wait() {
    g_wants_key = true;
    try {
        return await inkey_wait_keys();
    } finally {
        g_wants_key = false;
    }
}

async function inkey_wait_keys() {
    let c;
    for (;;) {
        ticks_update();
        scr_flash_update();
        c = inkey();
        if (c)
            break;
        await idle();
    }
    for (;;) {
        ticks_update();
        scr_flash_update();
        if (!inkey())
            break;
        await idle();
    }
    return c;
}

function inkey_no_wait() {
    return inkey();
}

function kempston() {
    const j = PLAT.joy();
    if (!(j & ZXV_JOY_CONNECTED))
        return 0;
    let b = j & 0x0F;
    if (j & (ZXV_JOY_FIRE1 | ZXV_JOY_FIRE2 | ZXV_JOY_FIRE3 | ZXV_JOY_FIRE4))
        b |= KEYPRESS_FIRE;
    if ((b & 0x03) === 0x03 || (b & 0x0C) === 0x0C)
        return 0;
    return b;
}

const MENU_MASKS = [KEYPRESS_UP, KEYPRESS_DOWN, KEYPRESS_LEFT, KEYPRESS_RIGHT, KEYPRESS_FIRE];
const JOY_KEYS = [
    [0x39, 0x38, 0x36, 0x37, 0x30],     /* Sinclair 1: 9 8 6 7 0 */
    [0x34, 0x33, 0x31, 0x32, 0x35],     /* Sinclair 2: 4 3 1 2 5 */
    [0x37, 0x36, 0x35, 0x38, 0x30],     /* cursor: 7 6 5 8 0 */
];

function menu_keys_match(a, keys, at) {
    let c = 0;
    for (let i = 0; i < 5; i++)
        if (a === keys[at + i])
            c |= MENU_MASKS[i];
    return c;
}

/* INKEY_MENU: xxxKUDLR from the keys and the joystick. */
function inkey_menu() {
    let c = 0;
    const a = inkey();
    ticks_update();
    scr_flash_update();
    if (a) {
        if (a === 0x09) c = KEYPRESS_RIGHT;
        else if (a === 0x08) c = KEYPRESS_LEFT;
        else if (a === 0x0A) c = KEYPRESS_DOWN;
        else if (a === 0x0B) c = KEYPRESS_UP;
        else if (a === 13) c = KEYPRESS_FIRE;
        else {
            c = menu_keys_match(a, g_config, 1);
            const t = g_config[0] - 1;
            if (t >= 0 && t < 3)
                c |= menu_keys_match(a, JOY_KEYS[t], 0);
        }
    }
    return c | kempston();
}

/* while (inkey_menu()) ; of the C code: until the keys are released. */
async function wait_menu_release() {
    while (inkey_menu())
        await idle();
}
