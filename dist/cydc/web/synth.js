/*
 * Choose Your Destiny - the interpreter for the web: the sound synthesizer.
 *
 * Port of the ZX-V SDK's synthesizer (external/ZX-V/sdk/sound: aysynth.c,
 * smpsynth.c and the mix of sndsynth.c; MIT, like the SDK): the two AY, the
 * twelve sample channels and the beeper, mixed at 48 kHz in stereo, with the
 * same integer arithmetic as the C, sample for sample (tests compare it with
 * the C compiled on the PC).
 *
 * Without the spans of sndsynth (snd_span_t, sndsynth_begin and the catch-up
 * with the state): here the writes come one by one, each before the next
 * sample rendered (syn_write, syn_upload, syn_beeper, then syn_render).
 *
 * A plain script, no DOM and no timers: it runs inside an
 * AudioWorkletProcessor, and in Node for the tests. Every name starts with
 * syn_ (or SYN_).
 */

var SYN_RATE = 48000;

/* The registers, as in the sound queues (sndregs.h). */
var SYN_REG_STEREO = 32;
var SYN_REG_VOLUME = 33;
var SYN_REG_AFLAGS = 34;
var SYN_REG_SMPVOL = 35;
var SYN_REG_SMPKEY_HI = 36;
var SYN_REG_SMPKEY = 37;
var SYN_REG_SMP = 64;

/* The sample channels (smpsynth.h). */
var SYN_SMP_CHANNELS = 12;
var SYN_SMP_MEM = 0x18000;
var SYN_SMP_SLOT_SIZE = 12;
var SYN_SMP_SOUND_MEM = SYN_SMP_MEM + 256 * SYN_SMP_SLOT_SIZE;
var SYN_SMP_CH_REGS = 8;
var SYN_SMP_REGS = SYN_SMP_CHANNELS * SYN_SMP_CH_REGS;
var SYN_ADPCM_BLOCK = 64;
var SYN_ADPCM_BYTES = 36;
var SYN_ADPCM_MAX_STEP = 0x20000;

/* ------------------------------------------------------------ the AY -- */

var SYN_AY_CLOCK_X2 = 3546895;              /* 2 x 1.773.447,5 Hz */
var SYN_AY_TICKS_DIV = 2 * 8 * SYN_RATE;

var syn_ay_dac = new Int32Array([
    0, 328, 475, 691, 1006, 1491, 2113, 3519,
    4148, 6717, 9575, 12215, 16138, 20816, 26397, 32767,
]);

var syn_ay_reg_mask = new Uint8Array([
    0xFF, 0x0F, 0xFF, 0x0F, 0xFF, 0x0F, 0x1F, 0xFF,
    0x1F, 0x1F, 0x1F, 0xFF, 0xFF, 0x0F, 0xFF, 0xFF,
]);

/* How many steps each channel is on, a byte per channel. */
var syn_ay_spread = new Int32Array([
    0x000000, 0x000001, 0x000100, 0x000101, 0x010000, 0x010001, 0x010100, 0x010101,
]);

var syn_ay_inv = new Int32Array([0, 65536, 32768, 21845, 16384, 13107]);

function syn_ay_new() {
    var a = {
        regs: new Uint8Array(16),
        tone_count: new Int32Array(3),
        tone_out: new Int32Array(3),
        noise_count: 0, noise_lfsr: 1, noise_out: 0,
        env_count: 0, env_pos: 0, env_attack: 0, env_holding: 0, env_level: 0,
        prescale: 0, tick_acc: 0,
        tp: new Int32Array(3), np: 1, ep: 1,
        tmask: 0, nmask: 0, envbits: 0,
        amp: new Int32Array(3),
    };
    a.regs[7] = 0x3F;
    syn_ay_env_restart(a);
    syn_ay_decode(a);
    return a;
}

function syn_ay_env_restart(a) {
    a.env_count = 0;
    a.env_pos = 0;
    a.env_attack = (a.regs[13] & 0x04) !== 0 ? 1 : 0;
    a.env_holding = 0;
    a.env_level = a.env_attack ? 0 : 15;
}

function syn_ay_decode(a) {
    var r = a.regs;
    for (var c = 0; c < 3; c++) {
        var tp = r[c * 2] | r[c * 2 + 1] << 8;
        a.tp[c] = tp ? tp : 1;
        a.amp[c] = syn_ay_dac[r[8 + c] & 15];
    }
    a.np = r[6] ? r[6] : 1;
    var ep = r[11] | r[12] << 8;
    a.ep = ep ? ep : 1;
    a.tmask = r[7] & 7;
    a.nmask = (r[7] >> 3) & 7;
    a.envbits = (r[8] >> 4 & 1) | (r[9] >> 3 & 2) | (r[10] >> 2 & 4);
}

