/*
 * Choose Your Destiny - the interpreter for the web: the WyzTracker player.
 *
 * Port of src/zxv/wyz.c, itself a port of wyz_player.asm (ZX PSG proPLAYER
 * 0.47c, WYZ 19.03.2016). The data is the engine's own WyzTracker bank, as
 * cydc_music.create_wyz_player_bank assembles it at $C000 (instruments,
 * compressed songs, the channel buffers and the player's variables): this
 * works on that image with the same 16-bit addresses, so its tables, the
 * fixed order of its variables (IX + an offset reaches channel B's from
 * channel A's) and even what a long note spills over a 16-byte channel
 * buffer behave as on the Spectrum. Where the Z80 code depends on the carry
 * left by the instruction before, so does this. Bytes and addresses wrap as
 * the C's uint8_t and uint16_t: every address goes through wyz_rb/wyz_wb,
 * which keep its low 16 bits, and the image is a Uint8Array.
 *
 * It runs at 50 steps a second, like the Spectrum's interrupt, and its AY
 * writes go to the timed queue ZXV_MUSIC_AHEAD_US ahead (snd_hw_event). The
 * time is a plain number of microseconds (now_us()), so unlike the C's
 * uint32_t it never wraps.
 */

const WYZ_BASE = 0xC000;
const WYZ_SIZE = 0x4000;

let wyz_M = null;                       /* $C000-$FFFF */
let wyz_on = false;                     /* the game has WyzTracker music */
const wyz_have = new Uint8Array(256);   /* the songs there are (FIND_WYZ_INDEX) */

/* The addresses of the player's labels (cydc_zxv.WYZ_SYMBOLS, same order). */
const WYZ_S_INTERR = 0, WYZ_S_SONG = 1, WYZ_S_TEMPO = 2, WYZ_S_TTEMPO = 3;
const WYZ_S_PUNTERO_A = 4, WYZ_S_PUNTERO_B = 5, WYZ_S_PUNTERO_C = 6;
const WYZ_S_CANAL_A = 7, WYZ_S_CANAL_B = 8, WYZ_S_CANAL_C = 9;
const WYZ_S_PUNTERO_P_A = 10, WYZ_S_PUNTERO_P_B = 11, WYZ_S_PUNTERO_P_C = 12;
const WYZ_S_PUNTERO_P_A0 = 13, WYZ_S_PUNTERO_P_DECA = 14, WYZ_S_PUNTERO_DECA = 15;
const WYZ_S_REG_NOTA_A = 16, WYZ_S_VOL_INST_A = 17, WYZ_S_PUNTERO_L_DECA = 18;
const WYZ_S_PUNTERO_P = 19, WYZ_S_CANAL_P = 20, WYZ_S_PUNTERO_P_DECP = 21, WYZ_S_PUNTERO_DECP = 22,
    WYZ_S_PUNTERO_L_DECP = 23;
const WYZ_S_SFX_L = 24, WYZ_S_SFX_H = 25, WYZ_S_SFX_V = 26, WYZ_S_SFX_MIX = 27, WYZ_S_PUNTERO_SONIDO = 28;
const WYZ_S_PSG_REG = 29, WYZ_S_PSG_REG_SEC = 30, WYZ_S_ENVOLVENTE = 31, WYZ_S_ENVOLVENTE_BACK = 32;
const WYZ_S_TABLA_SONG = 33, WYZ_S_TABLA_PAUTAS = 34, WYZ_S_TABLA_SONIDOS = 35, WYZ_S_DATOS_NOTAS = 36,
    WYZ_S_TABLA_DATOS_CANAL_SFX = 37;
const WYZ_S_BUFFER_CANAL_A = 38, WYZ_S_BUFFER_CANAL_B = 39, WYZ_S_BUFFER_CANAL_C = 40,
    WYZ_S_BUFFER_CANAL_P = 41, WYZ_S_BUFFER_UNPACK = 42;
