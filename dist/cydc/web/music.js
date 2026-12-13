/*
 * Choose Your Destiny - the interpreter for the web: the music library.
 *
 * Port of the ZX-V SDK's music library (external/ZX-V/sdk/music, MIT), only
 * what the runtime builds (src/zxv/Makefile: ZXV_MUSIC_FORMATS=0x86, PT3,
 * TurboSound and .zxm) and with its state outside (MUS_STATE_EXTERN): the
 * scheduler of music.c, the format detection of core.c, the players of
 * pt3.c, pt3tab.c and zxm.c, and the AYFX effects of afx.c. Same structures
 * and the same integer arithmetic, so it gives the same register writes at
 * the same times as the C.
 *
 * Every step is worked out ahead of time and its registers go to the sound
 * hardware with their exact time (zxv_ay_event, here snd_hw_event, defined
 * in sound.js), only those that change: those of the two AY and, with a
 * .zxm, those of the sample channels, whose new notes in a step start
 * together (KEYON). Two clocks: the AYFX effects go at 50 steps a second and
 * the song at its own (the tempo of a .zxm; otherwise 50 too).
 *
 * Times are microseconds, plain numbers (they don't wrap at 2^32 as in C).
 * Module data are Uint8Array; the state is in mus_state (the runtime sets
 * its .loop while a song plays, as LOOP does).
 */

const MUS_LOOP = 1;             /* at the end, go on from its loop position */
const MUS_AY2 = 2;              /* a module of one AY sounds on the second */
const MUS_AHEAD_US = 35000;
const MUS_SFX_AUTO = -1;
const MUS_FMT_NONE = 0, MUS_FMT_PT3 = 1, MUS_FMT_TS = 2, MUS_FMT_ZXM = 7;

const MUS_STEP_US = 20000;
const MUS_REG_AY2 = 16;                     /* ZXV_AY2: added to the register */
const MUS_SMP_KEYON_HI = 36, MUS_SMP_KEYON = 37;
const MUS_SMP_SLOT = 0, MUS_SMP_VOL = 1, MUS_SMP_PAN = 2, MUS_SMP_CTRL = 3;
const MUS_SMP_STEP = 4, MUS_SMP_OFFSET = 7;
const MUS_SMP_STOP = 0x02;
const MUS_SMP_MEM = 0x18000, MUS_SMP_TABLE = 0x18000;
const MUS_SMP_SLOTS = 256, MUS_SMP_SLOT_SIZE = 12;

/* ZXV_SMP_REG: the number of a register of a sample channel. */
function mus_smp_regn(ch, f) {
    return 64 + 8 * ch + f;
}

function mus_s8(v) {
    return (v << 24) >> 24;
}

function mus_s16(v) {
    return (v << 16) >> 16;
}

/* A byte (or a word) of the module, or 0 outside it. The index is a C
 * uint32: here it may come negative or past 2^32, and wraps the same. */
function mus_b(m, n, i) {
    i >>>= 0;
    return i < n ? m[i] : 0;
}

function mus_w(m, n, i) {
    return mus_b(m, n, i) | mus_b(m, n, i + 1) << 8;
}

/* mus_ay_t: the registers of an AY after a step; r13, the step writes R13. */
function mus_ay_new() {
    return { r: new Uint8Array(14), r13: 0 };
}

function mus_ay_copy(d, s) {
    d.r.set(s.r);
    d.r13 = s.r13;
}

/* ======================================================== pt3tab.c == */

const pt3_notes = [
    /* PT 3.3 */ new Uint16Array([
        3105, 2931, 2766, 2611, 2464, 2326, 2195, 2072, 1956, 1846, 1742, 1645,
        1552, 1465, 1383, 1305, 1232, 1163, 1097, 1036, 978, 923, 871, 822,
        776, 732, 691, 652, 616, 581, 548, 518, 489, 461, 435, 411,
        388, 366, 345, 326, 308, 290, 274, 259, 244, 230, 217, 205,
        194, 183, 172, 163, 154, 145, 137, 129, 122, 115, 108, 102,
        97, 91, 86, 81, 77, 72, 68, 64, 61, 57, 54, 51,
        48, 45, 43, 40, 38, 36, 34, 32, 30, 28, 27, 25,
        24, 22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12,
    ]),
    /* PT 3.4 and later */ new Uint16Array([
        3106, 2931, 2767, 2611, 2465, 2327, 2196, 2073, 1956, 1847, 1743, 1645,
        1553, 1466, 1383, 1306, 1232, 1163, 1098, 1036, 978, 923, 871, 823,
        776, 733, 692, 653, 616, 582, 549, 518, 489, 462, 436, 411,
        388, 366, 346, 326, 308, 291, 274, 259, 245, 231, 218, 206,
        194, 183, 173, 163, 154, 145, 137, 130, 122, 115, 109, 103,
        97, 92, 86, 82, 77, 73, 69, 65, 61, 58, 54, 51,
        49, 46, 43, 41, 39, 36, 34, 32, 31, 29, 27, 26,
        24, 23, 22, 20, 19, 18, 17, 16, 15, 14, 13, 12,
    ]),
    /* Sound Tracker */ new Uint16Array([
        3832, 3600, 3424, 3200, 3032, 2856, 2696, 2544, 2400, 2272, 2136, 2016,
        1916, 1800, 1712, 1600, 1516, 1428, 1348, 1272, 1200, 1136, 1068, 1021,
        958, 900, 856, 800, 758, 714, 674, 636, 600, 568, 534, 504,
        479, 450, 428, 400, 379, 357, 337, 318, 300, 284, 266, 252,
        239, 225, 214, 200, 189, 178, 168, 159, 150, 142, 133, 126,
        119, 112, 107, 100, 94, 89, 84, 79, 75, 71, 66, 63,
        59, 56, 53, 50, 47, 44, 42, 39, 37, 35, 33, 31,
        29, 28, 26, 25, 23, 22, 21, 19, 18, 17, 16, 15,
    ]),
    /* ASM 3.3 */ new Uint16Array([
        3390, 3200, 3020, 2850, 2690, 2540, 2396, 2262, 2136, 2016, 1902, 1796,
        1695, 1600, 1510, 1425, 1345, 1270, 1198, 1131, 1068, 1008, 951, 898,
        847, 800, 755, 712, 673, 635, 599, 566, 534, 504, 476, 449,
        424, 400, 377, 356, 336, 317, 300, 283, 267, 252, 238, 224,
        212, 200, 189, 178, 168, 159, 150, 141, 133, 126, 119, 112,
        106, 100, 94, 89, 84, 80, 75, 71, 67, 63, 60, 56,
        53, 50, 47, 45, 42, 40, 38, 36, 34, 32, 30, 29,
        27, 26, 25, 24, 21, 20, 19, 18, 17, 16, 15, 14,
    ]),
    /* ASM 3.4 and later */ new Uint16Array([
        3344, 3157, 2980, 2812, 2655, 2506, 2365, 2232, 2107, 1989, 1877, 1772,
        1672, 1578, 1490, 1406, 1327, 1253, 1182, 1116, 1053, 994, 939, 886,
        836, 789, 745, 703, 664, 626, 591, 558, 527, 497, 469, 443,
        418, 395, 372, 352, 332, 313, 296, 279, 263, 249, 235, 221,
        209, 197, 186, 176, 166, 157, 148, 140, 132, 124, 117, 111,
        105, 99, 93, 88, 83, 78, 74, 70, 66, 62, 59, 55,
        52, 49, 47, 44, 41, 39, 37, 35, 33, 31, 29, 28,
        26, 25, 23, 22, 21, 20, 18, 17, 16, 15, 14, 13,
    ]),
    /* Real 3.3 */ new Uint16Array([
        3290, 3106, 2931, 2767, 2611, 2465, 2327, 2196, 2073, 1956, 1847, 1743,
        1645, 1553, 1466, 1383, 1306, 1232, 1163, 1098, 1036, 978, 923, 871,
        823, 776, 733, 692, 653, 616, 582, 549, 518, 489, 462, 436,
        411, 388, 366, 346, 326, 308, 291, 275, 259, 245, 231, 218,
        206, 194, 183, 173, 163, 154, 145, 137, 130, 122, 115, 109,
        103, 97, 92, 86, 82, 77, 73, 69, 65, 61, 58, 54,
        51, 49, 46, 43, 41, 39, 36, 34, 32, 31, 29, 27,
        26, 24, 23, 22, 20, 19, 18, 17, 16, 15, 14, 13,
    ]),
    /* Real 3.4 and later */ new Uint16Array([
        3290, 3106, 2931, 2767, 2611, 2465, 2327, 2196, 2073, 1956, 1847, 1743,
        1645, 1553, 1466, 1383, 1306, 1232, 1163, 1098, 1036, 978, 923, 871,
        823, 776, 733, 692, 653, 616, 582, 549, 518, 489, 462, 436,
        411, 388, 366, 346, 326, 308, 291, 274, 259, 245, 231, 218,
        206, 194, 183, 173, 163, 154, 145, 137, 130, 122, 115, 109,
        103, 97, 92, 86, 82, 77, 73, 69, 65, 61, 58, 54,
        51, 49, 46, 43, 41, 39, 36, 34, 32, 31, 29, 27,
        26, 24, 23, 22, 20, 19, 18, 17, 16, 15, 14, 13,
    ]),
];

/* [0]: versions 3.3 and 3.4; [1]: 3.5 and later. */
const pt3_vols = [
    new Uint8Array([
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1,
        0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2,
        0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3,
        0, 0, 0, 0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4,
        0, 0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5,
        0, 0, 0, 1, 1, 2, 2, 3, 3, 3, 4, 4, 5, 5, 6, 6,
        0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7,
        0, 0, 1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 6, 7, 7, 8,
        0, 0, 1, 1, 2, 3, 3, 4, 5, 5, 6, 6, 7, 8, 8, 9,
        0, 0, 1, 2, 2, 3, 4, 4, 5, 6, 6, 7, 8, 8, 9, 10,
        0, 0, 1, 2, 3, 3, 4, 5, 6, 6, 7, 8, 9, 9, 10, 11,
        0, 0, 1, 2, 3, 4, 4, 5, 6, 7, 8, 8, 9, 10, 11, 12,
        0, 0, 1, 2, 3, 4, 5, 6, 7, 7, 8, 9, 10, 11, 12, 13,
        0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14,
        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
    ]),
    new Uint8Array([
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1,
        0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2,
        0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3,
        0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4,
        0, 0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5,
        0, 0, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 5, 5, 6, 6,
        0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7,
        0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8,
        0, 1, 1, 2, 2, 3, 4, 4, 5, 5, 6, 7, 7, 8, 8, 9,
        0, 1, 1, 2, 3, 3, 4, 5, 5, 6, 7, 7, 8, 9, 9, 10,
        0, 1, 1, 2, 3, 4, 4, 5, 6, 7, 7, 8, 9, 10, 10, 11,
        0, 1, 2, 2, 3, 4, 5, 6, 6, 7, 8, 9, 10, 10, 11, 12,
        0, 1, 2, 3, 3, 4, 5, 6, 7, 8, 9, 10, 10, 11, 12, 13,
        0, 1, 2, 3, 4, 5, 6, 7, 7, 8, 9, 10, 11, 12, 13, 14,
        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
    ]),
];

/* =========================================================== pt3.c == */

/*
 * The PT3 player: modules of Pro Tracker 3.x and Vortex Tracker II, and
 * TurboSound (two modules, one per AY). The header: "ProTracker 3.v
 * compilation of " (v, the version), title and author; at 0x63 the note
 * table, the tempo, the number of positions and the loop; at 0x67 the
 * patterns (three pointers per pattern), at 0x69 the 32 samples, at 0xA9
 * the 16 ornaments and at 0xC9 the position list. What each order does
 * (pt3_note, pt3_env, pt3_fx_*) and each step (pt3_tick) are apart from
 * reading the patterns: the AY tracks of a .zxm use them too.
 */

function pt3_chan_new() {
    return {
        addr: 0,                /* where it is in the pattern (u16) */
        smp: 0, orn: 0,         /* the sample and the ornament: their first line (u16) */
        smp_loop: 0, smp_len: 0, orn_loop: 0, orn_len: 0,
        pos_smp: 0, pos_orn: 0,
        note: 0, slide_to: 0,
        volume: 0, amp: 0,
        skip: 0, skip_cnt: 0,
        enabled: 0, env_on: 0, gliss: 0,
        amp_slide: 0,           /* i8 */
        noise_slide: 0,
        env_slide: 0,           /* i16 */
        onoff: 0, on_delay: 0, off_delay: 0,
        slide_delay: 0, slide_cnt: 0,
        slide_step: 0, delta: 0, sliding: 0, acc: 0,     /* i16 */
        ton: 0,                 /* u16 */
    };
}

