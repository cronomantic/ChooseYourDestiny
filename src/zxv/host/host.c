/*
 * Choose Your Destiny - runtime for ZX-V: running it on a PC.
 *
 * The runtime's sources built for the development machine, with this file
 * standing in for the ZX-V ROM: the banks come from the .zxv file, the time
 * is simulated (it advances with every look at the clock, so waits end at
 * once), the keys come from a script and the screen is written out as a
 * PPM. For fast, deterministic tests of the VM; the emulator remains the
 * reference for the machine itself.
 *
 *   cyd_host GAME.zxv OUT.ppm [KEYS]
 *
 * KEYS: a script of tokens separated by spaces, run in order:
 *   wN     wait N milliseconds (of simulated time)
 *   ENTER, SPACE, UP, DOWN, LEFT, RIGHT, or one character: press it for
 *          100 ms and release it for 100 ms
 * Without KEYS the screen is written once the program has had 5 s.
 * The screen is also written when the program ends or a system error
 * stops it. Next to it, OUT.ppm.flags: the 256 variables (FLAGS), and
 * OUT.ppm.border: the colour of the border.
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "zxv_api.h"
#include "zxv_bank.h"
#include "zxv_inflate.h"

uint32_t host_vram[2][96 * 1024 / 4];
volatile uint8_t host_border;
volatile uint32_t host_sysflags;
volatile uint8_t host_keyrows[8] = { 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF };
volatile uint8_t host_mode;
volatile uint16_t host_palette[4][16] = {
    { 0x0000, 0x001B, 0xD800, 0xD81B, 0x06C0, 0x06DB, 0xDEC0, 0xDEDB,
      0x0000, 0x001F, 0xF800, 0xF81F, 0x07E0, 0x07FF, 0xFFE0, 0xFFFF } };

static const char *s_out;
static uint8_t *s_file;
static long s_file_len;
static int s_mode;
static uint64_t s_us;
static uint64_t s_next_vbl;
static void (*s_hook)(void);

/* ------------------------------------------------------------ screen -- */

/* RGB565 to 8 bits per channel with the curve of the spec (4.1). */
static uint8_t ch5(int v) { return (uint8_t)(v <= 27 ? (v * 215 + 13) / 27 : 215 + (v - 27) * 10); }
static uint8_t ch6(int v) { return (uint8_t)(v <= 54 ? (v * 215 + 27) / 54 : 215 + ((v - 54) * 40 + 4) / 9); }

extern uint8_t FLAGS[256];
static FILE *s_beeper;
static FILE *s_ayf;

static void write_flags(void)
{
    char name[1024];
    snprintf(name, sizeof name, "%s.flags", s_out);
    FILE *f = fopen(name, "wb");
    if (f) {
        fwrite(FLAGS, 1, 256, f);
        fclose(f);
    }
    /* And the border's colour (0-15), in OUT.ppm.border. */
    snprintf(name, sizeof name, "%s.border", s_out);
    f = fopen(name, "w");
    if (f) {
        fprintf(f, "%u\n", host_border);
        fclose(f);
    }
}

static void write_screen(void)
{
    write_flags();
    if (s_beeper)
        fclose(s_beeper), s_beeper = NULL;
    if (s_ayf)
        fclose(s_ayf), s_ayf = NULL;
    int w = s_mode ? 512 : 256, h = s_mode ? 384 : 192;
    FILE *f = fopen(s_out, "wb");
    if (!f) {
        perror(s_out);
        return;
    }
    fprintf(f, "P6\n%d %d\n255\n", w, h);
    const uint8_t *v = (const uint8_t *)host_vram[0];
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            uint8_t b = v[y * (w / 2) + x / 2];
            int c = (x & 1) ? b >> 4 : b & 15;
            uint16_t p = host_palette[0][c];
            uint8_t rgb[3] = { ch5(p >> 11), ch6((p >> 5) & 63), ch5(p & 31) };
            fwrite(rgb, 1, 3, f);
        }
    fclose(f);
}

/* ------------------------------------------------------------- keys -- */

/* Each key of the Spectrum matrix: row, bit, and the shift it needs. */
static int key_pos(int c, int *row, int *bit, int *shift)
{
    static const char *rows[8] = { "\001zxcv", "asdfg", "qwert", "12345",
                                   "09876", "poiuy", "\002lkjh", " \003mnb" };
    *shift = 0;
    if (c >= 'A' && c <= 'Z') {
        c += 32;
        *shift = 1;
    }
    for (int r = 0; r < 8; r++)
        for (int b = 0; b < 5; b++)
            if (rows[r][b] == c) {
                *row = r;
                *bit = b;
                return 1;
            }
    return 0;
}

static char **s_keys;
static int s_nkeys, s_ki;
static uint64_t s_key_until;
static int s_key_state;     /* 0 idle, 1 pressed, 2 released */
static int s_script_done;
static uint64_t s_end_at = 5000000;

