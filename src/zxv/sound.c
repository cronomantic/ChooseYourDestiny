/*
 * Choose Your Destiny - runtime for ZX-V: music and sound effects.
 *
 * Music (TRACK, PLAY, LOOP): the PT3 modules of the engine, played by the
 * SDK's music library (sdk/music) on the first AY, 50 steps a second like
 * the Spectrum. The engine's state (VTR_STAT in VTII10bG.asm) is kept here:
 * a module loaded (bit 1), playing (bit 2) and, from LOOP 0, stop at the end
 * instead of looping (bit 0). TRACK loads and leaves it stopped, PLAY 0/1
 * pauses and resumes where it was, and LOOP can change while it plays: the
 * library checks it at the end of the song like CHECKLP (that's why it is
 * built with MUS_STATE_EXTERN: its state is ours to touch).
 *
 * Effects (SFX): the BeepFx player of the engine, in C. The effect data is
 * the BeepFx file assembled as it is (bank "sfx"); the player is rewritten
 * to give, instead of OUT (254), the changes of the beeper with their time,
 * counted in Z80 T-states at 3.5 MHz as the original loops take, to the
 * timed queue of ZX-V. Like the original it blocks until the effect ends.
 *
 * Only on ZX-V: SAMPLE n, the NNN.wav of the adventure (banks "smp" and
 * "sm0".., 8-bit PCM or ADPCM), uploaded to the sound memory at the start
 * and played on a free sample channel without waiting; AYFX n, the effects
 * of an .afb bank (bank "afb") on the channels of the second AY, by the
 * SDK's library. The music may also be TurboSound (two AY) or a .zxm with
 * its own samples, which go after those of SAMPLE.
 */
#include "cyd.h"
#include "zxv_bank.h"
#include "zxv_music.h"
#include "music_int.h"

/* ------------------------------------------------------------- music -- */

static mus_state_t s_mus = { .sfx_mask = -1 };
mus_state_t *mus_state = &s_mus;        /* the library's state (MUS_STATE_EXTERN) */

static uint8_t *s_mod;
static uint32_t s_mod_max;
static int s_loaded, s_playing, s_noloop;
static volatile int s_sfx_busy;

/* The music up to t, before an event of the beeper at t. With WyzTracker
 * the library still plays the AYFX effects: both go to the same timed queue,
 * each in order, so an effect may sound up to a frame late. */
static void music_until(uint32_t t)
{
    if (wyz_present())
        wyz_update_until(t);
    zxv_music_update_until(t);
}

/* The frame hook: the music's next 35 ms (not while an effect is queuing
 * its own events in order, see sfx()). */
void snd_frame(void)
{
    if (s_sfx_busy)
        return;
    music_until(zxv_time_us() + ZXV_MUSIC_AHEAD_US);
}

void snd_track(int n)
{
    if (!(g_meta->flags & CYD_META_F_TRACKS))
        return;                         /* no music: TRACK does nothing */
    if (wyz_present()) {
        wyz_track(n);
        return;
    }
    char name[8];
    name[0] = 't';
    int i = 1;
    if (n >= 100) name[i++] = (char)('0' + n / 100);
    if (n >= 10) name[i++] = (char)('0' + n / 10 % 10);
    name[i++] = (char)('0' + n % 10);
    name[i] = 0;
    int size = zxv_bank_size(name);
    if (size <= 0)
        sys_error(1);
    if ((uint32_t)size > s_mod_max) {
        /* Stop it before its memory changes; the biggest module, once. */
        zxv_music_stop();
        s_mod_max = g_meta->track_max > (uint32_t)size ? g_meta->track_max : (uint32_t)size;
        s_mod = pool_alloc(s_mod_max);
    }
    zxv_music_stop();
    if (zxv_bank_load(name, s_mod, s_mod_max) != size)
        sys_error(1);
    zxv_music_play(s_mod, (uint32_t)size, s_noloop ? 0 : ZXV_MUSIC_LOOP);
    zxv_music_pause(1);
    s_loaded = 1;
    s_playing = 0;
}

void snd_play(int a)
{
    if (!(g_meta->flags & CYD_META_F_TRACKS))
        return;
    if (wyz_present()) {
        wyz_play(a);
        return;
    }
    if (!s_loaded)
        sys_error(5);
    s_playing = a != 0;
    zxv_music_pause(!s_playing);
}

void snd_loop(int a)
{
    if (!(g_meta->flags & CYD_META_F_TRACKS))
        return;
    if (wyz_present()) {
        wyz_loop(a);
        return;
    }
    if (!s_loaded)
        sys_error(5);
    s_noloop = a == 0;
    s_mus.loop = (uint8_t)!s_noloop;
}

void snd_stop(void)
{
    if (wyz_present())
        wyz_stop();
    else
        zxv_music_stop();
}

/* ----------------------------------------------------------- effects -- */