function pt3_new() {
    return {
        m: null, n: 0,
        notes: pt3_notes[0], vols: pt3_vols[0],
        version: 0, delay: 0, delay_cnt: 0, pos: 0, npos: 0, loop: 0,
        noise_base: 0, add_noise: 0,
        env_delay: 0, env_delay_cnt: 0, r13: 0, r13_write: 0,
        env_base: 0,            /* u16 */
        env_slide_add: 0, env_slide: 0, add_env: 0,     /* i16 */
        looped: 0,              /* times it went back to the start */
        ch: [pt3_chan_new(), pt3_chan_new(), pt3_chan_new()],
    };
}

/* memset(s, 0, sizeof *s) */
function pt3_clear(s) {
    Object.assign(s, pt3_new());
    s.notes = null;
    s.vols = null;
}

function pt3_b(s, i) {
    return mus_b(s.m, s.n, i);
}

function pt3_w(s, i) {
    return mus_w(s.m, s.n, i);
}

/* --- The orders */

const pt3_tab = [[1, 2, 4, 6], [0, 2, 3, 5]];

function pt3_tables(s, version, table) {
    s.version = version & 0xFF;
    s.notes = pt3_notes[pt3_tab[version <= 3 ? 1 : 0][table & 3]];
    s.vols = pt3_vols[version >= 5 ? 1 : 0];
}

function pt3_sample_at(s, c, p) {
    c.smp_loop = pt3_b(s, p);
    c.smp_len = pt3_b(s, p + 1);
    c.smp = (p + 2) & 0xFFFF;
}

function pt3_ornament_at(s, c, p) {
    c.orn_loop = pt3_b(s, p);
    c.orn_len = pt3_b(s, p + 1);
    c.orn = (p + 2) & 0xFFFF;
    c.pos_orn = 0;
}

/* What starts again with a note or a rest. */
function pt3_restart(c) {
    c.pos_smp = 0;
    c.amp_slide = 0;
    c.noise_slide = 0;
    c.env_slide = 0;
    c.pos_orn = 0;
    c.slide_cnt = 0;
    c.sliding = 0;
    c.acc = 0;
    c.onoff = 0;
}

function pt3_note(c, note) {
    c.note = note & 0xFF;
    pt3_restart(c);
    c.enabled = 1;
}

function pt3_rest(c) {
    pt3_restart(c);
    c.enabled = 0;
}

function pt3_env(s, c, shape, base) {
    c.env_on = 1;
    s.r13 = shape & 0xFF;
    s.r13_write = 1;
    s.env_base = base & 0xFFFF;
    c.pos_orn = 0;
    s.env_slide = 0;
    s.env_delay_cnt = 0;
}

function pt3_env_off(c) {
    c.env_on = 0;
    c.pos_orn = 0;
}

function pt3_note_freq(s, note) {
    if (note < 0)
        note = 0;
    if (note > 95)
        note = 95;
    return s.notes[note];
}

function pt3_fx_gliss(s, c, delay, step) {
    c.slide_delay = delay;
    c.slide_cnt = delay;
    c.slide_step = step;
    c.gliss = 1;
    c.onoff = 0;
    if (c.slide_cnt === 0 && s.version >= 7)
        c.slide_cnt++;
}

/* Towards the note of the cell, from prev_note (the one before it) and its
 * sliding. */
function pt3_fx_porta(s, c, delay, step, prev_note, prev_sliding) {
    c.gliss = 0;
    c.onoff = 0;
    c.slide_delay = delay;
    c.slide_cnt = delay;
    if (step < 0)
        step = mus_s16(-step);
    c.delta = mus_s16(pt3_note_freq(s, c.note) - pt3_note_freq(s, prev_note));
    c.slide_to = c.note;
    c.note = prev_note & 0xFF;
    if (s.version >= 6)
        c.sliding = prev_sliding;
    if (c.delta - c.sliding < 0)
        step = mus_s16(-step);
    c.slide_step = step;
}

function pt3_fx_onoff(c, on, off) {
    c.on_delay = on;
    c.off_delay = off;
    c.onoff = on;
    c.slide_cnt = 0;
    c.sliding = 0;
}

function pt3_fx_env_slide(s, delay, add) {
    s.env_delay = delay;
    s.env_delay_cnt = delay;
    s.env_slide_add = add;
}

/* --- The PT3 module */

function pt3_set_sample(s, c, n) {
    pt3_sample_at(s, c, pt3_w(s, 0x69 + (n & 31) * 2));
}

function pt3_set_ornament(s, c, n) {
    pt3_ornament_at(s, c, pt3_w(s, 0xA9 + (n & 15) * 2));
}

function pt3_set_position(s) {
    const pat = (pt3_w(s, 0x67) + pt3_b(s, 0xC9 + s.pos) * 2) & 0xFFFF;   /* pattern x 3 x 2 bytes */
    for (let i = 0; i < 3; i++)
        s.ch[i].addr = pt3_w(s, pat + i * 2);
}

const pt3_sig = "ProTracker 3.", pt3_vt = "Vortex Tracker II";

function pt3_init(s, m, n) {
    let ok = n > 0xCA;
    for (let i = 0; ok && i < 13; i++)
        if (m[i] !== pt3_sig.charCodeAt(i))
            ok = false;
    if (!ok && n > 0xCA) {
        ok = true;
        for (let i = 0; ok && i < 17; i++)
            if (m[i] !== pt3_vt.charCodeAt(i))
                ok = false;
    }
    if (!ok)
        return -1;

    pt3_clear(s);
    s.m = m;
    s.n = n;
    pt3_tables(s, m[13] >= 0x30 && m[13] <= 0x39 ? m[13] - 0x30 : 6, pt3_b(s, 0x63));
    s.delay = pt3_b(s, 0x64);
    s.npos = pt3_b(s, 0x65);
    s.loop = pt3_b(s, 0x66);
    s.delay_cnt = 1;
    pt3_set_position(s);
    for (let i = 0; i < 3; i++) {
        const c = s.ch[i];
        pt3_set_sample(s, c, 1);
        pt3_set_ornament(s, c, 0);
        c.volume = 15;
        c.skip = 1;
        c.skip_cnt = 1;
    }
    return 0;
}

/* The orders of a row of a channel, up to its note (or its rest). */
function pt3_pattern(s, c) {
    let f9 = 0, f8 = 0, f5 = 0, f4 = 0, f3 = 0, f2 = 0, f1 = 0, cnt = 0;
    const prev_note = c.note;
    const prev_sliding = c.sliding;
    let a = c.addr;                         /* u16 */
    for (let quit = 0; !quit; a = (a + 1) & 0xFFFF) {
        const v = pt3_b(s, a);
        if (v >= 0xF0) {
            pt3_set_ornament(s, c, v - 0xF0);
            a = (a + 1) & 0xFFFF;
            pt3_set_sample(s, c, pt3_b(s, a) >> 1);
            c.env_on = 0;
        } else if (v >= 0xD1) {
            pt3_set_sample(s, c, v - 0xD0);
        } else if (v === 0xD0) {
            quit = 1;
        } else if (v >= 0xC1) {
            c.volume = v - 0xC0;
        } else if (v === 0xC0) {
            pt3_rest(c);
            quit = 1;
        } else if (v >= 0xB2) {
            pt3_env(s, c, v - 0xB1, pt3_b(s, a + 1) << 8 | pt3_b(s, a + 2));
            a = (a + 2) & 0xFFFF;
        } else if (v === 0xB1) {
            a = (a + 1) & 0xFFFF;
            c.skip = pt3_b(s, a);
        } else if (v === 0xB0) {
            pt3_env_off(c);
        } else if (v >= 0x50) {
            pt3_note(c, v - 0x50);
            quit = 1;
        } else if (v >= 0x40) {
            pt3_set_ornament(s, c, v - 0x40);
        } else if (v >= 0x20) {
            s.noise_base = v - 0x20;
        } else if (v >= 0x10) {
            if (v === 0x10) {
                c.env_on = 0;
            } else {
                pt3_env(s, c, v - 0x10, pt3_b(s, a + 1) << 8 | pt3_b(s, a + 2));
                a = (a + 2) & 0xFFFF;
            }
            a = (a + 1) & 0xFFFF;
            pt3_set_sample(s, c, pt3_b(s, a) >> 1);
            c.pos_orn = 0;
        } else if (v === 9) {
            f9 = ++cnt;
        } else if (v === 8) {
            f8 = ++cnt;
        } else if (v === 5) {
            f5 = ++cnt;
        } else if (v === 4) {
            f4 = ++cnt;
        } else if (v === 3) {
            f3 = ++cnt;
        } else if (v === 2) {
            f2 = ++cnt;
        } else if (v === 1) {
            f1 = ++cnt;
        }
    }
    cnt &= 0xFF;
    f9 &= 0xFF; f8 &= 0xFF; f5 &= 0xFF; f4 &= 0xFF; f3 &= 0xFF; f2 &= 0xFF; f1 &= 0xFF;

    /* The parameters of the effects go after the note, from the last to the
     * first. */
    for (; cnt > 0; cnt--) {
        if (cnt === f1) {                   /* glissando */
            pt3_fx_gliss(s, c, pt3_b(s, a), mus_s16(pt3_w(s, a + 1)));
            a = (a + 3) & 0xFFFF;
        } else if (cnt === f2) {            /* portamento */
            pt3_fx_porta(s, c, pt3_b(s, a), mus_s16(pt3_w(s, a + 3)), prev_note, prev_sliding);
            a = (a + 5) & 0xFFFF;
        } else if (cnt === f3) {            /* position in the sample */
            c.pos_smp = pt3_b(s, a);
            a = (a + 1) & 0xFFFF;
        } else if (cnt === f4) {            /* position in the ornament */
            c.pos_orn = pt3_b(s, a);
            a = (a + 1) & 0xFFFF;
        } else if (cnt === f5) {            /* vibrato: on and off */
            pt3_fx_onoff(c, pt3_b(s, a), pt3_b(s, a + 1));
            a = (a + 2) & 0xFFFF;
        } else if (cnt === f8) {            /* envelope slide */
            pt3_fx_env_slide(s, pt3_b(s, a), mus_s16(pt3_w(s, a + 1)));
            a = (a + 3) & 0xFFFF;
        } else if (cnt === f9) {            /* tempo */
            s.delay = pt3_b(s, a);
            a = (a + 1) & 0xFFFF;
        }
    }
    c.addr = a;
    c.skip_cnt = c.skip;
}

/* --- Each step */

/* A channel in this step: its tone, its volume and what it puts in the
 * mixer, the noise and the envelope. Gives the mixer. */
function pt3_channel(s, c, mixer) {
    if (c.enabled) {
        /* A position outside the sample is a silent line, without tone,
         * noise nor envelope, as in zxtune. */
        const l = c.smp + c.pos_smp * 4;
        const inside = c.pos_smp < c.smp_len;
        const b0 = inside ? pt3_b(s, l) : 0x01, b1 = inside ? pt3_b(s, l + 1) : 0x90;
        c.ton = ((inside ? pt3_w(s, l + 2) : 0) + c.acc) & 0xFFFF;
        if (b1 & 0x40)
            c.acc = mus_s16(c.ton);
        /* A position outside the ornament doesn't move the note. */
        const note = c.note + (c.pos_orn < c.orn_len ? mus_s8(pt3_b(s, c.orn + c.pos_orn)) : 0);
        c.ton = (c.ton + c.sliding + pt3_note_freq(s, note)) & 0xFFF;
        if (c.slide_cnt > 0 && --c.slide_cnt === 0) {
            c.sliding = mus_s16(c.sliding + c.slide_step);
            c.slide_cnt = c.slide_delay;
            if (!c.gliss && ((c.slide_step < 0 && c.sliding <= c.delta) ||
                             (c.slide_step >= 0 && c.sliding >= c.delta))) {
                c.note = c.slide_to;
                c.slide_cnt = 0;
                c.sliding = 0;
            }
        }
        if (b0 & 0x80) {
            if (b0 & 0x40) {
                if (c.amp_slide < 15)
                    c.amp_slide++;
            } else if (c.amp_slide > -15) {
                c.amp_slide--;
            }
        }
        let amp = (b1 & 15) + c.amp_slide;
        if (amp < 0)
            amp = 0;
        if (amp > 15)
            amp = 15;
        c.amp = s.vols[c.volume * 16 + amp];
        if (!(b0 & 1) && c.env_on)
            c.amp |= 16;
        if (b1 & 0x80) {
            const j = mus_s16(mus_s8(b0 & 0x20 ? (b0 >> 1) | 0xF0 : (b0 >> 1) & 0x0F) + c.env_slide);
            if (b1 & 0x20)
                c.env_slide = j;
            s.add_env = mus_s16(s.add_env + j);
        } else {
            s.add_noise = ((b0 >> 1) + c.noise_slide) & 0xFF;
            if (b1 & 0x20)
                c.noise_slide = s.add_noise;
        }
        mixer |= (b1 >> 1) & 0x48;
        c.pos_smp = (c.pos_smp + 1) & 0xFF;
        if (c.pos_smp >= c.smp_len)
            c.pos_smp = c.smp_loop;
        c.pos_orn = (c.pos_orn + 1) & 0xFF;
        if (c.pos_orn >= c.orn_len)
            c.pos_orn = c.orn_loop;
    } else {
        c.amp = 0;
    }
    mixer >>= 1;
    if (c.onoff > 0 && --c.onoff === 0) {
        c.enabled = c.enabled ? 0 : 1;
        c.onoff = c.enabled ? c.on_delay : c.off_delay;
    }
    return mixer;
}