static void set_key(const char *k, int down)
{
    int row = -1, bit = 0, shift = 0;
    if (!strcmp(k, "ENTER")) { row = 6; bit = 0; }
    else if (!strcmp(k, "SPACE")) { row = 7; bit = 0; }
    else if (!strcmp(k, "LEFT")) { row = 3; bit = 4; shift = 1; }
    else if (!strcmp(k, "DOWN")) { row = 4; bit = 4; shift = 1; }
    else if (!strcmp(k, "UP")) { row = 4; bit = 3; shift = 1; }
    else if (!strcmp(k, "RIGHT")) { row = 4; bit = 2; shift = 1; }
    else if (strlen(k) == 1) key_pos(k[0], &row, &bit, &shift);
    if (row < 0) {
        fprintf(stderr, "host: unknown key %s\n", k);
        exit(2);
    }
    for (int r = 0; r < 8; r++)
        host_keyrows[r] = 0xFF;
    if (down) {
        host_keyrows[row] &= (uint8_t)~(1 << bit);
        if (shift)
            host_keyrows[0] &= (uint8_t)~1;
    }
}

static void run_script(void)
{
    while (!s_script_done && s_us >= s_key_until) {
        if (s_key_state == 1) {
            set_key(s_keys[s_ki - 1], 0);
            s_key_state = 2;
            s_key_until = s_us + 100000;
            continue;
        }
        s_key_state = 0;
        if (s_ki >= s_nkeys) {
            s_script_done = 1;
            s_end_at = s_us + 2000000;
            return;
        }
        const char *k = s_keys[s_ki++];
        if (k[0] == 'w' && k[1] >= '0' && k[1] <= '9') {
            s_key_until = s_us + (uint64_t)atoi(k + 1) * 1000;
        } else {
            set_key(k, 1);
            s_key_state = 1;
            s_key_until = s_us + 100000;
        }
    }
}

/* ------------------------------------------------------------- API -- */

uint32_t zxv_time_us(void)
{
    s_us += 20;
    while (s_us >= s_next_vbl) {
        s_next_vbl += 16667;
        if (s_hook)
            s_hook();
    }
    run_script();
    if (s_script_done && s_us >= s_end_at) {
        write_screen();
        exit(0);
    }
    return (uint32_t)s_us;
}

void zxv_set_frame_hook(void (*fn)(void)) { s_hook = fn; }
void zxv_wait_vblank(void) { uint64_t t = s_next_vbl; while (s_us < t) zxv_time_us(); }
void zxv_set_mode(int mode) { s_mode = mode; host_mode = (uint8_t)mode; }
void zxv_set_page(int page) { (void)page; }
uint32_t zxv_joy_read(int n) { (void)n; return 0; }

void zxv_report_error(int code, const char *msg)
{
    fprintf(stderr, "host: report_error %d: %s\n", code, msg);
    write_screen();
    exit(3);
}

void zxv_exit_to_basic(int code)
{
    fprintf(stderr, "host: END (%d)\n", code);
    write_screen();
    exit(0);
}

/* ------------------------------------------------------------- sound -- */

/* No sound on the PC: the music calls do nothing, and the beeper's changes
 * go to OUT.ppm.beeper, one "time level" per line, to check the effects. */
#include "zxv_music.h"

void zxv_beeper_event_at(uint32_t t_us, int level)
{
    if (!s_beeper) {
        char name[1024];
        snprintf(name, sizeof name, "%s.beeper", s_out);
        s_beeper = fopen(name, "w");
    }
    if (s_beeper)
        fprintf(s_beeper, "%u %d\n", t_us, level != 0);
}

/* The AY writes to OUT.ppm.ay, "time register value" per line. */

void zxv_ay_event(uint32_t t_us, int reg, int val)
{
    if (!s_ayf) {
        char name[1024];
        snprintf(name, sizeof name, "%s.ay", s_out);
        s_ayf = fopen(name, "w");
    }
    if (s_ayf)
        fprintf(s_ayf, "%u %d %d\n", t_us, reg, val);
}

/* What goes to the sample channels and the AYFX effects, to OUT.ppm.snd:
 * "upload dst len crc32", "define slot addr fmt len", "smp ch slot step vol
 * pan dur", "afx n", "samples base slot", one per line. */
static FILE *s_snd;

static void snd_log(const char *fmt, ...)
{
    if (!s_snd) {
        char name[1024];
        snprintf(name, sizeof name, "%s.snd", s_out);
        s_snd = fopen(name, "w");
    }
    if (s_snd) {
        va_list ap;
        va_start(ap, fmt);
        vfprintf(s_snd, fmt, ap);
        va_end(ap);
        fflush(s_snd);
    }
}

