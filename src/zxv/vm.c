/*
 * Choose Your Destiny - runtime for ZX-V: the virtual machine.
 *
 * Port of interpreter.asm and the EXEC_LOOP of cyd_tape.asm (doc/dev/VM.md
 * describes both). Opcodes are stored x2; labels are [chunk, lo, hi], with
 * addresses from 0 inside the chunk (MLD-style addressing).
 */
#include "cyd.h"

enum {
    OP_END = 0x00, OP_TEXT = 0x01, OP_GOTO = 0x02, OP_GOSUB = 0x03, OP_RETURN = 0x04,
    OP_MARGINS = 0x05, OP_CENTER = 0x06, OP_AT = 0x07, OP_SET_D = 0x08, OP_SET_I = 0x09,
    OP_POP_SET = 0x0A, OP_PUSH_D = 0x0B, OP_PUSH_I = 0x0C, OP_IF_GOTO = 0x0D,
    OP_IF_N_GOTO = 0x0E, OP_PUSH_INKEY = 0x0F, OP_PUSH_RANDOM = 0x10, OP_NOT = 0x11,
    OP_NOT_B = 0x12, OP_AND = 0x13, OP_OR = 0x14, OP_ADD = 0x15, OP_SUB = 0x16,
    OP_CP_EQ = 0x17, OP_CP_NE = 0x18, OP_CP_LE = 0x19, OP_CP_ME = 0x1A, OP_CP_LT = 0x1B,
    OP_CP_MT = 0x1C, OP_INK_D = 0x1D, OP_PAPER_D = 0x1E, OP_BORDER_D = 0x1F,
    OP_PRINT_D = 0x20, OP_INK_I = 0x21, OP_PAPER_I = 0x22, OP_READ = 0x23,
    OP_PRINT_I = 0x24, OP_BRIGHT_D = 0x25, OP_FLASH_D = 0x26, OP_RESTORE = 0x27,
    OP_DATAEND = 0x28, OP_PICTURE_D = 0x29, OP_DISPLAY_D = 0x2A, OP_PICTURE_I = 0x2B,
    OP_DISPLAY_I = 0x2C, OP_RANDOM = 0x2D, OP_OPTION = 0x2E, OP_WAITKEY = 0x2F,
    OP_INKEY = 0x30, OP_WAIT = 0x31, OP_PAUSE = 0x32, OP_CHOOSE = 0x33, OP_CHOOSE_W = 0x34,
    OP_TYPERATE = 0x35, OP_CLEAR = 0x36, OP_PAGEPAUSE = 0x37, OP_CHAR_D = 0x38,
    OP_TAB = 0x39, OP_REPCHAR = 0x3A, OP_SFX_D = 0x3B, OP_SFX_I = 0x3C, OP_TRACK_D = 0x3D,
    OP_TRACK_I = 0x3E, OP_PLAY_D = 0x3F, OP_PLAY_I = 0x40, OP_LOOP_D = 0x41,
    OP_LOOP_I = 0x42, OP_RANDOMIZE = 0x43, OP_POP_AT = 0x44, OP_NEWLINE = 0x45,
    OP_SET_DI = 0x46, OP_POP_SET_DI = 0x47, OP_PUSH_DI = 0x48, OP_POP_INK = 0x49,
    OP_POP_PAPER = 0x4A, OP_POP_BORDER = 0x4B, OP_POP_BRIGHT = 0x4C, OP_POP_FLASH = 0x4D,
    OP_POP_PRINT = 0x4E, OP_CHAR_I = 0x4F, OP_POP_CHAR = 0x50, OP_POP_PICTURE = 0x51,
    OP_POP_DISPLAY = 0x52, OP_POP_SFX = 0x53, OP_POP_TRACK = 0x54, OP_POP_PLAY = 0x55,
    OP_POP_LOOP = 0x56, OP_POP_PUSH_I = 0x57, OP_SET_XPOS = 0x58, OP_SET_YPOS = 0x59,
    OP_PUSH_XPOS = 0x5A, OP_PUSH_YPOS = 0x5B, OP_MIN = 0x5C, OP_MAX = 0x5D, OP_BLIT = 0x5E,
    OP_POP_BLIT = 0x5F, OP_MENUCONFIG = 0x60, OP_POP_MENUCONFIG = 0x61,
    OP_PUSH_IS_DISK = 0x62, OP_BACKSPACE = 0x63, OP_RAMLOAD = 0x64, OP_RAMSAVE = 0x65,
    OP_POP_SLOT_LOAD = 0x66, OP_POP_SLOT_SAVE = 0x67, OP_PUSH_SAVE_RESULT = 0x68,
    OP_FADEOUT = 0x69, OP_FILLATTR = 0x6A, OP_PUTATTR = 0x6B, OP_POP_PUTATTR = 0x6C,
    OP_CHOOSE_CH = 0x6D, OP_PUSH_OPTION_ST = 0x6E, OP_CLEAR_OPTIONS = 0x6F,
    OP_PUSH_GET_ATTR = 0x70, OP_POP_ALL_BLIT = 0x71, OP_SHIFT_R = 0x72, OP_SHIFT_L = 0x73,
    OP_POP_ALL_PUTATTR = 0x74, OP_POP_FILLATTR = 0x75, OP_POP_VAL_OPTION = 0x76,
    OP_WINDOW = 0x77, OP_CHARSET = 0x78, OP_SKIP_ARRAY = 0x79, OP_PUSH_VAL_ARRAY = 0x7A,
    OP_POP_VAL_ARRAY = 0x7B, OP_PUSH_LEN_ARRAY = 0x7C, OP_POP_CONFIG = 0x7D,
    OP_PUSH_KEMPSTON = 0x7E, OP_EXTERN = 0x7F,
};

