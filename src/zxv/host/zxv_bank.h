/* Choose Your Destiny - runtime for ZX-V: the banks, from a PC (host.c). */
#ifndef ZXV_BANK_H
#define ZXV_BANK_H
#include <stdint.h>
int zxv_bank_load(const char *name, void *dst, uint32_t max);
int zxv_bank_size(const char *name);
#endif
