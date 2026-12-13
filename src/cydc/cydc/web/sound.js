/*
 * Choose Your Destiny - the interpreter for the web: music and effects.
 *
 * Port of src/zxv/sound.c. Music (TRACK, PLAY, LOOP): the PT3 modules (and
 * TurboSound, .zxm) played by the SDK's music library (music.js, a port of
 * sdk/music), or WyzTracker (wyz.js); 50 steps a second, ZXV_MUSIC_AHEAD_US
 * ahead. Effects (SFX): the BeepFx player of the engine, giving the beeper's
 * changes with their time in T-states. SAMPLE and AYFX as on ZX-V.
 *
 * Everything that sounds goes through the sound "hardware" of ZX-V: timed
 * register writes (two AY, the sample channels), the sound memory and the
 * beeper, which the page gives to the synthesizer (synth.js, a port of
 * sdk/sound, in an AudioWorklet) and tests/web_host.js writes to its logs.
 */

const ZXV_MUSIC_AHEAD_US = 35000;

/* ------------------------------------------------- the sound hardware -- */

/* zxv_ay_event, zxv_ay_write, zxv_smp_upload, zxv_beeper_event_at. */
function snd_hw_event(t, reg, val) {
    PLAT.sound_event(t, reg, val & 0xFF);
}

function snd_hw_write(reg, val) {
    PLAT.sound_write(reg, val & 0xFF);
}

function snd_hw_upload(dst, bytes) {
    PLAT.sound_upload(dst, bytes);
    return 0;
}

function snd_hw_beeper(t, level) {
    PLAT.beeper(t, level);
}

/* What the C runtime's host runner writes to OUT.ppm.snd: the same calls. */
function snd_trace(line) {
    if (PLAT.trace)
        PLAT.trace(line);
}

/* ------------------------------------------------------------- music -- */

let s_loaded = false, s_playing = false, s_noloop = false;
let s_sfx_busy = false;

function has_tracks() {
    return (g_meta.flags & CYD_META_F_TRACKS) !== 0;
}

/* The music up to t, before an event of the beeper at t. */
function music_until(t) {
    if (wyz_present())
        wyz_update_until(t);
    mus_update_until(t);
}

/* The frame hook: the music's next 35 ms (not while an effect queues its
 * own events in order). */
function snd_frame() {
    if (s_sfx_busy || !g_meta)
        return;
    music_until(now_us() + ZXV_MUSIC_AHEAD_US);
}

function snd_track(n) {
    if (!has_tracks())
        return;                         /* no music: TRACK does nothing */
    if (wyz_present()) {
        wyz_track(n);
        return;
    }
    const mod = bank("t" + n);
    if (!mod || !mod.length)
        sys_error(1);
    mus_stop();
    mus_play(mod, s_noloop ? 0 : MUS_LOOP);
    mus_pause(1);
    s_loaded = true;
    s_playing = false;
}

function snd_play(a) {
    if (!has_tracks())
        return;
    if (wyz_present()) {
        wyz_play(a);
        return;
    }
    if (!s_loaded)
        sys_error(5);
    s_playing = a !== 0;
    mus_pause(s_playing ? 0 : 1);
}

function snd_loop(a) {
    if (!has_tracks())
        return;
    if (wyz_present()) {
        wyz_loop(a);
        return;
    }
    if (!s_loaded)
        sys_error(5);
    s_noloop = a === 0;
    mus_state.loop = s_noloop ? 0 : 1;
}

function snd_stop() {
    if (!g_meta)
        return;
    if (wyz_present())
        wyz_stop();
    else
        mus_stop();
}

/* ----------------------------------------------------------- effects -- */

let s_sfx = null;               /* the assembled BeepFx file, from 0 */
let s_sfx_data = 0;             /* where sfxData is in it */

/* The noise reads bytes of the Spectrum ROM as its random source; this is
 * a stand-in for them (the same as the C). */
function noise_byte(hl) {
    let x = Math.imul(hl & 0x1FFF, 2654435761) >>> 0;
    x = (x ^ (x >>> 15)) >>> 0;
    x = Math.imul(x, 2246822519) >>> 0;
    x = (x ^ (x >>> 13)) >>> 0;
    return x & 0xFF;
}

let s_T = 0;                    /* T-states since the effect began */
let s_t0 = 0;
let s_end = 0;                  /* when the last effect ends */
let s_level = -1;

function t_at(T) {
    return s_t0 + Math.floor(T * 2 / 7);    /* 3.5 MHz */
}

