/*
 * Choose Your Destiny - runtime for ZX-V: the WyzTracker player.
 *
 * Port of wyz_player.asm (ZX PSG proPLAYER 0.47c, WYZ 19.03.2016). The data
 * is the engine's own WyzTracker bank, as cydc_music.create_wyz_player_bank
 * assembles it at $C000 (instruments, compressed songs, the channel buffers
 * and the player's variables): the C works on that image with the same
 * 16-bit addresses, so its tables, the fixed order of its variables (IX + an
 * offset reaches channel B's from channel A's) and even what a long note
 * spills over a 16-byte channel buffer behave as on the Spectrum. Where the
 * Z80 code depends on the carry left by the instruction before, so does this.
 *
 * It runs at 50 steps a second, like the Spectrum's interrupt, and its AY
 * writes go to the timed queue ZXV_MUSIC_AHEAD_US ahead, as the SDK music.
 */
#include "cyd.h"
#include "zxv_bank.h"
#include "zxv_music.h"

#define BASE        0xC000u
#define SIZE        0x4000u

static uint8_t *M;                      /* $C000-$FFFF */
static int s_on;                        /* the game has WyzTracker music */
static uint8_t s_have[256];             /* the songs there are (FIND_WYZ_INDEX) */

/* The addresses of the player's labels (cydc_zxv.WYZ_SYMBOLS, same order). */
enum {
    S_INTERR, S_SONG, S_TEMPO, S_TTEMPO,
    S_PUNTERO_A, S_PUNTERO_B, S_PUNTERO_C,
    S_CANAL_A, S_CANAL_B, S_CANAL_C,
    S_PUNTERO_P_A, S_PUNTERO_P_B, S_PUNTERO_P_C,
    S_PUNTERO_P_A0, S_PUNTERO_P_DECA, S_PUNTERO_DECA,
    S_REG_NOTA_A, S_VOL_INST_A, S_PUNTERO_L_DECA,
    S_PUNTERO_P, S_CANAL_P, S_PUNTERO_P_DECP, S_PUNTERO_DECP, S_PUNTERO_L_DECP,
    S_SFX_L, S_SFX_H, S_SFX_V, S_SFX_MIX, S_PUNTERO_SONIDO,
    S_PSG_REG, S_PSG_REG_SEC, S_ENVOLVENTE, S_ENVOLVENTE_BACK,
    S_TABLA_SONG, S_TABLA_PAUTAS, S_TABLA_SONIDOS, S_DATOS_NOTAS, S_TABLA_DATOS_CANAL_SFX,
    S_BUFFER_CANAL_A, S_BUFFER_CANAL_B, S_BUFFER_CANAL_C, S_BUFFER_CANAL_P, S_BUFFER_UNPACK,
    S_PUNTERO_DECB, S_PUNTERO_DECC, S_PUNTERO_P_DECB, S_PUNTERO_P_DECC,
    S_PUNTERO_L_DECB, S_PUNTERO_L_DECC,
    S_COUNT
};
static uint16_t A_[S_COUNT];

/* ------------------------------------------------------------- memory -- */

static inline uint8_t rb(uint16_t a)
{
    return a >= BASE ? M[a - BASE] : 0;
}

static inline void wb(uint16_t a, uint8_t v)
{
    if (a >= BASE)
        M[a - BASE] = v;
}

static inline uint16_t rw(uint16_t a)
{
    return (uint16_t)(rb(a) | rb((uint16_t)(a + 1)) << 8);
}

static inline void ww(uint16_t a, uint16_t v)
{
    wb(a, (uint8_t)v);
    wb((uint16_t)(a + 1), (uint8_t)(v >> 8));
}

#define INTERR      A_[S_INTERR]
#define PSG(n)      ((uint16_t)(A_[S_PSG_REG] + (n)))
#define SEC(n)      ((uint16_t)(A_[S_PSG_REG_SEC] + (n)))

static inline uint8_t rlca(uint8_t a)
{
    return (uint8_t)(a << 1 | a >> 7);
}

/* EXT_WORD: the word number A (RLCA: x2, with A's bit 7 back in bit 0) of
 * the table at hl. */
static uint16_t ext_word(uint16_t hl, uint8_t a)
{
    return rw((uint16_t)(hl + rlca(a)));
}

/* ------------------------------------------------------------- AY out -- */

static uint32_t s_t;                    /* time of the step being made */
static uint8_t s_sent[14];
static int s_sent_valid;