static uint8_t *s_sfx;                  /* the assembled BeepFx file, from 0 */
static uint32_t s_sfx_len;
static uint32_t s_sfx_data;             /* where sfxData is in it */

/* The noise reads bytes of the Spectrum ROM ($0000-$1FFF) as its random
 * source; this is a stand-in for them. */
static uint8_t noise_byte(uint32_t hl)
{
    uint32_t x = (hl & 0x1FFF) * 2654435761u;
    x ^= x >> 15;
    x *= 2246822519u;
    x ^= x >> 13;
    return (uint8_t)x;
}

static uint64_t s_T;                    /* T-states since the effect began */
static uint32_t s_t0;
static uint32_t s_end;                  /* when the last effect ends */
static int s_level;

static uint32_t t_at(uint64_t T)
{
    return s_t0 + (uint32_t)(T * 2u / 7u);  /* 3.5 MHz */
}

static void out_beeper(int level)
{
    if (level == s_level)
        return;
    s_level = level;
    uint32_t t = t_at(s_T);
    music_until(t);                         /* the music's events first, in order */
    zxv_beeper_event_at(t, level);
}

static uint8_t rd8(uint32_t a)
{
    return a < s_sfx_len ? s_sfx[a] : 0;
}

static uint16_t rd16(uint32_t a)
{
    return (uint16_t)(rd8(a) | rd8(a + 1) << 8);
}

static void tone(uint32_t ix)
{
    uint16_t bc = rd16(ix + 1), iy = rd16(ix + 3);
    uint16_t de = rd16(ix + 5), slide = rd16(ix + 7);
    uint8_t duty = rd8(ix + 9), dduty = rd8(ix + 10);
    uint16_t hl = 0;
    do {
        s_T += 36;                          /* push bc, push iy, pop bc */
        uint16_t n = iy;
        do {
            hl = (uint16_t)(hl + de);
            s_T += 40;                      /* up to the OUT */
            out_beeper((hl >> 8) < duty);
            s_T += 48;                      /* 88 T per pass */
        } while (--n);
        duty = (uint8_t)(duty + dduty);
        de = (uint16_t)(de + slide);
        s_T += 138;
    } while (--bc);
}

static void noise(uint32_t ix)
{
    uint16_t bc = rd16(ix + 1), iy = rd16(ix + 3);
    uint8_t e = rd8(ix + 5), slide = rd8(ix + 6);
    uint8_t d = 1;
    uint16_t hl = 0x0101;
    do {
        s_T += 36;
        uint16_t n = iy;
        do {
            s_T += 21;
            out_beeper((noise_byte(hl) & 16) != 0);
            s_T += 15;
            if (--d == 0) {
                d = e;
                hl = (uint16_t)(hl + 1);       /* inc hl : h &= 31 */
                hl = (uint16_t)((hl & 0x00FF) | (((hl >> 8) & 31) << 8));
                s_T += 52 + 24;             /* the other path: 112 T */
            } else {
                s_T += 52;                  /* 88 T */
            }
        } while (--n);
        e = (uint8_t)(e + slide);
        s_T += 63;
    } while (--bc);
}

static void sample(uint32_t ix)
{
    uint16_t bc = rd16(ix + 1);
    uint32_t hl = rd16(ix + 3);
    uint8_t pitch = rd8(ix + 5);
    int wait = 16 * ((pitch ? pitch : 256) - 1) + 11;
    do {
        uint8_t d = rd8(hl++);
        s_T += 20;
        for (int e = 8; e; e--) {
            s_T += 19 + (uint32_t)wait + 8;
            int bit = (d & 0x80) != 0;
            d = (uint8_t)(d << 1);
            s_T += 25;
            out_beeper(bit);
            s_T += 25;
        }
        s_T += 24;
    } while (--bc);
}

/* SFX n: plays effect n of the BeepFx file and waits for it to end. */
void snd_sfx(int n)
{
    if (!s_sfx)
        return;                             /* no effects: ignored */
    uint32_t ix = rd16(s_sfx_data + 2u * (uint32_t)(n & 0xFF));
    s_sfx_busy = 1;
    s_T = 0;
    s_level = -1;
    /* The queue goes ZXV_MUSIC_AHEAD_US ahead; an effect right after another
     * follows it without a gap, as on the Spectrum. */
    s_t0 = zxv_time_us() + ZXV_MUSIC_AHEAD_US + 1000u;
    if ((int32_t)(s_end - s_t0) > 0 && (int32_t)(s_end - s_t0) < 2000)
        s_t0 = s_end;
    for (int guard = 0; guard < 4096; guard++) {
        uint8_t type = rd8(ix);
        if (type == 1) {
            tone(ix);
            ix += 11;
        } else if (type == 2) {
            noise(ix);
            ix += 7;
        } else if (type == 3) {
            sample(ix);
            ix += 6;
        } else {
            break;
        }
    }
    out_beeper(0);
    s_end = t_at(s_T);
    /* Wait while it sounds, all but the time the queue goes ahead: the
     * program goes on as the effect ends, as on the Spectrum. */
    uint32_t back = s_end - ZXV_MUSIC_AHEAD_US - 1000u;
    while ((int32_t)(zxv_time_us() - back) < 0)
        music_until(zxv_time_us() + ZXV_MUSIC_AHEAD_US);
    s_sfx_busy = 0;
    /* Interrupts were off on the Spectrum: no frames went by. */
    ticks_skip();
}