const WYZ_S_PUNTERO_DECB = 43, WYZ_S_PUNTERO_DECC = 44, WYZ_S_PUNTERO_P_DECB = 45, WYZ_S_PUNTERO_P_DECC = 46;
const WYZ_S_PUNTERO_L_DECB = 47, WYZ_S_PUNTERO_L_DECC = 48;
const WYZ_S_COUNT = 49;
const wyz_A = new Uint16Array(WYZ_S_COUNT);

/* ------------------------------------------------------------- memory -- */

function wyz_rb(a) {
    a &= 0xFFFF;
    return a >= WYZ_BASE ? wyz_M[a - WYZ_BASE] : 0;
}

function wyz_wb(a, v) {
    a &= 0xFFFF;
    if (a >= WYZ_BASE)
        wyz_M[a - WYZ_BASE] = v;        /* the Uint8Array keeps the low 8 bits */
}

function wyz_rw(a) {
    return wyz_rb(a) | wyz_rb(a + 1) << 8;
}

function wyz_ww(a, v) {
    wyz_wb(a, v & 0xFF);
    wyz_wb(a + 1, (v >> 8) & 0xFF);
}

function wyz_interr() {
    return wyz_A[WYZ_S_INTERR];
}

function wyz_psg(n) {
    return (wyz_A[WYZ_S_PSG_REG] + n) & 0xFFFF;
}

function wyz_sec(n) {
    return (wyz_A[WYZ_S_PSG_REG_SEC] + n) & 0xFFFF;
}

function wyz_rlca(a) {
    return (a << 1 | a >> 7) & 0xFF;
}

/* EXT_WORD: the word number A (RLCA: x2, with A's bit 7 back in bit 0) of
 * the table at hl. */
function wyz_ext_word(hl, a) {
    return wyz_rw(hl + wyz_rlca(a));
}

/* ------------------------------------------------------------- AY out -- */

let wyz_t = 0;                          /* time of the step being made */
const wyz_sent = new Uint8Array(14);
let wyz_sent_valid = false;

function wyz_ay(reg, v) {
    if (reg < 13 && wyz_sent_valid && wyz_sent[reg] === v)
        return;
    wyz_sent[reg] = v;
    snd_hw_event(wyz_t, reg, v);
}

/* ROUT: the buffer PSG_REG_SEC to the AY (R13 only when not 0, then 0). */
function wyz_rout_a0() {
    for (let r = 0; r < 13; r++)
        wyz_ay(r, wyz_rb(wyz_sec(r)));
    wyz_sent_valid = true;
    const a = wyz_rb(wyz_sec(13));
    if (!a)
        return;
    wyz_ay(13, a);
    wyz_wb(wyz_sec(13), 0);
    wyz_wb(wyz_psg(13), 0);
}

function wyz_rout() {
    const a = wyz_rb(wyz_psg(13));
    if (a)
        wyz_wb(wyz_A[WYZ_S_ENVOLVENTE_BACK], a);
    wyz_rout_a0();
}

/* ------------------------------------------------------------- sounds -- */

function wyz_inicia_sonido(a) {
    wyz_ww(wyz_A[WYZ_S_PUNTERO_SONIDO], wyz_ext_word(wyz_A[WYZ_S_TABLA_SONIDOS], a));
    wyz_wb(wyz_interr(), wyz_rb(wyz_interr()) | 0x04);
}