static void ay(int reg, uint8_t v)
{
    if (reg < 13 && s_sent_valid && s_sent[reg] == v)
        return;
    s_sent[reg] = v;
    zxv_ay_event(s_t, reg, v);
}

/* ROUT: the buffer PSG_REG_SEC to the AY (R13 only when not 0, then 0). */
static void rout_a0(void)
{
    for (int r = 0; r < 13; r++)
        ay(r, rb(SEC(r)));
    s_sent_valid = 1;
    uint8_t a = rb(SEC(13));
    if (!a)
        return;
    ay(13, a);
    wb(SEC(13), 0);
    wb(PSG(13), 0);
}

static void rout(void)
{
    uint8_t a = rb(PSG(13));
    if (a)
        wb(A_[S_ENVOLVENTE_BACK], a);
    rout_a0();
}

/* ------------------------------------------------------------- sounds -- */

static void inicia_sonido(uint8_t a)
{
    ww(A_[S_PUNTERO_SONIDO], ext_word(A_[S_TABLA_SONIDOS], a));
    wb(INTERR, rb(INTERR) | 0x04);
}

static void reproduce_sonido(void)
{
    if (!(rb(INTERR) & 0x04))
        return;
    uint16_t hl = rw(A_[S_PUNTERO_SONIDO]);
    uint8_t a = rb(hl);
    if (a == 0xFF) {
        wb(INTERR, rb(INTERR) & ~0x04);
        a = rb(A_[S_ENVOLVENTE_BACK]);
        if (a)
            wb(SEC(13), a);
        wb(SEC(7), 0xB8);
        return;
    }
    wb(rw(A_[S_SFX_L]), a);
    hl++;
    a = rb(hl);
    wb(rw(A_[S_SFX_H]), (uint8_t)((a >> 4) & 0x0F));
    uint16_t de = rw(A_[S_SFX_V]);
    wb(de, a & 0x0F);
    hl++;
    a = rb(hl);
    uint8_t b = a;
    if (a & 0x80) {                     /* envelope */
        wb(de, 0x12);
        hl++;
        wb(SEC(11), rb(hl));
        hl++;
        wb(SEC(12), rb(hl));
        hl++;
        a = rb(hl);
        if (a != 1)
            wb(SEC(13), a);
    }
    a = b & 0x7F;
    if (a) {
        wb(SEC(6), a);
        a = rb(A_[S_SFX_MIX]);
    } else {
        wb(SEC(6), 0);
        a = 0xB8;
    }
    wb(SEC(7), a);
    hl++;
    ww(A_[S_PUNTERO_SONIDO], hl);
}

/* ------------------------------------------------------------- player -- */

static void player_off(void)
{
    wb(INTERR, 0);
    for (int i = 0; i < 15; i++)
        wb(PSG(i), 0);
    wb(PSG(7), 0xB8);
    for (int i = 0; i < 14; i++)
        wb(SEC(i), rb(PSG(i)));
    rout();
}

static void player_init(void)
{
    ww(A_[S_CANAL_A], A_[S_BUFFER_CANAL_A]);
    ww(A_[S_CANAL_B], A_[S_BUFFER_CANAL_B]);
    ww(A_[S_CANAL_C], A_[S_BUFFER_CANAL_C]);
    ww(A_[S_CANAL_P], A_[S_BUFFER_CANAL_P]);
    player_off();
}

/* GETLEN: A = the note (6 bits), B = its length as a bit (1, 2, 4, 8). */
static uint8_t getlen(uint8_t a, uint8_t *b)
{
    int len = ((a & 0xC0) >> 6) + 1;
    *b = (uint8_t)(1u << (len - 1));
    return a & 0x3F;
}

/* DECODE_CANAL: one note of the channel from the module (hl) to the
 * channel's buffer (de). Returns the module's pointer; *de advances. */
static uint16_t decode_canal(uint16_t hl, uint16_t *pde)
{
    uint16_t de = *pde;
    uint8_t a, b;
    for (;;) {
        a = rb(hl);
        if (a == 0) {                   /* end of the channel */
            wb(de++, 0x80);
            *pde = de;
            return hl;
        }
        a = getlen(a, &b);
        if (a == 0x01) {                /* silence */
            a |= 0x40;
            break;
        }
        if (a == 0x3E) {                /* dot: half the length */
            b = (uint8_t)(b >> 1 | b << 7);
            a = 0;
            break;
        }
        if (a != 0x3F)
            break;
        if (b & 0x01) {                 /* instrument */
            wb(de, 0xC1);
            hl++;
            de++;
            wb(de++, rb(hl++));
            wb(de++, rb(hl++));
            continue;
        }
        if (b & 0x04) {                 /* envelope */
            wb(de, 0xC4);
            de++;
            hl++;
            wb(de++, rb(hl++));
            continue;
        }
        if (b & 0x02) {                 /* effect */
            wb(de, 0xC2);
            hl++;
            de++;
            a = getlen(rb(hl), &b);
        }
        break;
    }
    /* NO_MODIFICA: the note, then zeros for its length (DJNZ: 0 = 256) */
    do {
        wb(de++, a);
        a = 0;
    } while (--b);
    wb(de++, 0x81);
    hl++;
    *pde = de;
    return hl;
}

