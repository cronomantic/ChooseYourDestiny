/*
 * Choose Your Destiny - the interpreter for the web: the virtual machine.
 *
 * Port of src/zxv/vm.c (interpreter.asm and the EXEC_LOOP of cyd_tape.asm;
 * doc/dev/VM.md describes both). Opcodes are stored x2; the odd bytes are
 * the commands of ZX-V (and of this target). Labels are [chunk, lo, hi],
 * with addresses from 0 inside the chunk.
 */

const VM_STACK_SIZE = 1024;
const NATIVE_BANK = 0xFD, ARR_RESIDENT_BANK = 0xFE;

let s_chunk = 0;
let s_code = null;
let s_pc = 0;
const s_stack = new Uint8Array(VM_STACK_SIZE + 16);
let s_sp = VM_STACK_SIZE;
let s_data_ptr = 0;
let s_rnd_seed = 0;
const s_timeout_option = new Uint8Array(4);
let s_choose_ch_self = 0;
const s_choose_ch_label = new Uint8Array(3);
let s_ops = 0;

function fetch() {
    return s_code[s_pc++];
}

function fetch16() {
    const v = s_code[s_pc] | (s_code[s_pc + 1] << 8);
    s_pc += 2;
    return v;
}

function push(v) {
    if (s_sp <= 0)
        sys_error(10);
    s_stack[--s_sp] = v;
}

function pop() {
    const v = s_stack[s_sp];
    if (s_sp < VM_STACK_SIZE + 15)
        s_sp++;
    return v;
}

function peek_stack(n) {
    const i = s_sp + n;
    return i < s_stack.length ? s_stack[i] : 0;
}

function drop(n) {
    s_sp += n;
    if (s_sp > VM_STACK_SIZE + 15)
        s_sp = VM_STACK_SIZE + 15;
}

function chunk_get(n) {
    if (n < 0 || n >= g_meta.num_chunks)
        sys_error(1);
    const c = bank("c" + n);
    if (!c)
        sys_error(1);
    return c;
}

function load_chunk(n) {
    s_code = chunk_get(n);
    s_chunk = n;
}

/* GOTO to the label [chunk, lo, hi] at p[at]. */
function jump_to(p, at) {
    const c = p[at];
    const a = p[at + 1] | (p[at + 2] << 8);
    if (c !== s_chunk)
        load_chunk(c);
    s_pc = a;
}

function op_goto() {
    jump_to(s_code.slice(s_pc, s_pc + 3), 0);
}

function push_frame(chunk, ret) {
    if (s_sp < 64 + 3)
        sys_error(10);
    s_stack[s_sp - 1] = ret & 0xFF;
    s_stack[s_sp - 2] = ret >> 8;
    s_stack[s_sp - 3] = chunk;
    s_sp -= 3;
}

function gosub_to(label, at, ret) {
    push_frame(s_chunk, ret);
    jump_to(label, at);
}

/* The commands of ZX-V: the odd bytes (cydc_codegen.ZXV_OPCODES). */
const XOP_POP_PALETTE = 0x00, XOP_POP_FADEOUT = 0x01, XOP_POP_FADEIN = 0x02;
const XOP_POP_SAMPLE = 0x03, XOP_POP_SAMPLE_VP = 0x04, XOP_POP_AYFX = 0x05;

async function zxv_op(op) {
    switch (op) {
    case XOP_POP_PALETTE: {
        const bl = pop(), g = pop(), r = pop(), n = pop();
        scr_palette(n, ((r >> 3) << 11) | ((g >> 2) << 5) | (bl >> 3));
        break;
    }
    case XOP_POP_FADEOUT: await scr_palette_fade(false, pop()); break;
    case XOP_POP_FADEIN: await scr_palette_fade(true, pop()); break;
    case XOP_POP_SAMPLE: snd_sample(pop(), 64, 128); break;
    case XOP_POP_SAMPLE_VP: {
        const pan = pop(), vol = pop();
        snd_sample(pop(), vol, pan);
        break;
    }
    case XOP_POP_AYFX: snd_ayfx(pop()); break;
    default: sys_error(6);
    }
}