function pt3_tick(s, ay) {
    let mixer = 0;
    s.add_env = 0;
    for (let i = 0; i < 3; i++)
        mixer = pt3_channel(s, s.ch[i], mixer);

    for (let i = 0; i < 3; i++) {
        ay.r[i * 2] = s.ch[i].ton & 0xFF;
        ay.r[i * 2 + 1] = s.ch[i].ton >> 8;
        ay.r[8 + i] = s.ch[i].amp;
    }
    ay.r[6] = (s.noise_base + s.add_noise) & 31;
    ay.r[7] = mixer;
    const env = (s.env_base + s.add_env + s.env_slide) & 0xFFFF;
    ay.r[11] = env & 0xFF;
    ay.r[12] = env >> 8;
    ay.r[13] = s.r13;
    ay.r13 = s.r13_write;
    if (s.env_delay_cnt > 0 && --s.env_delay_cnt === 0) {
        s.env_delay_cnt = s.env_delay;
        s.env_slide = mus_s16(s.env_slide + s.env_slide_add);
    }
}

function pt3_step(s, ay) {
    s.r13_write = 0;
    s.delay_cnt = (s.delay_cnt - 1) & 0xFF;
    if (s.delay_cnt === 0) {
        const c = s.ch;
        c[0].skip_cnt = (c[0].skip_cnt - 1) & 0xFF;
        if (c[0].skip_cnt === 0) {
            if (pt3_b(s, c[0].addr) === 0) {     /* end of the pattern */
                s.pos = (s.pos + 1) & 0xFF;
                if (s.pos >= s.npos) {
                    s.pos = s.loop;
                    s.looped = (s.looped + 1) & 0xFF;
                }
                pt3_set_position(s);
                s.noise_base = 0;
            }
            pt3_pattern(s, c[0]);
        }
        c[1].skip_cnt = (c[1].skip_cnt - 1) & 0xFF;
        if (c[1].skip_cnt === 0)
            pt3_pattern(s, c[1]);
        c[2].skip_cnt = (c[2].skip_cnt - 1) & 0xFF;
        if (c[2].skip_cnt === 0)
            pt3_pattern(s, c[2]);
        s.delay_cnt = s.delay;
    }
    pt3_tick(s, ay);
}

/* TurboSound: module 1, module 2 and the footer "PT3!" + len1, "PT3!" +
 * len2, "02TS". The sizes of the two in out[0] and out[1]; true if it is
 * one. */
function pt3_ts_split(m, n, out) {
    if (n < 16 + 2 * 0xCA)
        return false;
    const f = n - 16;
    const a = "PT3!", b = "02TS";
    for (let i = 0; i < 4; i++)
        if (m[f + i] !== a.charCodeAt(i) || m[f + 6 + i] !== a.charCodeAt(i) ||
            m[f + 12 + i] !== b.charCodeAt(i))
            return false;
    out[0] = m[f + 4] | m[f + 5] << 8;
    out[1] = m[f + 10] | m[f + 11] << 8;
    return out[0] + out[1] + 16 <= n;
}

/* ===================================================== zxm_format.h == */

const ZXM_MAGIC = "ZXVMUS02";
const ZXM_HEADER = 144;
const ZXM_H_AY = 0x48, ZXM_H_SMP = 0x49, ZXM_H_SPEED = 0x4A, ZXM_H_TEMPO = 0x4B;
const ZXM_H_FLAGS = 0x4C, ZXM_H_AYTABLE = 0x4D, ZXM_H_GLOBAL = 0x4F;
const ZXM_H_POSITIONS = 0x50, ZXM_H_LOOP = 0x52, ZXM_H_PATTERNS = 0x54;
const ZXM_H_AYINS = 0x56, ZXM_H_SMPINS = 0x57, ZXM_H_ORNS = 0x58, ZXM_H_SAMPLES = 0x59;
const ZXM_H_AY2 = 0x5A, ZXM_H_PAN = 0x5C, ZXM_H_OFFSETS = 0x68;
const ZXM_H_SIZE = 0x88, ZXM_H_REQUIRED = 0x8A;
const ZXM_R_KNOWN = 0x00;

const ZXM_O_POSITIONS = 0, ZXM_O_PATTERNS = 1, ZXM_O_AYINS = 2, ZXM_O_SMPINS = 3;
const ZXM_O_ORNS = 4, ZXM_O_SAMPLES = 5, ZXM_O_DATA = 6, ZXM_O_DATA_SIZE = 7;

const ZXM_F_LINEAR = 0x01, ZXM_F_NOINTERP = 0x02, ZXM_F_S3MCLOCK = 0x04, ZXM_F_ST300 = 0x08;
const ZXM_F_MODFX = 0x80;

function zxm_pt3ver(f) {
    return (f >> 4) & 7;
}

const ZXM_C_NOTE = 0x01, ZXM_C_INS = 0x02, ZXM_C_VOL = 0x04, ZXM_C_ORN = 0x08;
const ZXM_C_ENV = 0x10, ZXM_C_FX1 = 0x20, ZXM_C_FX2 = 0x40;
const ZXM_ENV_SET_ONLY = 0x80;
const ZXM_NOTE_OFF = 254, ZXM_NOTE_CUT = 255;

/* The effects: the number of each one is its place here. */
const ZXM_FX_CODES = "0123456789ABCDEFGHIKLPRUXgitpoen";

/* The letter of the effect of a byte of the file; "" (C: 0) if unknown. */
function zxm_fx_code(b) {
    const id = b & 0x3F;
    return id < ZXM_FX_CODES.length ? ZXM_FX_CODES[id] : "";
}

function zxm_fx_param(b) {
    return (b >> 6) & 3;
}

const ZXM_SINS_SIZE = 208;
const ZXM_SI_MAP = 0, ZXM_SI_VENV = 96, ZXM_SI_PENV = 148;
const ZXM_SI_FADE = 200, ZXM_SI_VIBRATO = 202, ZXM_SI_FLAGS = 206;
const ZXM_SIF_VENV = 0x01, ZXM_SIF_VSUS = 0x02, ZXM_SIF_VLOOP = 0x04;
const ZXM_SIF_PENV = 0x08, ZXM_SIF_PSUS = 0x10, ZXM_SIF_PLOOP = 0x20;

const ZXM_SMP_SIZE = 20;
const ZXM_S_FORMAT = 12, ZXM_S_RELNOTE = 13, ZXM_S_FINE = 14, ZXM_S_VOL = 15;
const ZXM_S_PAN = 16, ZXM_S_FLAGS = 17;
const ZXM_SF_PAN = 0x01;

/* =========================================================== zxm.c == */

/*
 * The player of ZX-V's own format, .zxm: the tracks of the two AY and those
 * of the sample channels, with a tempo and a position list. It gives the
 * registers of the AY of each step and what it asks of each sample channel
 * (mus_smp_t); the scheduler writes them at their time. The AY tracks are
 * those of the PT3: same instruments, ornaments and code (pt3_tick).
 */

/* mus_smp_t: what the song asks of a sample channel in a step. */
function mus_smp_new() {
    return { on: 0, key: 0, stop: 0, slot: 0, vol: 0, pan: 0, offset: 0, ctrl: 0, step: 0 };
}

/* mus_rt_t: the scheduler's things while a song with its own clock plays:
 * the song's clock, its AY in the last step, what each effect gave in its
 * own, the last sent to each sample channel, in which it is valid and which
 * sound; and the channels an effect of samples covers, and until when. */
function mus_rt_new() {
    const smp_sent = [];
    for (let i = 0; i < 12; i++)
        smp_sent.push(new Uint8Array(8));
    return {
        song_next: 0,
        last_ay: [mus_ay_new(), mus_ay_new()],
        sfx_how: new Uint8Array(6),
        smp_sent,
        smp_valid: 0, smp_live: 0,          /* u16 */
        fx_mask: 0, fx_loop: 0,             /* u16 */
        fx_end: new Float64Array(12),
    };
}

/* zxm_cell_t: a cell read. */
function zxm_cell_new() {
    return {
        has: 0, note: 0, ins: 0, vol: 0, orn: 0, env: 0, env_period: 0,
        fx: ["", ""], fxp: [new Uint8Array(3), new Uint8Array(3)],
    };
}

function zxm_cell_clear(c) {
    c.has = c.note = c.ins = c.vol = c.orn = c.env = c.env_period = 0;
    c.fx[0] = c.fx[1] = "";
    c.fxp[0].fill(0);
    c.fxp[1].fill(0);
}

function zxm_cell_copy(d, c) {
    d.has = c.has; d.note = c.note; d.ins = c.ins; d.vol = c.vol; d.orn = c.orn;
    d.env = c.env; d.env_period = c.env_period;
    d.fx[0] = c.fx[0]; d.fx[1] = c.fx[1];
    d.fxp[0].set(c.fxp[0]);
    d.fxp[1].set(c.fxp[1]);
}

/* zxm_strk_t: a sample track. */
function zxm_strk_new() {
    return {
        note: 0, ins: 0, smp: 0,        /* the note (0-95), the instrument (1-, 0 none), the sample */
        rel: 0, fine: 0,                /* i8: the sample's relative note and fine tune */
        vol: 0, pan: 0,                 /* the track's: 0-64 and 0-255 */
        playing: 0, keyon: 0,
        pitch: 0, target: 0,            /* i32: period x 4 (Amiga) or note x 64 (linear) */
        vib: 0,                         /* i16 */
        vol_add: 0,                     /* i8 */
        arp: 0,
        fx: ["", ""], fxp: [0, 0],      /* the effects of the row */
        m_slide: 0, m_porta: 0, m_vib: 0, m_trem: 0, m_vol: 0, m_fine: 0, m_xfine: 0,
        m_retrig: 0, m_tremor: 0, m_pan: 0, m_offset: 0, m_gvol: 0,
        vib_pos: 0, trem_pos: 0, vib_wave: 0, trem_wave: 0,
        retrig_cnt: 0, tremor_cnt: 0,
        delay_tick: 0, cut_tick: 0, off_tick: 0,    /* EDx, ECx and Kxx (0xFF: no) */
        loop_row: 0, loop_cnt: 0,                   /* E6x */
        pend: zxm_cell_new(),           /* the cell of the delayed note (EDx) */
        venv: { pos: 0 }, penv: { pos: 0 },         /* u16 */
        fade: 0,                        /* 0-65536 */
        av_pos: 0,
        av_sweep: 0,                    /* u16 */
        orn_pos: 0, orn_len: 0, orn_loop: 0,
        orn: 0,                         /* u32: its first line, or 0 */
    };
}

/* zxm_reader_t: where a track is in its pattern. */
function zxm_reader_new() {
    return { addr: 0, left: 0, wait: 0 };
}

function zxm_new() {
    const s = {};
    zxm_clear(s);
    return s;
}