function wyz_reproduce_sonido() {
    if (!(wyz_rb(wyz_interr()) & 0x04))
        return;
    let hl = wyz_rw(wyz_A[WYZ_S_PUNTERO_SONIDO]);
    let a = wyz_rb(hl);
    if (a === 0xFF) {
        wyz_wb(wyz_interr(), wyz_rb(wyz_interr()) & ~0x04);
        a = wyz_rb(wyz_A[WYZ_S_ENVOLVENTE_BACK]);
        if (a)
            wyz_wb(wyz_sec(13), a);
        wyz_wb(wyz_sec(7), 0xB8);
        return;
    }
    wyz_wb(wyz_rw(wyz_A[WYZ_S_SFX_L]), a);
    hl = (hl + 1) & 0xFFFF;
    a = wyz_rb(hl);
    wyz_wb(wyz_rw(wyz_A[WYZ_S_SFX_H]), (a >> 4) & 0x0F);
    const de = wyz_rw(wyz_A[WYZ_S_SFX_V]);
    wyz_wb(de, a & 0x0F);
    hl = (hl + 1) & 0xFFFF;
    a = wyz_rb(hl);
    const b = a;
    if (a & 0x80) {                     /* envelope */
        wyz_wb(de, 0x12);
        hl = (hl + 1) & 0xFFFF;
        wyz_wb(wyz_sec(11), wyz_rb(hl));
        hl = (hl + 1) & 0xFFFF;
        wyz_wb(wyz_sec(12), wyz_rb(hl));
        hl = (hl + 1) & 0xFFFF;
        a = wyz_rb(hl);
        if (a !== 1)
            wyz_wb(wyz_sec(13), a);
    }
    a = b & 0x7F;
    if (a) {
        wyz_wb(wyz_sec(6), a);
        a = wyz_rb(wyz_A[WYZ_S_SFX_MIX]);
    } else {
        wyz_wb(wyz_sec(6), 0);
        a = 0xB8;
    }
    wyz_wb(wyz_sec(7), a);
    hl = (hl + 1) & 0xFFFF;
    wyz_ww(wyz_A[WYZ_S_PUNTERO_SONIDO], hl);
}

/* ------------------------------------------------------------- player -- */

function wyz_player_off() {
    wyz_wb(wyz_interr(), 0);
    for (let i = 0; i < 15; i++)
        wyz_wb(wyz_psg(i), 0);
    wyz_wb(wyz_psg(7), 0xB8);
    for (let i = 0; i < 14; i++)
        wyz_wb(wyz_sec(i), wyz_rb(wyz_psg(i)));
    wyz_rout();
}

function wyz_player_init() {
    wyz_ww(wyz_A[WYZ_S_CANAL_A], wyz_A[WYZ_S_BUFFER_CANAL_A]);
    wyz_ww(wyz_A[WYZ_S_CANAL_B], wyz_A[WYZ_S_BUFFER_CANAL_B]);
    wyz_ww(wyz_A[WYZ_S_CANAL_C], wyz_A[WYZ_S_BUFFER_CANAL_C]);
    wyz_ww(wyz_A[WYZ_S_CANAL_P], wyz_A[WYZ_S_BUFFER_CANAL_P]);
    wyz_player_off();
}

/* GETLEN: [the note (6 bits), its length as a bit (1, 2, 4, 8)]. */
function wyz_getlen(a) {
    const len = ((a & 0xC0) >> 6) + 1;
    return [a & 0x3F, 1 << (len - 1)];
}

/* DECODE_CANAL: one note of the channel from the module (hl) to the
 * channel's buffer (de). Returns [the module's pointer, de advanced]. */
function wyz_decode_canal(hl, de) {
    let a, b;
    for (;;) {
        a = wyz_rb(hl);
        if (a === 0) {                  /* end of the channel */
            wyz_wb(de, 0x80);
            de = (de + 1) & 0xFFFF;
            return [hl & 0xFFFF, de];
        }
        [a, b] = wyz_getlen(a);
        if (a === 0x01) {               /* silence */
            a |= 0x40;
            break;
        }
        if (a === 0x3E) {               /* dot: half the length */
            b = (b >> 1 | b << 7) & 0xFF;
            a = 0;
            break;
        }
        if (a !== 0x3F)
            break;
        if (b & 0x01) {                 /* instrument */
            wyz_wb(de, 0xC1);
            hl++;
            de++;
            wyz_wb(de++, wyz_rb(hl++));
            wyz_wb(de++, wyz_rb(hl++));
            continue;
        }
        if (b & 0x04) {                 /* envelope */
            wyz_wb(de, 0xC4);
            de++;
            hl++;
            wyz_wb(de++, wyz_rb(hl++));
            continue;
        }
        if (b & 0x02) {                 /* effect */
            wyz_wb(de, 0xC2);
            hl++;
            de++;
            [a, b] = wyz_getlen(wyz_rb(hl));
        }
        break;
    }
    /* NO_MODIFICA: the note, then zeros for its length (DJNZ: 0 = 256) */
    do {
        wyz_wb(de++, a);
        a = 0;
        b = (b - 1) & 0xFF;
    } while (b);
    wyz_wb(de++, 0x81);
    hl++;
    return [hl & 0xFFFF, de & 0xFFFF];
}