void chunk_pin(int n);

/* ------------------------------------------------------------- state -- */

static int s_chunk;                 /* CHUNK */
static const uint8_t *s_code;       /* its bytes */
static uint32_t s_pc;               /* HL, from the start of the chunk */

/* The VM stack (IX): values and GOSUB frames, growing down. The padding
 * above the top makes a pop on an empty stack read 0, not other memory. */
static uint8_t s_stack[VM_STACK_SIZE + 16];
static int s_sp = VM_STACK_SIZE;

static uint16_t s_data_ptr;         /* DATA_PTR */
static uint16_t s_rnd_seed;         /* RND_SEED */
static uint8_t s_timeout_option[4]; /* TIMEOUT_OPTION: type + label */
static uint32_t s_choose_ch_self;   /* the return address of a GOSUB option */
static uint8_t s_choose_ch_label[3];/* CHOOSE_CH_GOSUB_ADDRESS */

static inline uint8_t fetch(void)
{
    return s_code[s_pc++];
}

static inline uint16_t fetch16(void)
{
    uint16_t v = s_code[s_pc];
    v |= (uint16_t)(s_code[s_pc + 1] << 8);
    s_pc += 2;
    return v;
}

static inline void push(uint8_t v)
{
    if (s_sp <= 0)
        sys_error(10);
    s_stack[--s_sp] = v;
}

static inline uint8_t pop(void)
{
    uint8_t v = s_stack[s_sp];
    if (s_sp < VM_STACK_SIZE + 15)
        s_sp++;
    return v;
}

/* (ix+n) */
static inline uint8_t peek_stack(int n)
{
    int i = s_sp + n;
    return i < (int)sizeof s_stack ? s_stack[i] : 0;
}

static inline void drop(int n)
{
    s_sp += n;
    if (s_sp > VM_STACK_SIZE + 15)
        s_sp = VM_STACK_SIZE + 15;
}

static void load_chunk(int n)
{
    s_code = chunk_get(n);
    s_chunk = n;
    chunk_pin(n);
}

/* GOTO to the label [chunk, lo, hi] at p. */
static void jump_to(const uint8_t *p)
{
    int c = p[0];
    uint32_t a = (uint32_t)p[1] | ((uint32_t)p[2] << 8);
    if (c != s_chunk)
        load_chunk(c);
    s_pc = a;
}

static void op_goto(void)
{
    uint8_t l[3] = { s_code[s_pc], s_code[s_pc + 1], s_code[s_pc + 2] };
    jump_to(l);
}

/* GOSUB_RET_HL: frame [chunk, hi, lo] with the return address `ret`. */
/*
 * The opcodes of ZX-V alone: the odd bytes. The bytecode keeps every opcode
 * times 2 (the Z80 indexes its jump table with it), so bit 0 is free; the
 * compiler only emits an odd byte for the zxv target (cydc_codegen,
 * ZXV_OPCODES).
 */
enum {
    XOP_POP_PALETTE = 0x00,     /* n, r, g, b */
    XOP_POP_FADEOUT = 0x01,     /* frames: table 0 to black */
    XOP_POP_FADEIN = 0x02,      /* frames: back to its colours */
    XOP_POP_SAMPLE = 0x03,      /* n */
    XOP_POP_SAMPLE_VP = 0x04,   /* n, volume, pan */
    XOP_POP_AYFX = 0x05,        /* n */
};