/* ------------------------------------------------- samples and AYFX -- */

#define SMP_BANK    (16u * 1024u)       /* cydc_zxv.SMP_BANK */

static struct smp { uint32_t addr, len, rate; } *s_smp;
static int s_smp_slots, s_smp_fmt, s_smp_next, s_afx;

static uint32_t rd32le(const uint8_t *p)
{
    return p[0] | p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

/* The samples to the sound memory (from 0) and their slots in its table;
 * the samples of a .zxm, after them. */
static void samples_init(void)
{
    int n = zxv_bank_size("smp");
    if (n < 8)
        return;
    uint8_t *idx = pool_alloc((uint32_t)n);
    if (zxv_bank_load("smp", idx, (uint32_t)n) != n)
        sys_error(1);
    s_smp_fmt = idx[0];
    s_smp_slots = idx[2] | idx[3] << 8;
    uint32_t total = rd32le(idx + 4);
    s_smp = pool_alloc((uint32_t)s_smp_slots * sizeof *s_smp);
    for (int i = 0; i < s_smp_slots; i++) {
        const uint8_t *e = idx + 8 + 12 * i;
        s_smp[i].addr = rd32le(e);
        s_smp[i].len = rd32le(e + 4);
        s_smp[i].rate = rd32le(e + 8);
    }
    uint32_t mark = pool_mark();
    uint8_t *buf = pool_alloc(SMP_BANK);
    char name[8] = "sm";
    uint32_t dst = 0;
    for (int b = 0; dst < total; b++) {
        name[2] = (char)('0' + b);          /* 96 KB: 6 banks at most */
        name[3] = 0;
        int got = zxv_bank_load(name, buf, SMP_BANK);
        if (got <= 0 || zxv_smp_upload(dst, buf, ((uint32_t)got + 3u) & ~3u) != ZXV_OK)
            sys_error(1);
        dst += (uint32_t)got;
    }
    pool_release(mark);
    for (int i = 0; i < s_smp_slots; i++)
        if (s_smp[i].addr != 0xFFFFFFFFu)
            zxv_smp_define(i, s_smp[i].addr, s_smp_fmt, s_smp[i].len, s_smp[i].len);
    zxv_music_samples((total + 3u) & ~3u, s_smp_slots);
}

/* SAMPLE n, vol, pan: on a sample channel the song doesn't use, the one
 * after the last, from the top; without waiting. One that doesn't exist:
 * nothing (like SFX without effects). */
void snd_sample(int n, int vol, int pan)
{
    if (n >= s_smp_slots || s_smp[n].addr == 0xFFFFFFFFu || !s_smp[n].rate)
        return;
    int free = 12 - zxv_music_smp_tracks();
    if (free <= 0)
        return;
    int ch = 11 - s_smp_next++ % free;
    uint32_t step = zxv_smp_step(s_smp[n].rate);
    if (s_smp_fmt == ZXV_SMP_ADPCM && step > 0x20000u)
        step = 0x20000u;
    uint32_t dur = (uint32_t)((uint64_t)s_smp[n].len * 1000000u / s_smp[n].rate) + 1u;
    zxv_music_smp_fx(ch, n, step, vol > 64 ? 64 : vol, pan, dur);
}

/* AYFX n: on a free channel of the second AY (or the one that has sounded
 * longest). Without a bank, nothing. */
void snd_ayfx(int n)
{
    if (s_afx)
        zxv_music_sfx_play(n, ZXV_MUSIC_SFX_AUTO);
}

static void ayfx_init(void)
{
    int n = zxv_bank_size("afb");
    if (n <= 0)
        return;
    uint8_t *b = pool_alloc((uint32_t)n);
    if (zxv_bank_load("afb", b, (uint32_t)n) != n)
        sys_error(1);
    zxv_music_sfx_channels(0x38);           /* channels 3-5: the second AY */
    s_afx = zxv_music_sfx_bank(b, (uint32_t)n) > 0;
}

void snd_init(void)
{
    wyz_init();
    samples_init();
    ayfx_init();
    int n = zxv_bank_size("sfx");
    if (n > 2) {
        uint8_t *b = pool_alloc((uint32_t)n);
        if (zxv_bank_load("sfx", b, (uint32_t)n) == n) {
            s_sfx_data = (uint32_t)(b[0] | b[1] << 8);
            s_sfx = b + 2;
            s_sfx_len = (uint32_t)n - 2;
        }
    }
}