/* BGICMODBC1: the start of the next channel in the module: past the next
 * 0 that doesn't follow the code of instrument 0 ($3F) one or two before. */
function wyz_bgicmodbc1(hl) {
    for (;;) {
        let guard = 0;
        while (wyz_rb(hl) !== 0 && ++guard < 0x10000)
            hl = (hl + 1) & 0xFFFF;
        hl = (hl + 1) & 0xFFFF;         /* CPIR leaves it past the 0 */
        if (wyz_rb(hl - 2) === 0x3F)
            continue;
        if (wyz_rb(hl - 3) === 0x3F)
            continue;
        return hl;
    }
}

/* The channel blocks: IX = PUNTERO_A/B/C reaches its own variables with
 * the offsets channel A's have (the fixed order of the variables). */
function wyz_off(s) {
    return (wyz_A[s] - wyz_A[WYZ_S_PUNTERO_A]) & 0xFFFF;
}

const WYZ_PDEC = [WYZ_S_PUNTERO_P_DECA, WYZ_S_PUNTERO_P_DECB, WYZ_S_PUNTERO_P_DECC, WYZ_S_PUNTERO_P_DECP];
const WYZ_LDEC = [WYZ_S_PUNTERO_L_DECA, WYZ_S_PUNTERO_L_DECB, WYZ_S_PUNTERO_L_DECC, WYZ_S_PUNTERO_L_DECP];
const WYZ_PTR = [WYZ_S_PUNTERO_A, WYZ_S_PUNTERO_B, WYZ_S_PUNTERO_C, WYZ_S_PUNTERO_P];
const WYZ_CAN = [WYZ_S_CANAL_A, WYZ_S_CANAL_B, WYZ_S_CANAL_C, WYZ_S_CANAL_P];
const WYZ_DEC = [WYZ_S_PUNTERO_DECA, WYZ_S_PUNTERO_DECB, WYZ_S_PUNTERO_DECC, WYZ_S_PUNTERO_DECP];

function wyz_carga_cancion(n) {
    wyz_wb(wyz_interr(), wyz_rb(wyz_interr()) & ~0x02);
    wyz_wb(wyz_A[WYZ_S_SONG], n);
    /* DECODE_SONG */
    const src = wyz_ext_word(wyz_A[WYZ_S_TABLA_SONG], n);
    let de = wyz_A[WYZ_S_BUFFER_UNPACK];
    if (src >= WYZ_BASE && de >= WYZ_BASE)
        zx0_decompress(wyz_M.subarray(src - WYZ_BASE), wyz_M.subarray(de - WYZ_BASE),
                       WYZ_SIZE - (de - WYZ_BASE));
    let a = wyz_rb(de);
    wyz_wb(wyz_A[WYZ_S_TEMPO], a);
    wyz_wb(wyz_A[WYZ_S_TTEMPO], a - 1);
    de = (de + 1) & 0xFFFF;
    a = wyz_rb(de);
    if (a & 1)
        wyz_wb(wyz_interr(), wyz_rb(wyz_interr()) | 0x10);
    a = (a & 0x06) >> 1;
    let ix = wyz_ext_word(wyz_A[WYZ_S_TABLA_DATOS_CANAL_SFX], a);
    wyz_ww(wyz_A[WYZ_S_SFX_L], wyz_rw(ix));
    wyz_ww(wyz_A[WYZ_S_SFX_H], wyz_rw(ix + 2));
    wyz_ww(wyz_A[WYZ_S_SFX_V], wyz_rw(ix + 4));
    wyz_wb(wyz_A[WYZ_S_SFX_MIX], wyz_rb(ix + 6));
    let hl = (de + 3) & 0xFFFF;         /* 2 reserved bytes */
    ix = hl;                            /* the loop offsets of the channels */
    hl = (hl + 8) & 0xFFFF;
    for (let c = 0; c < 4; c++) {
        /* The next channel is searched from this one's loop point (HL after
         * ADD HL,DE), as the Z80 code does. */
        if (c)
            hl = wyz_bgicmodbc1(hl);
        wyz_ww(wyz_A[WYZ_PDEC[c]], hl);
        hl = (hl + wyz_rw(ix + 2 * c)) & 0xFFFF;
        wyz_ww(wyz_A[WYZ_LDEC[c]], hl);
    }
    /* INIT_DECODER */
    for (let c = 0; c < 4; c++) {
        const d = wyz_rw(wyz_A[WYZ_CAN[c]]);
        wyz_ww(wyz_A[WYZ_PTR[c]], d);
        wyz_ww(wyz_A[WYZ_DEC[c]], wyz_decode_canal(wyz_rw(wyz_A[WYZ_PDEC[c]]), d)[0]);
    }
}