static void zxv_op(int op)
{
    switch (op) {
    case XOP_POP_PALETTE: {
        int bl = pop(), g = pop(), r = pop(), n = pop();
        scr_palette(n, (uint16_t)((r >> 3) << 11 | (g >> 2) << 5 | (bl >> 3)));
        break;
    }
    case XOP_POP_FADEOUT: scr_palette_fade(0, pop()); break;
    case XOP_POP_FADEIN: scr_palette_fade(1, pop()); break;
    case XOP_POP_SAMPLE: snd_sample(pop(), 64, 128); break;
    case XOP_POP_SAMPLE_VP: {
        int pan = pop(), vol = pop();
        snd_sample(pop(), vol, pan);
        break;
    }
    case XOP_POP_AYFX: snd_ayfx(pop()); break;
    default: sys_error(6);
    }
}

static void push_frame(int chunk, uint32_t ret)
{
    if (s_sp < 64 + 3)
        sys_error(10);
    s_stack[s_sp - 1] = (uint8_t)(ret & 0xFF);
    s_stack[s_sp - 2] = (uint8_t)(ret >> 8);
    s_stack[s_sp - 3] = (uint8_t)chunk;
    s_sp -= 3;
}

static void gosub_to(const uint8_t *label, uint32_t ret)
{
    push_frame(s_chunk, ret);
    jump_to(label);
}

/* ------------------------------------------------------------ random -- */

static uint32_t r_reg(void)
{
#ifdef __riscv
    uint32_t c;
    __asm__ volatile ("csrr %0, mcycle" : "=r"(c));
    return c;
#else
    return zxv_time_us();
#endif
}

/* SET_RND_SEED2 / RANDOM: the Z80 generator, 1 to 4 rounds (from R). */
static uint16_t rnd_rounds(uint16_t hl)
{
    int b = (int)(r_reg() & 3) + 1;
    uint8_t h = (uint8_t)(hl >> 8), l = (uint8_t)hl;
    while (b--) {
        uint8_t a, carry;
        /* ld a,h : rra */
        carry = h & 1;
        /* ld a,l : rra (with the carry of h) */
        a = (uint8_t)((l >> 1) | (carry << 7));
        a ^= h;
        h = a;
        /* ld a,l : rra */
        carry = l & 1;
        /* ld a,h : rra */
        a = (uint8_t)((h >> 1) | (carry << 7));
        a ^= l;
        l = a;
        h ^= l;
    }
    s_rnd_seed = (uint16_t)((h << 8) | l);
    return s_rnd_seed;
}

static uint8_t random_byte(uint8_t limit)
{
    uint16_t hl = rnd_rounds(s_rnd_seed);
    uint8_t v = (r_reg() & 1) ? (uint8_t)(hl >> 8) : (uint8_t)hl;
    if (limit == 0xFF)
        return v;
    return (uint8_t)(v % (limit + 1));
}

/* ------------------------------------------------------------- menus -- */

/* MENU_MOVE: 2 if selected (fire), 1 if the selection moved, 0 if not. */
static int menu_move(int k)
{
    int step, fwd;
    if (k & KEYPRESS_RIGHT) { step = g_incr_x_option; fwd = 1; }
    else if (k & KEYPRESS_LEFT) { step = g_incr_x_option; fwd = 0; }
    else if (k & KEYPRESS_DOWN) { step = g_incr_y_option; fwd = 1; }
    else if (k & KEYPRESS_UP) { step = g_incr_y_option; fwd = 0; }
    else if (k & KEYPRESS_FIRE) return 2;
    else return 0;
    int n;
    if (fwd) {
        n = g_selected_option + step;
        if (n > 255 || n >= g_num_options)
            return 0;
    } else {
        n = g_selected_option - step;
        if (n < 0)
            return 0;
    }
    if (step == 0)
        return 0;
    print_selected_option_bullet(NO_SELECTED_BULLET);
    g_selected_option = (uint8_t)n;
    print_selected_option_bullet(SELECTED_BULLET);
    while (inkey_menu())
        ;
    return 1;
}

static void wait_menu_release(void)
{
    while (inkey_menu())
        ;
}

/* The chosen option: GOTO it, or GOSUB returning to `ret`. */
static void take_option(int sel, uint32_t ret)
{
    cyd_option *o = &g_options[sel & (MAXIMUM_OPTIONS - 1)];
    g_num_options = 0;
    wait_menu_release();
    g_selected_option_value = o->value;
    if (o->gosub == 0)
        jump_to(o->addr);
    else
        gosub_to(o->addr, ret);
}