function syn_ay_write(a, reg, val) {
    reg &= 15;
    a.regs[reg] = val & syn_ay_reg_mask[reg];
    if (reg === 13)
        syn_ay_env_restart(a);
    syn_ay_decode(a);
}

function syn_ay_env_step(a) {
    if (a.env_holding)
        return;
    if (++a.env_pos < 16) {
        a.env_level = a.env_attack ? a.env_pos : 15 - a.env_pos;
        return;
    }
    var shape = a.regs[13];
    var cont = shape & 0x08, alt = shape & 0x02, hold = shape & 0x01;
    if (!cont) {
        a.env_holding = 1;
        a.env_level = 0;
    } else if (hold) {
        a.env_holding = 1;
        a.env_level = (a.env_attack !== (alt !== 0 ? 1 : 0)) ? 15 : 0;
    } else {
        if (alt)
            a.env_attack = a.env_attack ? 0 : 1;
        a.env_pos = 0;
        a.env_level = a.env_attack ? 0 : 15;
    }
}

/* One sample: the mean level of each channel (0..32767) into ch. */
function syn_ay_step(a, ch) {
    /* The steps at clock/8 in this sample: 4 or 5. */
    var acc = a.tick_acc + SYN_AY_CLOCK_X2;
    var n = 0;
    while (acc >= SYN_AY_TICKS_DIV) {
        acc -= SYN_AY_TICKS_DIV;
        n++;
    }
    a.tick_acc = acc;

    var tp0 = a.tp[0], tp1 = a.tp[1], tp2 = a.tp[2], np = a.np, ep = a.ep;
    var tmask = a.tmask, nmask = a.nmask, envbits = a.envbits;
    var ea = syn_ay_dac[a.env_level];
    var amp0 = envbits & 1 ? ea : a.amp[0], amp1 = envbits & 2 ? ea : a.amp[1],
        amp2 = envbits & 4 ? ea : a.amp[2];
    var c0 = a.tone_count[0], c1 = a.tone_count[1], c2 = a.tone_count[2];
    var tone = a.tone_out[0] | a.tone_out[1] << 1 | a.tone_out[2] << 2;
    var noise = a.noise_out ? 7 : 0;
    var pre = a.prescale;
    var nc = a.noise_count, lfsr = a.noise_lfsr, ec = a.env_count;
    var s0 = 0, s1 = 0, s2 = 0, cnt = 0;

    for (var k = 0; k < n; k++) {
        if (++c0 >= tp0) {
            c0 = 0;
            tone ^= 1;
        }
        if (++c1 >= tp1) {
            c1 = 0;
            tone ^= 2;
        }
        if (++c2 >= tp2) {
            c2 = 0;
            tone ^= 4;
        }
        pre ^= 1;
        if (pre) {                              /* clock/16: noise and envelope */
            if (++nc >= np) {
                nc = 0;
                lfsr = (lfsr >>> 1) | (((lfsr ^ (lfsr >>> 3)) & 1) << 16);
                noise = (lfsr & 1) ? 7 : 0;
            }
            if (++ec >= ep) {
                ec = 0;
                if (!a.env_holding) {
                    syn_ay_env_step(a);
                    s0 += amp0 * (cnt & 0xFF);
                    s1 += amp1 * ((cnt >> 8) & 0xFF);
                    s2 += amp2 * (cnt >> 16);
                    cnt = 0;
                    ea = syn_ay_dac[a.env_level];
                    if (envbits & 1)
                        amp0 = ea;
                    if (envbits & 2)
                        amp1 = ea;
                    if (envbits & 4)
                        amp2 = ea;
                }
            }
        }
        cnt += syn_ay_spread[(tone | tmask) & (noise | nmask)];
    }
    s0 += amp0 * (cnt & 0xFF);
    s1 += amp1 * ((cnt >> 8) & 0xFF);
    s2 += amp2 * (cnt >> 16);

    a.tone_count[0] = c0;
    a.tone_count[1] = c1;
    a.tone_count[2] = c2;
    a.tone_out[0] = tone & 1;
    a.tone_out[1] = (tone >> 1) & 1;
    a.tone_out[2] = (tone >> 2) & 1;
    a.noise_out = noise & 1;
    a.prescale = pre;
    a.noise_count = nc;
    a.noise_lfsr = lfsr;
    a.env_count = ec;

    /* The mean: n is 4 or 5 (the products fit in 31 bits). */
    var inv = syn_ay_inv[n];
    ch[0] = (s0 * inv) >> 16;
    ch[1] = (s1 * inv) >> 16;
    ch[2] = (s2 * inv) >> 16;
}

