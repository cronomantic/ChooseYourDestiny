/*
 * Choose Your Destiny - runtime for ZX-V: keyboard and joystick.
 *
 * ZX-V keeps the Spectrum keyboard matrix (ZXV_I_KEYROWS, spec §6.2), with
 * the PC keys mapped onto it, so INKEY is the Spectrum ROM's KEY_SCAN,
 * K_TEST and K_DECODE in 'L' mode, as inkey.asm does: the same codes as on
 * the Spectrum (cursor keys 8-11, ENTER 13, CAPS SHIFT for capitals...).
 */
#include "cyd.h"

#define KEYROWS ((volatile uint8_t *)(uintptr_t)ZXV_I_KEYROWS)

/* MENUJOY (0 none, 1 Sinclair 1, 2 Sinclair 2, 3 cursor) and MENUKEY. */
uint8_t g_config[CONFIG_SIZE] = { 0, 'q', 'a', 'o', 'p', ' ' };

static const uint8_t KEYTABLE_A[] = {
    0x42, 0x48, 0x59, 0x36, 0x35, 0x54, 0x47, 0x56,
    0x4E, 0x4A, 0x55, 0x37, 0x34, 0x52, 0x46, 0x43,
    0x4D, 0x4B, 0x49, 0x38, 0x33, 0x45, 0x44, 0x58,
    0x0E, 0x4C, 0x4F, 0x39, 0x32, 0x57, 0x53, 0x5A,
    0x20, 0x0D, 0x50, 0x30, 0x31, 0x51, 0x41,
};
static const uint8_t KEYTABLE_D[] = {   /* CAPS SHIFT + digit */
    0x0C, 0x07, 0x06, 0x04, 0x05, 0x08, 0x0A, 0x0B, 0x09, 0x0F,
};
static const uint8_t KEYTABLE_E[] = {   /* SYMBOL SHIFT + letter */
    0xE2, 0x2A, 0x3F, 0xCD, 0xC8, 0xCC, 0xCB, 0x5E,
    0xAC, 0x2D, 0x2B, 0x3D, 0x2E, 0x2C, 0x3B, 0x22,
    0xC7, 0x3C, 0xC3, 0x3E, 0xC5, 0x2F, 0xC9, 0x60,
    0xC6, 0x3A,
};

/* KEY_SCAN (ROM $028E). Returns 1 (Z) if the keys make a valid
 * combination: D = the shift key ($27 CAPS, $18 SYMBOL, $FF none),
 * E = the other key. */
static int key_scan(int *pd, int *pe)
{
    int l = 0x2F, d = 0xFF, e = 0xFF;
    for (int row = 0; row < 8; row++, l--) {
        int h = (~KEYROWS[row]) & 0x1F;
        if (!h)
            continue;
        int a = l;
        for (;;) {
            d = (d + 1) & 0xFF;
            if (d != 0)
                return 0;               /* three keys */
            int carry;
            do {
                a = (a - 8) & 0xFF;
                carry = h & 1;
                h >>= 1;
            } while (!carry);
            d = e;
            e = a;
            if (!h)
                break;
        }
    }
    *pd = d;
    *pe = e;
    if (d == 0xFF)
        return 1;
    if (d == 0x27 || d == 0x18)
        return 1;
    *pd = e;
    *pe = d;
    return e == 0x18;
}

int inkey(void)
{
    int d, e;
    if (!key_scan(&d, &e))
        return 0;
    /* K_TEST (ROM $031E) */
    int b = d;
    if (e >= 0x27)
        return 0;
    if (e == 0x18 && (b & 0x80))
        return 0;
    int a = KEYTABLE_A[e];
    /* K_DECODE (ROM $0333), mode 'L', CAPS LOCK off */
    if (a < 0x3A) {
        if (a < '0')
            return a;
        if (b == 0xFF)
            return a;
        if (b == 0x27)                  /* CAPS SHIFT */
            return KEYTABLE_D[a - '0'];
        a -= 0x10;                      /* SYMBOL SHIFT */
        if (a == 0x22)
            return '@';
        if (a == 0x20)
            return '_';
        return a;
    }
    if (b == 0x18)                      /* SYMBOL SHIFT */
        return KEYTABLE_E[a - 'A'];
    if (b == 0x27)                      /* CAPS SHIFT: capital */
        return a;
    return a + 0x20;
}

int inkey_wait(void)
{
    int c;
    for (;;) {
        do {
            ticks_update();
            scr_flash_update();
            c = inkey();
        } while (!c);
        int ok = 1;
        for (int i = 0; i < 10 && ok; i++) {
            int k;
            do
                k = inkey();
            while (!k);
            if (k != c)
                ok = 0;
        }
        if (ok)
            break;
    }
    while (inkey()) {
        ticks_update();
        scr_flash_update();
    }
    return c;
}

int inkey_no_wait(void)
{
    for (;;) {
        int c = inkey();
        if (!c)
            return 0;
        int i;
        for (i = 0; i < 10; i++) {
            int k = inkey();
            if (!k)
                return 0;
            if (k != c)
                break;
        }
        if (i == 10)
            return c;
    }
}

int kempston(void)
{
    uint32_t j = zxv_joy_read(0);
    if (!(j & ZXV_JOY_CONNECTED))
        return 0;
    int b = (int)(j & 0x0F);
    if (j & (ZXV_JOY_FIRE1 | ZXV_JOY_FIRE2 | ZXV_JOY_FIRE3 | ZXV_JOY_FIRE4))
        b |= KEYPRESS_FIRE;
    if ((b & 0x03) == 0x03 || (b & 0x0C) == 0x0C)
        return 0;
    return b;
}

static const uint8_t MENU_MASKS[5] = {
    KEYPRESS_UP, KEYPRESS_DOWN, KEYPRESS_LEFT, KEYPRESS_RIGHT, KEYPRESS_FIRE,
};
static const uint8_t JOY_KEYS[3][5] = {
    { '9', '8', '6', '7', '0' },        /* Sinclair 1 */
    { '4', '3', '1', '2', '5' },        /* Sinclair 2 */
    { '7', '6', '5', '8', '0' },        /* cursor */
};

static int menu_keys_match(int a, const uint8_t *keys)
{
    int c = 0;
    for (int i = 0; i < 5; i++)
        if (a == keys[i])
            c |= MENU_MASKS[i];
    return c;
}

/* INKEY_MENU: xxxKUDLR from the keys and the joystick. */
int inkey_menu(void)
{
    int c = 0;
    int a = inkey();
    ticks_update();
    scr_flash_update();
    if (a) {
        if (a == 0x09) c = KEYPRESS_RIGHT;
        else if (a == 0x08) c = KEYPRESS_LEFT;
        else if (a == 0x0A) c = KEYPRESS_DOWN;
        else if (a == 0x0B) c = KEYPRESS_UP;
        else if (a == 13) c = KEYPRESS_FIRE;
        else {
            c = menu_keys_match(a, &g_config[1]);
            int t = g_config[0] - 1;
            if (t >= 0 && t < 3)
                c |= menu_keys_match(a, JOY_KEYS[t]);
        }
    }
    return c | kempston();
}