static void add_option(int value_from_stack)
{
    if (g_num_options >= MAXIMUM_OPTIONS)
        sys_error(2);
    int x = W.pos_x, y = W.pos_y;
    if (g_option_bullet_enabled) {
        adjust_char_pos(&x, &y);
        put_8x8_char_at(NO_SELECTED_BULLET, x, y);
    }
    cyd_option *o = &g_options[g_num_options];
    o->x = x;
    o->y = y;
    o->value = value_from_stack ? pop() : g_num_options;
    g_num_options++;
    o->gosub = fetch();
    o->addr[0] = fetch();
    o->addr[1] = fetch();
    o->addr[2] = fetch();
}

/* WAITKEY and PAUSE: the bullet blinks until the select key (or the time). */
static void wait_with_bullet(int timed)
{
    int x, y;
    adjust_char_pos_no_advance(&x, &y);
    put_8x8_char_at(WAIT_TO_KEY_BULLET, x, y);
    for (;;) {
        if (inkey_menu() & KEYPRESS_FIRE)
            break;
        if (timed) {
            ticks_update();
            if (!g_down_counter)
                break;
        }
        int c = WAIT_TO_KEY_BULLET + g_cycle_option;
        halt();
        put_8x8_char_at(c, x, y);
    }
    put_8x8_char_at(32, x, y);
    W.pos_x = x;
    W.pos_y = y;
    wait_menu_release();
    W.printed_lines = 0;
}

/* ------------------------------------------------------------ arrays -- */

/* The [len-1][data] record of the array in the operand at the PC. */
static uint8_t *array_at(void)
{
    int bank = fetch();
    uint32_t off = fetch16();
    if (bank == ARR_RESIDENT_BANK)
        return arr_pool() + off;
    /* An array left inside its chunk (only if the compiler didn't relocate
     * it): writable while the chunk stays in the cache. The running chunk is
     * pinned, so loading another one doesn't evict it. */
    return (uint8_t *)chunk_get(bank) + off;
}

/* -------------------------------------------------------------- loop -- */

static uint8_t option_state(int n)
{
    switch (n) {
    case 0: return g_num_options;
    case 1: return g_selected_option;
    case 2: return g_selected_option_value;
    case 3: return g_incr_x_option;
    case 4: return g_incr_y_option;
    case 5: return g_default_option;
    case 6: return g_option_bullet_enabled;
    case 7: return g_cycle_option;
    default: return 0;
    }
}

static void clamp_pos(int *x, int *y)          /* POS_ADJUST */
{
    if (*y > SCR_ROWS - 1) *y = SCR_ROWS - 1;
    if (*x > SCR_COLS - 1) *x = SCR_COLS - 1;
}

static void clamp_rect(int x, int y, int *w, int *h)   /* RECT_ADJUST */
{
    if (x + *w >= SCR_COLS) *w = SCR_COLS - x;
    if (y + *h >= SCR_ROWS) *h = SCR_ROWS - y;
}

/* BLIT (interpreter.asm): with POP_ALL_BLIT the source is clipped first
 * (POS_ADJUST, RECT_ADJUST); then the destination: out of the screen, nothing;
 * else the size is clipped to it. */
static void blit(int sx, int sy, int w, int h, int dx, int dy, int clip_source)
{
    if (clip_source) {
        clamp_pos(&sx, &sy);
        clamp_rect(sx, sy, &w, &h);
    }
    if (dy > SCR_ROWS - 1 || dx > SCR_COLS - 1)
        return;
    clamp_rect(dx, dy, &w, &h);
    if (w <= 0 || h <= 0)
        return;
    scr_blit(sx, sy, w, h, dx, dy);
}

/* FADEOUT, as fixed in 1.7.1: clipped like FILLATTR (POS_ADJUST,
 * RECT_ADJUST); nothing if it is left empty. */
static void fadeout(int x, int y, int w, int h)
{
    clamp_pos(&x, &y);
    clamp_rect(x, y, &w, &h);
    if (w <= 0 || h <= 0)
        return;
    for (int i = 0; i < 8; i++) {
        halt();
        scr_fade_step(x, y, w, h);
    }
}

static void fill_attr(int x, int y, int w, int h, uint8_t a)
{
    clamp_pos(&x, &y);
    clamp_rect(x, y, &w, &h);
    scr_fill_attr(x, y, w, h, a);
}

static void put_attr(int x, int y, uint8_t a, uint8_t mask)
{
    clamp_pos(&x, &y);
    scr_put_attr(x, y, a, mask);
}

