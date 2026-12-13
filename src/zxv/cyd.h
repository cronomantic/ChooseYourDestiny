/*
 * Choose Your Destiny - runtime for ZX-V
 *
 * Copyright (c) 2026 Sergio Chico (Cronomantic)
 * Same license as the rest of CYD (see LICENSE).
 *
 * The CYD virtual machine rewritten in C for the ZX-V (RISC-V) machine. It
 * runs the same bytecode the compiler makes for the Spectrum targets, with
 * the semantics of the Z80 interpreter (the .asm files in src/cydc/cydc/cyd), which is
 * the reference: when in doubt, do what the Z80 code does.
 */
#ifndef CYD_H
#define CYD_H

#include <stdint.h>
#include <stddef.h>
#include "zxv_api.h"

/* ---------------------------------------------------------------- pack -- */

/* The "cyd" bank: what the compiler packs besides the bytecode chunks. */
#define CYD_META_MAGIC      0x31445943u     /* "CYD1" */
#define CYD_META_VERSION    1
#define CYD_META_F_LOADSCR  0x01        /* the .zxv carries a loading screen */
#define CYD_META_F_TRACKS   0x02        /* there is music (banks "tN") */

typedef struct {
    uint32_t magic;
    uint16_t version;
    uint8_t  mode;              /* screen mode: 0 (256x192) or 1 (512x384) */
    uint8_t  flags;
    uint16_t num_chunks;
    uint16_t num_tokens;
    uint32_t data_len;          /* DATA blob (bank "data") */
    uint32_t arr_len;           /* resident array pool (bank "arr") */
    uint8_t  game_id[16];
    uint16_t pause_start;       /* 0xFFFF: none; else 50ths of a second */
    uint16_t tokens_len;        /* bytes of the token table */
    uint32_t track_max;         /* the biggest music module */
    uint8_t  reserved[20];
    /* then: 256 * 8 charset, 256 widths, tokens_len bytes of tokens */
} cyd_meta;

#define CYD_META_HEAD       64
#define CYD_CHARSET_LEN     (256 * 8)

/* ------------------------------------------------------------- limits -- */

#define CHUNK_SIZE          (16 * 1024)
#define MAX_CHUNKS          255
#define CACHE_SLOTS         8
#define POOL_SIZE           (120 * 1024)
#define IMG_HEAD            40      /* picture header (cydc_zxv.py) */
#define NATIVE_BANK         0xFD    /* OP_EXTERN to a routine of natives.c */
#define IMG_SPECTRUM        0       /* 1 bpp + attributes, like a .scr */
#define IMG_NATIVE          1       /* 4 bpp, every pixel its colour */
#define IMG_F_PALETTE       0x01
#define ARR_RESIDENT_BANK   0xFE
#define VM_STACK_SIZE       1024
#define MAXIMUM_OPTIONS     32
#define MAXWINDOWS          8

/* ------------------------------------------------------------ globals -- */

extern uint8_t FLAGS[256];
extern const cyd_meta *g_meta;
extern const uint8_t *g_charset;    /* 256 * 8 */
extern const uint8_t *g_charw;      /* 256 */
extern const char *g_token[128];    /* expanded, NUL terminated */

/* main.c */
const uint8_t *chunk_get(int n);    /* NULL never: errors out */
void chunk_pin(int n);              /* the running chunk: never evicted */
const uint8_t *data_blob(void);
uint8_t *arr_pool(void);
void sys_error(int n) __attribute__((noreturn));
void *pool_alloc(uint32_t n);
uint32_t pool_mark(void);
void pool_release(uint32_t mark);
void img_load(int n);
void end_program(void) __attribute__((noreturn));

/* timing (main.c): the Spectrum's 50 Hz interrupt, kept from the clock */
extern volatile uint32_t g_vbl_us;
extern volatile uint32_t g_vbl_count;
void ticks_update(void);            /* catch up with the 50 Hz ticks */
void halt(void);                    /* wait for the next 50 Hz tick */
extern uint16_t g_down_counter;     /* DOWN_COUNTER */
extern uint16_t g_frames;           /* FRAMES ($5C78) */
extern uint8_t  g_cycle_option;     /* CYCLE_OPTION */
void busy_wait_us(uint32_t us);
void ticks_skip(void);              /* forget the ticks gone by (SFX: no IRQ) */

/* screen.c */
extern int SCR_W, SCR_H, SCR_COLS, SCR_ROWS;
void scr_init(int mode);
void vram_guard(void);
void scr_border(int c);
/* An attribute: the Spectrum's byte (ink, paper, bright, flash) and, on
 * ZX-V, ink or paper 8-15 of their own (INK/PAPER 8-15): colour per pixel. */
typedef uint16_t attr_t;
#define ATTR_INK_HI     0x100
#define ATTR_PAPER_HI   0x200