function wyz_tabla_notas(a, iy) {
    wyz_ww(iy, wyz_ext_word(wyz_A[WYZ_S_DATOS_NOTAS], a));
}

/* EVOLVENTES: the note as the envelope's period. The carry the Z80 code
 * rotates in is followed step by step. */
function wyz_evolventes(a, iy) {
    const sum = wyz_A[WYZ_S_DATOS_NOTAS] + wyz_rlca(a);
    const hl = sum & 0xFFFF;
    let cf = sum > 0xFFFF ? 1 : 0;      /* ADD HL,DE */
    let de = wyz_rw(hl);
    const pushed = de;
    const env = wyz_rb(wyz_A[WYZ_S_ENVOLVENTE]);
    /* RRA */
    const bit0 = env & 1;
    let acc = (env >> 1 | cf << 7) & 0xFF;
    cf = bit0;
    if (cf)
        wyz_ww(iy, de);
    else
        wyz_ww(iy, 0);
    de = pushed;
    const saved_a = acc;
    const saved_cf = cf;                /* PUSH AF */
    let b = acc & 3;
    cf = 0;                             /* AND 3 clears the carry */
    let d = de >> 8, e = de & 0xFF;
    /* RR D : RR E */
    let nc = d & 1;
    d = (d >> 1 | cf << 7) & 0xFF;
    cf = nc;
    nc = e & 1;
    e = (e >> 1 | cf << 7) & 0xFF;
    cf = nc;
    do {                                /* CRTBC0, DJNZ (0 = 256) */
        nc = d & 1;
        d = (d >> 1 | cf << 7) & 0xFF;
        cf = nc;
        nc = e & 1;
        e = (e >> 1 | cf << 7) & 0xFF;
        cf = nc;
        b = (b - 1) & 0xFF;
    } while (b);
    wyz_wb(wyz_psg(11), e);
    wyz_wb(wyz_psg(12), d & 3);
    /* POP AF, RRA */
    acc = (saved_a >> 1 | saved_cf << 7) & 0xFF;
    acc = ((acc & 0x06) + 8) & 0xFF;
    wyz_wb(wyz_psg(13), acc);
    wyz_wb(wyz_A[WYZ_S_ENVOLVENTE_BACK], acc);
}

function wyz_nota(a, iy, bc) {
    if (wyz_rb(bc) & 0x10)
        wyz_evolventes(a, iy);
    else
        wyz_tabla_notas(a, iy);
}

/* LOCALIZA_NOTA: the next note of a channel. 0, or -1 if the song ended
 * without LOOP (FIN_CANAL_A: POP AF and PLAYER_OFF, leaving PLAY). */