function out_beeper(level) {
    if (level === s_level)
        return;
    s_level = level;
    const t = t_at(s_T);
    music_until(t);                         /* the music's events first, in order */
    snd_hw_beeper(t, level);
}

function fx_rd8(a) {
    return a < s_sfx.length ? s_sfx[a] : 0;
}

function fx_rd16(a) {
    return fx_rd8(a) | fx_rd8(a + 1) << 8;
}

function fx_tone(ix) {
    let bc = fx_rd16(ix + 1);
    const iy = fx_rd16(ix + 3);
    let de = fx_rd16(ix + 5);
    const slide = fx_rd16(ix + 7);
    let duty = fx_rd8(ix + 9);
    const dduty = fx_rd8(ix + 10);
    let hl = 0;
    do {
        s_T += 36;                          /* push bc, push iy, pop bc */
        let n = iy;
        do {
            hl = (hl + de) & 0xFFFF;
            s_T += 40;                      /* up to the OUT */
            out_beeper((hl >> 8) < duty ? 1 : 0);
            s_T += 48;                      /* 88 T per pass */
            n = (n - 1) & 0xFFFF;
        } while (n);
        duty = (duty + dduty) & 0xFF;
        de = (de + slide) & 0xFFFF;
        s_T += 138;
        bc = (bc - 1) & 0xFFFF;
    } while (bc);
}

function fx_noise(ix) {
    let bc = fx_rd16(ix + 1);
    const iy = fx_rd16(ix + 3);
    let e = fx_rd8(ix + 5);
    const slide = fx_rd8(ix + 6);
    let d = 1;
    let hl = 0x0101;
    do {
        s_T += 36;
        let n = iy;
        do {
            s_T += 21;
            out_beeper((noise_byte(hl) & 16) !== 0 ? 1 : 0);
            s_T += 15;
            d = (d - 1) & 0xFF;
            if (d === 0) {
                d = e;
                hl = (hl + 1) & 0xFFFF;     /* inc hl : h &= 31 */
                hl = (hl & 0x00FF) | (((hl >> 8) & 31) << 8);
                s_T += 52 + 24;             /* the other path: 112 T */
            } else {
                s_T += 52;                  /* 88 T */
            }
            n = (n - 1) & 0xFFFF;
        } while (n);
        e = (e + slide) & 0xFF;
        s_T += 63;
        bc = (bc - 1) & 0xFFFF;
    } while (bc);
}

function fx_sample(ix) {
    let bc = fx_rd16(ix + 1);
    let hl = fx_rd16(ix + 3);
    const pitch = fx_rd8(ix + 5);
    const wait = 16 * ((pitch ? pitch : 256) - 1) + 11;
    do {
        let d = fx_rd8(hl++);
        s_T += 20;
        for (let e = 8; e; e--) {
            s_T += 19 + wait + 8;
            const bit = (d & 0x80) !== 0 ? 1 : 0;
            d = (d << 1) & 0xFF;
            s_T += 25;
            out_beeper(bit);
            s_T += 25;
        }
        s_T += 24;
        bc = (bc - 1) & 0xFFFF;
    } while (bc);
}

/* SFX n: plays effect n of the BeepFx file and waits for it to end. */
async function snd_sfx(n) {
    if (!s_sfx)
        return;                             /* no effects: ignored */
    let ix = fx_rd16(s_sfx_data + 2 * (n & 0xFF));
    s_sfx_busy = true;
    try {
        s_T = 0;
        s_level = -1;
        /* An effect right after another follows it without a gap. */
        s_t0 = now_us() + ZXV_MUSIC_AHEAD_US + 1000;
        if (s_end - s_t0 > 0 && s_end - s_t0 < 2000)
            s_t0 = s_end;
        for (let guard = 0; guard < 4096; guard++) {
            const type = fx_rd8(ix);
            if (type === 1) {
                fx_tone(ix);
                ix += 11;
            } else if (type === 2) {
                fx_noise(ix);
                ix += 7;
            } else if (type === 3) {
                fx_sample(ix);
                ix += 6;
            } else {
                break;
            }
        }
        out_beeper(0);
        s_end = t_at(s_T);
        /* Wait while it sounds, all but the time the queue goes ahead. */
        const back = s_end - ZXV_MUSIC_AHEAD_US - 1000;
        while (now_us() < back) {
            music_until(now_us() + ZXV_MUSIC_AHEAD_US);
            await sleep_until(Math.min(back, now_us() + 10000));
        }
    } finally {
        s_sfx_busy = false;
    }
    /* Interrupts were off on the Spectrum: no frames went by. */
    ticks_skip();
}