/* ------------------------------------------------ the sample channels -- */

var syn_ima_index = new Int8Array([-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8]);

var syn_ima_step = new Int32Array([
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97,
    107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724,
    796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026,
    4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500,
    20350, 22385, 24623, 27086, 29794, 32767,
]);

/* For each step index and the three low bits of a nibble: the difference
 * and the next index (ima_tables). */
var syn_ima_diff = new Int32Array(89 * 8);
var syn_ima_next = new Int32Array(89 * 8);

(function () {
    for (var i = 0; i < 89; i++)
        for (var nib = 0; nib < 8; nib++) {
            var step = syn_ima_step[i], diff = step >> 3, next = i + syn_ima_index[nib];
            if (nib & 4)
                diff += step;
            if (nib & 2)
                diff += step >> 1;
            if (nib & 1)
                diff += step >> 2;
            syn_ima_diff[i * 8 + nib] = diff;
            syn_ima_next[i * 8 + nib] = next < 0 ? 0 : next > 88 ? 88 : next;
        }
})();

function syn_smp_channel_new() {
    return {
        playing: 0, fmt: 0, interp: 1, direct: 0,
        base: 0, len: 0, loop: 0,
        pos: 0, frac: 0, step: 0,
        gl: 0, gr: 0,
        a: 0, b: 0, loopv: 0,
        pred: 0, index: 0, blk: 0, di: 0,
    };
}

/* The decoder of a channel, in order: the next sample (adpcm_get). d holds
 * pred, index, blk and di. */
function syn_adpcm_get(mem, d) {
    if (d.di === SYN_ADPCM_BLOCK) {
        d.blk += SYN_ADPCM_BYTES;
        d.di = 0;
    }
    var p = d.blk;
    if (!d.di++) {
        var v = mem[p] | mem[p + 1] << 8;
        d.pred = v << 16 >> 16;
        d.index = mem[p + 2] > 88 ? 88 : mem[p + 2];
        return d.pred;
    }
    var j = d.di - 2;
    var nib = (mem[p + 4 + (j >> 1)] >> ((j & 1) * 4)) & 15;
    var k = d.index * 8 + (nib & 7);
    var diff = syn_ima_diff[k], pr = nib & 8 ? d.pred - diff : d.pred + diff;
    pr = pr > 32767 ? 32767 : pr < -32768 ? -32768 : pr;
    d.index = syn_ima_next[k];
    d.pred = pr;
    return pr;
}

function syn_adpcm_load(d, c) {
    d.pred = c.pred;
    d.index = c.index;
    d.blk = c.blk;
    d.di = c.di;
}

function syn_adpcm_save(d, c) {
    c.pred = d.pred;
    c.index = d.index;
    c.blk = d.blk;
    c.di = d.di;
}

/* The sample after pos: that of pos + 1 or, at the end, that of the loop
 * (or the same one without loop). */
function syn_adpcm_next(mem, d, c, pos, a) {
    if (pos + 1 < c.len)
        return syn_adpcm_get(mem, d);
    return c.loop < c.len ? c.loopv : a;
}

/* The decoder at sample pos: a gets that of pos, b the next one. */
function syn_adpcm_seek(s, c) {
    var d = s.seekd;
    d.pred = 0;
    d.index = 0;
    d.blk = c.base + Math.floor(c.pos / SYN_ADPCM_BLOCK) * SYN_ADPCM_BYTES;
    d.di = 0;
    var m = c.pos % SYN_ADPCM_BLOCK;
    for (var i = 0; i <= m; i++)
        c.a = syn_adpcm_get(s.mem, d);
    c.b = syn_adpcm_next(s.mem, d, c, c.pos, c.a);
    syn_adpcm_save(d, c);
}

function syn_get_le(mem, p, n) {
    var v = 0;
    while (n--)
        v = v * 256 + mem[p + n];
    return v;
}