/* BGICMODBC1: the start of the next channel in the module: past the next
 * 0 that doesn't follow the code of instrument 0 ($3F) one or two before. */
static uint16_t bgicmodbc1(uint16_t hl)
{
    for (;;) {
        uint32_t guard = 0;
        while (rb(hl) != 0 && ++guard < 0x10000)
            hl++;
        hl++;                           /* CPIR leaves it past the 0 */
        if (rb((uint16_t)(hl - 2)) == 0x3F)
            continue;
        if (rb((uint16_t)(hl - 3)) == 0x3F)
            continue;
        return hl;
    }
}

/* The channel blocks: IX = PUNTERO_A/B/C reaches its own variables with
 * the offsets channel A's have (the fixed order of the variables). */
#define OFF(name)   ((uint16_t)(A_[S_##name] - A_[S_PUNTERO_A]))

static void carga_cancion(uint8_t n)
{
    wb(INTERR, rb(INTERR) & ~0x02);
    wb(A_[S_SONG], n);
    /* DECODE_SONG */
    uint16_t src = ext_word(A_[S_TABLA_SONG], n);
    uint16_t de = A_[S_BUFFER_UNPACK];
    if (src >= BASE && de >= BASE)
        zx0_decompress(M + (src - BASE), SIZE - (src - BASE), M + (de - BASE), SIZE - (de - BASE), NULL);
    uint8_t a = rb(de);
    wb(A_[S_TEMPO], a);
    wb(A_[S_TTEMPO], (uint8_t)(a - 1));
    de++;
    a = rb(de);
    if (a & 1)
        wb(INTERR, rb(INTERR) | 0x10);
    a = (uint8_t)((a & 0x06) >> 1);
    uint16_t ix = ext_word(A_[S_TABLA_DATOS_CANAL_SFX], a);
    ww(A_[S_SFX_L], rw(ix));
    ww(A_[S_SFX_H], rw((uint16_t)(ix + 2)));
    ww(A_[S_SFX_V], rw((uint16_t)(ix + 4)));
    wb(A_[S_SFX_MIX], rb((uint16_t)(ix + 6)));
    uint16_t hl = (uint16_t)(de + 3);   /* 2 reserved bytes */
    ix = hl;                            /* the loop offsets of the channels */
    hl = (uint16_t)(hl + 8);
    static const int pdec[4] = { S_PUNTERO_P_DECA, S_PUNTERO_P_DECB, S_PUNTERO_P_DECC, S_PUNTERO_P_DECP };
    static const int ldec[4] = { S_PUNTERO_L_DECA, S_PUNTERO_L_DECB, S_PUNTERO_L_DECC, S_PUNTERO_L_DECP };
    for (int c = 0; c < 4; c++) {
        /* The next channel is searched from this one's loop point (HL after
         * ADD HL,DE), as the Z80 code does. */
        if (c)
            hl = bgicmodbc1(hl);
        ww(A_[pdec[c]], hl);
        hl = (uint16_t)(hl + rw((uint16_t)(ix + 2 * c)));
        ww(A_[ldec[c]], hl);
    }
    /* INIT_DECODER */
    static const int ptr[4] = { S_PUNTERO_A, S_PUNTERO_B, S_PUNTERO_C, S_PUNTERO_P };
    static const int can[4] = { S_CANAL_A, S_CANAL_B, S_CANAL_C, S_CANAL_P };
    static const int dec[4] = { S_PUNTERO_DECA, S_PUNTERO_DECB, S_PUNTERO_DECC, S_PUNTERO_DECP };
    for (int c = 0; c < 4; c++) {
        uint16_t d = rw(A_[can[c]]);
        ww(A_[ptr[c]], d);
        ww(A_[dec[c]], decode_canal(rw(A_[pdec[c]]), &d));
    }
}

