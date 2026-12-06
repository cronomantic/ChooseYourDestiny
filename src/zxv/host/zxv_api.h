/*
 * Choose Your Destiny - runtime for ZX-V: the SDK as seen from a PC.
 *
 * A stand-in for the ZX-V SDK headers so the runtime can be built and run on
 * the development machine (host.c): fast, deterministic tests of the VM
 * without the emulator. Only what the runtime uses. Not the real SDK.
 */
#ifndef ZXV_API_H
#define ZXV_API_H

#include <stdint.h>
#include <stddef.h>

extern uint32_t host_vram[2][96 * 1024 / 4];
extern volatile uint8_t host_border;
extern volatile uint32_t host_sysflags;
extern volatile uint8_t host_keyrows[8];
extern volatile uint8_t host_mode;
extern volatile uint16_t host_palette[4][16];

#define ZXV_VRAM0_BASE          ((uintptr_t)host_vram[0])
#define ZXV_VRAM1_BASE          ((uintptr_t)host_vram[1])
#define ZXV_V_BORDER            ((uintptr_t)&host_border)
#define ZXV_V_MODE              ((uintptr_t)&host_mode)
#define ZXV_PALETTE(t)          ((uintptr_t)host_palette[t])
#define ZXV_SV_SYSFLAGS         ((uintptr_t)&host_sysflags)
#define ZXV_SYSF_LINK_BUSY      0x01u
#define ZXV_I_KEYROWS           ((uintptr_t)host_keyrows)

#define ZXV_JOY_RIGHT           0x0001u
#define ZXV_JOY_LEFT            0x0002u
#define ZXV_JOY_DOWN            0x0004u
#define ZXV_JOY_UP              0x0008u
#define ZXV_JOY_FIRE1           0x0010u
#define ZXV_JOY_FIRE2           0x0020u
#define ZXV_JOY_FIRE3           0x0040u
#define ZXV_JOY_FIRE4           0x0200u
#define ZXV_JOY_CONNECTED       0x8000u

#define ZXV_E_NOENT             (-1)
#define ZXV_E_FORMAT            (-14)
#define ZXV_E_RANGE             (-15)

#define ZXV_O_READ              0x01u
#define ZXV_O_WRITE             0x02u
#define ZXV_O_CREATE            0x04u
#define ZXV_O_TRUNC             0x08u

int zxv_file_open(const char *name, uint32_t flags);
int zxv_file_read(int f, void *buf, uint32_t n);
int zxv_file_write(int f, const void *buf, uint32_t n);
int zxv_file_close(int f);

void zxv_beeper_event_at(uint32_t t_us, int level);
void zxv_ay_event(uint32_t t_us, int reg, int val);

/* The sample channels (spec 5.6): on the PC, written to OUT.ppm.snd. */
#define ZXV_OK                  0
#define ZXV_SMP_PCM8            0
#define ZXV_SMP_ADPCM           1
int zxv_smp_upload(uint32_t dst, const void *src, uint32_t len);
int zxv_smp_define(int slot, uint32_t addr, int fmt, uint32_t len, uint32_t loop);
static inline uint32_t zxv_smp_step(uint32_t sample_hz) { return (uint32_t)(((uint64_t)sample_hz << 16) / 48000u); }

uint32_t zxv_time_us(void);
void zxv_set_frame_hook(void (*fn)(void));
void zxv_wait_vblank(void);
void zxv_set_mode(int mode);
void zxv_set_page(int page);
uint32_t zxv_joy_read(int n);
void zxv_report_error(int code, const char *msg);
void zxv_exit_to_basic(int code);

#endif
