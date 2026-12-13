#!/usr/bin/env node
/*
 * Choose Your Destiny - the web interpreter run in Node, for the tests.
 *
 * The twin of src/zxv/host/host.c (cyd_host): the same arguments, the same
 * script of keys and the same outputs, so a program compiled for zxv and for
 * web can be run on both and compared.
 *
 *   node web_host.js GAME.html OUT.ppm [KEYS]
 *
 * KEYS: tokens separated by spaces, run in order:
 *   wN     wait N milliseconds (of simulated time)
 *   ENTER, SPACE, UP, DOWN, LEFT, RIGHT, or one character: press it for
 *          100 ms and release it for 100 ms
 *   optN   touch option N of the menu that waits (as the page does on a
 *          touch or a click), then 200 ms
 * Without KEYS the screen is written once the program has had 5 s; with
 * them, 2 s after the last one. Also when the program ends or can't run.
 * Next to OUT.ppm: OUT.ppm.flags (the 256 variables) and OUT.ppm.border; and
 * the sound: OUT.ppm.beeper ("time level"), OUT.ppm.ay (every timed write to
 * the sound registers, "time register value") and OUT.ppm.snd (the samples
 * and AYFX calls, the lines of host.c), each only if there is something.
 * The time is virtual: it advances when the interpreter waits, so the run
 * takes no real time. Saved games go to the current folder (NNN.SAV).
 */
"use strict";
const fs = require("fs");

const [, , game, out, script] = process.argv;
if (!game || !out) {
    process.stderr.write("use: node web_host.js GAME.html OUT.ppm [KEYS]\n");
    process.exit(2);
}

const html = fs.readFileSync(game, "utf8");
const pick = (id) => {
    const m = new RegExp('<script id="' + id + '"[^>]*>([\\s\\S]*?)</script>').exec(html);
    if (!m) {
        process.stderr.write("host: " + game + " is not a CYD page\n");
        process.exit(2);
    }
    return m[1];
};
const runtime = pick("cyd-runtime");
const bytes = Buffer.from(pick("cyd-game").replace(/\s+/g, ""), "base64");
const cyd_engine = new Function(runtime + "\nreturn cyd_engine;")();

/* ------------------------------------------------------------- keys -- */

const keyrows = new Uint8Array(8).fill(0xFF);
const ROWS = ["\u0001zxcv", "asdfg", "qwert", "12345", "09876", "poiuy", "\u0002lkjh", " \u0003mnb"];

function key_pos(c) {
    let shift = 0;
    if (c >= "A" && c <= "Z") {
        c = c.toLowerCase();
        shift = 1;
    }
    for (let r = 0; r < 8; r++) {
        const b = ROWS[r].indexOf(c);
        if (b >= 0)
            return [r, b, shift];
    }
    return null;
}

function set_key(k, down) {
    const NAMED = { ENTER: [6, 0, 0], SPACE: [7, 0, 0], LEFT: [3, 4, 1], DOWN: [4, 4, 1],
                    UP: [4, 3, 1], RIGHT: [4, 2, 1] };
    const p = NAMED[k] || (k.length === 1 ? key_pos(k) : null);
    if (!p) {
        process.stderr.write("host: unknown key " + k + "\n");
        process.exit(2);
    }
    keyrows.fill(0xFF);
    if (down) {
        keyrows[p[0]] &= ~(1 << p[1]);
        if (p[2])
            keyrows[0] &= ~1;
    }
}

const keys = script ? script.split(" ").filter((t) => t) : [];
let ki = 0, key_until = 0, key_state = 0, script_done = !script, end_at = 5000000;
let vt = 0, next_vbl = 16667;