static void tabla_notas(uint8_t a, uint16_t iy)
{
    ww(iy, ext_word(A_[S_DATOS_NOTAS], a));
}

/* EVOLVENTES: the note as the envelope's period. The carry the Z80 code
 * rotates in is followed step by step. */
static void evolventes(uint8_t a, uint16_t iy)
{
    uint16_t hl = (uint16_t)(A_[S_DATOS_NOTAS] + rlca(a));
    uint32_t sum = (uint32_t)A_[S_DATOS_NOTAS] + rlca(a);
    int cf = sum > 0xFFFF;              /* ADD HL,DE */
    uint16_t de = rw(hl);
    uint16_t pushed = de;
    uint8_t env = rb(A_[S_ENVOLVENTE]);
    /* RRA */
    int bit0 = env & 1;
    uint8_t acc = (uint8_t)(env >> 1 | cf << 7);
    cf = bit0;
    if (cf)
        ww(iy, de);
    else
        ww(iy, 0);
    de = pushed;
    uint8_t saved_a = acc;
    int saved_cf = cf;                  /* PUSH AF */
    uint8_t b = acc & 3;
    cf = 0;                             /* AND 3 clears the carry */
    uint8_t d = (uint8_t)(de >> 8), e = (uint8_t)de;
    /* RR D : RR E */
    int nc = d & 1;
    d = (uint8_t)(d >> 1 | cf << 7);
    cf = nc;
    nc = e & 1;
    e = (uint8_t)(e >> 1 | cf << 7);
    cf = nc;
    do {                                /* CRTBC0, DJNZ (0 = 256) */
        nc = d & 1;
        d = (uint8_t)(d >> 1 | cf << 7);
        cf = nc;
        nc = e & 1;
        e = (uint8_t)(e >> 1 | cf << 7);
        cf = nc;
    } while (--b);
    wb(PSG(11), e);
    wb(PSG(12), d & 3);
    /* POP AF, RRA */
    acc = (uint8_t)(saved_a >> 1 | saved_cf << 7);
    acc = (uint8_t)((acc & 0x06) + 8);
    wb(PSG(13), acc);
    wb(A_[S_ENVOLVENTE_BACK], acc);
}

static void nota(uint8_t a, uint16_t iy, uint16_t bc)
{
    if (rb(bc) & 0x10)
        evolventes(a, iy);
    else
        tabla_notas(a, iy);
}

/* LOCALIZA_NOTA: the next note of a channel. 0, or -1 if the song ended
 * without LOOP (FIN_CANAL_A: POP AF and PLAYER_OFF, leaving PLAY). */
static int localiza_nota(uint16_t iy, uint16_t ix, uint16_t bc)
{
    for (;;) {
        uint16_t hl = rw(ix);
        uint8_t a = rb(hl);
        if ((a & 0xC0) == 0xC0) {
            if (a & 0x01) {             /* instrument */
                hl++;
                a = rb(hl);
                hl++;
                uint8_t e = rb(hl);
                uint16_t t = A_[S_TEMPO];
                if (e & 0x20)
                    wb(t, (uint8_t)(rb(t) - 1));
                if (e & 0x40)
                    wb(t, (uint8_t)(rb(t) + 1));
                e &= (uint8_t)~0x60;
                wb((uint16_t)(ix + OFF(VOL_INST_A)), e);
                hl++;
                ww(ix, hl);
                uint16_t de = ext_word(A_[S_TABLA_PAUTAS], a);
                ww((uint16_t)(ix + OFF(PUNTERO_P_A0)), de);
                ww((uint16_t)(ix + OFF(PUNTERO_P_A)), de);
                wb(bc, rb(bc) & ~0x10);
                wb(SEC(13), 0);
                wb(PSG(13), 0);
                continue;
            }
            if (a & 0x02) {             /* sound effect */
                hl++;
                a = rb(hl);
                hl++;
                ww(ix, hl);
                inicia_sonido(a);
                return 0;
            }
            if (a & 0x04) {             /* envelope */
                hl++;
                wb(A_[S_ENVOLVENTE], rb(hl));
                hl++;
                ww(ix, hl);
                wb(bc, 0x10);
                continue;
            }
            return 0;
        }
        a = rb(hl);
        hl++;
        if (a & 0x80) {
            if (!(a & 0x01)) {          /* FIN_CANAL: the end of the song */
                if (!(rb(INTERR) & 0x10))
                    return -1;
                ww((uint16_t)(ix + OFF(PUNTERO_DECA)), rw((uint16_t)(ix + OFF(PUNTERO_L_DECA))));
            }
            /* FIN_NOTA: decode the next note into the buffer */
            uint16_t de = rw((uint16_t)(ix + OFF(CANAL_A)));
            ww(ix, de);
            uint16_t dec = rw((uint16_t)(ix + OFF(PUNTERO_DECA)));
            dec = decode_canal(dec, &de);
            ww((uint16_t)(ix + OFF(PUNTERO_DECA)), dec);
            continue;
        }
        ww(ix, hl);
        if (a == 0)
            return 0;
        if (a & 0x40) {                 /* silence */
            if (rb(bc) & 0x10) {
                wb(PSG(11), 0xFF);
                wb(PSG(12), 0xFF);
                wb(PSG(13), 0);
            } else {
                wb(bc, 0);
            }
            wb(iy, 0);
            wb((uint16_t)(iy + 1), 0);
            return 0;
        }
        wb((uint16_t)(ix + OFF(REG_NOTA_A)), a);
        nota(a, iy, bc);
        ww((uint16_t)(ix + OFF(PUNTERO_P_A)), rw((uint16_t)(ix + OFF(PUNTERO_P_A0))));
        return 0;
    }
}

