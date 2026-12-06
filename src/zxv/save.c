/*
 * Choose Your Destiny - runtime for ZX-V: RAMSAVE, RAMLOAD, SAVE and LOAD.
 *
 * Port of savegame_esxdos.asm: the same record (SAVE_START..SAVE_END of
 * vars.asm), the same CRC and the same file names (NNN.SAV, NNN the slot),
 * in the current folder of the SD card. A saved game is the same file as on
 * the esxdos target.
 *
 * As in the engine, SAVE_FLAGS is shared: RAMSAVE keeps its copy there, and
 * SAVE and LOAD go through it.
 */
#include "cyd.h"

/* SAVE_START: GAME_ID(16) SLOT NVARS ORIGIN FLAGS(256) CHECKSUM(2) */
#define SAVE_SIZE   (16 + 1 + 1 + 1 + 256 + 2)

static uint8_t s_save[SAVE_SIZE];
#define SAVE_GAME_ID    (s_save + 0)
#define SAVE_SLOT       s_save[16]
#define SAVE_NVARS      s_save[17]
#define SAVE_ORIGIN     s_save[18]
#define SAVE_FLAGS      (s_save + 19)

uint8_t g_last_save_result = 0xFF;

/* CHK_RAMLOAD_PARAMETERS: from variable b, c of them; 0 = up to the end
 * (256 - b); 0, 0 = all. */
static void check_params(int *b, int *c)
{
    if (*b == 0 && *c == 0)
        return;
    if (*c == 0 || *b + *c > 255)
        *c = (256 - *b) & 0xFF;
}

/* COPY_FLAGS: c variables from b (c = 0: 256). */
static void copy_flags(uint8_t *dst, const uint8_t *src, int b, int c)
{
    int n = c ? c : 256;
    for (int i = 0; i < n && b + i < 256; i++)
        dst[b + i] = src[b + i];
}

static void ramsave_raw(int b, int c)
{
    for (int i = 0; i < 256; i++)
        SAVE_FLAGS[i] = 0;
    copy_flags(SAVE_FLAGS, FLAGS, b, c);
}

void ramsave(int b, int c)
{
    check_params(&b, &c);
    ramsave_raw(b, c);
}

void ramload(int b, int c)
{
    check_params(&b, &c);
    copy_flags(FLAGS, SAVE_FLAGS, b, c);
}

/* CRC16 of the engine: CCITT, 0x1021, from 0xFFFF. */
static uint16_t crc16(const uint8_t *p, int n)
{
    uint16_t hl = 0xFFFF;
    while (n--) {
        hl ^= (uint16_t)(*p++ << 8);
        for (int i = 0; i < 8; i++)
            hl = (uint16_t)(hl & 0x8000 ? (hl << 1) ^ 0x1021 : hl << 1);
    }
    return hl;
}

/* BUILD_FILENAME: the slot with three digits, and .SAV */
static void file_name(char *name, int slot)
{
    name[0] = (char)('0' + slot / 100);
    name[1] = (char)('0' + slot / 10 % 10);
    name[2] = (char)('0' + slot % 10);
    name[3] = '.';
    name[4] = 'S';
    name[5] = 'A';
    name[6] = 'V';
    name[7] = 0;
}

void do_save(int slot, int b, int c)
{
    check_params(&b, &c);
    SAVE_SLOT = (uint8_t)slot;
    SAVE_NVARS = (uint8_t)c;
    SAVE_ORIGIN = (uint8_t)b;
    ramsave_raw(b, c);
    for (int i = 0; i < 16; i++)
        SAVE_GAME_ID[i] = g_meta->game_id[i];
    uint16_t crc = crc16(s_save, SAVE_SIZE - 2);
    s_save[SAVE_SIZE - 2] = (uint8_t)crc;
    s_save[SAVE_SIZE - 1] = (uint8_t)(crc >> 8);
    char name[8];
    file_name(name, slot);
    int f = zxv_file_open(name, ZXV_O_WRITE | ZXV_O_CREATE | ZXV_O_TRUNC);
    if (f < 0) {
        g_last_save_result = 1;
        return;
    }
    int n = zxv_file_write(f, s_save, SAVE_SIZE);
    int r = zxv_file_close(f);
    g_last_save_result = (n == SAVE_SIZE && r >= 0) ? 0 : 1;
}

void do_load(int slot)
{
    char name[8];
    file_name(name, slot);
    int f = zxv_file_open(name, ZXV_O_READ);
    if (f < 0) {
        g_last_save_result = 1;
        return;
    }
    int n = zxv_file_read(f, s_save, SAVE_SIZE);
    int r = zxv_file_close(f);
    if (n != SAVE_SIZE || r < 0) {
        g_last_save_result = 1;
        return;
    }
    uint16_t crc = crc16(s_save, SAVE_SIZE - 2);
    if (s_save[SAVE_SIZE - 2] != (uint8_t)crc || s_save[SAVE_SIZE - 1] != (uint8_t)(crc >> 8)) {
        g_last_save_result = 4;
        return;
    }
    for (int i = 0; i < 16; i++)
        if (SAVE_GAME_ID[i] != g_meta->game_id[i]) {
            g_last_save_result = 2;
            return;
        }
    if (SAVE_SLOT != (uint8_t)slot) {
        g_last_save_result = 3;
        return;
    }
    /* RAMLOAD with the saved range (BC = NVARS, ORIGIN: C = count, B = from) */
    copy_flags(FLAGS, SAVE_FLAGS, SAVE_ORIGIN, SAVE_NVARS);
    g_last_save_result = 0;
}