/* The sample of SLOT, from OFFSET. */
function syn_smp_trigger(s, ch) {
    var c = s.ch[ch];
    var mem = s.mem;
    c.playing = 0;
    var r = ch * SYN_SMP_CH_REGS;
    var t = SYN_SMP_MEM + s.sregs[r] * SYN_SMP_SLOT_SIZE;
    var base = syn_get_le(mem, t, 3), fmt = mem[t + 3], len = syn_get_le(mem, t + 4, 4),
        loop = syn_get_le(mem, t + 8, 4);
    var bytes = fmt === 1 ? Math.floor((len + SYN_ADPCM_BLOCK - 1) / SYN_ADPCM_BLOCK) * SYN_ADPCM_BYTES : len;
    var pos = s.sregs[r + 7] << 8;
    if (fmt > 1 || !len || base > SYN_SMP_MEM || bytes > SYN_SMP_MEM - base || pos >= len)
        return;                         /* an entry that is not valid: silence */
    c.fmt = fmt;
    c.base = base;
    c.len = len;
    c.loop = loop;
    c.frac = 0;
    c.playing = 1;
    if (fmt === 1) {
        c.loopv = 0;
        if (loop < len) {               /* that of the loop, once */
            c.pos = loop;
            syn_adpcm_seek(s, c);
            c.loopv = c.a;
        }
        c.pos = pos;
        syn_adpcm_seek(s, c);
    } else {
        c.loopv = loop < len ? s.mem8[base + loop] * 256 : 0;
        c.pos = pos;
    }
}

function syn_smp_gains(s, ch) {
    var r = ch * SYN_SMP_CH_REGS;
    var vol = s.sregs[r + 1] > 64 ? 64 : s.sregs[r + 1], pan = s.sregs[r + 2];
    s.ch[ch].gl = vol * (256 - pan) >> 6;
    s.ch[ch].gr = vol * (pan + 1) >> 6;
}

function syn_smp_write(s, reg, val) {
    if (reg >= SYN_SMP_REGS)
        return;
    var ch = (reg / SYN_SMP_CH_REGS) | 0, f = reg % SYN_SMP_CH_REGS;
    var c = s.ch[ch];
    s.sregs[reg] = f === 3 ? (val & 0x0C) : val;
    switch (f) {
    case 1:
    case 2:
        syn_smp_gains(s, ch);
        break;
    case 3:
        c.interp = (val & 0x04) ? 0 : 1;
        c.direct = (val & 0x08) ? 1 : 0;
        if (val & 0x02)
            c.playing = 0;
        if (val & 0x01)
            syn_smp_trigger(s, ch);
        break;
    case 4:
    case 5:
    case 6:
        c.step = syn_get_le(s.sregs, ch * SYN_SMP_CH_REGS + 4, 3);
        break;
    default:
        break;
    }
}

function syn_smp_key(s, mask) {
    for (var ch = 0; ch < SYN_SMP_CHANNELS; ch++)
        if (mask >> ch & 1)
            syn_smp_trigger(s, ch);
}

/* Past the end: back to the loop, or stop (false). */
function syn_smp_wrap(c) {
    if (c.loop >= c.len) {
        c.playing = 0;
        return false;
    }
    c.pos = c.loop + (c.pos - c.len) % (c.len - c.loop);
    return true;
}

function syn_mix_pcm8(s, c, n, l, r) {
    var m = s.mem8, base = c.base;
    var pos = c.pos, frac = c.frac, istep = c.step >>> 16, fstep = c.step & 0xFFFF;
    var len = c.len, last = len - 1;
    var gl = c.gl, gr = c.gr, after = c.loop < len ? (c.loopv / 256) | 0 : m[base + last];
    var interp = c.interp;
    for (var i = 0; i < n; i++) {
        var a = m[base + pos], v = a * 256;
        if (interp) {
            var b = pos < last ? m[base + pos + 1] : after;
            v += ((b - a) * frac) >> 8;
        }
        l[i] += (v * gl) >> 8;
        r[i] += (v * gr) >> 8;
        frac += fstep;
        pos += istep + (frac >>> 16);
        frac &= 0xFFFF;
        if (pos >= len) {
            c.pos = pos;
            if (!syn_smp_wrap(c))
                return;
            pos = c.pos;
        }
    }
    c.pos = pos;
    c.frac = frac;
}

