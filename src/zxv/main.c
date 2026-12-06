/*
 * Choose Your Destiny - runtime for ZX-V: start, resources and time.
 *
 * The adventure travels as banks at the end of this same .zxv (spec §9.2):
 *   "cyd"   the meta block (cyd_meta), charset, widths and abbreviations;
 *   "c0".." the bytecode chunks (16 KB at most, addressed from 0);
 *   "arr"   the initial resident array pool;
 *   "data"  the DATA blob;
 *   "iN", "dN"  picture N: header and data (PICTURE loads them).
 * Chunks are loaded on demand into a small cache (all of them at start when
 * they fit), so an adventure can be much longer than the RAM.
 *
 * Memory: one pool in the user RAM for the adventure's data (meta, DATA,
 * arrays) and what the screen mode needs (screen.c), and the rest for the
 * chunk cache. In mode 0 VRAM page 1, never shown, holds the picture store
 * and more chunk slots.
 */
#include "cyd.h"
#include "zxv_bank.h"

#ifdef CYD_HOST
#define main cyd_main     /* host/host.c has the real main */
#endif

uint8_t FLAGS[256];
const cyd_meta *g_meta;
const uint8_t *g_charset;
const uint8_t *g_charw;
const char *g_token[128];

/* -------------------------------------------------------------- pool -- */

static uint8_t s_pool[POOL_SIZE] __attribute__((aligned(4)));
static uint32_t s_pool_used;

void *pool_alloc(uint32_t n)
{
    n = (n + 3u) & ~3u;
    if (s_pool_used + n > sizeof s_pool) {
        zxv_set_frame_hook(0);
        zxv_report_error(ZXV_E_RANGE, "CYD: no memory for the adventure data");
    }
    void *p = &s_pool[s_pool_used];
    s_pool_used += n;
    return p;
}

/* For a buffer only needed for a while at the start (the samples' upload):
 * what pool_alloc gave after the mark goes back with pool_release. */
uint32_t pool_mark(void) { return s_pool_used; }
void pool_release(uint32_t mark) { s_pool_used = mark; }

#define arena_alloc pool_alloc

static void load_bank(const char *name, void *dst, uint32_t max)
{
    int n = zxv_bank_load(name, dst, max);
    if (n < 0) {
        zxv_set_frame_hook(0);
        zxv_report_error(n, "CYD: can't load the adventure");
    }
}

/* ------------------------------------------------------------- time -- */

volatile uint32_t g_vbl_us;
volatile uint32_t g_vbl_count;
uint16_t g_down_counter;
uint16_t g_frames;
uint8_t g_cycle_option;
static uint32_t s_tick_us;

static void frame_hook(void)
{
    g_vbl_us = zxv_time_us();
    g_vbl_count++;
    snd_frame();
}

/* The Spectrum's 50 Hz interrupt (ISR in cyd_tape.asm): the pause counter,
 * FRAMES and the bullet animation, kept from the clock. */
void ticks_update(void)
{
    uint32_t d = zxv_time_us() - s_tick_us;
    if (d < 20000u)
        return;
    uint32_t n = d / 20000u;
    s_tick_us += n * 20000u;
    g_down_counter = (uint16_t)(g_down_counter > n ? g_down_counter - n : 0);
    g_frames = (uint16_t)(g_frames + n);
    g_cycle_option = (uint8_t)((g_frames >> 2) & 7);
}

void ticks_skip(void)
{
    s_tick_us = zxv_time_us();
}

void halt(void)
{
    uint16_t f = g_frames;
    do {
        ticks_update();
        scr_flash_update();
    } while (f == g_frames);
}

void busy_wait_us(uint32_t us)
{
    uint32_t t0 = zxv_time_us();
    while ((uint32_t)(zxv_time_us() - t0) < us)
        ;
}

/* ----------------------------------------------------------- chunks -- */

static uint8_t *s_cache[CACHE_SLOTS];
static int s_slots;
static int16_t s_slot_chunk[CACHE_SLOTS];
static uint32_t s_slot_use[CACHE_SLOTS];
static int16_t s_chunk_slot[MAX_CHUNKS];
static uint32_t s_use_clock;
static int s_pinned = -1;
static uint8_t *s_data;
static uint8_t *s_arr;

static void chunk_name(char *b, int n)
{
    b[0] = 'c';
    int i = 1;
    if (n >= 100) b[i++] = (char)('0' + n / 100);
    if (n >= 10) b[i++] = (char)('0' + n / 10 % 10);
    b[i++] = (char)('0' + n % 10);
    b[i] = 0;
}

static int slot_for(void)
{
    int best = -1;
    for (int s = 0; s < s_slots; s++) {
        if (s_slot_chunk[s] < 0)
            return s;
        if (s_slot_chunk[s] == s_pinned)
            continue;
        if (best < 0 || s_slot_use[s] < s_slot_use[best])
            best = s;
    }
    return best;
}

const uint8_t *chunk_get(int n)
{
    if (n < 0 || n >= g_meta->num_chunks)
        sys_error(1);
    int s = s_chunk_slot[n];
    if (s < 0) {
        s = slot_for();
        if (s_slot_chunk[s] >= 0)
            s_chunk_slot[s_slot_chunk[s]] = -1;
        char name[8];
        chunk_name(name, n);
        load_bank(name, s_cache[s], CHUNK_SIZE);
        s_slot_chunk[s] = (int16_t)n;
        s_chunk_slot[n] = (int16_t)s;
    }
    s_slot_use[s] = ++s_use_clock;
    return s_cache[s];
}

/* The chunk the VM is running: never evicted while it runs. */
void chunk_pin(int n)
{
    s_pinned = n;
}

const uint8_t *data_blob(void)
{
    return s_data;
}

