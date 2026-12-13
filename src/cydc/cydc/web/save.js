/*
 * Choose Your Destiny - the interpreter for the web: RAMSAVE, RAMLOAD, SAVE
 * and LOAD.
 *
 * Port of src/zxv/save.c (savegame_esxdos.asm): the same record, the same
 * CRC and the same names (NNN.SAV), kept by the page (localStorage in a
 * browser). SAVE_FLAGS is shared: RAMSAVE keeps its copy there, and SAVE and
 * LOAD go through it.
 */

/* SAVE_START: GAME_ID(16) SLOT NVARS ORIGIN FLAGS(256) CHECKSUM(2) */
const SAVE_SIZE = 16 + 1 + 1 + 1 + 256 + 2;
const s_save = new Uint8Array(SAVE_SIZE);
const SAVE_FLAGS = s_save.subarray(19, 19 + 256);
let g_last_save_result = 0xFF;

/* CHK_RAMLOAD_PARAMETERS: from variable b, c of them; 0 = up to the end;
 * 0, 0 = all. Returns [b, c]. */
function check_params(b, c) {
    if (b === 0 && c === 0)
        return [b, c];
    if (c === 0 || b + c > 255)
        c = (256 - b) & 0xFF;
    return [b, c];
}

/* COPY_FLAGS: c variables from b (c = 0: 256). */
function copy_flags(dst, src, b, c) {
    const n = c ? c : 256;
    for (let i = 0; i < n && b + i < 256; i++)
        dst[b + i] = src[b + i];
}

function ramsave_raw(b, c) {
    SAVE_FLAGS.fill(0);
    copy_flags(SAVE_FLAGS, FLAGS, b, c);
}

function ramsave(b, c) {
    [b, c] = check_params(b, c);
    ramsave_raw(b, c);
}

function ramload(b, c) {
    [b, c] = check_params(b, c);
    copy_flags(FLAGS, SAVE_FLAGS, b, c);
}

/* CRC16 of the engine: CCITT, 0x1021, from 0xFFFF. */
function crc16(p, n) {
    let hl = 0xFFFF;
    for (let i = 0; i < n; i++) {
        hl ^= p[i] << 8;
        for (let j = 0; j < 8; j++)
            hl = (hl & 0x8000) ? ((hl << 1) ^ 0x1021) & 0xFFFF : (hl << 1) & 0xFFFF;
    }
    return hl;
}

function save_name(slot) {
    return String(slot).padStart(3, "0") + ".SAV";
}

/* The adventure's GAME_ID as text: the page keeps the saved games of each
 * adventure apart. */
function game_id_str() {
    let s = "";
    for (const b of g_meta.game_id) {
        if (!b)
            break;
        s += String.fromCharCode(b);
    }
    return s;
}

function do_save(slot, b, c) {
    [b, c] = check_params(b, c);
    s_save[16] = slot;
    s_save[17] = c;
    s_save[18] = b;
    ramsave_raw(b, c);
    s_save.set(g_meta.game_id, 0);
    const crc = crc16(s_save, SAVE_SIZE - 2);
    s_save[SAVE_SIZE - 2] = crc & 0xFF;
    s_save[SAVE_SIZE - 1] = crc >> 8;
    let ok = false;
    try {
        ok = PLAT.save_write(save_name(slot), s_save.slice(), game_id_str()) !== false;
    } catch (e) {
        ok = false;
    }
    g_last_save_result = ok ? 0 : 1;
}

function do_load(slot) {
    let data = null;
    try {
        data = PLAT.save_read(save_name(slot), game_id_str());
    } catch (e) {
        data = null;
    }
    if (!data || data.length !== SAVE_SIZE) {
        g_last_save_result = 1;
        return;
    }
    s_save.set(data);
    const crc = crc16(s_save, SAVE_SIZE - 2);
    if (s_save[SAVE_SIZE - 2] !== (crc & 0xFF) || s_save[SAVE_SIZE - 1] !== (crc >> 8)) {
        g_last_save_result = 4;
        return;
    }
    for (let i = 0; i < 16; i++)
        if (s_save[i] !== g_meta.game_id[i]) {
            g_last_save_result = 2;
            return;
        }
    if (s_save[16] !== (slot & 0xFF)) {
        g_last_save_result = 3;
        return;
    }
    copy_flags(FLAGS, SAVE_FLAGS, s_save[18], s_save[17]);
    g_last_save_result = 0;
}