/* memset(s, 0, sizeof *s) */
function zxm_clear(s) {
    s.m = null;
    s.n = 0;
    s.ay_tracks = 0; s.smp_tracks = 0; s.flags = 0; s.speed = 0; s.tempo = 0;
    s.delay_cnt = 0; s.looped = 0;
    s.tick = 0; s.row_delay = 0; s.gvol = 0;
    s.npos = 0; s.loop = 0; s.pos = 0; s.rows = 0; s.row = 0;      /* u16 */
    s.jump_pos = 0; s.jump_row = 0;                                 /* i16 */
    s.o = new Float64Array(8);                                      /* u32 */
    s.n_ayins = 0; s.n_smpins = 0; s.n_orns = 0; s.n_samples = 0;
    s.n_patterns = 0;
    s.rd = [];
    for (let i = 0; i < 18; i++)
        s.rd.push(zxm_reader_new());
    s.ay = [pt3_new(), pt3_new()];
    for (let a = 0; a < 2; a++) {
        s.ay[a].notes = null;
        s.ay[a].vols = null;
    }
    s.st = [];
    s.out = [];
    for (let i = 0; i < 12; i++) {
        s.st.push(zxm_strk_new());
        s.out.push(mus_smp_new());
    }
    s.rt = mus_rt_new();
}

function zxm_b(s, i) {
    return mus_b(s.m, s.n, i);
}

function zxm_w(s, i) {
    return mus_w(s.m, s.n, i);
}

function zxm_l(s, i) {
    return (zxm_w(s, i) | zxm_w(s, i + 2) << 16) >>> 0;
}

function zxm_init(s, m, n) {
    if (n < ZXM_HEADER)
        return -1;
    for (let i = 0; i < 8; i++)
        if (m[i] !== ZXM_MAGIC.charCodeAt(i))
            return -1;
    /* A later 02: more header (ignored) or something it needs and this
     * player can't do (it doesn't play it). */
    if ((m[ZXM_H_SIZE] | m[ZXM_H_SIZE + 1] << 8) < ZXM_HEADER || (m[ZXM_H_REQUIRED] & ~ZXM_R_KNOWN))
        return -1;
    zxm_clear(s);
    s.m = m;
    s.n = n;
    s.ay_tracks = zxm_b(s, ZXM_H_AY);
    s.smp_tracks = zxm_b(s, ZXM_H_SMP);
    if ((s.ay_tracks !== 0 && s.ay_tracks !== 3 && s.ay_tracks !== 6) || s.smp_tracks > 12 ||
        s.ay_tracks + s.smp_tracks === 0)
        return -1;
    s.flags = zxm_b(s, ZXM_H_FLAGS);
    s.speed = zxm_b(s, ZXM_H_SPEED);
    s.tempo = zxm_b(s, ZXM_H_TEMPO);
    if (s.tempo < 32)
        s.tempo = 125;
    s.npos = zxm_w(s, ZXM_H_POSITIONS);
    s.loop = zxm_w(s, ZXM_H_LOOP);
    s.n_patterns = zxm_w(s, ZXM_H_PATTERNS);
    s.n_ayins = zxm_b(s, ZXM_H_AYINS);
    s.n_smpins = zxm_b(s, ZXM_H_SMPINS);
    s.n_orns = zxm_b(s, ZXM_H_ORNS);
    s.n_samples = zxm_b(s, ZXM_H_SAMPLES);
    for (let i = 0; i < 8; i++)
        s.o[i] = zxm_l(s, ZXM_H_OFFSETS + 4 * i);
    if (!s.npos || s.npos > 256)
        return -1;
    if (s.loop >= s.npos)
        s.loop = 0;

    for (let a = 0; a < 2; a++) {
        /* The PT3 engine sees the file from the AY instruments: they and the
         * ornaments fit in 64 KB. */
        const ay = s.ay[a];
        const base = s.o[ZXM_O_AYINS] < n ? s.o[ZXM_O_AYINS] : n;
        ay.m = m.subarray(base);
        ay.n = n - base;
        /* Each AY, with its note table and its PT3. */
        if (a === 0)
            pt3_tables(ay, zxm_pt3ver(s.flags), zxm_b(s, ZXM_H_AYTABLE));
        else
            pt3_tables(ay, zxm_pt3ver(zxm_b(s, ZXM_H_AY2)), zxm_b(s, ZXM_H_AY2) & 3);
        for (let c = 0; c < 3; c++) {
            const ch = ay.ch[c];
            if (s.n_ayins > 1)
                pt3_sample_at(ay, ch, zxm_l(s, s.o[ZXM_O_AYINS] + 4) - base);
            if (s.n_orns > 0)
                pt3_ornament_at(ay, ch, zxm_l(s, s.o[ZXM_O_ORNS]) - base);
            ch.volume = 15;
        }
    }
    s.gvol = zxm_b(s, ZXM_H_GLOBAL) > 64 ? 64 : zxm_b(s, ZXM_H_GLOBAL);
    for (let t = 0; t < s.smp_tracks; t++) {
        const c = s.st[t];
        c.vol = 64;
        c.pan = zxm_b(s, ZXM_H_PAN + t);
        c.delay_tick = c.cut_tick = c.off_tick = 0xFF;
        c.fade = 65536;
        s.out[t].on = 1;
        s.out[t].pan = c.pan;
    }
    s.jump_pos = s.jump_row = -1;
    s.delay_cnt = 1;
    zxm_set_position(s, 0, 0);
    return 0;
}

/* --- The positions and the patterns */

const zxm_skip = zxm_cell_new();

function zxm_set_position(s, pos, row) {
    s.pos = pos & 0xFFFF;
    const tracks = s.ay_tracks + s.smp_tracks;
    const p = s.o[ZXM_O_POSITIONS] + (pos >>> 0) * (2 + 2 * tracks);
    s.rows = zxm_w(s, p);
    if (!s.rows)
        s.rows = 1;
    s.row = 0;
    for (let t = 0; t < tracks; t++) {
        const r = s.rd[t];
        const pat = zxm_w(s, p + 2 + 2 * t);
        r.addr = 0;
        r.left = 0;
        r.wait = 0;
        if (pat < s.n_patterns) {
            const a = zxm_l(s, s.o[ZXM_O_PATTERNS] + 4 * pat);
            r.left = zxm_w(s, a + 1);
            r.addr = (a + 3) >>> 0;
        }
    }
    /* Starting at a row (D): those before, read and not done. */
    for (; s.row < row && s.row < s.rows; s.row = (s.row + 1) & 0xFFFF)
        for (let t = 0; t < tracks; t++)
            zxm_read_cell(s, s.rd[t], zxm_skip);
}

/* The cell of the row of a track: 0 if empty. */
function zxm_read_cell(s, r, c) {
    zxm_cell_clear(c);
    if (!r.addr || !r.left)
        return 0;
    r.left--;
    if (r.wait) {
        r.wait--;
        return 0;
    }
    let a = r.addr;
    const b = zxm_b(s, a++);
    if (b < 0x80) {
        r.wait = b;
        r.addr = a >>> 0;
        return 0;
    }
    c.has = b & 0x7F;
    if (c.has & ZXM_C_NOTE)
        c.note = zxm_b(s, a++);
    if (c.has & ZXM_C_INS)
        c.ins = zxm_b(s, a++);
    if (c.has & ZXM_C_VOL)
        c.vol = zxm_b(s, a++);
    if (c.has & ZXM_C_ORN)
        c.orn = zxm_b(s, a++);
    if (c.has & ZXM_C_ENV) {
        c.env = zxm_b(s, a);
        c.env_period = zxm_w(s, a + 1);
        a += 3;
    }
    for (let k = 0; k < 2; k++)
        if (c.has & (ZXM_C_FX1 << k)) {
            const fb = zxm_b(s, a++), len = zxm_fx_param(fb);
            c.fx[k] = zxm_fx_code(fb);      /* an unknown one, "": does nothing */
            for (let i = 0; i < 3; i++)
                c.fxp[k][i] = i < len ? zxm_b(s, a + i) : 0;
            a += len;
        }
    r.addr = a >>> 0;
    return 1;
}

/* What goes for all the tracks: the tempo and the jumps. */
function zxm_global_fx(s, code, p) {
    switch (code) {
    case "F":                           /* the MOD's: speed, or from 32 the tempo */
        if (p[0] >= 32)
            s.tempo = p[0];
        else if (p[0])
            s.speed = s.delay_cnt = p[0];
        break;
    case "t":                           /* the PT3's: the speed, 0-255 */
        s.speed = s.delay_cnt = p[0];
        break;
    case "B":
        s.jump_pos = p[0];
        if (s.jump_row < 0)
            s.jump_row = 0;
        break;
    case "D":
        if (s.jump_pos < 0)
            s.jump_pos = mus_s16(s.pos + 1);
        s.jump_row = p[0];
        break;
    }
}

/* --- The AY tracks */

function zxm_ay_cell(s, t, cell) {
    const ay = s.ay[(t / 3) | 0];
    const c = ay.ch[t % 3];
    const prev_note = c.note;
    const prev_sliding = c.sliding;
    const base = s.o[ZXM_O_AYINS];
    if ((cell.has & ZXM_C_INS) && cell.ins < s.n_ayins)
        pt3_sample_at(ay, c, zxm_l(s, s.o[ZXM_O_AYINS] + 4 * cell.ins) - base);
    if ((cell.has & ZXM_C_ORN) && cell.orn < s.n_orns)
        pt3_ornament_at(ay, c, zxm_l(s, s.o[ZXM_O_ORNS] + 4 * cell.orn) - base);
    if ((cell.has & ZXM_C_VOL) && cell.vol >= 1 && cell.vol <= 15)
        c.volume = cell.vol;
    if (cell.has & ZXM_C_ENV) {
        if (cell.env & 15)
            pt3_env(ay, c, cell.env & 15, cell.env_period);
        if (!(cell.env & 15) || (cell.env & ZXM_ENV_SET_ONLY))
            pt3_env_off(c);
    }
    if (cell.has & ZXM_C_NOTE) {
        if (cell.note >= 1 && cell.note <= 96)
            pt3_note(c, cell.note - 1);
        else if (cell.note === ZXM_NOTE_OFF || cell.note === ZXM_NOTE_CUT)
            pt3_rest(c);
    }
    for (let k = 0; k < 2; k++) {
        if (!(cell.has & (ZXM_C_FX1 << k)))
            continue;
        const p = cell.fxp[k];
        const step = mus_s16(p[1] | p[2] << 8);
        switch (cell.fx[k]) {
        case "g": pt3_fx_gliss(ay, c, p[0], step); break;
        case "p": pt3_fx_porta(ay, c, p[0], step, prev_note, prev_sliding); break;
        case "9": c.pos_smp = p[0]; break;
        case "o": c.pos_orn = p[0]; break;
        case "i": pt3_fx_onoff(c, p[0], p[1]); break;
        case "e": pt3_fx_env_slide(ay, p[0], step); break;
        case "n": ay.noise_base = p[0]; break;
        default: zxm_global_fx(s, cell.fx[k], p); break;
        }
    }
}

/* --- The sample tracks */

/* 2^(s/12) and 2^(f/768) - 1, in 16.16: the pitch in 1/64 of a semitone,
 * without floating point. */
const zxm_semi_tab = [
    65536, 69433, 73562, 77936, 82570, 87480, 92682, 98193, 104032, 110218, 116772, 123715,
];
const zxm_fine_tab = [
    0, 59, 118, 178, 237, 296, 356, 415, 475, 535, 594, 654, 714, 773, 833, 893, 953, 1013, 1073,
    1134, 1194, 1254, 1314, 1375, 1435, 1496, 1556, 1617, 1677, 1738, 1799, 1859, 1920, 1981, 2042,
    2103, 2164, 2225, 2287, 2348, 2409, 2471, 2532, 2593, 2655, 2716, 2778, 2840, 2902, 2963, 3025,
    3087, 3149, 3211, 3273, 3335, 3397, 3460, 3522, 3584, 3647, 3709, 3772, 3834,
];
/* The quarter wave of the ProTracker's vibrato and tremolo. */
const zxm_sine_tab = [
    0, 24, 49, 74, 97, 120, 141, 161, 180, 197, 212, 224, 235, 244, 250, 253,
    255, 253, 250, 244, 235, 224, 212, 197, 180, 161, 141, 120, 97, 74, 49, 24,
];

const ZXM_K_PAL = 19370773;             /* 14,187,578 (Amiga PAL clock x 4) x 65,536 / 48,000 */
const ZXM_K_S3M = 19548100;             /* 8,363 x 1,712 x 65,536 / 48,000 */
const ZXM_NONE = 0xFF;