/* ------------------------------------------------------------ random -- */

/* The Z80's R register: here the clock and the opcodes run. */
function r_reg() {
    return (Math.floor(now_us()) + s_ops) >>> 0;
}

/* SET_RND_SEED2 / RANDOM: the Z80 generator, 1 to 4 rounds. */
function rnd_rounds(hl) {
    let b = (r_reg() & 3) + 1;
    let h = (hl >> 8) & 0xFF, l = hl & 0xFF;
    while (b--) {
        let carry = h & 1;
        let a = ((l >> 1) | (carry << 7)) & 0xFF;
        a ^= h;
        h = a;
        carry = l & 1;
        a = ((h >> 1) | (carry << 7)) & 0xFF;
        a ^= l;
        l = a;
        h ^= l;
    }
    s_rnd_seed = (h << 8) | l;
    return s_rnd_seed;
}

function random_byte(limit) {
    const hl = rnd_rounds(s_rnd_seed);
    const v = (r_reg() & 1) ? (hl >> 8) : (hl & 0xFF);
    if (limit === 0xFF)
        return v;
    return v % (limit + 1);
}

/* ------------------------------------------------------------- menus -- */

/* MENU_MOVE: 2 if selected (fire), 1 if the selection moved, 0 if not. */
async function menu_move(k) {
    let step, fwd;
    if (k & KEYPRESS_RIGHT) { step = g_incr_x_option; fwd = true; }
    else if (k & KEYPRESS_LEFT) { step = g_incr_x_option; fwd = false; }
    else if (k & KEYPRESS_DOWN) { step = g_incr_y_option; fwd = true; }
    else if (k & KEYPRESS_UP) { step = g_incr_y_option; fwd = false; }
    else if (k & KEYPRESS_FIRE) return 2;
    else return 0;
    let n;
    if (fwd) {
        n = g_selected_option + step;
        if (n > 255 || n >= g_num_options)
            return 0;
    } else {
        n = g_selected_option - step;
        if (n < 0)
            return 0;
    }
    if (step === 0)
        return 0;
    print_selected_option_bullet(NO_SELECTED_BULLET);
    g_selected_option = n;
    print_selected_option_bullet(SELECTED_BULLET);
    await wait_menu_release();
    return 1;
}

/* The chosen option: GOTO it, or GOSUB returning to `ret`. */
async function take_option(sel, ret) {
    const o = g_options[sel & (MAXIMUM_OPTIONS - 1)];
    s_choosing = false;
    s_touch = -1;
    g_num_options = 0;
    await wait_menu_release();
    g_selected_option_value = o.value;
    if (o.gosub === 0)
        jump_to(o.addr, 0);
    else
        gosub_to(o.addr, 0, ret);
}

async function add_option(value_from_stack) {
    if (g_num_options >= MAXIMUM_OPTIONS)
        sys_error(2);
    let x = W.pos_x, y = W.pos_y;
    if (g_option_bullet_enabled) {
        [x, y] = await adjust_char_pos();
        put_8x8_char_at(NO_SELECTED_BULLET, x, y);
    }
    const o = g_options[g_num_options];
    o.x = x;
    o.y = y;
    o.value = value_from_stack ? pop() : g_num_options;
    g_num_options++;
    o.gosub = fetch();
    o.addr[0] = fetch();
    o.addr[1] = fetch();
    o.addr[2] = fetch();
}

/* WAITKEY and PAUSE: the bullet blinks until the select key (or the time). */
async function wait_with_bullet(timed) {
    const [x, y] = await adjust_char_pos_no_advance();
    put_8x8_char_at(WAIT_TO_KEY_BULLET, x, y);
    for (;;) {
        if (inkey_menu() & KEYPRESS_FIRE)
            break;
        if (timed) {
            ticks_update();
            if (!g_down_counter)
                break;
        }
        const c = WAIT_TO_KEY_BULLET + g_cycle_option;
        await halt();
        put_8x8_char_at(c, x, y);
    }
    put_8x8_char_at(32, x, y);
    W.pos_x = x;
    W.pos_y = y;
    await wait_menu_release();
    W.printed_lines = 0;
}