static void localiza_efecto(uint16_t ix)
{
    for (;;) {
        uint16_t hl = rw(ix);
        uint8_t a = rb(hl);
        if (a == 0xC2) {
            hl++;
            a = rb(hl);
            hl++;
            ww(ix, hl);
            inicia_sonido(a);
            return;
        }
        hl++;
        if (a & 0x80) {
            if (!(a & 0x01))
                ww(A_[S_PUNTERO_DECP], rw(A_[S_PUNTERO_L_DECP]));
            uint16_t de = rw(A_[S_CANAL_P]);
            ww(ix, de);
            uint16_t dec = decode_canal(rw(A_[S_PUNTERO_DECP]), &de);
            ww(A_[S_PUNTERO_DECP], dec);
            continue;
        }
        ww(ix, hl);
        return;
    }
}

/* PAUTA: the instrument's pattern on a channel (ix = PUNTERO_P_A/B/C,
 * vol = its volume register, iy = its frequency registers). */
#define POFF(name)  ((uint16_t)(A_[S_##name] - A_[S_PUNTERO_P_A]))

static void pauta(uint16_t iy, uint16_t ix, uint16_t vol)
{
    if (rb(vol) & 0x10)
        return;
    if ((rb(iy) | rb((uint16_t)(iy + 1))) == 0)
        return;
    int cf = 0;                         /* OR B */
    uint16_t hl = rw(ix);
    uint8_t a = rb(hl);
    if (a & 0x80) {                     /* loop of the pattern */
        a = (uint8_t)((a & 0x1F) << 1);
        hl = (uint16_t)(hl - a);
        a = rb(hl);
    }
    if (a & 0x40) {                     /* octave down */
        uint16_t de = rw(iy);
        uint8_t d = (uint8_t)(de >> 8), e = (uint8_t)de;
        int c = d & 1;
        d = (uint8_t)(d >> 1 | (d & 1) << 7);   /* RRC D */
        int c2 = e & 1;
        e = (uint8_t)(e >> 1 | c << 7);         /* RR E */
        cf = c2;
        ww(iy, (uint16_t)(d << 8 | e));
    } else if (a & 0x20) {              /* octave up */
        uint16_t de = rw(iy);
        uint8_t d = (uint8_t)(de >> 8), e = (uint8_t)de;
        int c = e >> 7;
        e = (uint8_t)(e << 1 | e >> 7);         /* RLC E */
        int c2 = d >> 7;
        d = (uint8_t)(d << 1 | c);              /* RL D */
        cf = c2;
        ww(iy, (uint16_t)(d << 8 | e));
    }
    a = rb(hl);
    if (a & 0x10) {                     /* ornament */
        hl++;
        uint8_t e = rb(hl);
        uint8_t n = (uint8_t)(rb((uint16_t)(ix + POFF(REG_NOTA_A))) + e + cf);
        tabla_notas(n, iy);
    } else {                            /* pitch */
        hl++;
        uint8_t pitch = rb(hl);
        uint8_t sum = (uint8_t)(rb(iy) + rb((uint16_t)(iy + 1)));
        if (pitch && sum) {
            uint16_t h = (uint16_t)((pitch & 0x80) ? 0xFF00 | pitch : pitch);
            ww(iy, (uint16_t)(h + rw(iy)));
        }
    }
    hl++;
    ww(ix, hl);
    int v = (int8_t)(uint8_t)(a + rb((uint16_t)(ix + POFF(VOL_INST_A))));
    uint8_t r = (uint8_t)(a + rb((uint16_t)(ix + POFF(VOL_INST_A))));
    if (v < 0)
        r = 1;                          /* the volume doesn't die out */
    wb(vol, r & 0x0F);
}