/* 2^(x/768) in 16.16 (all the products fit in a double exactly). */
function zxm_pow2_768(x) {
    const oct = x >= 0 ? Math.trunc(x / 768) : -Math.trunc((-x + 767) / 768);
    const r = x - oct * 768;
    let v = Math.floor(zxm_semi_tab[r >> 6] * (65536 + zxm_fine_tab[r & 63]) / 65536);
    if (oct >= 0)
        v *= 2 ** (oct > 16 ? 16 : oct);
    else
        v = oct < -31 ? 0 : Math.floor(v / 2 ** -oct);
    return v > 0xFFFFFFFF ? 0xFFFFFFFF : v;
}

/* A wave of the vibrato or the tremolo (0 sine, 1 saw, 2 square) at pos
 * (0-63): -255..255. */
function zxm_wave(w, pos) {
    pos &= 63;
    switch (w & 3) {
    case 1: return 255 - pos * 8;
    case 2: return pos < 32 ? 255 : -255;
    default: return pos < 32 ? zxm_sine_tab[pos] : -zxm_sine_tab[pos - 32];
    }
}

function zxm_linear(s) {
    return (s.flags & ZXM_F_LINEAR) !== 0;
}

/* The pitch of a note (0-95) with the sample's tuning: the period x 4
 * (C-4: 1,712) or the note x 64 (C-4: 3,072). */
function zxm_note_pitch(s, c, note) {
    const x = (note - 48 + c.rel) * 64 + Math.trunc(c.fine / 2);
    if (zxm_linear(s))
        return 3072 + x;
    const p = zxm_pow2_768(x);
    return p ? Math.floor(1712 * 65536 / p) : 0x7FFF;
}

/* The channel's step (8.16) with a shift in 1/64 of a semitone. */
function zxm_pitch_step(s, pitch, semi64) {
    let st;
    if (zxm_linear(s)) {
        st = Math.floor(8363 * zxm_pow2_768(pitch + semi64 - 3072) / 48000);
    } else {
        if (pitch < 1)
            pitch = 1;
        st = Math.floor(((s.flags & ZXM_F_S3MCLOCK) ? ZXM_K_S3M : ZXM_K_PAL) / pitch);
        if (semi64) {
            /* st * p >> 16, exact: p in two halves. */
            const p = zxm_pow2_768(semi64), ph = Math.floor(p / 65536), pl = p % 65536;
            st = st * ph + Math.floor(st * pl / 65536);
        }
    }
    return st > 0xFFFFFF ? 0xFFFFFF : st;
}

/* Raise (d > 0) or lower the pitch d units. */
function zxm_slide(s, c, d) {
    c.pitch += zxm_linear(s) ? d : -d;
    if (c.pitch < 1)
        c.pitch = 1;
    if (!zxm_linear(s) && c.pitch > 0x7FFF * 4)
        c.pitch = 0x7FFF * 4;
}

function zxm_porta(c, d) {
    if (c.pitch < c.target)
        c.pitch = c.pitch + d > c.target ? c.target : c.pitch + d;
    else if (c.pitch > c.target)
        c.pitch = c.pitch - d < c.target ? c.target : c.pitch - d;
}

function zxm_vol_slide(c, p) {
    let v = c.vol + (p >> 4) - (p & 15);
    if (p >> 4 && p & 15)
        v = c.vol + (p >> 4);           /* both: the one up counts, as in the MOD */
    c.vol = v < 0 ? 0 : v > 64 ? 64 : v;
}

function zxm_sins_at(s, ins) {
    return (s.o[ZXM_O_SMPINS] + (ins - 1) * ZXM_SINS_SIZE) >>> 0;
}

function zxm_sample_at(s, smp) {
    return (s.o[ZXM_O_SAMPLES] + smp * ZXM_SMP_SIZE) >>> 0;
}

/* The sample of a note with the track's instrument; without sample
 * instruments, the instrument is the sample (1, the 0). -1 if none. */
function zxm_note_sample(s, c, note) {
    let smp = -1;
    if (c.ins && c.ins <= s.n_smpins)
        smp = zxm_b(s, zxm_sins_at(s, c.ins) + ZXM_SI_MAP + note);
    else if (c.ins && !s.n_smpins)
        smp = c.ins - 1;
    return smp >= 0 && smp < s.n_samples ? smp : -1;
}

/* The sample's: tuning, and default volume and panning. */
function zxm_load_sample(s, c, smp, defaults) {
    const a = zxm_sample_at(s, smp);
    c.smp = smp & 0xFF;
    c.rel = mus_s8(zxm_b(s, a + ZXM_S_RELNOTE));
    c.fine = mus_s8(zxm_b(s, a + ZXM_S_FINE));
    if (defaults) {
        c.vol = zxm_b(s, a + ZXM_S_VOL) > 64 ? 64 : zxm_b(s, a + ZXM_S_VOL);
        if (zxm_b(s, a + ZXM_S_FLAGS) & ZXM_SF_PAN)
            c.pan = zxm_b(s, a + ZXM_S_PAN);
    }
}

function zxm_trigger(c, o, offset) {
    c.playing = 1;
    c.keyon = 1;
    c.venv.pos = c.penv.pos = 0;
    c.fade = 65536;
    c.av_pos = 0;
    c.av_sweep = 0;
    if (!(c.vib_wave & 4))
        c.vib_pos = 0;
    if (!(c.trem_wave & 4))
        c.trem_pos = 0;
    c.retrig_cnt = c.tremor_cnt = 0;
    c.orn_pos = 0;
    o.key = 1;
    o.slot = c.smp;
    o.offset = offset & 0xFF;
}

/* Release the note (97 or Kxx): without a volume envelope, silent. */
function zxm_key_off(s, c) {
    c.keyon = 0;
    if (!(c.ins && c.ins <= s.n_smpins && (zxm_b(s, zxm_sins_at(s, c.ins) + ZXM_SI_FLAGS) & ZXM_SIF_VENV)))
        c.vol = 0;
}

function zxm_has_fx(cell, code) {
    return ((cell.has & ZXM_C_FX1) && cell.fx[0] === code) || ((cell.has & ZXM_C_FX2) && cell.fx[1] === code);
}

/* The note, the instrument, the volume and the ornament of a cell (at tick
 * 0, or at that of EDx). */
function zxm_smp_note(s, t, cell) {
    const c = s.st[t];
    const o = s.out[t];
    const porta_fx = zxm_has_fx(cell, "3") || zxm_has_fx(cell, "5");
    if (cell.has & ZXM_C_INS)
        c.ins = cell.ins;
    if ((cell.has & ZXM_C_NOTE) && cell.note >= 1 && cell.note <= 96) {
        const n = cell.note - 1, smp = zxm_note_sample(s, c, n);
        if (porta_fx && c.playing) {
            c.target = zxm_note_pitch(s, c, n);
            if ((cell.has & ZXM_C_INS) && smp >= 0) {     /* with an instrument: its volume */
                const a = zxm_sample_at(s, smp);
                c.vol = zxm_b(s, a + ZXM_S_VOL) > 64 ? 64 : zxm_b(s, a + ZXM_S_VOL);
            }
        } else if (smp >= 0) {
            zxm_load_sample(s, c, smp, (cell.has & ZXM_C_INS) !== 0);
            c.note = n;
            c.pitch = c.target = zxm_note_pitch(s, c, n);
            zxm_trigger(c, o, zxm_has_fx(cell, "9") ? c.m_offset : 0);
        }
    } else if ((cell.has & ZXM_C_NOTE) && cell.note === ZXM_NOTE_OFF) {
        zxm_key_off(s, c);
    } else if ((cell.has & ZXM_C_NOTE) && cell.note === ZXM_NOTE_CUT) {
        c.playing = 0;
        o.stop = 1;
    } else if ((cell.has & ZXM_C_INS) && c.playing) {
        zxm_load_sample(s, c, c.smp, 1);    /* the instrument alone: its volume and panning again */
        c.venv.pos = c.penv.pos = 0;
        c.fade = 65536;
        c.keyon = 1;
    }
    if (cell.has & ZXM_C_VOL)
        c.vol = cell.vol > 64 ? 64 : cell.vol;
    if ((cell.has & ZXM_C_ORN) && cell.orn < s.n_orns) {
        const a = zxm_l(s, s.o[ZXM_O_ORNS] + 4 * cell.orn);
        c.orn_loop = zxm_b(s, a);
        c.orn_len = zxm_b(s, a + 1);
        c.orn = (a + 2) >>> 0;
        c.orn_pos = 0;
    }
}

/* A cell of a sample track, at tick 0. */
function zxm_smp_cell(s, t, cell) {
    const c = s.st[t];
    c.delay_tick = c.cut_tick = c.off_tick = ZXM_NONE;
    c.fx[0] = c.fx[1] = "";
    for (let k = 0; k < 2; k++)
        if (cell.has & (ZXM_C_FX1 << k)) {
            c.fx[k] = cell.fx[k];
            c.fxp[k] = cell.fxp[k][0];
        }
    /* What the note needs first: from where (9xx) and whether it waits (EDx). */
    for (let k = 0; k < 2; k++) {
        const p = c.fxp[k];
        if (c.fx[k] === "9" && p)
            c.m_offset = p;
        if (c.fx[k] === "E" && p >> 4 === 0xD && (p & 15))
            c.delay_tick = p & 15;
    }
    if (c.delay_tick !== ZXM_NONE)
        zxm_cell_copy(c.pend, cell);
    else
        zxm_smp_note(s, t, cell);
    for (let k = 0; k < 2; k++) {
        const p = c.fxp[k], x = p >> 4, y = p & 15;
        switch (c.fx[k]) {
        case "3":
            if (p)
                c.m_porta = p;
            break;
        case "4":
        case "U":
            if (x)
                c.m_vib = (c.m_vib & 15) | x << 4;
            if (y)
                c.m_vib = (c.m_vib & 0xF0) | y;
            break;
        case "7":
            if (x)
                c.m_trem = (c.m_trem & 15) | x << 4;
            if (y)
                c.m_trem = (c.m_trem & 0xF0) | y;
            break;
        case "1":
        case "2":
            if (p || (s.flags & ZXM_F_MODFX))
                c.m_slide = p;
            break;
        case "5":
        case "6":
        case "A":
            if (p || (s.flags & ZXM_F_MODFX))  /* in the MOD, 00 does nothing */
                c.m_vol = p;
            if (s.flags & ZXM_F_ST300)
                zxm_vol_slide(c, c.m_vol);
            break;
        case "8":
            c.pan = p;
            break;
        case "C":
            c.vol = p > 64 ? 64 : p;
            break;
        case "G":
            s.gvol = p > 64 ? 64 : p;
            break;
        case "H":
            if (p)
                c.m_gvol = p;
            break;
        case "I":
            if (p)
                c.m_tremor = p;
            break;
        case "K":
            c.off_tick = p;
            break;
        case "L":
            c.venv.pos = c.penv.pos = p;
            break;
        case "P":
            if (p)
                c.m_pan = p;
            break;
        case "R":
            if (p)
                c.m_retrig = p;
            break;
        case "X":
            if (p)
                c.m_xfine = p;
            if (c.m_xfine >> 4 === 1)
                zxm_slide(s, c, c.m_xfine & 15);
            else if (c.m_xfine >> 4 === 2)
                zxm_slide(s, c, -(c.m_xfine & 15));
            break;
        case "E":
            switch (x) {
            case 0x1: zxm_slide(s, c, 4 * y); break;       /* fine up */
            case 0x2: zxm_slide(s, c, -4 * y); break;
            case 0x4: c.vib_wave = y; break;
            case 0x5: c.fine = mus_s8((y - (y >= 8 ? 16 : 0)) * 16); break;
            case 0x6:                                       /* row loop */
                if (!y) {
                    c.loop_row = s.row & 0xFF;
                } else if (!c.loop_cnt) {
                    c.loop_cnt = y;
                    s.jump_pos = mus_s16(s.pos);
                    s.jump_row = c.loop_row;
                } else if ((c.loop_cnt = (c.loop_cnt - 1) & 0xFF)) {
                    s.jump_pos = mus_s16(s.pos);
                    s.jump_row = c.loop_row;
                }
                break;
            case 0x7: c.trem_wave = y; break;
            case 0x8: c.pan = (y * 17) & 0xFF; break;
            case 0xA: zxm_vol_slide(c, (y << 4) & 0xFF); break;
            case 0xB: zxm_vol_slide(c, y); break;
            case 0xC: c.cut_tick = y; break;
            case 0xE: s.row_delay = y; break;
            }
            break;
        default:
            zxm_global_fx(s, c.fx[k], cell.fxp[k]);
            break;
        }
    }
}

