/*
 * Choose Your Destiny - the interpreter for the web: what it asks of the
 * platform.
 *
 * Copyright (c) 2026 Sergio Chico (Cronomantic)
 * Same license as the rest of CYD (see LICENSE).
 *
 * The CYD virtual machine in JavaScript: a port of the ZX-V runtime
 * (src/zxv, in C), file by file, with the same structures, so the same
 * program gives the same screen on both (doc/dev/WEB_TARGET_DESIGN.md).
 * These files are plain scripts that share one scope: cydc_web.py puts them
 * one after the other inside function cyd_engine(PLAT).
 *
 * PLAT, the platform (the page in a browser, tests/web_host.js in Node):
 *   now_us()             the time in microseconds
 *   sleep_until(t)       a promise that resolves at time t
 *   idle()               a promise that resolves a moment later (a polling
 *                        loop waits on it every turn)
 *   keyrows              Uint8Array(8): the Spectrum keyboard matrix, a bit
 *                        at 0 for each key down (as port $FE)
 *   joy()                the joystick: ZXV_JOY_* bits
 *   save_write(name, bytes, game) / save_read(name, game)   a saved game
 *                        (NNN.SAV) of the adventure `game`; null: none
 *   breathe()            a promise that resolves at once, letting the page
 *                        run (a long stretch of opcodes without waiting)
 *   frame()              optional: called at every 60 Hz frame (Node)
 *   ay(t, chip, reg, value), beeper(t, level), smp_*(...)  the sound
 *
 * The C runtime waits by looking at the clock; here every function that may
 * wait is async and is awaited. Errors are exceptions: CydError (SYSTEM
 * ERROR n) and CydStop (the end of the program).
 */
"use strict";

class CydError extends Error {
    constructor(n) {
        super("SYSTEM ERROR No:" + n);
        this.code = n;
    }
}

class CydStop extends Error {
    constructor(code, why) {
        super(why || "END");
        this.code = code;
    }
}

function sys_error(n) {
    throw new CydError(n);
}

/* zxv_report_error: the adventure can't run at all. */
function fatal(msg) {
    throw new CydStop(-1, "CYD: " + msg);
}

function now_us() {
    return PLAT.now_us();
}

function sleep_until(t) {
    return PLAT.sleep_until(t);
}

function idle() {
    return PLAT.idle();
}

const ZXV_JOY_RIGHT = 0x0001, ZXV_JOY_LEFT = 0x0002, ZXV_JOY_DOWN = 0x0004, ZXV_JOY_UP = 0x0008;
const ZXV_JOY_FIRE1 = 0x0010, ZXV_JOY_FIRE2 = 0x0020, ZXV_JOY_FIRE3 = 0x0040;
const ZXV_JOY_FIRE4 = 0x0200, ZXV_JOY_CONNECTED = 0x8000;

/* ------------------------------------------------------------- banks -- */

/* The adventure: the banks of cydc_zxv (ZXVBANK1, ZX-V spec §9.2), all of
 * them unpacked at the start. */
const BANKS = new Map();

function rd32le(p, i) {
    return (p[i] | p[i + 1] << 8 | p[i + 2] << 16 | p[i + 3] << 24) >>> 0;
}

async function inflate_raw(data) {
    const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
}

async function load_banks(file) {
    const tail = file.length - 16;
    const magic = String.fromCharCode(...file.subarray(tail, tail + 8));
    if (tail < 0 || magic !== "ZXVBANK1")
        fatal("this page has no adventure");
    const idx = rd32le(file, tail + 8);
    const n = rd32le(file, idx);
    for (let i = 0; i < n; i++) {
        const e = idx + 16 + 48 * i;
        let name = "";
        for (let j = 0; j < 16 && file[e + j]; j++)
            name += String.fromCharCode(file[e + j]);
        const method = file[e + 17];
        const off = rd32le(file, e + 20), stored = rd32le(file, e + 24), size = rd32le(file, e + 28);
        let data = file.slice(off, off + stored);
        if (method !== 0)
            data = await inflate_raw(data);
        if (data.length !== size)
            fatal("the adventure is damaged");
        BANKS.set(name, data);
    }
}

/* zxv_bank_size / zxv_bank_load: a bank, or null. */
function bank(name) {
    return BANKS.has(name) ? BANKS.get(name) : null;
}