int zxv_smp_upload(uint32_t dst, const void *src, uint32_t len)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (uint32_t i = 0; i < len; i++) {
        crc ^= ((const uint8_t *)src)[i];
        for (int k = 0; k < 8; k++)
            crc = crc >> 1 ^ (0xEDB88320u & -(crc & 1));
    }
    snd_log("upload %u %u %08x\n", dst, len, ~crc);
    return 0;
}

int zxv_smp_define(int slot, uint32_t addr, int fmt, uint32_t len, uint32_t loop)
{
    (void)loop;
    snd_log("define %d %u %d %u\n", slot, addr, fmt, len);
    return 0;
}

void zxv_music_samples(uint32_t base, int slot) { snd_log("samples %u %d\n", base, slot); }
int zxv_music_smp_tracks(void) { return 0; }
void zxv_music_smp_fx(int ch, int slot, uint32_t step, int vol, int pan, uint32_t dur_us)
{
    snd_log("smp %d %d %u %d %d %u\n", ch, slot, step, vol, pan, dur_us);
}
void zxv_music_sfx_channels(int mask) { (void)mask; }
int zxv_music_sfx_bank(const void *data, uint32_t size)
{
    (void)data;
    return size ? 1 : 0;
}
int zxv_music_sfx_play(int n, int channel)
{
    (void)channel;
    snd_log("afx %d\n", n);
    return 3;
}

int zxv_music_play(const void *data, uint32_t size, int flags) { (void)data; (void)size; (void)flags; return 1; }
void zxv_music_stop(void) {}
void zxv_music_pause(int on) { (void)on; }
void zxv_music_update(void) {}
void zxv_music_update_until(uint32_t t_us) { (void)t_us; }

/* ------------------------------------------------------------- files -- */

/* The card is the current folder. */
static FILE *s_files[8];

int zxv_file_open(const char *name, uint32_t flags)
{
    for (int i = 0; i < 8; i++)
        if (!s_files[i]) {
            const char *mode = (flags & ZXV_O_WRITE) ? "wb" : "rb";
            s_files[i] = fopen(name, mode);
            return s_files[i] ? i : -1;
        }
    return -8;
}

int zxv_file_read(int f, void *buf, uint32_t n) { return (int)fread(buf, 1, n, s_files[f]); }
int zxv_file_write(int f, const void *buf, uint32_t n) { return (int)fwrite(buf, 1, n, s_files[f]); }

int zxv_file_close(int f)
{
    int r = fclose(s_files[f]);
    s_files[f] = NULL;
    return r ? -11 : 0;
}

/* ------------------------------------------------------------- banks -- */

static uint32_t rd32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static const uint8_t *find_bank(const char *name)
{
    const uint8_t *tail = s_file + s_file_len - 16;
    if (memcmp(tail, "ZXVBANK1", 8))
        return NULL;
    const uint8_t *idx = s_file + rd32(tail + 8);
    uint32_t n = rd32(idx);
    for (uint32_t i = 0; i < n; i++) {
        const uint8_t *e = idx + 16 + 48 * i;
        if (!strncmp((const char *)e, name, 16))
            return e;
    }
    return NULL;
}

int zxv_bank_size(const char *name)
{
    const uint8_t *e = find_bank(name);
    return e ? (int)rd32(e + 28) : ZXV_E_NOENT;
}

int zxv_bank_load(const char *name, void *dst, uint32_t max)
{
    const uint8_t *e = find_bank(name);
    if (!e)
        return ZXV_E_NOENT;
    uint32_t off = rd32(e + 20), stored = rd32(e + 24), size = rd32(e + 28);
    if (size > max)
        return ZXV_E_RANGE;
    if (e[17] == 0) {
        memcpy(dst, s_file + off, size);
        return (int)size;
    }
    int n = zxv_inflate(s_file + off, stored, dst, max);
    return n < 0 ? ZXV_E_FORMAT : n;
}

/* -------------------------------------------------------------- main -- */

int cyd_main(void);

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "use: cyd_host GAME.zxv OUT.ppm [KEYS]\n");
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        perror(argv[1]);
        return 2;
    }
    fseek(f, 0, SEEK_END);
    s_file_len = ftell(f);
    fseek(f, 0, SEEK_SET);
    s_file = malloc((size_t)s_file_len);
    if (fread(s_file, 1, (size_t)s_file_len, f) != (size_t)s_file_len)
        return 2;
    fclose(f);
    s_out = argv[2];
    s_next_vbl = 16667;
    if (argc > 3) {
        static char *toks[1024];
        char *p = strtok(argv[3], " ");
        while (p && s_nkeys < 1024) {
            toks[s_nkeys++] = p;
            p = strtok(NULL, " ");
        }
        s_keys = toks;
    } else {
        s_script_done = 1;
    }
    return cyd_main();
}