const zxm_retrig_add = [0, -1, -2, -4, -8, -16, 0, 0, 0, 1, 2, 4, 8, 16, 0, 0];

/* (uint32_t)a * (uint32_t)b, wrapping as in C. */
function zxm_mul32(a, b) {
    return Math.imul(a, b) >>> 0;
}

/* A tick of a sample track: the effects and what it asks of the channel. */
function zxm_smp_tick(s, t) {
    const c = s.st[t];
    const o = s.out[t];
    const tick = s.tick;
    if (tick === c.delay_tick)
        zxm_smp_note(s, t, c.pend);
    if (tick === c.cut_tick)
        c.vol = 0;
    if (tick === c.off_tick)
        zxm_key_off(s, c);
    c.vib = 0;
    c.vol_add = 0;
    c.arp = 0;
    let tremor_off = 0;
    for (let k = 0; k < 2; k++) {
        const p = c.fxp[k], x = p >> 4, y = p & 15;
        const later = tick > 0;
        switch (c.fx[k]) {
        case "0":
            if (p)
                c.arp = tick % 3 === 1 ? x : tick % 3 === 2 ? y : 0;
            break;
        case "1":
            if (p)
                c.m_slide = p;
            if (later)
                zxm_slide(s, c, 4 * c.m_slide);
            break;
        case "2":
            if (p)
                c.m_slide = p;
            if (later)
                zxm_slide(s, c, -4 * c.m_slide);
            break;
        case "3":
        case "5":
            if (later)
                zxm_porta(c, 4 * c.m_porta);
            if (c.fx[k] === "5" && later)
                zxm_vol_slide(c, c.m_vol);
            break;
        case "4":
        case "U":
        case "6":
            c.vib = mus_s16(zxm_wave(c.vib_wave, c.vib_pos) * (c.m_vib & 15) >> (c.fx[k] === "U" ? 7 : 5));
            if (later)
                c.vib_pos = (c.vib_pos + (c.m_vib >> 4)) & 0xFF;
            if (c.fx[k] === "6" && later)
                zxm_vol_slide(c, c.m_vol);
            break;
        case "7":
            c.vol_add = mus_s8(zxm_wave(c.trem_wave, c.trem_pos) * (c.m_trem & 15) >> 6);
            if (later)
                c.trem_pos = (c.trem_pos + (c.m_trem >> 4)) & 0xFF;
            break;
        case "A":
            if (later)
                zxm_vol_slide(c, c.m_vol);
            break;
        case "H":
            if (later) {
                const g = s.gvol + (c.m_gvol >> 4) - (c.m_gvol & 15);
                s.gvol = g < 0 ? 0 : g > 64 ? 64 : g;
            }
            break;
        case "I": {
            const on = (c.m_tremor >> 4) + 1, off = (c.m_tremor & 15) + 1;
            tremor_off = c.tremor_cnt % (on + off) >= on ? 1 : 0;
            c.tremor_cnt = (c.tremor_cnt + 1) & 0xFF;
            break;
        }
        case "P":
            if (later) {
                const v = c.pan + (c.m_pan >> 4) - (c.m_pan & 15);
                c.pan = v < 0 ? 0 : v > 255 ? 255 : v;
            }
            break;
        case "R":
            if (later && (c.m_retrig & 15) &&
                (c.retrig_cnt = (c.retrig_cnt + 1) & 0xFF) >= (c.m_retrig & 15)) {
                const r = c.m_retrig >> 4;
                let v = c.vol + zxm_retrig_add[r];
                if (r === 6)
                    v = Math.trunc(v * 2 / 3);
                else if (r === 7)
                    v = Math.trunc(v / 2);
                else if (r === 14)
                    v = Math.trunc(v * 3 / 2);
                else if (r === 15)
                    v *= 2;
                c.vol = v < 0 ? 0 : v > 64 ? 64 : v;
                c.retrig_cnt = 0;
                if (c.playing)
                    zxm_trigger(c, o, 0);
            }
            break;
        case "E":
            if (x === 0x9 && y && later && tick % y === 0 && c.playing)
                zxm_trigger(c, o, 0);
            break;
        }
    }

    /* The ornament: an arpeggio that goes on by itself. */
    let semi = c.arp;
    if (c.orn && c.orn_len) {
        semi += mus_s8(zxm_b(s, c.orn + c.orn_pos));
        c.orn_pos = (c.orn_pos + 1) & 0xFF;
        if (c.orn_pos >= c.orn_len)
            c.orn_pos = c.orn_loop < c.orn_len ? c.orn_loop : 0;
    }

    /* The instrument's: the envelopes, the fade and the auto vibrato. */
    let env_vol = 64, env_pan = 32, av = 0;
    if (c.ins && c.ins <= s.n_smpins && c.playing) {
        const a = zxm_sins_at(s, c.ins);
        const f = zxm_b(s, a + ZXM_SI_FLAGS);
        for (let e = 0; e < 2; e++) {
            const on = e ? ZXM_SIF_PENV : ZXM_SIF_VENV;
            if (!(f & on))
                continue;
            const pts = a + (e ? ZXM_SI_PENV : ZXM_SI_VENV), cnt = pts + 48;
            const ev = e ? c.penv : c.venv;
            const n = zxm_b(s, cnt) > 12 ? 12 : zxm_b(s, cnt), sus = zxm_b(s, cnt + 1);
            const ls = zxm_b(s, cnt + 2), le = zxm_b(s, cnt + 3);
            if (n < 1)
                continue;
            let i = 0;
            while (i + 1 < n && zxm_w(s, pts + 4 * (i + 1)) <= ev.pos)
                i++;
            let v = zxm_w(s, pts + 4 * i + 2);
            if (i + 1 < n) {
                const t0 = zxm_w(s, pts + 4 * i), t1 = zxm_w(s, pts + 4 * (i + 1));
                const v1 = zxm_w(s, pts + 4 * (i + 1) + 2);
                if (t1 > t0)
                    v += Math.trunc(Math.imul(v1 - v, ev.pos - t0) / (t1 - t0));
            }
            const hold = c.keyon && (f & (e ? ZXM_SIF_PSUS : ZXM_SIF_VSUS)) && sus < n &&
                         ev.pos === zxm_w(s, pts + 4 * sus);
            if (!hold) {
                ev.pos = (ev.pos + 1) & 0xFFFF;
                if ((f & (e ? ZXM_SIF_PLOOP : ZXM_SIF_VLOOP)) && le < n && ls <= le &&
                    ev.pos >= zxm_w(s, pts + 4 * le))
                    ev.pos = zxm_w(s, pts + 4 * ls);
            }
            if (e)
                env_pan = v;
            else
                env_vol = v > 64 ? 64 : v;
        }
        if (!c.keyon) {
            const fo = zxm_w(s, a + ZXM_SI_FADE);
            c.fade = c.fade > fo ? c.fade - fo : 0;
        }
        const vt = zxm_b(s, a + ZXM_SI_VIBRATO), sweep = zxm_b(s, a + ZXM_SI_VIBRATO + 1);
        const depth = zxm_b(s, a + ZXM_SI_VIBRATO + 2), rate = zxm_b(s, a + ZXM_SI_VIBRATO + 3);
        if (depth) {
            av = zxm_wave(vt, c.av_pos >> 2) * depth;
            if (sweep && c.av_sweep < sweep) {
                av = Math.trunc(av * c.av_sweep / sweep);
                c.av_sweep = (c.av_sweep + 1) & 0xFFFF;
            }
            av >>= 8;
            c.av_pos = (c.av_pos + rate) & 0xFF;
        }
    }

    let vol = c.vol + c.vol_add;
    vol = vol < 0 ? 0 : vol > 64 ? 64 : vol;
    if (tremor_off)
        vol = 0;
    /* (uint32_t)vol * (uint32_t)env_vol / 64u * (fade >> 6) / 1024u * gvol / 64u */
    let u = Math.floor(zxm_mul32(vol, env_vol >>> 0) / 64);
    u = Math.floor(zxm_mul32(u, c.fade >>> 6) / 1024);
    u = Math.floor(zxm_mul32(u, s.gvol) / 64);
    vol = u | 0;
    let pan = c.pan;
    if (env_pan !== 32) {
        const room = 128 - (pan > 128 ? pan - 128 : 128 - pan);
        pan += Math.trunc((env_pan - 32) * room / 32);
        pan = pan < 0 ? 0 : pan > 255 ? 255 : pan;
    }
    o.on = 1;
    o.vol = (c.playing ? vol : 0) & 0xFF;
    o.pan = pan & 0xFF;
    o.step = zxm_pitch_step(s, c.pitch + c.vib + av, semi * 64);
    o.ctrl = (s.flags & ZXM_F_NOINTERP) ? 0x04 : 0;   /* ZXV_SMP_NOINTERP */
}

/* --- Each step */

const zxm_cell = zxm_cell_new();

function zxm_do_row(s) {
    if (s.row >= s.rows || s.jump_pos >= 0) {
        let pos = s.jump_pos >= 0 ? s.jump_pos : s.pos + 1;
        const row = s.jump_row >= 0 ? s.jump_row : 0;
        s.jump_pos = s.jump_row = -1;
        if (pos >= s.npos) {
            pos = s.loop;
            s.looped = (s.looped + 1) & 0xFF;
        }
        zxm_set_position(s, pos, row);
        s.ay[0].noise_base = s.ay[1].noise_base = 0;      /* as the PT3, at each position */
    }
    const cell = zxm_cell;
    for (let t = 0; t < s.ay_tracks + s.smp_tracks; t++) {
        const got = zxm_read_cell(s, s.rd[t], cell);
        if (t < s.ay_tracks) {
            if (got)
                zxm_ay_cell(s, t, cell);
        } else {
            if (!got)
                cell.has = 0;
            zxm_smp_cell(s, t - s.ay_tracks, cell);   /* empty too: the effects end */
        }
    }
    s.row = (s.row + 1) & 0xFFFF;
}

function zxm_step(s, ay) {
    s.ay[0].r13_write = s.ay[1].r13_write = 0;
    for (let t = 0; t < s.smp_tracks; t++)
        s.out[t].key = s.out[t].stop = 0;
    s.delay_cnt = (s.delay_cnt - 1) & 0xFF;
    if (s.delay_cnt === 0) {
        s.delay_cnt = s.speed;
        if (s.row_delay) {
            s.row_delay--;              /* EEx: the row again, without reading it */
            s.tick = (s.tick + 1) & 0xFF;
        } else {
            s.tick = 0;
            zxm_do_row(s);
        }
    } else {
        s.tick = (s.tick + 1) & 0xFF;
    }
    for (let a = 0; a < ((s.ay_tracks / 3) | 0); a++)
        pt3_tick(s.ay[a], ay[a]);
    for (let t = 0; t < s.smp_tracks; t++)
        zxm_smp_tick(s, t);
}

/* =========================================================== afx.c == */

/*
 * The AYFX effects (of Shiru's AY Sound FX Editor), as its Z80 player: a
 * frame per step of 1/50 s, each a byte of options and the values that
 * change: bits 0-3 the volume, bit 4 no tone, bit 5 the tone follows (2
 * bytes), bit 6 the noise follows (1 byte), bit 7 no noise. A noise of 0x20
 * ends the effect. A bank (.afb): the number of effects (0 is 256) and, per
 * effect, its offset from the second byte of the offset itself.
 */

function afx_new() {
    return {
        m: null,                /* the bytes p and end are in */
        p: null,                /* the next frame (an index), or null if it doesn't sound */
        end: 0,
        tone: 0,
        vol: 0, mix: 0,         /* mix: bit 0 no tone, bit 1 no noise */
        noise: 0,
        has_tone: 0, has_noise: 0,
        age: 0,                 /* steps it has been sounding */
    };
}

/* Where effect fx of a bank starts (an index), or null; in cnt[0], if
 * given, how many it has. */
function afx_find(m, n, fx, cnt) {
    const total = n ? (m[0] ? m[0] : 256) : 0;
    if (cnt)
        cnt[0] = total;
    if (fx < 0 || fx >= total || 3 + 2 * fx > n)
        return null;
    const at = 2 + 2 * fx + (m[1 + 2 * fx] | m[2 + 2 * fx] << 8);
    return at < n ? at : null;
}