function syn_mix_adpcm(s, c, n, l, r) {
    var mem = s.mem, d = s.mixd;
    var step = c.step < SYN_ADPCM_MAX_STEP ? c.step : SYN_ADPCM_MAX_STEP;
    var istep = step >>> 16, fstep = step & 0xFFFF, pos = c.pos, frac = c.frac, len = c.len;
    var gl = c.gl, gr = c.gr, a = c.a, b = c.b, interp = c.interp;
    syn_adpcm_load(d, c);
    for (var i = 0; i < n; i++) {
        var v = a;
        if (interp)
            v += ((b - a) * (frac >>> 1)) >> 15;
        l[i] += (v * gl) >> 8;
        r[i] += (v * gr) >> 8;
        frac += fstep;
        var k = istep + (frac >>> 16);
        frac &= 0xFFFF;
        while (k) {
            k--;
            if (++pos >= len) {
                c.pos = pos + k;        /* what is left, from the start of the loop */
                if (!syn_smp_wrap(c))
                    return;
                syn_adpcm_seek(s, c);
                pos = c.pos;
                a = c.a;
                b = c.b;
                syn_adpcm_load(d, c);
                break;
            }
            a = b;
            b = syn_adpcm_next(mem, d, c, pos, a);
        }
    }
    c.pos = pos;
    c.frac = frac;
    c.a = a;
    c.b = b;
    syn_adpcm_save(d, c);
}

/* Adds n samples of every channel to l and r (smp_mix). */
function syn_smp_mix(s, n, l, r) {
    for (var ch = 0; ch < SYN_SMP_CHANNELS; ch++) {
        var c = s.ch[ch];
        if (c.direct) {
            var v = (s.sregs[ch * SYN_SMP_CH_REGS + 7] << 24 >> 24) * 256;
            var vl = (v * c.gl) >> 8, vr = (v * c.gr) >> 8;
            for (var i = 0; i < n; i++) {
                l[i] += vl;
                r[i] += vr;
            }
        } else if (c.playing) {
            if (c.fmt === 1)
                syn_mix_adpcm(s, c, n, l, r);
            else
                syn_mix_pcm8(s, c, n, l, r);
        }
    }
}

/* -------------------------------------------------------------- the mix -- */

/* One stereo sample (aymix_sample_x), into s.out[0] and s.out[1]. */
function syn_mix_sample(s, ch, ch2, beeper, xl, xr) {
    var a = ch[0] + ch2[0], b = ch[1] + ch2[1], c = ch[2] + ch2[2];
    var l, r;
    switch (s.stereo) {
    case 1: l = a + (b >> 1); r = c + (b >> 1); break;
    case 2: l = a + (c >> 1); r = b + (c >> 1); break;
    default: l = r = (a + b + c) >> 1; break;
    }
    /* 0,42 of the AY and 0,35 of the beeper (in Q15). */
    var bp = (beeper * 22938) >> 16;
    var m0 = ((l * 13763) >> 15) + bp + xl, m1 = ((r * 13763) >> 15) + bp + xr;
    /* The gain, 0..65535: the C multiplies by it times 2^16 and keeps the
     * high 32 bits of 64, that is (a * gain) >> 16, exact in a double. */
    var gain = (s.aflags & 1) ? 0 : s.volume * 257;
    var dc_in = s.dc_in, dc_out = s.dc_out, out = s.out;
    for (var i = 0; i < 2; i++) {
        var mix = i ? m1 : m0;
        /* High pass of about 3,7 Hz, with 8 bits of fraction. */
        var y = ((mix - dc_in[i]) * 256 + dc_out[i] - (dc_out[i] >> 11)) | 0;
        dc_in[i] = mix;
        dc_out[i] = y;
        var v = Math.floor((y >> 8) * gain / 65536);
        out[i] = v > 32767 ? 32767 : v < -32768 ? -32768 : v;
    }
}

/* ------------------------------------------------------------ the synth -- */

/* A synthesizer at 48000 Hz as the ZX-V machine has it at power-on:
 * sndsynth_reset (everything silent, the sound memory at zero, the sample
 * channels stopped) and then what the ROM sets when it starts: VOLUME 200,
 * AY_STEREO ABC (1), SMP_VOLUME 255 and AFLAGS 0 (spec 5.2 and 5.5). */