void scr_put_byte(int cx, int py, uint8_t bits, uint8_t keep, attr_t attr);
void scr_put_8x8(int cx, int cy, const uint8_t *glyph, attr_t attr);
void scr_set_attr(int cx, int cy, attr_t attr);
uint8_t scr_get_attr(int cx, int cy);   /* the Spectrum's byte */
void scr_clear_rect(int cx, int cy, int w, int h, attr_t attr);
void scr_scroll_up(int cx, int cy, int w, int h);
void scr_fill_attr(int cx, int cy, int w, int h, uint8_t attr);
void scr_put_attr(int cx, int cy, uint8_t attr, uint8_t mask);
void scr_fade_step(int cx, int cy, int w, int h);
void scr_palette(int n, uint16_t rgb565);
void scr_palette_fade(int in, int frames);
void scr_flash_update(void);
uint8_t *scr_vram1_free(void);
uint32_t scr_vram1_free_size(void);
uint8_t *scr_img_prepare(const uint8_t *head, uint32_t *max);
int scr_img_csc(const uint8_t *csc, uint32_t len);
void scr_display(void);
void scr_blit(int sx, int sy, int w, int h, int dx, int dy);

uint8_t scr_bits_get(int cx, int py);
void scr_bits_set(int cx, int py, uint8_t v, uint8_t keep);
void scr_attr_set(int cx, int cy, uint8_t a);
void scr_cell_save(int cx, int cy, uint32_t *words, uint8_t *bits, attr_t *attr, uint8_t *native);
void scr_cell_restore(int cx, int cy, const uint32_t *words, const uint8_t *bits, attr_t attr,
                      uint8_t native);
uint8_t img_bits_get(int x, int y);
uint8_t img_attr_get(int x, int y);
int img_native(void);
uint32_t img_pix_get(int x, int y);
uint32_t scr_word_get(int cx, int py);
void scr_word_set(int cx, int py, uint32_t w, uint32_t mask);

/* natives.c */
void natives_init(void);
uint8_t native_call(int index);

/* input.c */
#define KEYPRESS_RIGHT  0x01
#define KEYPRESS_LEFT   0x02
#define KEYPRESS_DOWN   0x04
#define KEYPRESS_UP     0x08
#define KEYPRESS_FIRE   0x10
int  inkey(void);                   /* Spectrum key code, 0 = none */
int  inkey_wait(void);
int  inkey_no_wait(void);
int  inkey_menu(void);
int  kempston(void);
extern uint8_t g_config[6];         /* MENUJOY, MENUKEY up/down/left/right/select */
#define CONFIG_SIZE 6

/* text.c */
typedef struct {
    int pos_x, pos_y, min_x, min_y, max_x, max_y, printed_lines;
} cyd_win;
extern cyd_win W;                   /* the current window */
extern attr_t ATTR_P;
extern attr_t ATTR_T;
extern uint8_t g_num_options, g_selected_option, g_selected_option_value;
extern uint8_t g_incr_x_option, g_incr_y_option, g_default_option;
extern uint8_t g_option_bullet_enabled;
extern uint8_t g_return_from_choose_ch;
extern uint8_t g_choose_ch_ret[3];
extern uint16_t g_prt_interval;
extern uint8_t g_wait_new_screen, g_skip_spaces, g_charset_offset;
extern uint8_t g_width_backspace;
extern uint8_t g_curr_window;
typedef struct { int x, y; uint8_t value; uint8_t gosub; uint8_t addr[3]; } cyd_option;
extern cyd_option g_options[MAXIMUM_OPTIONS];

#define NO_SELECTED_BULLET  127
#define SELECTED_BULLET     128
#define WAIT_TO_KEY_BULLET  (SELECTED_BULLET + 8)

void ink(int a, attr_t *attr);
void paper(int a, attr_t *attr);
void bright(int a, attr_t *attr);
void flash(int a, attr_t *attr);
void border(int a);
void init_win(void);
void set_margins(int x, int y, int w, int h);
void set_cursor(int col, int row);
void set_backspace_margins_width(void);
void crlf(void);
void put_var_char(int c);
void put_var_char_cs(int c);        /* with the charset offset */
void put_8x8_char_at(int c, int x, int y);
void center(void);
void wait_next_page(void);
void print_str(const char *s);
void print_token_str(const uint8_t *p, const uint8_t **end);
void print_a_byte(int v);
void adjust_char_pos(int *x, int *y);
void adjust_char_pos_no_advance(int *x, int *y);
void backspace(void);
void clear_win(void);
void clear_line(void);
void print_selected_option_bullet(int c);
void animate_option_bullet(void);
void select_window(int n);
int  char_width(int c);

/* save.c */
extern uint8_t g_last_save_result;
void ramsave(int b, int c);
void ramload(int b, int c);
void do_save(int slot, int b, int c);
void do_load(int slot);

/* sound.c */
void snd_init(void);
void snd_sample(int n, int vol, int pan);
void snd_ayfx(int n);
void snd_frame(void);
void snd_track(int n);
void snd_play(int a);
void snd_loop(int a);
void snd_stop(void);
void snd_sfx(int n);

/* wyz.c */
void wyz_init(void);
int  wyz_present(void);
void wyz_update_until(uint32_t t);
void wyz_track(int n);
void wyz_play(int a);
void wyz_loop(int a);
void wyz_stop(void);

/* zx0.c */
int zx0_decompress(const uint8_t *in, uint32_t in_len, uint8_t *out, uint32_t out_max,
                   uint32_t *used);

/* vm.c */
void vm_run(void) __attribute__((noreturn));

#endif