function run_script() {
    while (!script_done && vt >= key_until) {
        if (key_state === 1) {
            set_key(keys[ki - 1], false);
            key_state = 2;
            key_until = vt + 100000;
            continue;
        }
        key_state = 0;
        if (ki >= keys.length) {
            script_done = true;
            end_at = vt + 2000000;
            return;
        }
        const k = keys[ki++];
        if (/^w[0-9]/.test(k)) {
            key_until = vt + parseInt(k.slice(1), 10) * 1000;
        } else if (/^opt[0-9]+$/.test(k)) {
            engine.touch_option(parseInt(k.slice(3), 10));
            key_until = vt + 200000;
        } else {
            set_key(k, true);
            key_state = 1;
            key_until = vt + 100000;
        }
    }
}

/* ----------------------------------------------------------- output -- */

class HostExit extends Error {}

let engine = null;
const logs = { beeper: [], ay: [], snd: [] };

function write_logs() {
    for (const [ext, lines] of Object.entries(logs))
        if (lines.length)
            fs.writeFileSync(out + "." + ext, lines.join("\n") + "\n");
}

function write_screen() {
    write_logs();
    fs.writeFileSync(out + ".flags", Buffer.from(engine.FLAGS));
    const s = engine.screen();
    fs.writeFileSync(out + ".border", s.border + "\n");
    const ch5 = (v) => (v <= 27 ? Math.trunc((v * 215 + 13) / 27) : 215 + (v - 27) * 10);
    const ch6 = (v) => (v <= 54 ? Math.trunc((v * 215 + 27) / 54) : 215 + Math.trunc(((v - 54) * 40 + 4) / 9));
    const head = Buffer.from("P6\n" + s.width + " " + s.height + "\n255\n");
    const px = Buffer.alloc(s.width * s.height * 3);
    let o = 0;
    for (let y = 0; y < s.height; y++)
        for (let x = 0; x < s.width; x++) {
            const w = engine.VRAM[y * s.cols + (x >> 3)];
            const p = engine.PALETTE[(w >>> (4 * (x & 7))) & 15];
            px[o++] = ch5(p >> 11);
            px[o++] = ch6((p >> 5) & 63);
            px[o++] = ch5(p & 31);
        }
    fs.writeFileSync(out, Buffer.concat([head, px]));
}

/* The virtual clock up to t: the 60 Hz frames, the keys, the end. */
function advance(t) {
    while (vt < t) {
        let step = Math.min(t, next_vbl);
        if (!script_done && key_until > vt)
            step = Math.min(step, key_until);
        if (script_done)
            step = Math.min(step, end_at);
        vt = Math.max(step, vt + 1);
        while (vt >= next_vbl) {
            next_vbl += 16667;
            engine.frame();
        }
        run_script();
        if (script_done && vt >= end_at)
            throw new HostExit();
    }
}

const PLAT = {
    now_us: () => vt,
    sleep_until: (t) => { advance(t); return Promise.resolve(); },
    idle: () => { advance(vt + 1000); return Promise.resolve(); },
    breathe: () => Promise.resolve(),
    keyrows,
    joy: () => 0,
    save_write: (name, data) => { fs.writeFileSync(name, Buffer.from(data)); return true; },
    save_read: (name) => (fs.existsSync(name) ? new Uint8Array(fs.readFileSync(name)) : null),
    sound_event: (t, reg, val) => logs.ay.push(`${t} ${reg} ${val}`),
    sound_write: () => {},
    sound_upload: () => {},
    beeper: (t, level) => logs.beeper.push(`${t} ${level ? 1 : 0}`),
    trace: (line) => logs.snd.push(line),
};

engine = cyd_engine(PLAT);
run_script();
engine.start(new Uint8Array(bytes)).then((r) => {
    if (r.code < 0) {
        process.stderr.write("host: report_error: " + r.message + "\n");
        write_screen();
        process.exit(3);
    }
    process.stderr.write("host: END (" + r.code + ")\n");
    write_screen();
    process.exit(0);
}, (e) => {
    if (e instanceof HostExit) {
        write_screen();
        process.exit(0);
    }
    process.stderr.write("host: " + (e && e.stack || e) + "\n");
    write_screen();
    process.exit(4);
});
