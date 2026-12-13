# Choose Your Destiny - runtime for ZX-V.
#
# Builds the CYD virtual machine for ZX-V with its C SDK. The result, the
# bare runtime (a .zxv without an adventure), is what the compiler packs the
# adventures onto (target zxv): the authors don't need this toolchain.
#
#   make                       build/cyd_zxv.zxv
#   make ZXV_SDK=path/to/sdk   another copy of the ZX-V SDK
#   make install               copies it next to the compiler
#   make host                  the same runtime for the PC (tests/test_zxv.py)
#
# The SDK is the one of ZX-V's public repository, a submodule in
# external/ZX-V (git submodule update --init external/ZX-V).

ZXV_SDK ?= ../../external/ZX-V/sdk
CROSS   ?= riscv64-unknown-elf-
CC      := $(CROSS)gcc
PYTHON  ?= python

MARCH   ?= rv32imac_zicsr_zifencei_zba_zbb_zbs_zbkb_zcb
CFLAGS  := -march=$(MARCH) -mabi=ilp32 -O2 -g -Wall -Wextra -std=gnu11 \
           -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns \
           -ffunction-sections -fdata-sections -I$(ZXV_SDK)/include
LDFLAGS := -nostdlib -nostartfiles -static -T $(ZXV_SDK)/zxv.ld -Wl,--gc-sections \
           -Wl,--no-warn-rwx-segments

SOURCES := main.c vm.c text.c screen.c input.c zx0.c save.c sound.c wyz.c natives.c
SDK_SRC := $(ZXV_SDK)/crt0.S $(ZXV_SDK)/zxvlib.c $(ZXV_SDK)/zxvbank.c
# The music library, PT3 only (ZXV_MUSIC_BIT(ZXV_MUSIC_PT3) = 2), with its
# state in sound.c (MUS_STATE_EXTERN) so LOOP can change while it plays.
MUSIC_SRC := $(addprefix $(ZXV_SDK)/music/,music.c core.c afx.c pt3.c pt3tab.c zxm.c)
MUSIC_DEFS := -DZXV_MUSIC_FORMATS=0x86 -DMUS_STATE_EXTERN -I$(ZXV_SDK)/music

all: build/cyd_zxv.zxv

build:
	mkdir -p build

build/cyd_zxv.elf: $(SOURCES) cyd.h | build
	$(CC) $(CFLAGS) $(MUSIC_DEFS) $(LDFLAGS) $(SDK_SRC) $(MUSIC_SRC) $(SOURCES) -lgcc -o $@

build/cyd_zxv.zxv: build/cyd_zxv.elf
	$(PYTHON) $(ZXV_SDK)/tools/elf2zxv.py $< $@ --name "CYD"

install: build/cyd_zxv.zxv
	cp build/cyd_zxv.zxv ../cydc/cydc/zxv/cyd_zxv.zxv

clean:
	rm -rf build

.PHONY: all install clean

# The runtime on the development machine (host/host.c), for fast tests:
# build/cyd_host.exe on Windows, build/cyd_host elsewhere (tests/test_zxv.py).
HOST_CC ?= gcc
ifeq ($(OS),Windows_NT)
HOST_EXE := build/cyd_host.exe
else
HOST_EXE := build/cyd_host
endif
$(HOST_EXE): $(SOURCES) cyd.h host/host.c host/zxv_api.h host/zxv_bank.h | build
	$(HOST_CC) -O1 -g -Wall -Wextra -std=gnu11 -DCYD_HOST -Ihost -I$(ZXV_SDK)/include -I$(ZXV_SDK)/music \
	    $(SOURCES) host/host.c $(ZXV_SDK)/lib/inflate.c -o $@

host: $(HOST_EXE)

.PHONY: host
