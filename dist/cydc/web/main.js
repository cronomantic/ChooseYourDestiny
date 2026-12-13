/*
 * Choose Your Destiny - the interpreter for the web: start, resources and
 * time.
 *
 * Port of src/zxv/main.c. The adventure is the banks of cydc_zxv (all in
 * memory, see platform.js):
 *   "cyd"   the meta block (cyd_meta of src/zxv/cyd.h), charset, widths and
 *           abbreviations;
 *   "c0".." the bytecode chunks, addressed from 0;
 *   "arr"   the initial resident array pool;   "data"  the DATA blob;
 *   "sN"    Spectrum picture N (.csc);   "iN", "dN"  native picture N;
 *   "load"  the loading screen (.scr), and the sound banks (sound.js).
 */

const CYD_META_MAGIC = 0x31445943, CYD_META_VERSION = 1;
const CYD_META_F_LOADSCR = 0x01, CYD_META_F_TRACKS = 0x02;
const CYD_META_HEAD = 64, CYD_CHARSET_LEN = 256 * 8;

const FLAGS = new Uint8Array(256);
let g_meta = null;
let g_charset = null;       /* 256 * 8 */
let g_charw = null;         /* 256 */
const g_token = [];         /* the abbreviations, expanded: arrays of bytes */
let s_data = null;
let s_arr = null;

function data_blob() {
    return s_data;
}

function arr_pool() {
    return s_arr;
}

/* ------------------------------------------------------------- time -- */

/* The Spectrum's 50 Hz interrupt (ISR in cyd_tape.asm): the pause counter,
 * FRAMES and the bullet animation, kept from the clock. */
let g_down_counter = 0, g_frames = 0, g_cycle_option = 0;
let s_tick_us = 0;

function ticks_update() {
    const d = now_us() - s_tick_us;
    if (d < 20000)
        return;
    const n = Math.floor(d / 20000);
    s_tick_us += n * 20000;
    g_down_counter = g_down_counter > n ? g_down_counter - n : 0;
    g_frames = (g_frames + n) & 0xFFFF;
    g_cycle_option = (g_frames >> 2) & 7;
}

function ticks_skip() {
    s_tick_us = now_us();
}

/* Wait for the next 50 Hz tick. */
async function halt() {
    const f = g_frames;
    for (;;) {
        ticks_update();
        scr_flash_update();
        if (f !== g_frames)
            return;
        await sleep_until(s_tick_us + 20000);
    }
}

/* ------------------------------------------------------------- start -- */

function load_meta() {
    const m = bank("cyd");
    if (!m || m.length < CYD_META_HEAD + CYD_CHARSET_LEN + 256)
        fatal("this is the bare runtime, without an adventure");
    const u16 = (i) => m[i] | m[i + 1] << 8;
    const u32 = (i) => rd32le(m, i);
    g_meta = {
        magic: u32(0),
        version: u16(4),
        mode: m[6],
        flags: m[7],
        num_chunks: u16(8),
        num_tokens: u16(10),
        data_len: u32(12),
        arr_len: u32(16),
        game_id: m.slice(20, 36),
        pause_start: u16(36),
        tokens_len: u16(38),
        track_max: u32(40),
    };
    if (g_meta.magic !== CYD_META_MAGIC || g_meta.version !== CYD_META_VERSION)
        fatal("adventure made by another version of the compiler");
    g_charset = m.subarray(CYD_META_HEAD, CYD_META_HEAD + CYD_CHARSET_LEN);
    g_charw = m.subarray(CYD_META_HEAD + CYD_CHARSET_LEN, CYD_META_HEAD + CYD_CHARSET_LEN + 256);
    /* The abbreviations: [length][characters] each, already expanded. */
    let t = CYD_META_HEAD + CYD_CHARSET_LEN + 256;
    for (let i = 0; i < g_meta.num_tokens && i < 128; i++) {
        const len = m[t++];
        g_token[i] = Array.from(m.subarray(t, t + len));
        t += len;
    }
    if (g_meta.data_len) {
        s_data = bank("data");
        if (!s_data)
            fatal("can't load the adventure");
    }
    if (g_meta.arr_len) {
        s_arr = bank("arr");
        if (!s_arr)
            fatal("can't load the adventure");
    }
}

/* PICTURE: picture n into the store (IMG_LOAD): a Spectrum one is the
 * engine's .csc ("sN"); a native one (a PNG), its header and its data. */
function img_load(n) {
    const csc = bank("s" + n);
    if (csc) {
        if (!scr_img_csc(csc))
            sys_error(1);
        return;
    }
    const head = bank("i" + n), body = bank("d" + n);
    if (!head || head.length !== IMG_HEAD || !body)
        sys_error(1);
    scr_img_native(head, body);
}

function end_program() {
    snd_stop();
    throw new CydStop(0);
}

/* SYSTEM ERROR n: the message, and BREAK (Esc) to end, as a reset of the
 * Spectrum. */
async function show_error(n) {
    ATTR_P = 0xF2;          /* %11110010: FLASH, BRIGHT, PAPER 6, INK 2 */
    init_win();
    await print_str(Array.from("SYSTEM ERROR No:", (ch) => ch.charCodeAt(0)));
    await print_a_byte(n);
    for (;;) {
        ticks_update();
        scr_flash_update();
        if (inkey() === 32 && !(PLAT.keyrows[0] & 1))
            end_program();
        await idle();
    }
}

let s_state = "loading";    /* loading, ready, running, ended, error */

/* The result of a CydStop for the page: { code, message }. */
function stopped(e) {
    if (!(e instanceof CydStop))
        throw e;
    s_state = e.code < 0 ? "error" : "ended";
    return { code: e.code, message: e.message };
}

/* Before the start: the adventure unpacked and the screen (with the loading
 * screen, if there is one) ready. null, or the CydStop if it can't run. */
async function prepare(file) {
    try {
        s_tick_us = now_us();
        await load_banks(file);
        load_meta();
        snd_init();
        scr_init(g_meta.mode);
        natives_init();
        s_state = "ready";
        return null;
    } catch (e) {
        return stopped(e);
    }
}

async function run() {
    try {
        s_state = "running";
        ticks_skip();
        border(0);
        if (g_meta.pause_start !== 0xFFFF) {
            g_down_counter = g_meta.pause_start;
            while (!inkey_menu() && g_down_counter)
                await idle();
            while (inkey_menu())
                await idle();
        }
        ATTR_P = paper(0, ATTR_P);
        ATTR_P = ink(7, ATTR_P);
        init_win();
        try {
            await vm_run();
        } catch (e) {
            if (!(e instanceof CydError))
                throw e;
            s_state = "error";
            await show_error(e.code);
        }
    } catch (e) {
        return stopped(e);
    }
    return { code: 0, message: "END" };
}

async function start(file) {
    return (await prepare(file)) || run();
}

/* What the page and the tests see. */
const cyd_api = {
    prepare,
    run,
    start,
    state: () => s_state,
    FLAGS,
    VRAM,
    PALETTE,
    screen: () => ({ width: SCR_W, height: SCR_H, cols: SCR_COLS, mode: SCR_MODE,
                     border: BORDER_COLOUR, dirty: SCR_DIRTY }),
    clean: () => { SCR_DIRTY = false; },
    menu: () => menu_state(),
    touch_option: (i) => touch_option(i),
    wants_key: () => g_wants_key,
    frame: () => snd_frame(),
};