function wyz_localiza_nota(iy, ix, bc) {
    for (;;) {
        let hl = wyz_rw(ix);
        let a = wyz_rb(hl);
        if ((a & 0xC0) === 0xC0) {
            if (a & 0x01) {             /* instrument */
                hl = (hl + 1) & 0xFFFF;
                a = wyz_rb(hl);
                hl = (hl + 1) & 0xFFFF;
                let e = wyz_rb(hl);
                const t = wyz_A[WYZ_S_TEMPO];
                if (e & 0x20)
                    wyz_wb(t, wyz_rb(t) - 1);
                if (e & 0x40)
                    wyz_wb(t, wyz_rb(t) + 1);
                e &= ~0x60;
                wyz_wb(ix + wyz_off(WYZ_S_VOL_INST_A), e);
                hl = (hl + 1) & 0xFFFF;
                wyz_ww(ix, hl);
                const de = wyz_ext_word(wyz_A[WYZ_S_TABLA_PAUTAS], a);
                wyz_ww(ix + wyz_off(WYZ_S_PUNTERO_P_A0), de);
                wyz_ww(ix + wyz_off(WYZ_S_PUNTERO_P_A), de);
                wyz_wb(bc, wyz_rb(bc) & ~0x10);
                wyz_wb(wyz_sec(13), 0);
                wyz_wb(wyz_psg(13), 0);
                continue;
            }
            if (a & 0x02) {             /* sound effect */
                hl = (hl + 1) & 0xFFFF;
                a = wyz_rb(hl);
                hl = (hl + 1) & 0xFFFF;
                wyz_ww(ix, hl);
                wyz_inicia_sonido(a);
                return 0;
            }
            if (a & 0x04) {             /* envelope */
                hl = (hl + 1) & 0xFFFF;
                wyz_wb(wyz_A[WYZ_S_ENVOLVENTE], wyz_rb(hl));
                hl = (hl + 1) & 0xFFFF;
                wyz_ww(ix, hl);
                wyz_wb(bc, 0x10);
                continue;
            }
            return 0;
        }
        a = wyz_rb(hl);
        hl = (hl + 1) & 0xFFFF;
        if (a & 0x80) {
            if (!(a & 0x01)) {          /* FIN_CANAL: the end of the song */
                if (!(wyz_rb(wyz_interr()) & 0x10))
                    return -1;
                wyz_ww(ix + wyz_off(WYZ_S_PUNTERO_DECA), wyz_rw(ix + wyz_off(WYZ_S_PUNTERO_L_DECA)));
            }
            /* FIN_NOTA: decode the next note into the buffer */
            const de = wyz_rw(ix + wyz_off(WYZ_S_CANAL_A));
            wyz_ww(ix, de);
            const dec = wyz_rw(ix + wyz_off(WYZ_S_PUNTERO_DECA));
            wyz_ww(ix + wyz_off(WYZ_S_PUNTERO_DECA), wyz_decode_canal(dec, de)[0]);
            continue;
        }
        wyz_ww(ix, hl);
        if (a === 0)
            return 0;
        if (a & 0x40) {                 /* silence */
            if (wyz_rb(bc) & 0x10) {
                wyz_wb(wyz_psg(11), 0xFF);
                wyz_wb(wyz_psg(12), 0xFF);
                wyz_wb(wyz_psg(13), 0);
            } else {
                wyz_wb(bc, 0);
            }
            wyz_wb(iy, 0);
            wyz_wb(iy + 1, 0);
            return 0;
        }
        wyz_wb(ix + wyz_off(WYZ_S_REG_NOTA_A), a);
        wyz_nota(a, iy, bc);
        wyz_ww(ix + wyz_off(WYZ_S_PUNTERO_P_A), wyz_rw(ix + wyz_off(WYZ_S_PUNTERO_P_A0)));
        return 0;
    }
}