/* ------------------------------------------------- samples and AYFX -- */

const SMP_BANK = 16 * 1024;             /* cydc_zxv.SMP_BANK */
const ZXV_SMP_TABLE = 0x18000, ZXV_SMP_SLOT_SIZE = 12, ZXV_SMP_ADPCM = 1;

let s_smp = [];
let s_smp_fmt = 0, s_smp_next = 0, s_afx = false;

function crc32(p) {
    let crc = 0xFFFFFFFF;
    for (let i = 0; i < p.length; i++) {
        crc ^= p[i];
        for (let k = 0; k < 8; k++)
            crc = (crc >>> 1) ^ (0xEDB88320 & -(crc & 1));
    }
    return (~crc) >>> 0;
}

/* zxv_smp_define: an entry of the sample table, in the sound memory. */
function smp_define(slot, addr, fmt, len, loop) {
    snd_trace(`define ${slot} ${addr} ${fmt} ${len}`);
    const e = new Uint8Array(12);
    const v = new DataView(e.buffer);
    v.setUint32(0, (addr | fmt << 24) >>> 0, true);
    v.setUint32(4, len, true);
    v.setUint32(8, loop, true);
    snd_hw_upload(ZXV_SMP_TABLE + slot * ZXV_SMP_SLOT_SIZE, e);
}

/* The samples to the sound memory (from 0) and their slots in its table;
 * the samples of a .zxm, after them. */
function samples_init() {
    const idx = bank("smp");
    if (!idx || idx.length < 8)
        return;
    s_smp_fmt = idx[0];
    const slots = idx[2] | idx[3] << 8;
    const total = rd32le(idx, 4);
    s_smp = [];
    for (let i = 0; i < slots; i++) {
        const e = 8 + 12 * i;
        s_smp.push({ addr: rd32le(idx, e), len: rd32le(idx, e + 4), rate: rd32le(idx, e + 8) });
    }
    let dst = 0;
    for (let b = 0; dst < total; b++) {
        const data = bank("sm" + b);
        if (!data || !data.length)
            sys_error(1);
        const padded = new Uint8Array((data.length + 3) & ~3);
        padded.set(data);
        snd_trace(`upload ${dst} ${padded.length} ${crc32(padded).toString(16).padStart(8, "0")}`);
        snd_hw_upload(dst, padded);
        dst += data.length;
    }
    for (let i = 0; i < slots; i++)
        if (s_smp[i].addr !== 0xFFFFFFFF)
            smp_define(i, s_smp[i].addr, s_smp_fmt, s_smp[i].len, s_smp[i].len);
    const base = (total + 3) & ~3;
    snd_trace(`samples ${base} ${slots}`);
    mus_samples(base, slots);
}

/* SAMPLE n, vol, pan: on a sample channel the song doesn't use, the one
 * after the last, from the top; without waiting. One that doesn't exist:
 * nothing. */
function snd_sample(n, vol, pan) {
    if (n >= s_smp.length || s_smp[n].addr === 0xFFFFFFFF || !s_smp[n].rate)
        return;
    const free = 12 - mus_smp_tracks();
    if (free <= 0)
        return;
    const ch = 11 - s_smp_next++ % free;
    let step = Math.floor(s_smp[n].rate * 65536 / 48000);
    if (s_smp_fmt === ZXV_SMP_ADPCM && step > 0x20000)
        step = 0x20000;
    const dur = Math.floor(s_smp[n].len * 1000000 / s_smp[n].rate) + 1;
    vol = vol > 64 ? 64 : vol;
    snd_trace(`smp ${ch} ${n} ${step} ${vol} ${pan} ${dur}`);
    mus_smp_fx(ch, n, step, vol, pan, dur);
}

/* AYFX n: on a free channel of the second AY (or the one that has sounded
 * longest). Without a bank, nothing. */
function snd_ayfx(n) {
    if (s_afx) {
        snd_trace(`afx ${n}`);
        mus_sfx_play(n, MUS_SFX_AUTO);
    }
}

function ayfx_init() {
    const b = bank("afb");
    if (!b || !b.length)
        return;
    mus_sfx_channels(0x38);                 /* channels 3-5: the second AY */
    s_afx = mus_sfx_bank(b) > 0;
}

function snd_init() {
    wyz_init();
    samples_init();
    ayfx_init();
    const b = bank("sfx");
    if (b && b.length > 2) {
        s_sfx_data = b[0] | b[1] << 8;
        s_sfx = b.subarray(2);
    }
}