function syn_new() {
    var buf = new ArrayBuffer(SYN_SMP_SOUND_MEM);
    var s = {
        ay: [syn_ay_new(), syn_ay_new()],
        mem: new Uint8Array(buf),
        mem8: new Int8Array(buf),
        sregs: new Uint8Array(SYN_SMP_REGS),
        ch: [],
        stereo: 0, volume: 0, aflags: 0, smpvol: 0,
        smpkey_hi: 0,
        beep: 0,
        dc_in: new Int32Array(2),
        dc_out: new Int32Array(2),
        /* Scratch: the decoders of the mix and of a seek, the channel
         * levels of the AY, a run of the sample channels and a sample. */
        mixd: { pred: 0, index: 0, blk: 0, di: 0 },
        seekd: { pred: 0, index: 0, blk: 0, di: 0 },
        ch1: new Int32Array(3),
        ch2: new Int32Array(3),
        xl: new Int32Array(64),
        xr: new Int32Array(64),
        out: new Int32Array(2),
    };
    for (var c = 0; c < SYN_SMP_CHANNELS; c++) {
        s.ch.push(syn_smp_channel_new());
        s.sregs[c * SYN_SMP_CH_REGS + 2] = 128;
    }
    syn_write(s, SYN_REG_STEREO, 1);
    syn_write(s, SYN_REG_VOLUME, 200);
    syn_write(s, SYN_REG_AFLAGS, 0);
    syn_write(s, SYN_REG_SMPVOL, 255);
    return s;
}

/* A register write, now (before the next sample): 0-31 the two AY, 32-35
 * STEREO, VOLUME, AFLAGS and SMPVOL, 36 and 37 SMPKEY_HI and SMPKEY, 64-159
 * the sample channels; the rest are ignored. */
function syn_write(s, reg, val) {
    val &= 0xFF;
    if (reg < 32)
        syn_ay_write(s.ay[reg >> 4], reg & 15, val);
    else if (reg === SYN_REG_STEREO)
        s.stereo = val;
    else if (reg === SYN_REG_VOLUME)
        s.volume = val;
    else if (reg === SYN_REG_AFLAGS)
        s.aflags = val;
    else if (reg === SYN_REG_SMPVOL)
        s.smpvol = val;
    else if (reg === SYN_REG_SMPKEY_HI)
        s.smpkey_hi = val & 0x0F;
    else if (reg === SYN_REG_SMPKEY) {
        syn_smp_key(s, val | s.smpkey_hi << 8);
        s.smpkey_hi = 0;
    } else if (reg >= SYN_REG_SMP && reg < SYN_REG_SMP + SYN_SMP_REGS)
        syn_smp_write(s, reg - SYN_REG_SMP, val);
}

/* Bytes (a Uint8Array) into the sound memory from dst (zxv_smp_upload: the
 * samples, and the sample table at SYN_SMP_MEM). False, and nothing copied,
 * if they do not fit (ZXV_E_RANGE). */
function syn_upload(s, dst, bytes) {
    if (dst < 0 || dst > SYN_SMP_SOUND_MEM || bytes.length > SYN_SMP_SOUND_MEM - dst)
        return false;
    s.mem.set(bytes, dst);
    return true;
}

/* The beeper's level from now on: 0 or 1 (2: the direct beeper and the
 * timed one both at 1, which on the machine add up). In sndsynth's scale,
 * 0..65536 for 0..2. */
function syn_beeper(s, level) {
    s.beep = level >= 2 ? 65536 : level ? 32768 : 0;
}

/* The next n samples: as floats into left and right from index at, or (raw)
 * as the C's packed int16 pairs (left in bits 0-15). */
function syn_generate(s, n, left, right, at, raw) {
    var xl = s.xl, xr = s.xr, ch1 = s.ch1, ch2 = s.ch2, out = s.out;
    var k = 0;
    while (n) {
        /* The sample channels for the whole run, the AY sample by sample. */
        var run = n < 64 ? n : 64;
        xl.fill(0, 0, run);
        xr.fill(0, 0, run);
        syn_smp_mix(s, run, xl, xr);
        /* In the scale of the mix, by SMP_VOLUME (0-255). */
        var g = (s.smpvol * 13763 / 255) | 0;
        for (var i = 0; i < run; i++, k++) {
            syn_ay_step(s.ay[0], ch1);
            syn_ay_step(s.ay[1], ch2);
            syn_mix_sample(s, ch1, ch2, s.beep, ((xl[i] >> 2) * g) >> 14, ((xr[i] >> 2) * g) >> 14);
            if (raw)
                raw[k] = (out[0] & 0xFFFF) | (out[1] & 0xFFFF) << 16;
            else {
                left[at + k] = out[0] / 32768;
                right[at + k] = out[1] / 32768;
            }
        }
        n -= run;
    }
}

function syn_render(s, n, left, right, at) {
    syn_generate(s, n, left, right, at || 0, null);
}

function syn_render_raw(s, n) {
    var raw = new Uint32Array(n);
    syn_generate(s, n, null, null, 0, raw);
    return raw;
}