function wyz_localiza_efecto(ix) {
    for (;;) {
        let hl = wyz_rw(ix);
        let a = wyz_rb(hl);
        if (a === 0xC2) {
            hl = (hl + 1) & 0xFFFF;
            a = wyz_rb(hl);
            hl = (hl + 1) & 0xFFFF;
            wyz_ww(ix, hl);
            wyz_inicia_sonido(a);
            return;
        }
        hl = (hl + 1) & 0xFFFF;
        if (a & 0x80) {
            if (!(a & 0x01))
                wyz_ww(wyz_A[WYZ_S_PUNTERO_DECP], wyz_rw(wyz_A[WYZ_S_PUNTERO_L_DECP]));
            const de = wyz_rw(wyz_A[WYZ_S_CANAL_P]);
            wyz_ww(ix, de);
            wyz_ww(wyz_A[WYZ_S_PUNTERO_DECP], wyz_decode_canal(wyz_rw(wyz_A[WYZ_S_PUNTERO_DECP]), de)[0]);
            continue;
        }
        wyz_ww(ix, hl);
        return;
    }
}

/* PAUTA: the instrument's pattern on a channel (ix = PUNTERO_P_A/B/C,
 * vol = its volume register, iy = its frequency registers). */
function wyz_poff(s) {
    return (wyz_A[s] - wyz_A[WYZ_S_PUNTERO_P_A]) & 0xFFFF;
}

function wyz_pauta(iy, ix, vol) {
    if (wyz_rb(vol) & 0x10)
        return;
    if ((wyz_rb(iy) | wyz_rb(iy + 1)) === 0)
        return;
    let cf = 0;                         /* OR B */
    let hl = wyz_rw(ix);
    let a = wyz_rb(hl);
    if (a & 0x80) {                     /* loop of the pattern */
        a = ((a & 0x1F) << 1) & 0xFF;
        hl = (hl - a) & 0xFFFF;
        a = wyz_rb(hl);
    }
    if (a & 0x40) {                     /* octave down */
        const de = wyz_rw(iy);
        let d = de >> 8, e = de & 0xFF;
        const c = d & 1;
        d = (d >> 1 | (d & 1) << 7) & 0xFF;     /* RRC D */
        const c2 = e & 1;
        e = (e >> 1 | c << 7) & 0xFF;           /* RR E */
        cf = c2;
        wyz_ww(iy, d << 8 | e);
    } else if (a & 0x20) {              /* octave up */
        const de = wyz_rw(iy);
        let d = de >> 8, e = de & 0xFF;
        const c = e >> 7;
        e = (e << 1 | e >> 7) & 0xFF;           /* RLC E */
        const c2 = d >> 7;
        d = (d << 1 | c) & 0xFF;                /* RL D */
        cf = c2;
        wyz_ww(iy, d << 8 | e);
    }
    a = wyz_rb(hl);
    if (a & 0x10) {                     /* ornament */
        hl = (hl + 1) & 0xFFFF;
        const e = wyz_rb(hl);
        const n = (wyz_rb(ix + wyz_poff(WYZ_S_REG_NOTA_A)) + e + cf) & 0xFF;
        wyz_tabla_notas(n, iy);
    } else {                            /* pitch */
        hl = (hl + 1) & 0xFFFF;
        const pitch = wyz_rb(hl);
        const sum = (wyz_rb(iy) + wyz_rb(iy + 1)) & 0xFF;
        if (pitch && sum) {
            const h = (pitch & 0x80) ? 0xFF00 | pitch : pitch;
            wyz_ww(iy, (h + wyz_rw(iy)) & 0xFFFF);
        }
    }
    hl = (hl + 1) & 0xFFFF;
    wyz_ww(ix, hl);
    let r = (a + wyz_rb(ix + wyz_poff(WYZ_S_VOL_INST_A))) & 0xFF;
    if (r & 0x80)
        r = 1;                          /* negative: the volume doesn't die out */
    wyz_wb(vol, r & 0x0F);
}