function afx_start(a, m, p, end) {
    a.m = m;
    a.p = p;
    a.end = end;
    a.vol = 0;
    a.mix = 3;
    a.has_tone = 0;
    a.has_noise = 0;
    a.age = 0;
}

/* A step: 1 if the channel sounds in it, 2 if it is the last (only its
 * volume counts; p goes null), 0 if the effect had ended. */
function afx_step(a) {
    let p = a.p;
    if (p === null)
        return 0;
    const m = a.m;
    if (p >= a.end) {
        a.p = null;
        a.vol = 0;
        return 2;
    }
    const e = m[p++];
    a.vol = e & 15;
    if (e & 0x20) {
        if (p + 2 > a.end) {
            a.p = null;
            return 2;
        }
        a.tone = (m[p] | m[p + 1] << 8) & 0xFFF;
        a.has_tone = 1;
        p += 2;
    }
    if (e & 0x40) {
        if (p >= a.end || m[p] >= 0x20) {     /* the end: only the volume counts */
            a.p = null;
            return 2;
        }
        a.noise = m[p++];
        a.has_noise = 1;
    }
    a.mix = (e >> 4 & 1) | (e >> 6 & 2);
    a.p = p;
    a.age = (a.age + 1) >>> 0;
    return 1;
}

/* ========================================================== core.c == */

/* mus_song_t: any format (here PT3, TurboSound and .zxm). */
function mus_song_new() {
    return {
        format: MUS_FMT_NONE,
        chips: 0,               /* the AY it uses: bit 0 the first, bit 1 the second */
        zxm: null,              /* the state of a .zxm */
        pt3: [pt3_new(), pt3_new()],
    };
}

const mus_ts_sizes = [0, 0];

/* The format, or MUS_FMT_NONE if it is none known. */
function mus_song_init(s, m, n) {
    s.format = MUS_FMT_NONE;
    s.chips = 0;
    let magic = n >= 8;
    for (let i = 0; magic && i < 8; i++)
        if (m[i] !== ZXM_MAGIC.charCodeAt(i))
            magic = false;
    if (magic) {                        /* its own, with its signature: the first */
        if (s.zxm ? !zxm_init(s.zxm, m, n) : n >= ZXM_HEADER) {
            const ay = mus_b(m, n, ZXM_H_AY);
            s.format = MUS_FMT_ZXM;
            s.chips = ay === 6 ? 3 : ay === 3 ? 1 : 0;
        }
        return s.format;
    }
    const sz = mus_ts_sizes;
    if (pt3_ts_split(m, n, sz) && !pt3_init(s.pt3[0], m, sz[0]) &&
        !pt3_init(s.pt3[1], m.subarray(sz[0]), sz[1])) {
        s.format = MUS_FMT_TS;
        s.chips = 3;
        return s.format;
    }
    if (!pt3_init(s.pt3[0], m, n)) {
        s.format = MUS_FMT_PT3;
        s.chips = 1;
        return s.format;
    }
    return s.format;
}

/* A step: ay[0] the module's first AY and, with two, ay[1] the second. */
function mus_song_step(s, ay) {
    switch (s.format) {
    case MUS_FMT_ZXM:
        if (s.zxm)
            zxm_step(s.zxm, ay);
        break;
    case MUS_FMT_TS:
        pt3_step(s.pt3[1], ay[1]);
        /* fallthrough */
    case MUS_FMT_PT3:
        pt3_step(s.pt3[0], ay[0]);
        break;
    }
}

/* What the next step lasts, in microseconds (20,000 but in a .zxm, where
 * the tempo gives it). */
function mus_song_step_us(s) {
    return s.format === MUS_FMT_ZXM && s.zxm ? Math.floor(2500000 / s.zxm.tempo) : 20000;
}

/* The sample channels after the last step (12), or null if it uses none. */
function mus_song_samples(s) {
    return s.format === MUS_FMT_ZXM && s.zxm && s.zxm.smp_tracks ? s.zxm.out : null;
}

/* The times it has reached the end and gone back to its loop position. */
function mus_song_looped(s) {
    switch (s.format) {
    case MUS_FMT_ZXM:
        return s.zxm ? s.zxm.looped : 0;
    case MUS_FMT_TS:
    case MUS_FMT_PT3:
        return s.pt3[0].looped;
    }
    return 0;
}

/* ========================================================= music.c == */

/* All the state (mus_state_t), outside as with MUS_STATE_EXTERN: the
 * runtime changes its .loop while a song plays. */
const mus_state = {
    song: mus_song_new(),
    song_data: null,            /* the module that sounds */
    playing: 0, paused: 0, loop: 0, ay2: 0, song_ays: 0,
    steps: 0,
    bank: null,
    bank_size: 0,
    sfx: [afx_new(), afx_new(), afx_new(), afx_new(), afx_new(), afx_new()],
    sfx_mask: -1,               /* -1: the default one */
    running: 0,                 /* there are steps going */
    next: 0,                    /* the time of the next step (with a .zxm, that of the effects) */
    sent: new Uint8Array(32),   /* the last sent to each register */
    /* The AY (bit 0 the first, bit 1 the second) used in the last step, and
     * in which sent[] is what they have: the program may write the others. */
    owned: 0, valid: 0,
    busy: 0,
};

/* Where mus_play puts the samples of a .zxm (mus_samples). */
let mus_smp_base = 0;
let mus_smp_slot = 0;

function mus_ticking() {
    return mus_state.playing && !mus_state.paused;
}

/* The state of the .zxm that is the song, or null if it isn't one. */
function mus_Z() {
    const S = mus_state;
    return S.song.format === MUS_FMT_ZXM ? S.song.zxm : null;
}

/* What a song with its own clock (a .zxm) has, or null. */
function mus_R() {
    const z = mus_Z();
    return z ? z.rt : null;
}

function mus_active() {
    const S = mus_state;
    const z = mus_R();
    if (mus_ticking() || (z && z.smp_live))
        return true;
    for (let i = 0; i < 6; i++)
        if (S.sfx[i].p !== null)
            return true;
    return false;
}

function mus_silent(ay) {
    ay.r.fill(0);
    ay.r[7] = 0x3F;
    ay.r13 = 0;
}

/* What an effect covers on its channel. */
function mus_overlay(ay, ch, a, how) {
    ay.r[8 + ch] = a.vol;
    if (how === 2)
        return;
    if (a.has_tone) {
        ay.r[ch * 2] = a.tone & 0xFF;
        ay.r[ch * 2 + 1] = a.tone >> 8;
    }
    if (a.has_noise)
        ay.r[6] = a.noise;
    const bits = (1 << ch | 8 << ch) & 0xFF;
    ay.r[7] = (ay.r[7] & ~bits) | ((a.mix & 1) << ch) | ((a.mix >> 1 & 1) << (ch + 3));
}

function mus_emit(t, base, ay, all) {
    const S = mus_state;
    for (let r = 0; r < 13; r++) {      /* R13 only when it is written */
        const v = ay.r[r];
        if (all || S.sent[base + r] !== v) {
            S.sent[base + r] = v;
            snd_hw_event(t, base + r, v);
        }
    }
    if (ay.r13) {
        S.sent[base + 13] = ay.r[13];
        snd_hw_event(t, base + 13, ay.r[13]);
    }
}

/* --- The song's sample channels */

function mus_smp_reg(z, t, ch, reg, v, force) {
    v &= 0xFF;
    const sent = z.smp_sent[ch];
    if (force || !(z.smp_valid >> ch & 1) || sent[reg] !== v) {
        sent[reg] = v;
        snd_hw_event(t, mus_smp_regn(ch, reg), v);
    }
}

/* What the song asks of its channels in this step (or, without it, that
 * they go quiet): what changes, and the new notes, started together. */
function mus_emit_samples(z, t) {
    const o = mus_ticking() ? mus_song_samples(mus_state.song) : null;
    let key = 0;
    for (let ch = 0; ch < 12; ch++) {
        const bit = 1 << ch;
        if (z.fx_mask & bit) {                  /* an effect covers it */
            if ((z.fx_loop & bit) || t - z.fx_end[ch] < 0)
                continue;
            z.fx_mask &= ~bit & 0xFFFF;         /* it ended: the song's again, all of it */
            z.smp_valid &= ~bit & 0xFFFF;
        }
        const live = z.smp_live >> ch & 1;
        if (!o || !o[ch].on) {
            if (live) {                         /* the song stops or pauses */
                mus_smp_reg(z, t, ch, MUS_SMP_CTRL, MUS_SMP_STOP, 1);
                z.smp_live &= ~bit & 0xFFFF;
            }
            continue;
        }
        const c = o[ch];
        const slot = (mus_smp_slot + c.slot) & 0xFF;
        if (c.key) {
            mus_smp_reg(z, t, ch, MUS_SMP_SLOT, slot, 0);
            mus_smp_reg(z, t, ch, MUS_SMP_OFFSET, c.offset, 0);
        }
        mus_smp_reg(z, t, ch, MUS_SMP_VOL, c.vol, 0);
        mus_smp_reg(z, t, ch, MUS_SMP_PAN, c.pan, 0);
        for (let i = 0; i < 3; i++)
            mus_smp_reg(z, t, ch, MUS_SMP_STEP + i, c.step >>> (8 * i), 0);
        if (!(z.smp_valid >> ch & 1) || z.smp_sent[ch][MUS_SMP_CTRL] !== c.ctrl || c.stop)
            mus_smp_reg(z, t, ch, MUS_SMP_CTRL, c.ctrl | (c.stop ? MUS_SMP_STOP : 0), 1);
        z.smp_sent[ch][MUS_SMP_CTRL] = c.ctrl;
        z.smp_valid |= bit;
        z.smp_live |= bit;
        if (c.key)
            key |= bit;
    }
    if (key >> 8)
        snd_hw_event(t, MUS_SMP_KEYON_HI, key >> 8);
    if (key)
        snd_hw_event(t, MUS_SMP_KEYON, key & 0xFF);
}

/* The song's samples, to the sound memory and to its table (before it
 * sounds). */
function mus_load_samples(z) {
    let size = z.o[ZXM_O_DATA_SIZE];
    const base = mus_smp_base;
    if (!z.n_samples || base >= MUS_SMP_MEM)
        return;
    if (size > MUS_SMP_MEM - base)
        size = MUS_SMP_MEM - base;
    const at = z.o[ZXM_O_DATA];
    if (size && ((at + size) >>> 0) <= z.n) {
        /* (size + 3) & ~3 bytes from the module, as the C (which may read up
         * to 3 bytes past it: here, zeros). */
        const len = ((size + 3) & ~3) >>> 0;
        const bytes = new Uint8Array(len);
        bytes.set(z.m.subarray(at, Math.min(at + len, z.m.length)));
        snd_hw_upload(base, bytes);
    }
    const e = new Uint8Array(16 * 12);
    let k = 0, first = mus_smp_slot;
    const m = z.m;
    for (let i = 0; i < z.n_samples && mus_smp_slot + i < MUS_SMP_SLOTS; i++) {
        const p = z.o[ZXM_O_SAMPLES] + i * ZXM_SMP_SIZE;
        const start = (mus_w(m, z.n, p) | mus_w(m, z.n, p + 2) << 16) >>> 0;
        const len = (mus_w(m, z.n, p + 4) | mus_w(m, z.n, p + 6) << 16) >>> 0;
        const loop = (mus_w(m, z.n, p + 8) | mus_w(m, z.n, p + 10) << 16) >>> 0;
        const words = [((base + start) | mus_b(m, z.n, p + ZXM_S_FORMAT) << 24) >>> 0, len, loop];
        for (let w = 0; w < 3; w++)
            for (let b = 0; b < 4; b++)
                e[12 * k + 4 * w + b] = words[w] >>> (8 * b);
        if (++k === 16 || i + 1 === z.n_samples) {
            snd_hw_upload(MUS_SMP_TABLE + first * MUS_SMP_SLOT_SIZE, e.slice(0, k * 12));
            first += k;
            k = 0;
        }
    }
}

/* --- The steps */

const mus_here = [mus_ay_new(), mus_ay_new()];
const mus_how_here = new Uint8Array(6);
const mus_ay_out = [mus_ay_new(), mus_ay_new()];

/* A step at time t: the song if it's its turn (song) and the effects if
 * it's theirs (sfx), over it, and what changes in the AY in use (and, in the
 * step they're left, their silence). */