/* ------------------------------------------------------------ arrays -- */

/* The [len-1][data] record of the array in the operand at the PC: [bytes,
 * offset]. */
function array_at() {
    const b = fetch();
    const off = fetch16();
    if (b === ARR_RESIDENT_BANK)
        return [arr_pool(), off];
    return [chunk_get(b), off];
}

/* -------------------------------------------------------------- loop -- */

function option_state(n) {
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

function clamp_pos(x, y) {                  /* POS_ADJUST */
    if (y > SCR_ROWS - 1) y = SCR_ROWS - 1;
    if (x > SCR_COLS - 1) x = SCR_COLS - 1;
    return [x, y];
}

function clamp_rect(x, y, w, h) {           /* RECT_ADJUST */
    if (x + w >= SCR_COLS) w = SCR_COLS - x;
    if (y + h >= SCR_ROWS) h = SCR_ROWS - y;
    return [w, h];
}

/* BLIT: with POP_ALL_BLIT the source is clipped first; then the
 * destination: out of the screen, nothing; else the size is clipped. */
function blit(sx, sy, w, h, dx, dy, clip_source) {
    if (clip_source) {
        [sx, sy] = clamp_pos(sx, sy);
        [w, h] = clamp_rect(sx, sy, w, h);
    }
    if (dy > SCR_ROWS - 1 || dx > SCR_COLS - 1)
        return;
    [w, h] = clamp_rect(dx, dy, w, h);
    if (w <= 0 || h <= 0)
        return;
    scr_blit(sx, sy, w, h, dx, dy);
}

/* FADEOUT, as fixed in 1.7.1: clipped like FILLATTR. */
async function fadeout(x, y, w, h) {
    [x, y] = clamp_pos(x, y);
    [w, h] = clamp_rect(x, y, w, h);
    if (w <= 0 || h <= 0)
        return;
    for (let i = 0; i < 8; i++) {
        await halt();
        scr_fade_step(x, y, w, h);
    }
}

function fill_attr(x, y, w, h, a) {
    [x, y] = clamp_pos(x, y);
    [w, h] = clamp_rect(x, y, w, h);
    scr_fill_attr(x, y, w, h, a);
}

function put_attr(x, y, a, mask) {
    [x, y] = clamp_pos(x, y);
    scr_put_attr(x, y, a, mask);
}

/* A binary operator: p1 below, p2 on top. */
function binop(f) {
    const p2 = peek_stack(0), p1 = peek_stack(1);
    drop(1);
    s_stack[s_sp] = f(p1, p2);
}

/* Touch (or a click) on a menu: the page gives the option the player
 * touched (touch_option, while a CHOOSE waits). First the selection moves
 * there as with the keys (1: CHOOSE CHANGED calls its subroutine), then it
 * is chosen (2). Only on this target: the Spectrum has no touch. */
let s_touch = -1;
let s_choosing = false;

function touch_option(i) {
    if (s_choosing && i >= 0 && i < g_num_options)
        s_touch = i;
}

function touch_move() {
    if (s_touch < 0)
        return 0;
    if (s_touch >= g_num_options) {
        s_touch = -1;
        return 0;
    }
    if (s_touch !== g_selected_option) {
        print_selected_option_bullet(NO_SELECTED_BULLET);
        g_selected_option = s_touch;
        print_selected_option_bullet(SELECTED_BULLET);
        return 1;
    }
    s_touch = -1;
    return 2;
}

/* What a CHOOSE waits on: the options, where they are, and which one is
 * selected (for the page to know what a touch hits); null if none waits. */
function menu_state() {
    if (!s_choosing)
        return null;
    const options = [];
    for (let i = 0; i < g_num_options; i++)
        options.push({ x: g_options[i].x, y: g_options[i].y });
    return { options, selected: g_selected_option };
}

/* The keys or a touch: 2 chosen, 1 moved, 0 nothing. */
async function menu_input() {
    s_choosing = true;
    const t = touch_move();
    return t || await menu_move(inkey_menu());
}

async function choose_wait_loop(timed) {
    for (;;) {
        const r = await menu_input();
        if (r === 2)
            return false;
        if (r === 1 && timed)
            continue;
        if (timed) {
            ticks_update();
            if (!g_down_counter)
                return true;
        }
        if (r === 0)
            await animate_option_bullet();
    }
}

async function vm_run() {
    s_rnd_seed = g_frames;
    rnd_rounds(g_frames);
    load_chunk(0);
    s_pc = 0;

    for (;;) {
        /* A long stretch without waiting gives the page a moment. */
        if ((++s_ops & 0x3FFF) === 0)
            await PLAT.breathe();
        const byte = fetch();
        if (byte & 1) {
            await zxv_op(byte >> 1);
            continue;
        }
        const op = byte >> 1;
        let a, b, c, d, e;
        switch (op) {
        case 0x00:                          /* END */
            end_program();
            break;
        case 0x01:                          /* TEXT */
            s_pc = await print_token_str(s_code, s_pc);
            break;
        case 0x02: op_goto(); break;        /* GOTO */
        case 0x03:                          /* GOSUB */
            gosub_to(s_code.slice(s_pc, s_pc + 3), 0, s_pc + 3);
            break;
        case 0x04:                          /* RETURN */
            if (s_sp >= VM_STACK_SIZE)
                sys_error(9);
            a = [s_stack[s_sp], s_stack[s_sp + 2], s_stack[s_sp + 1]];
            s_sp += 3;
            jump_to(a, 0);
            break;
        case 0x0D:                          /* IF_GOTO */
            if (pop()) op_goto(); else s_pc += 3;
            break;
        case 0x0E:                          /* IF_N_GOTO */
            if (!pop()) op_goto(); else s_pc += 3;
            break;

        /* variables */
        case 0x0A: a = fetch(); FLAGS[a] = pop(); break;                /* POP_SET */
        case 0x47: a = fetch(); FLAGS[FLAGS[a]] = pop(); break;         /* POP_SET_DI */
        case 0x0B: push(fetch()); break;                                /* PUSH_D */
        case 0x0C: push(FLAGS[fetch()]); break;                         /* PUSH_I */
        case 0x48: push(FLAGS[FLAGS[fetch()]]); break;                  /* PUSH_DI */
        case 0x57: s_stack[s_sp] = FLAGS[s_stack[s_sp]]; break;         /* POP_PUSH_I */
        case 0x08: a = fetch(); FLAGS[a] = fetch(); break;              /* SET_D */
        case 0x09: a = fetch(); FLAGS[a] = FLAGS[fetch()]; break;       /* SET_I */
        case 0x46: a = fetch(); FLAGS[a] = FLAGS[FLAGS[fetch()]]; break;    /* SET_DI */

        /* operators */
        case 0x11: s_stack[s_sp] ^= 1; break;                           /* NOT */
        case 0x12: s_stack[s_sp] = ~s_stack[s_sp]; break;               /* NOT_B */
        case 0x13: binop((p1, p2) => p1 & p2); break;                   /* AND */
        case 0x14: binop((p1, p2) => p1 | p2); break;                   /* OR */
        case 0x15: binop((p1, p2) => (p1 + p2 > 255 ? 255 : p1 + p2)); break;   /* ADD */
        case 0x16: binop((p1, p2) => (p1 < p2 ? 0 : p1 - p2)); break;   /* SUB */
        case 0x17: binop((p1, p2) => +(p1 === p2)); break;              /* CP_EQ */
        case 0x18: binop((p1, p2) => +(p1 !== p2)); break;              /* CP_NE */
        case 0x19: binop((p1, p2) => +(p1 <= p2)); break;               /* CP_LE */
        case 0x1A: binop((p1, p2) => +(p1 >= p2)); break;               /* CP_ME */
        case 0x1B: binop((p1, p2) => +(p1 < p2)); break;                /* CP_LT */
        case 0x1C: binop((p1, p2) => +(p1 > p2)); break;                /* CP_MT */
        case 0x5C: binop((p1, p2) => (p1 >= p2 ? p1 : p2)); break;      /* MIN */
        case 0x5D: binop((p1, p2) => (p1 < p2 ? p1 : p2)); break;       /* MAX */
        case 0x72: binop((p1, p2) => (p2 >= 8 ? 0 : p1 >> p2)); break;  /* SHIFT_R */
        case 0x73: binop((p1, p2) => (p2 >= 8 ? 0 : (p1 << p2) & 0xFF)); break;     /* SHIFT_L */

        /* keyboard, random */
        case 0x30:                          /* INKEY */
            a = fetch();
            b = fetch();
            FLAGS[a] = b ? inkey_no_wait() : await inkey_wait();
            break;
        case 0x0F:                          /* PUSH_INKEY */
            b = fetch();
            push(b ? inkey_no_wait() : await inkey_wait());
            break;
        case 0x7D: {                        /* POP_CONFIG */
            const s = peek_stack(1), v = peek_stack(0);
            if (s < CONFIG_SIZE)
                g_config[s] = v;
            drop(2);
            break;
        }
        case 0x7E: push(kempston()); break;                             /* PUSH_KEMPSTON */
        case 0x10: push(random_byte(fetch())); break;                   /* PUSH_RANDOM */
        case 0x2D: a = fetch(); FLAGS[a] = random_byte(fetch()); break; /* RANDOM */
        case 0x43: {                        /* RANDOMIZE */
            const s = fetch16();
            rnd_rounds(s ? s : g_frames);
            break;
        }

        /* DATA */
        case 0x23:                          /* READ */
            if (s_data_ptr >= g_meta.data_len)
                s_data_ptr = 0;
            push(g_meta.data_len ? data_blob()[s_data_ptr] : 0);
            s_data_ptr = (s_data_ptr + 1) & 0xFFFF;
            break;
        case 0x27: s_data_ptr = fetch16(); break;                       /* RESTORE */
        case 0x28: push(+(s_data_ptr >= g_meta.data_len)); break;       /* DATAEND */

        /* text */
        case 0x07: b = fetch(); a = fetch(); set_cursor(b, a); break;   /* AT */
        case 0x44:                          /* POP_AT */
            a = pop(); if (a > SCR_ROWS - 1) a = SCR_ROWS - 1;
            b = pop(); if (b > SCR_COLS - 1) b = SCR_COLS - 1;
            set_cursor(b, a);
            break;
        case 0x05:                          /* MARGINS */
            a = fetch(); b = fetch(); c = fetch(); d = fetch();
            set_margins(a, b, c, d);
            set_backspace_margins_width();
            break;
        case 0x06: center(); break;                                     /* CENTER */
        case 0x1D: ATTR_P = ink(fetch(), ATTR_P); break;                /* INK_D */
        case 0x1E: ATTR_P = paper(fetch(), ATTR_P); break;              /* PAPER_D */
        case 0x25: ATTR_P = bright(fetch(), ATTR_P); break;             /* BRIGHT_D */
        case 0x26: ATTR_P = flash(fetch(), ATTR_P); break;              /* FLASH_D */
        case 0x1F: border(fetch()); break;                              /* BORDER_D */
        case 0x21: ATTR_P = ink(FLAGS[fetch()], ATTR_P); break;         /* INK_I */
        case 0x22: ATTR_P = paper(FLAGS[fetch()], ATTR_P); break;       /* PAPER_I */
        case 0x49: ATTR_P = ink(pop(), ATTR_P); break;                  /* POP_INK */
        case 0x4A: ATTR_P = paper(pop(), ATTR_P); break;                /* POP_PAPER */
        case 0x4C: ATTR_P = bright(pop(), ATTR_P); break;               /* POP_BRIGHT */
        case 0x4D: ATTR_P = flash(pop(), ATTR_P); break;                /* POP_FLASH */
        case 0x4B: border(pop()); break;                                /* POP_BORDER */
        case 0x20: await print_a_byte(fetch()); break;                  /* PRINT_D */
        case 0x24: await print_a_byte(FLAGS[fetch()]); break;           /* PRINT_I */
        case 0x4E: await print_a_byte(pop()); break;                    /* POP_PRINT */
        case 0x38: await put_var_char(fetch()); break;                  /* CHAR_D */
        case 0x4F: await put_var_char(FLAGS[fetch()]); break;           /* CHAR_I */
        case 0x50: await put_var_char(pop()); break;                    /* POP_CHAR */
        case 0x39:                          /* TAB */
        case 0x3A:                          /* REPCHAR */
            if (op === 0x39) {
                a = g_charset_offset + 32;
                b = fetch();
            } else {
                a = fetch();
                b = fetch();
            }
            for (let i = b ? b : 256; i > 0; i--)
                await put_var_char(a);
            break;
        case 0x45:                          /* NEWLINE */
            b = fetch();
            for (let i = b ? b : 256; i > 0; i--)
                await crlf();
            break;
        case 0x63:                          /* BACKSPACE */
            b = fetch();
            for (let i = b ? b : 256; i > 0; i--)
                await backspace();
            break;
        case 0x36: clear_win(); break;                                  /* CLEAR */
        case 0x37: g_wait_new_screen = fetch(); break;                  /* PAGEPAUSE */
        case 0x35: g_prt_interval = fetch16(); break;                   /* TYPERATE */
        case 0x77:                          /* WINDOW */
            select_window(fetch());
            set_backspace_margins_width();
            break;
        case 0x78:                          /* CHARSET */
            g_charset_offset = fetch() ? 0x80 : 0;
            g_width_backspace = char_width(g_charset_offset + 32);
            set_backspace_margins_width();
            break;
        case 0x58: FLAGS[fetch()] = W.pos_x >> 3; break;                /* SET_XPOS */
        case 0x59: FLAGS[fetch()] = W.pos_y; break;                     /* SET_YPOS */
        case 0x5A: push(W.pos_x >> 3); break;                           /* PUSH_XPOS */
        case 0x5B: push(W.pos_y); break;                                /* PUSH_YPOS */

        /* waits */
        case 0x31:                          /* WAIT */
            g_down_counter = fetch16();
            for (;;) {
                ticks_update();
                scr_flash_update();
                if (!g_down_counter)
                    break;
                await halt();
            }
            break;
        case 0x2F: await wait_with_bullet(false); break;                /* WAITKEY */
        case 0x32:                          /* PAUSE */
            g_down_counter = fetch16();
            await wait_with_bullet(true);
            break;

        /* menus */
        case 0x2E: await add_option(false); break;                      /* OPTION */
        case 0x76: await add_option(true); break;                       /* POP_VAL_OPTION */
        case 0x6F: g_num_options = 0; break;                            /* CLEAR_OPTIONS */
        case 0x6E: push(option_state(fetch())); break;                  /* PUSH_OPTION_ST */
        case 0x60:                          /* MENUCONFIG */
            g_incr_x_option = fetch();
            g_incr_y_option = fetch();
            g_default_option = fetch();
            g_option_bullet_enabled = fetch();
            break;
        case 0x61:                          /* POP_MENUCONFIG */
            g_option_bullet_enabled = peek_stack(0);
            g_default_option = peek_stack(1);
            g_incr_y_option = peek_stack(2);
            g_incr_x_option = peek_stack(3);
            drop(4);
            break;
        case 0x33: {                        /* CHOOSE */
            const self = s_pc;
            g_selected_option = g_default_option;
            if (!g_num_options)
                sys_error(3);
            print_selected_option_bullet(SELECTED_BULLET);
            await choose_wait_loop(false);
            await take_option(g_selected_option, self);
            break;
        }
        case 0x34: {                        /* CHOOSE_W */
            g_down_counter = fetch16();
            for (let i = 0; i < 4; i++)
                s_timeout_option[i] = fetch();
            const self = s_pc;
            g_selected_option = g_default_option;
            if (!g_num_options)
                sys_error(3);
            print_selected_option_bullet(SELECTED_BULLET);
            if (await choose_wait_loop(true)) {
                s_choosing = false;
                s_touch = -1;
                g_selected_option = 0xFF;
                g_selected_option_value = 0xFF;
                g_num_options = 0;
                await wait_menu_release();
                if (s_timeout_option[0] === 0)
                    jump_to(s_timeout_option, 1);
                else
                    gosub_to(s_timeout_option, 1, self);
            } else {
                await take_option(g_selected_option, self);
            }
            break;
        }
        case 0x6D: {                        /* CHOOSE_CH */
            if (!g_return_from_choose_ch) {
                g_return_from_choose_ch = 1;
                const opaddr = s_pc - 1;    /* back to this opcode */
                g_choose_ch_ret[0] = s_chunk;
                g_choose_ch_ret[1] = opaddr & 0xFF;
                g_choose_ch_ret[2] = opaddr >> 8;
                for (let i = 0; i < 3; i++)
                    s_choose_ch_label[i] = fetch();
                g_selected_option = g_default_option;
                s_choose_ch_self = s_pc;
                /* the "on change" subroutine, returning to this opcode */
                push_frame(g_choose_ch_ret[0], opaddr);
                jump_to(s_choose_ch_label, 0);
                break;
            }
            if (!g_num_options)
                sys_error(3);
            print_selected_option_bullet(SELECTED_BULLET);
            let r;
            for (;;) {
                r = await menu_input();
                if (r)
                    break;
                await animate_option_bullet();
            }
            if (r === 1) {
                /* moved: call the "on change" subroutine again (the menu
                 * waits no more until it comes back) */
                s_choosing = false;
                const opaddr = g_choose_ch_ret[1] | (g_choose_ch_ret[2] << 8);
                push_frame(g_choose_ch_ret[0], opaddr);
                jump_to(s_choose_ch_label, 0);
                break;
            }
            g_return_from_choose_ch = 0;
            await take_option(g_selected_option, s_choose_ch_self);
            break;
        }

        /* attributes */
        case 0x69:                          /* FADEOUT */
            a = fetch(); b = fetch(); c = fetch(); d = fetch();
            await fadeout(a, b, c, d);
            break;
        case 0x6A:                          /* FILLATTR */
            a = fetch(); b = fetch(); c = fetch(); d = fetch(); e = fetch();
            fill_attr(a, b, c, d, e);
            break;
        case 0x75:                          /* POP_FILLATTR */
            e = peek_stack(0); d = peek_stack(1); c = peek_stack(2);
            b = peek_stack(3); a = peek_stack(4);
            drop(5);
            fill_attr(a, b, c, d, e);
            break;
        case 0x6B:                          /* PUTATTR */
            d = fetch(); e = fetch(); a = fetch(); b = fetch();
            put_attr(a, b, d, e);
            break;
        case 0x6C:                          /* POP_PUTATTR */
            a = fetch(); b = fetch();
            e = peek_stack(0); d = peek_stack(1);
            drop(2);
            put_attr(a, b, d, e);
            break;
        case 0x74:                          /* POP_ALL_PUTATTR */
            b = peek_stack(0); a = peek_stack(1); e = peek_stack(2); d = peek_stack(3);
            drop(4);
            put_attr(a, b, d, e);
            break;
        case 0x70:                          /* PUSH_GET_ATTR */
            b = pop(); a = pop();
            [a, b] = clamp_pos(a, b);
            push(scr_get_attr(a, b));
            break;

        /* arrays */
        case 0x79: a = fetch(); s_pc += a + 1; break;                   /* SKIP_ARRAY */
        case 0x7A: {                        /* PUSH_VAL_ARRAY */
            const [p, o] = array_at();
            const i = s_stack[s_sp];
            if (i > p[o])
                sys_error(7);
            s_stack[s_sp] = p[o + 1 + i];
            break;
        }
        case 0x7B: {                        /* POP_VAL_ARRAY */
            const [p, o] = array_at();
            const i = peek_stack(0);
            if (i > p[o])
                sys_error(7);
            p[o + 1 + i] = peek_stack(1);
            drop(2);
            break;
        }
        case 0x7C: {                        /* PUSH_LEN_ARRAY */
            const [p, o] = array_at();
            push(p[o]);
            break;
        }

        /* save */
        case 0x65: b = fetch(); c = fetch(); ramsave(b, c); break;      /* RAMSAVE */
        case 0x64: b = fetch(); c = fetch(); ramload(b, c); break;      /* RAMLOAD */
        case 0x67:                          /* POP_SLOT_SAVE */
            a = pop(); b = fetch(); c = fetch();
            do_save(a, b, c);
            break;
        case 0x66: do_load(pop()); break;                               /* POP_SLOT_LOAD */
        case 0x68: push(g_last_save_result); break;                     /* PUSH_SAVE_RESULT */
        case 0x62: push(1); break;                                      /* PUSH_IS_DISK */

        /* pictures */
        case 0x29: img_load(fetch()); break;                            /* PICTURE_D */
        case 0x2B: img_load(FLAGS[fetch()]); break;                     /* PICTURE_I */
        case 0x51: img_load(pop()); break;                              /* POP_PICTURE */
        case 0x2A: if (fetch()) scr_display(); break;                   /* DISPLAY_D */
        case 0x2C: if (FLAGS[fetch()]) scr_display(); break;            /* DISPLAY_I */
        case 0x52: if (pop()) scr_display(); break;                     /* POP_DISPLAY */
        case 0x5E:                          /* BLIT */
            a = fetch(); b = fetch(); c = fetch(); d = fetch();
            e = fetch();
            blit(a, b, c, d, e, fetch(), false);
            break;
        case 0x5F: {                        /* POP_BLIT */
            a = fetch(); b = fetch(); c = fetch(); d = fetch();
            const dy = peek_stack(0), dx = peek_stack(1);
            drop(2);
            blit(a, b, c, d, dx, dy, false);
            break;
        }
        case 0x71: {                        /* POP_ALL_BLIT */
            const dy = peek_stack(0), dx = peek_stack(1);
            d = peek_stack(2); c = peek_stack(3); b = peek_stack(4); a = peek_stack(5);
            drop(6);
            blit(a, b, c, d, dx, dy, true);
            break;
        }

        /* music, effects */
        case 0x3D: snd_track(fetch()); break;                           /* TRACK_D */
        case 0x3E: snd_track(FLAGS[fetch()]); break;                    /* TRACK_I */
        case 0x54: snd_track(pop()); break;                             /* POP_TRACK */
        case 0x3F: snd_play(fetch()); break;                            /* PLAY_D */
        case 0x40: snd_play(FLAGS[fetch()]); break;                     /* PLAY_I */
        case 0x55: snd_play(pop()); break;                              /* POP_PLAY */
        case 0x41: snd_loop(fetch()); break;                            /* LOOP_D */
        case 0x42: snd_loop(FLAGS[fetch()]); break;                     /* LOOP_I */
        case 0x56: snd_loop(pop()); break;                              /* POP_LOOP */
        case 0x3B: await snd_sfx(fetch()); break;                       /* SFX_D */
        case 0x3C: await snd_sfx(FLAGS[fetch()]); break;                /* SFX_I */
        case 0x53: await snd_sfx(pop()); break;                         /* POP_SFX */

        case 0x7F: {                        /* EXTERN */
            /* [bank, lo, hi, as value]: bank NATIVE_BANK and the index of
             * the routine in the bank "nat" (natives.js). */
            const bk = fetch();
            const index = fetch16();
            const as_value = fetch();
            if (bk !== NATIVE_BANK)
                sys_error(6);
            const r = await native_call(index);
            if (as_value === 1)
                push(r);
            break;
        }

        default:
            sys_error(6);
        }
    }
}