static void play(void)
{
    if (!(rb(INTERR) & 0x02))
        return;
    uint16_t tt = A_[S_TTEMPO];
    wb(tt, (uint8_t)(rb(tt) + 1));
    if (rb(A_[S_TEMPO]) == rb(tt)) {
        wb(tt, 0);
        if (localiza_nota(PSG(0), A_[S_PUNTERO_A], PSG(8)) < 0
            || localiza_nota(PSG(2), A_[S_PUNTERO_B], PSG(9)) < 0
            || localiza_nota(PSG(4), A_[S_PUNTERO_C], PSG(10)) < 0) {
            player_off();
            return;
        }
        localiza_efecto(A_[S_PUNTERO_P]);
    }
    pauta(PSG(0), A_[S_PUNTERO_P_A], PSG(8));
    pauta(PSG(2), A_[S_PUNTERO_P_B], PSG(9));
    pauta(PSG(4), A_[S_PUNTERO_P_C], PSG(10));
}

/* INICIO: one interrupt of the Spectrum. */
static void inicio(void)
{
    rout();
    for (int i = 0; i < 14; i++)
        wb(SEC(i), rb(PSG(i)));
    reproduce_sonido();
    play();
}

/* -------------------------------------------------------------- calls -- */

static volatile int s_busy;
static uint32_t s_next;

/* The steps due until t (50 a second), their AY writes at their time. */
void wyz_update_until(uint32_t t)
{
    if (!s_on || s_busy)
        return;
    uint32_t now = zxv_time_us();
    if ((int32_t)(s_next - now) < 0)
        s_next = now;
    while ((int32_t)(t - s_next) > 0) {
        s_t = s_next;
        inicio();
        s_next += 20000u;
    }
}

int wyz_present(void)
{
    return s_on;
}

void wyz_stop(void)
{
    if (!s_on)
        return;
    wyz_play(0);                        /* END: WYZ_CALL 2, 0 */
}

void wyz_init(void)
{
    int n = zxv_bank_size("wyz");
    if (n <= 2)
        return;
    uint8_t *b = pool_alloc((uint32_t)n);
    if (zxv_bank_load("wyz", b, (uint32_t)n) != n)
        return;
    int count = b[0] | b[1] << 8;
    if (count != S_COUNT)
        zxv_report_error(ZXV_E_FORMAT, "CYD: WyzTracker bank of another version");
    for (int i = 0; i < S_COUNT; i++)
        A_[i] = (uint16_t)(b[2 + 2 * i] | b[3 + 2 * i] << 8);
    M = pool_alloc(SIZE);
    uint32_t img = (uint32_t)n - 2u - 2u * S_COUNT;
    for (uint32_t i = 0; i < SIZE; i++)
        M[i] = i < img ? b[2 + 2 * S_COUNT + i] : 0;
    uint8_t list[256];
    int k = zxv_bank_load("wyzt", list, sizeof list);
    for (int i = 0; i < k; i++)
        s_have[list[i]] = 1;
    s_on = 1;
    s_next = zxv_time_us() + ZXV_MUSIC_AHEAD_US;
    s_t = s_next;
    player_init();                      /* WYZ_CALL $FF at the start */
}

/* WYZ_CALL 1: TRACK n (FIND_WYZ_INDEX first: error 1 if there's none). */
void wyz_track(int n)
{
    if (!s_have[n & 0xFF])
        sys_error(1);
    s_busy = 1;
    s_t = s_next;
    player_off();
    carga_cancion((uint8_t)n);
    s_busy = 0;
}

/* WYZ_CALL 2: PLAY a (0 stops: PLAYER_OFF). */
void wyz_play(int a)
{
    s_busy = 1;
    s_t = s_next;
    if (a == 0)
        player_off();
    else
        wb(INTERR, rb(INTERR) | 0x02);
    s_busy = 0;
}

/* WYZ_CALL 3: LOOP a */
void wyz_loop(int a)
{
    s_busy = 1;
    s_t = s_next;
    wb(INTERR, a ? (rb(INTERR) | 0x10) : (rb(INTERR) & ~0x10));
    s_busy = 0;
}