function mus_step(t, song, sfx) {
    const S = mus_state;
    /* Without a .zxm, the song and the effects always go in the same step,
     * and nothing of the previous one needs keeping. */
    const z = mus_R();
    const ay = mus_ay_out;
    const last = z ? z.last_ay : mus_here;
    const how = z ? z.sfx_how : mus_how_here;
    let own = S.playing ? S.song_ays : 0;
    mus_silent(ay[0]);
    mus_silent(ay[1]);
    if (song) {
        mus_song_step(S.song, last);
        if (!S.loop && mus_song_looped(S.song))
            S.playing = 0;                  /* the step that goes back doesn't sound */
        else
            S.steps = (S.steps + 1) >>> 0;
    }
    if (mus_ticking()) {
        if (S.song.chips === 3) {
            mus_ay_copy(ay[0], last[0]);
            mus_ay_copy(ay[1], last[1]);
        } else if (S.song.chips) {
            mus_ay_copy(ay[S.ay2], last[0]);
        }
    }
    if (z && (song || z.smp_live))
        mus_emit_samples(z, t);
    last[0].r13 = last[1].r13 = 0;          /* R13, only in the step that writes it */
    for (let i = 0; i < 6; i++) {
        if (sfx)
            how[i] = afx_step(S.sfx[i]);
        if (how[i]) {
            mus_overlay(ay[(i / 3) | 0], i % 3, S.sfx[i], how[i]);
            own |= 1 << ((i / 3) | 0);
        }
    }
    for (let a = 0; a < 2; a++)
        if ((own | S.owned) >> a & 1)
            mus_emit(t, a ? MUS_REG_AY2 : 0, ay[a], !(S.valid >> a & 1));
    S.valid = own;
    S.owned = own;
}

/* The music and the effects up to MUS_AHEAD_US ahead. */
function mus_update() {
    mus_update_until(now_us() + MUS_AHEAD_US);
}

/* The same, but only the steps before t_us (never beyond MUS_AHEAD_US
 * ahead): to mix the music with other timed events, which go in order of
 * time. */
function mus_update_until(t_us) {
    const S = mus_state;
    const z = mus_R();
    if (S.busy || (S.running && S.next - t_us >= 0 &&
                   (!z || !mus_ticking() || z.song_next - t_us >= 0)))
        return;                             /* it already goes up to there */
    const now = now_us();
    if (t_us - (now + MUS_AHEAD_US) > 0)
        t_us = now + MUS_AHEAD_US;
    if (!S.running) {
        if (!mus_active())
            return;
        S.running = 1;
        S.next = now;
        if (z)
            z.song_next = now;
    }
    /* Very late (the program hasn't called in a long time): it doesn't
     * catch up at once, it goes on from now. */
    if (now - S.next > 2 * MUS_AHEAD_US) {
        S.next = now;
        if (z)
            z.song_next = now;
    }
    for (;;) {
        /* The next step. With a .zxm, that of the effects or that of the
         * song, the first one (or both at once); without it, both go
         * together. */
        let t = S.next;
        let song = mus_ticking(), sfx = 1;
        if (z && !mus_ticking()) {
            z.song_next = S.next;           /* stopped or paused: goes on with the other clock */
        } else if (z) {
            song = z.song_next - S.next <= 0;
            if (song && z.song_next !== S.next) {
                t = z.song_next;
                sfx = 0;
            }
        }
        if (t - t_us >= 0)
            break;
        const was = mus_active();
        mus_step(t, song, sfx);
        if (song && z)
            z.song_next += mus_song_step_us(S.song);
        if (sfx)
            S.next += MUS_STEP_US;
        if (!was) {                         /* the step of silence has gone out */
            S.running = 0;
            break;
        }
    }
}

/* The song's sample channels that sound, quiet now (by the untimed queue:
 * the song stops being this one). */
function mus_smp_silence() {
    const z = mus_R();
    for (let ch = 0; z && ch < 12; ch++)
        if (z.smp_live >> ch & 1)
            snd_hw_write(mus_smp_regn(ch, MUS_SMP_CTRL), MUS_SMP_STOP);
    if (z)
        z.smp_live = 0;
}

/* Starts playing a module (Uint8Array); gives its format or, if it doesn't
 * know it, MUS_FMT_NONE and plays nothing. */
function mus_play(data, flags) {
    const S = mus_state;
    S.busy = 1;
    S.playing = 0;
    mus_smp_silence();
    S.song.zxm = zxm_new();
    const format = mus_song_init(S.song, data, data.length);
    S.song_data = data;
    if (format !== MUS_FMT_NONE) {
        if (format === MUS_FMT_ZXM)
            mus_load_samples(S.song.zxm);
        S.loop = flags & MUS_LOOP ? 1 : 0;
        S.ay2 = S.song.chips === 1 && (flags & MUS_AY2) ? 1 : 0;
        S.song_ays = S.song.chips === 3 ? 3 : S.song.chips ? 1 << S.ay2 : 0;
        S.steps = 0;
        S.paused = 0;
        if (mus_R())
            mus_R().song_next = S.next;
        S.playing = 1;
    }
    S.busy = 0;
    return format;
}

/* Where mus_play puts the samples of a .zxm: in the sound memory from base,
 * and in the sample table from entry slot. */
function mus_samples(base, slot) {
    mus_smp_base = base >>> 0;
    mus_smp_slot = slot & 0xFF;
}

/* --- The samples as effects */

/* A write of an effect: with the music going, at its step (with its lead,
 * by the timed queue, which must go in order); otherwise, now. */
function mus_fx_reg(t, reg, v) {
    if (t)
        snd_hw_event(t, reg, v);
    else
        snd_hw_write(reg, v);
}

function mus_fx_time() {
    return mus_state.running ? now_us() + MUS_AHEAD_US : 0;
}

/* A sample as an effect, together with the song: on channel ch (0-11), the
 * table entry slot, with its step, volume (0-64) and panning (0-255), for
 * dur_us (0: until mus_smp_fx_stop). On a channel of the song, it covers it
 * while it sounds and then the song goes on with its next note. */
function mus_smp_fx(ch, slot, step, vol, pan, dur_us) {
    if (ch < 0 || ch > 11)
        return;
    const S = mus_state;
    S.busy = 1;
    const t = mus_fx_time();
    const bit = 1 << ch;
    const z = mus_R();
    if (z) {
        z.fx_mask |= bit;
        z.smp_valid &= ~bit & 0xFFFF;
        if (dur_us) {
            z.fx_loop &= ~bit & 0xFFFF;
            z.fx_end[ch] = (t ? t : now_us()) + dur_us;
        } else {
            z.fx_loop |= bit;
        }
    }
    step >>>= 0;
    mus_fx_reg(t, mus_smp_regn(ch, MUS_SMP_SLOT), slot);
    mus_fx_reg(t, mus_smp_regn(ch, MUS_SMP_VOL), vol);
    mus_fx_reg(t, mus_smp_regn(ch, MUS_SMP_PAN), pan);
    for (let i = 0; i < 3; i++)
        mus_fx_reg(t, mus_smp_regn(ch, MUS_SMP_STEP + i), step >>> (8 * i) & 0xFF);
    mus_fx_reg(t, mus_smp_regn(ch, MUS_SMP_OFFSET), 0);
    mus_fx_reg(t, mus_smp_regn(ch, MUS_SMP_CTRL), 0);
    if (ch >= 8)
        mus_fx_reg(t, MUS_SMP_KEYON_HI, 1 << (ch - 8));
    mus_fx_reg(t, MUS_SMP_KEYON, ch < 8 ? 1 << ch : 0);
    S.busy = 0;
}

function mus_smp_fx_stop(ch) {
    if (ch < 0 || ch > 11)
        return;
    const S = mus_state;
    S.busy = 1;
    mus_fx_reg(mus_fx_time(), mus_smp_regn(ch, MUS_SMP_CTRL), MUS_SMP_STOP);
    const z = mus_R();
    if (z && (z.fx_mask >> ch & 1)) {
        z.fx_mask &= ~(1 << ch) & 0xFFFF;
        z.smp_valid &= ~(1 << ch) & 0xFFFF;
    }
    S.busy = 0;
}

/* The sample channels of the song that sounds (the first ones): 0 if no
 * .zxm sounds. The effects, in those above. */
function mus_smp_tracks() {
    return mus_ticking() && mus_Z() ? mus_Z().smp_tracks : 0;
}

/* On stopping or pausing, without AYFX effects: the silence now, at
 * MUS_AHEAD_US from now, which is behind everything in the queue and no
 * further. So it goes quiet even if the program doesn't call mus_update
 * again. With effects, the program goes on calling it for them, and the
 * silence goes out in its step. */
const mus_quiet = mus_ay_new();

function mus_hush() {
    const S = mus_state;
    if (!S.running || S.busy)
        return;
    for (let i = 0; i < 6; i++)
        if (S.sfx[i].p !== null)
            return;
    S.busy = 1;
    const t = now_us() + MUS_AHEAD_US;
    mus_silent(mus_quiet);
    for (let a = 0; a < 2; a++)
        if (S.owned >> a & 1)
            mus_emit(t, a ? MUS_REG_AY2 : 0, mus_quiet, !(S.valid >> a & 1));
    S.valid = S.owned = 0;
    if (mus_R())
        mus_emit_samples(mus_R(), t);       /* stopped or paused: the song's channels, quiet */
    S.running = 0;                          /* the next mus_update starts again, from now */
    S.busy = 0;
}

function mus_stop() {
    mus_state.playing = 0;
    mus_hush();
}

function mus_pause(on) {
    mus_state.paused = on ? 1 : 0;
    if (mus_R())
        mus_R().smp_valid = 0;              /* on going on, everything again */
    if (on)
        mus_hush();
}

/* 1 while it sounds (without MUS_LOOP, until the end). */
function mus_playing() {
    return mus_state.playing;
}

/* The steps of 1/50 s it has been sounding. */
function mus_steps() {
    return mus_state.steps;
}

/* --- Effects */

const mus_count = [0];

/* The effect bank (.afb, Uint8Array) of mus_sfx_play; gives how many
 * effects it has. */
function mus_sfx_bank(data) {
    const S = mus_state;
    S.bank = data;
    S.bank_size = data ? data.length : 0;
    mus_count[0] = 0;
    afx_find(S.bank, S.bank_size, 0, mus_count);
    return mus_count[0];
}

function mus_pick(channel) {
    const S = mus_state;
    if (channel >= 0)
        return channel < 6 ? channel : -1;
    let mask = S.sfx_mask;
    if (mask < 0)
        mask = S.playing && S.song_ays !== 3 ? 7 << 3 * (S.song_ays === 1 ? 1 : 0) : 0x3F;
    let best = -1;
    let age = 0;
    for (let i = 0; i < 6; i++) {
        if (!(mask >> i & 1))
            continue;
        if (S.sfx[i].p === null)
            return i;
        if (best < 0 || S.sfx[i].age >= age) {
            best = i;
            age = S.sfx[i].age;
        }
    }
    return best;
}

function mus_start(m, p, end, channel) {
    const S = mus_state;
    const ch = mus_pick(channel);
    if (p === null || ch < 0)
        return -1;
    S.busy = 1;
    afx_start(S.sfx[ch], m, p, end);
    S.busy = 0;
    return ch;
}

/* Effect n of the bank on a channel (0-2 the first AY's A, B and C, 3-5 the
 * second's; or MUS_SFX_AUTO: a free one of those of mus_sfx_channels or,
 * if none, the one that has sounded longest). Gives the channel, or -1 if
 * the effect doesn't exist. */
function mus_sfx_play(n, channel) {
    const S = mus_state;
    return mus_start(S.bank, afx_find(S.bank, S.bank_size, n, null), S.bank_size, channel);
}

/* Stops the effect of a channel (or all, with MUS_SFX_AUTO). */
function mus_sfx_stop(channel) {
    const S = mus_state;
    for (let i = 0; i < 6; i++)
        if (channel < 0 || channel === i)
            S.sfx[i].p = null;
}

/* The channels for MUS_SFX_AUTO (bit n, channel n). By default, those of
 * the AY the music doesn't use (or all, if it uses both). */
function mus_sfx_channels(mask) {
    mus_state.sfx_mask = mask & 0x3F;
}

/* 1 if some effect sounds on the channel (or on any, with MUS_SFX_AUTO). */
function mus_sfx_playing(channel) {
    const S = mus_state;
    for (let i = 0; i < 6; i++)
        if ((channel < 0 || channel === i) && S.sfx[i].p !== null)
            return 1;
    return 0;
}