void vm_run(void)
{
    s_rnd_seed = g_frames;
    rnd_rounds(g_frames);
    load_chunk(0);
    s_pc = 0;

    for (;;) {
        int byte = fetch();
        if (byte & 1) {
            zxv_op(byte >> 1);
            continue;
        }
        int op = byte >> 1;
        int a, b, c, d, e;
        switch (op) {
        case OP_END:
            end_program();

        case OP_TEXT: {
            const uint8_t *end;
            print_token_str(s_code + s_pc, &end);
            s_pc = (uint32_t)(end - s_code);
            break;
        }
        case OP_GOTO:
            op_goto();
            break;
        case OP_GOSUB: {
            uint8_t l[3] = { s_code[s_pc], s_code[s_pc + 1], s_code[s_pc + 2] };
            gosub_to(l, s_pc + 3);
            break;
        }
        case OP_RETURN: {
            if (s_sp >= VM_STACK_SIZE)
                sys_error(9);
            uint8_t l[3] = { s_stack[s_sp], s_stack[s_sp + 2], s_stack[s_sp + 1] };
            s_sp += 3;
            jump_to(l);
            break;
        }
        case OP_IF_GOTO:
            if (pop()) op_goto(); else s_pc += 3;
            break;
        case OP_IF_N_GOTO:
            if (!pop()) op_goto(); else s_pc += 3;
            break;

        /* variables */
        case OP_POP_SET: a = fetch(); FLAGS[a] = pop(); break;
        case OP_POP_SET_DI: a = fetch(); FLAGS[FLAGS[a]] = pop(); break;
        case OP_PUSH_D: push(fetch()); break;
        case OP_PUSH_I: push(FLAGS[fetch()]); break;
        case OP_PUSH_DI: push(FLAGS[FLAGS[fetch()]]); break;
        case OP_POP_PUSH_I: s_stack[s_sp] = FLAGS[s_stack[s_sp]]; break;
        case OP_SET_D: a = fetch(); FLAGS[a] = fetch(); break;
        case OP_SET_I: a = fetch(); FLAGS[a] = FLAGS[fetch()]; break;
        case OP_SET_DI: a = fetch(); FLAGS[a] = FLAGS[FLAGS[fetch()]]; break;

        /* operators: p1 below, p2 on top */
        case OP_NOT: s_stack[s_sp] ^= 1; break;
        case OP_NOT_B: s_stack[s_sp] = (uint8_t)~s_stack[s_sp]; break;
#define BINOP(expr) do { int p2 = peek_stack(0), p1 = peek_stack(1); drop(1); \
                         s_stack[s_sp] = (uint8_t)(expr); } while (0)
        case OP_AND: BINOP(p1 & p2); break;
        case OP_OR: BINOP(p1 | p2); break;
        case OP_ADD: BINOP(p1 + p2 > 255 ? 255 : p1 + p2); break;
        case OP_SUB: BINOP(p1 < p2 ? 0 : p1 - p2); break;
        case OP_CP_EQ: BINOP(p1 == p2); break;
        case OP_CP_NE: BINOP(p1 != p2); break;
        case OP_CP_LE: BINOP(p1 <= p2); break;
        case OP_CP_ME: BINOP(p1 >= p2); break;
        case OP_CP_LT: BINOP(p1 < p2); break;
        case OP_CP_MT: BINOP(p1 > p2); break;
        case OP_MIN: BINOP(p1 >= p2 ? p1 : p2); break;
        case OP_MAX: BINOP(p1 < p2 ? p1 : p2); break;
        case OP_SHIFT_R: BINOP(p2 >= 8 ? 0 : p1 >> p2); break;
        case OP_SHIFT_L: BINOP(p2 >= 8 ? 0 : (p1 << p2) & 0xFF); break;
#undef BINOP

        /* keyboard, random */
        case OP_INKEY:
            a = fetch();
            b = fetch();
            FLAGS[a] = (uint8_t)(b ? inkey_no_wait() : inkey_wait());
            break;
        case OP_PUSH_INKEY:
            b = fetch();
            push((uint8_t)(b ? inkey_no_wait() : inkey_wait()));
            break;
        case OP_POP_CONFIG: {
            int s = peek_stack(1), v = peek_stack(0);
            if (s < CONFIG_SIZE)
                g_config[s] = (uint8_t)v;
            drop(2);
            break;
        }
        case OP_PUSH_KEMPSTON: push((uint8_t)kempston()); break;
        case OP_PUSH_RANDOM: push(random_byte(fetch())); break;
        case OP_RANDOM: a = fetch(); FLAGS[a] = random_byte(fetch()); break;
        case OP_RANDOMIZE: {
            uint16_t s = fetch16();
            rnd_rounds(s ? s : g_frames);
            break;
        }

        /* DATA */
        case OP_READ:
            if (s_data_ptr >= g_meta->data_len)
                s_data_ptr = 0;
            push(g_meta->data_len ? data_blob()[s_data_ptr] : 0);
            s_data_ptr++;
            break;
        case OP_RESTORE: s_data_ptr = fetch16(); break;
        case OP_DATAEND: push(s_data_ptr >= g_meta->data_len); break;

        /* text */
        case OP_AT: b = fetch(); a = fetch(); set_cursor(b, a); break;
        case OP_POP_AT:
            a = pop(); if (a > SCR_ROWS - 1) a = SCR_ROWS - 1;     /* rows */
            b = pop(); if (b > SCR_COLS - 1) b = SCR_COLS - 1;     /* cols */
            set_cursor(b, a);
            break;
        case OP_MARGINS:
            a = fetch(); b = fetch(); c = fetch(); d = fetch();
            set_margins(a, b, c, d);
            set_backspace_margins_width();
            break;
        case OP_CENTER: center(); break;
        case OP_INK_D: ink(fetch(), &ATTR_P); break;
        case OP_PAPER_D: paper(fetch(), &ATTR_P); break;
        case OP_BRIGHT_D: bright(fetch(), &ATTR_P); break;
        case OP_FLASH_D: flash(fetch(), &ATTR_P); break;
        case OP_BORDER_D: border(fetch()); break;
        case OP_INK_I: ink(FLAGS[fetch()], &ATTR_P); break;
        case OP_PAPER_I: paper(FLAGS[fetch()], &ATTR_P); break;
        case OP_POP_INK: ink(pop(), &ATTR_P); break;
        case OP_POP_PAPER: paper(pop(), &ATTR_P); break;
        case OP_POP_BRIGHT: bright(pop(), &ATTR_P); break;
        case OP_POP_FLASH: flash(pop(), &ATTR_P); break;
        case OP_POP_BORDER: border(pop()); break;
        case OP_PRINT_D: print_a_byte(fetch()); break;
        case OP_PRINT_I: print_a_byte(FLAGS[fetch()]); break;
        case OP_POP_PRINT: print_a_byte(pop()); break;
        case OP_CHAR_D: put_var_char(fetch()); break;
        case OP_CHAR_I: put_var_char(FLAGS[fetch()]); break;
        case OP_POP_CHAR: put_var_char(pop()); break;
        case OP_TAB:
            a = g_charset_offset + 32;
            b = fetch();
            goto repchar;
        case OP_REPCHAR:
            a = fetch();
            b = fetch();
        repchar:
            for (int i = b ? b : 256; i > 0; i--)
                put_var_char(a);
            break;
        case OP_NEWLINE:
            b = fetch();
            for (int i = b ? b : 256; i > 0; i--)
                crlf();
            break;
        case OP_BACKSPACE:
            b = fetch();
            for (int i = b ? b : 256; i > 0; i--)
                backspace();
            break;
        case OP_CLEAR: clear_win(); break;
        case OP_PAGEPAUSE: g_wait_new_screen = fetch(); break;
        case OP_TYPERATE: g_prt_interval = fetch16(); break;
        case OP_WINDOW:                 /* 1.7.1: both recompute the */
            select_window(fetch());     /* backspace margin */
            set_backspace_margins_width();
            break;
        case OP_CHARSET:
            g_charset_offset = fetch() ? 0x80 : 0;
            g_width_backspace = (uint8_t)char_width(g_charset_offset + 32);
            set_backspace_margins_width();
            break;
        case OP_SET_XPOS: FLAGS[fetch()] = (uint8_t)(W.pos_x >> 3); break;
        case OP_SET_YPOS: FLAGS[fetch()] = (uint8_t)W.pos_y; break;
        case OP_PUSH_XPOS: push((uint8_t)(W.pos_x >> 3)); break;
        case OP_PUSH_YPOS: push((uint8_t)W.pos_y); break;

        /* waits */
        case OP_WAIT:
            g_down_counter = fetch16();
            while (g_down_counter) {
                ticks_update();
                scr_flash_update();
            }
            break;
        case OP_WAITKEY: wait_with_bullet(0); break;
        case OP_PAUSE:
            g_down_counter = fetch16();
            wait_with_bullet(1);
            break;

        /* menus */
        case OP_OPTION: add_option(0); break;
        case OP_POP_VAL_OPTION: add_option(1); break;
        case OP_CLEAR_OPTIONS: g_num_options = 0; break;
        case OP_PUSH_OPTION_ST: push(option_state(fetch())); break;
        case OP_MENUCONFIG:
            g_incr_x_option = fetch();
            g_incr_y_option = fetch();
            g_default_option = fetch();
            g_option_bullet_enabled = fetch();
            break;
        case OP_POP_MENUCONFIG:
            g_option_bullet_enabled = peek_stack(0);
            g_default_option = peek_stack(1);
            g_incr_y_option = peek_stack(2);
            g_incr_x_option = peek_stack(3);
            drop(4);
            break;
        case OP_CHOOSE: {
            uint32_t self = s_pc;
            g_selected_option = g_default_option;
            if (!g_num_options)
                sys_error(3);
            print_selected_option_bullet(SELECTED_BULLET);
            for (;;) {
                int r = menu_move(inkey_menu());
                if (r == 2)
                    break;
                if (r == 0)
                    animate_option_bullet();
            }
            take_option(g_selected_option, self);
            break;
        }
        case OP_CHOOSE_W: {
            g_down_counter = fetch16();
            for (int i = 0; i < 4; i++)
                s_timeout_option[i] = fetch();
            uint32_t self = s_pc;
            g_selected_option = g_default_option;
            if (!g_num_options)
                sys_error(3);
            print_selected_option_bullet(SELECTED_BULLET);   /* 1.7.1 */
            int timed_out = 0;
            for (;;) {
                int r = menu_move(inkey_menu());
                if (r == 2)
                    break;
                if (r == 1)
                    continue;
                ticks_update();
                if (!g_down_counter) {
                    timed_out = 1;
                    break;
                }
                animate_option_bullet();
            }
            if (timed_out) {
                g_selected_option = 0xFF;
                g_selected_option_value = 0xFF;
                g_num_options = 0;
                wait_menu_release();
                if (s_timeout_option[0] == 0)
                    jump_to(&s_timeout_option[1]);
                else
                    gosub_to(&s_timeout_option[1], self);
            } else {
                take_option(g_selected_option, self);
            }
            break;
        }
        case OP_CHOOSE_CH: {
            if (!g_return_from_choose_ch) {
                g_return_from_choose_ch = 1;
                uint32_t opaddr = s_pc - 1;     /* back to this opcode */
                g_choose_ch_ret[0] = (uint8_t)s_chunk;
                g_choose_ch_ret[1] = (uint8_t)(opaddr & 0xFF);
                g_choose_ch_ret[2] = (uint8_t)(opaddr >> 8);
                for (int i = 0; i < 3; i++)
                    s_choose_ch_label[i] = fetch();
                g_selected_option = g_default_option;
                s_choose_ch_self = s_pc;
                /* the "on change" subroutine, returning to this opcode */
                push_frame(g_choose_ch_ret[0], opaddr);
                jump_to(s_choose_ch_label);
                break;
            }
            if (!g_num_options)
                sys_error(3);
            print_selected_option_bullet(SELECTED_BULLET);
            int r;
            for (;;) {
                r = menu_move(inkey_menu());
                if (r)
                    break;
                animate_option_bullet();
            }
            if (r == 1) {
                /* moved: call the "on change" subroutine again */
                uint32_t opaddr = (uint32_t)g_choose_ch_ret[1] | ((uint32_t)g_choose_ch_ret[2] << 8);
                push_frame(g_choose_ch_ret[0], opaddr);
                jump_to(s_choose_ch_label);
                break;
            }
            g_return_from_choose_ch = 0;
            take_option(g_selected_option, s_choose_ch_self);
            break;
        }

        /* attributes */
        case OP_FADEOUT:
            a = fetch(); b = fetch(); c = fetch(); d = fetch();
            fadeout(a, b, c, d);
            break;
        case OP_FILLATTR:
            a = fetch(); b = fetch(); c = fetch(); d = fetch(); e = fetch();
            fill_attr(a, b, c, d, (uint8_t)e);
            break;
        case OP_POP_FILLATTR:
            e = peek_stack(0); d = peek_stack(1); c = peek_stack(2);
            b = peek_stack(3); a = peek_stack(4);
            drop(5);
            fill_attr(a, b, c, d, (uint8_t)e);
            break;
        case OP_PUTATTR:
            d = fetch(); e = fetch(); a = fetch(); b = fetch();
            put_attr(a, b, (uint8_t)d, (uint8_t)e);
            break;
        case OP_POP_PUTATTR:
            a = fetch(); b = fetch();
            e = peek_stack(0); d = peek_stack(1);
            drop(2);
            put_attr(a, b, (uint8_t)d, (uint8_t)e);
            break;
        case OP_POP_ALL_PUTATTR:
            b = peek_stack(0); a = peek_stack(1); e = peek_stack(2); d = peek_stack(3);
            drop(4);
            put_attr(a, b, (uint8_t)d, (uint8_t)e);
            break;
        case OP_PUSH_GET_ATTR:
            b = pop(); a = pop();
            clamp_pos(&a, &b);
            push(scr_get_attr(a, b));
            break;

        /* arrays */
        case OP_SKIP_ARRAY: a = fetch(); s_pc += (uint32_t)a + 1; break;
        case OP_PUSH_VAL_ARRAY: {
            uint8_t *p = array_at();
            int i = s_stack[s_sp];
            if (i > p[0])
                sys_error(7);
            s_stack[s_sp] = p[1 + i];
            break;
        }
        case OP_POP_VAL_ARRAY: {
            uint8_t *p = array_at();
            int i = peek_stack(0);
            if (i > p[0])
                sys_error(7);
            p[1 + i] = peek_stack(1);
            drop(2);
            break;
        }
        case OP_PUSH_LEN_ARRAY: push(array_at()[0]); break;

        /* save */
        case OP_RAMSAVE: b = fetch(); c = fetch(); ramsave(b, c); break;
        case OP_RAMLOAD: b = fetch(); c = fetch(); ramload(b, c); break;
        case OP_POP_SLOT_SAVE:
            a = pop(); b = fetch(); c = fetch();
            do_save(a, b, c);
            break;
        case OP_POP_SLOT_LOAD: do_load(pop()); break;
        case OP_PUSH_SAVE_RESULT: push(g_last_save_result); break;
        case OP_PUSH_IS_DISK: push(1); break;

        /* pictures */
        case OP_PICTURE_D: img_load(fetch()); break;
        case OP_PICTURE_I: img_load(FLAGS[fetch()]); break;
        case OP_POP_PICTURE: img_load(pop()); break;
        case OP_DISPLAY_D: if (fetch()) scr_display(); break;
        case OP_DISPLAY_I: if (FLAGS[fetch()]) scr_display(); break;
        case OP_POP_DISPLAY: if (pop()) scr_display(); break;
        case OP_BLIT:
            a = fetch(); b = fetch(); c = fetch(); d = fetch();     /* x y w h */
            blit(a, b, c, d, fetch(), fetch(), 0);
            break;
        case OP_POP_BLIT: {
            a = fetch(); b = fetch(); c = fetch(); d = fetch();
            int dy = peek_stack(0), dx = peek_stack(1);
            drop(2);
            blit(a, b, c, d, dx, dy, 0);
            break;
        }
        case OP_POP_ALL_BLIT: {
            int dy = peek_stack(0), dx = peek_stack(1);
            d = peek_stack(2); c = peek_stack(3); b = peek_stack(4); a = peek_stack(5);
            drop(6);
            blit(a, b, c, d, dx, dy, 1);
            break;
        }

        /* music, effects */
        case OP_TRACK_D: snd_track(fetch()); break;
        case OP_TRACK_I: snd_track(FLAGS[fetch()]); break;
        case OP_POP_TRACK: snd_track(pop()); break;
        case OP_PLAY_D: snd_play(fetch()); break;
        case OP_PLAY_I: snd_play(FLAGS[fetch()]); break;
        case OP_POP_PLAY: snd_play(pop()); break;
        case OP_LOOP_D: snd_loop(fetch()); break;
        case OP_LOOP_I: snd_loop(FLAGS[fetch()]); break;
        case OP_POP_LOOP: snd_loop(pop()); break;
        case OP_SFX_D: snd_sfx(fetch()); break;
        case OP_SFX_I: snd_sfx(FLAGS[fetch()]); break;
        case OP_POP_SFX: snd_sfx(pop()); break;

        case OP_EXTERN: {
            /* [bank, lo, hi, as value]: the compiler sets bank NATIVE_BANK
             * and the index of the routine in the bank "nat" (natives.c). */
            uint8_t bank = fetch();
            uint16_t index = fetch16();
            uint8_t as_value = fetch();
            if (bank != NATIVE_BANK)
                sys_error(6);
            uint8_t a = native_call(index);
            if (as_value == 1)
                push(a);
            break;
        }

        default:
            sys_error(6);
        }
    }
}