function wyz_play_step() {
    if (!(wyz_rb(wyz_interr()) & 0x02))
        return;
    const tt = wyz_A[WYZ_S_TTEMPO];
    wyz_wb(tt, wyz_rb(tt) + 1);
    if (wyz_rb(wyz_A[WYZ_S_TEMPO]) === wyz_rb(tt)) {
        wyz_wb(tt, 0);
        if (wyz_localiza_nota(wyz_psg(0), wyz_A[WYZ_S_PUNTERO_A], wyz_psg(8)) < 0
            || wyz_localiza_nota(wyz_psg(2), wyz_A[WYZ_S_PUNTERO_B], wyz_psg(9)) < 0
            || wyz_localiza_nota(wyz_psg(4), wyz_A[WYZ_S_PUNTERO_C], wyz_psg(10)) < 0) {
            wyz_player_off();
            return;
        }
        wyz_localiza_efecto(wyz_A[WYZ_S_PUNTERO_P]);
    }
    wyz_pauta(wyz_psg(0), wyz_A[WYZ_S_PUNTERO_P_A], wyz_psg(8));
    wyz_pauta(wyz_psg(2), wyz_A[WYZ_S_PUNTERO_P_B], wyz_psg(9));
    wyz_pauta(wyz_psg(4), wyz_A[WYZ_S_PUNTERO_P_C], wyz_psg(10));
}

/* INICIO: one interrupt of the Spectrum. */
function wyz_inicio() {
    wyz_rout();
    for (let i = 0; i < 14; i++)
        wyz_wb(wyz_sec(i), wyz_rb(wyz_psg(i)));
    wyz_reproduce_sonido();
    wyz_play_step();
}

/* -------------------------------------------------------------- calls -- */

let wyz_busy = false;
let wyz_next = 0;

/* The steps due until t (50 a second), their AY writes at their time. */
function wyz_update_until(t) {
    if (!wyz_on || wyz_busy)
        return;
    const now = now_us();
    if (wyz_next - now < 0)
        wyz_next = now;
    while (t - wyz_next > 0) {
        wyz_t = wyz_next;
        wyz_inicio();
        wyz_next += 20000;
    }
}

function wyz_present() {
    return wyz_on;
}

function wyz_stop() {
    if (!wyz_on)
        return;
    wyz_play(0);                        /* END: WYZ_CALL 2, 0 */
}

function wyz_init() {
    const b = bank("wyz");
    if (!b || b.length <= 2)
        return;
    const count = b[0] | b[1] << 8;
    if (count !== WYZ_S_COUNT)
        fatal("WyzTracker bank of another version");
    for (let i = 0; i < WYZ_S_COUNT; i++)
        wyz_A[i] = b[2 + 2 * i] | b[3 + 2 * i] << 8;
    wyz_M = new Uint8Array(WYZ_SIZE);
    const at = 2 + 2 * WYZ_S_COUNT;
    wyz_M.set(b.subarray(at, Math.min(b.length, at + WYZ_SIZE)));
    /* zxv_bank_load gives nothing for a list longer than its buffer. */
    const list = bank("wyzt");
    if (list && list.length <= 256)
        for (let i = 0; i < list.length; i++)
            wyz_have[list[i]] = 1;
    wyz_on = true;
    wyz_next = now_us() + ZXV_MUSIC_AHEAD_US;
    wyz_t = wyz_next;
    wyz_player_init();                  /* WYZ_CALL $FF at the start */
}

/* WYZ_CALL 1: TRACK n (FIND_WYZ_INDEX first: error 1 if there's none). */
function wyz_track(n) {
    if (!wyz_have[n & 0xFF])
        sys_error(1);
    wyz_busy = true;
    wyz_t = wyz_next;
    wyz_player_off();
    wyz_carga_cancion(n & 0xFF);
    wyz_busy = false;
}

/* WYZ_CALL 2: PLAY a (0 stops: PLAYER_OFF). */
function wyz_play(a) {
    wyz_busy = true;
    wyz_t = wyz_next;
    if (a === 0)
        wyz_player_off();
    else
        wyz_wb(wyz_interr(), wyz_rb(wyz_interr()) | 0x02);
    wyz_busy = false;
}

/* WYZ_CALL 3: LOOP a */
function wyz_loop(a) {
    wyz_busy = true;
    wyz_t = wyz_next;
    wyz_wb(wyz_interr(), a ? (wyz_rb(wyz_interr()) | 0x10) : (wyz_rb(wyz_interr()) & ~0x10));
    wyz_busy = false;
}