uint8_t *arr_pool(void)
{
    return s_arr;
}

/* ------------------------------------------------------------- start -- */

static void load_meta(void)
{
    int n = zxv_bank_size("cyd");
    if (n < CYD_META_HEAD + CYD_CHARSET_LEN + 256) {
        zxv_report_error(n < 0 ? n : ZXV_E_FORMAT, "CYD: this is the bare runtime, without an adventure");
    }
    uint8_t *m = arena_alloc((uint32_t)n);
    load_bank("cyd", m, (uint32_t)n);
    g_meta = (const cyd_meta *)m;
    if (g_meta->magic != CYD_META_MAGIC || g_meta->version != CYD_META_VERSION)
        zxv_report_error(ZXV_E_FORMAT, "CYD: adventure made by another version of the compiler");
    g_charset = m + CYD_META_HEAD;
    g_charw = g_charset + CYD_CHARSET_LEN;
    /* The abbreviations: [length][characters] each, already expanded. */
    const uint8_t *t = g_charw + 256;
    for (int i = 0; i < g_meta->num_tokens && i < 128; i++) {
        int len = *t++;
        char *s = arena_alloc((uint32_t)len + 1);
        for (int j = 0; j < len; j++)
            s[j] = (char)t[j];
        s[len] = 0;
        g_token[i] = s;
        t += len;
    }
    if (g_meta->data_len) {
        s_data = arena_alloc(g_meta->data_len);
        load_bank("data", s_data, g_meta->data_len);
    }
    if (g_meta->arr_len) {
        s_arr = arena_alloc(g_meta->arr_len);
        load_bank("arr", s_arr, g_meta->arr_len);
    }
}

/* The chunk slots: the free space scr_init left in page 1 (mode 0), then
 * what is left of the pool. At least two: the running chunk and another. */
static void preload_chunks(void)
{
    uint8_t *p1 = scr_vram1_free();
    uint32_t p1_free = scr_vram1_free_size();
    while (s_slots < CACHE_SLOTS && p1_free >= CHUNK_SIZE) {
        s_cache[s_slots++] = p1;
        p1 += CHUNK_SIZE;
        p1_free -= CHUNK_SIZE;
    }
    while (s_slots < CACHE_SLOTS && s_slots < g_meta->num_chunks
           && s_pool_used + CHUNK_SIZE <= sizeof s_pool)
        s_cache[s_slots++] = pool_alloc(CHUNK_SIZE);
    if (s_slots < 2 && s_slots < g_meta->num_chunks) {
        zxv_set_frame_hook(0);
        zxv_report_error(ZXV_E_RANGE, "CYD: no memory for the adventure's code");
    }
    for (int s = 0; s < CACHE_SLOTS; s++)
        s_slot_chunk[s] = -1;
    for (int i = 0; i < MAX_CHUNKS; i++)
        s_chunk_slot[i] = -1;
    for (int i = 0; i < g_meta->num_chunks && i < s_slots; i++)
        chunk_get(i);
}

/* PICTURE: the picture n into the store (IMG_LOAD). A Spectrum picture is
 * the engine's .csc as it is (bank "sN"); a native one (a PNG), its header
 * and its data (banks "iN", "dN"). */
static uint8_t *s_csc;
static uint32_t s_csc_max;

static void bank_name(char *name, char c, int n)
{
    int i = 0;
    name[i++] = c;
    if (n >= 100) name[i++] = (char)('0' + n / 100);
    if (n >= 10) name[i++] = (char)('0' + n / 10 % 10);
    name[i++] = (char)('0' + n % 10);
    name[i] = 0;
}

void img_load(int n)
{
    char name[8];
    bank_name(name, 's', n);
    int size = zxv_bank_size(name);
    if (size > 0) {
        if ((uint32_t)size > s_csc_max) {
            s_csc_max = ((uint32_t)size + 1023u) & ~1023u;
            s_csc = pool_alloc(s_csc_max);
        }
        load_bank(name, s_csc, s_csc_max);
        if (scr_img_csc(s_csc, (uint32_t)size) < 0)
            sys_error(1);
        return;
    }
    bank_name(name, 'i', n);
    uint8_t head[IMG_HEAD];
    if (zxv_bank_load(name, head, sizeof head) != IMG_HEAD)
        sys_error(1);
    uint32_t max;
    uint8_t *dst = scr_img_prepare(head, &max);
    name[0] = 'd';
    load_bank(name, dst, max);
}

void end_program(void)
{
    snd_stop();
    zxv_set_frame_hook(0);
    zxv_exit_to_basic(0);
    for (;;)
        ;
}

void sys_error(int n)
{
    ATTR_P = 0xF2;          /* %11110010: FLASH, BRIGHT, PAPER 6, INK 2 */
    init_win();
    print_str("SYSTEM ERROR No:");
    print_a_byte(n);
    for (;;) {
        ticks_update();
        scr_flash_update();
        /* BREAK (Esc) goes back to the BASIC: on the Spectrum, a reset. */
        if (inkey() == ' ' && !(*(volatile uint8_t *)(uintptr_t)ZXV_I_KEYROWS & 1))
            end_program();
    }
}

int main(void)
{
    g_vbl_us = zxv_time_us();
    zxv_set_frame_hook(frame_hook);
    s_tick_us = zxv_time_us();

    load_meta();
    snd_init();
    scr_init(g_meta->mode);
    preload_chunks();
    natives_init();

    border(0);
    if (g_meta->pause_start != 0xFFFF) {
        g_down_counter = g_meta->pause_start;
        while (!inkey_menu() && g_down_counter)
            ticks_update();
        while (inkey_menu())
            ticks_update();
    }
    paper(0, &ATTR_P);
    ink(7, &ATTR_P);
    init_win();
    vm_run();
}
