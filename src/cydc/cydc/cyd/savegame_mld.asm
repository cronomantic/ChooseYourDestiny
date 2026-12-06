; ==============================================================================
; Choose Your Destiny - Dandanator MLD savegame backend
; ==============================================================================

; 4KB EEPROM sectors for the save slots: the ROM generator gives the game four
; free sectors and writes them in the footer of the MLD (MLD_SECTOR_IDS).
SAVE_SECTOR_SIZE    EQU $1000
SAVE_SLOTS_MASK     EQU %00000011

; 4KB scratch buffer for building/reading an EEPROM save sector. On MLD there is
; no disk image-staging PIC_BUFFER (that is +3-only), so the save uses this
; dedicated buffer at the very top of RAM ($F000-$FFFF); everything below (down to
; the end of the interpreter) is free for the array pool. Size = SAVE_SECTOR_SIZE.
DAN_SAVE_BUFFER     EQU $F000

; B <- Start flag
; C <- Number of flags to save
CHK_RAMLOAD_PARAMETERS:
    ld a, c
    or b
    ret z
    ld a, c
    or a
    jr z, 1f
    ld a, b
    add a, c
    ret nc
1:  xor a
    sub b
    ld c, a
    ret

; B <- Start flag
; C <- Number of flags to load
RAMLOAD:
    ld hl, SAVE_FLAGS
    ld de, FLAGS
    jr COPY_FLAGS

; B <- Start flag
; C <- Number of flags to save
RAMSAVE:
    exx
    ld hl, SAVE_FLAGS
    ld de, SAVE_FLAGS+1
    ld bc, 255
    xor a
    ld (hl), a
    ldir
    exx
    ld hl, FLAGS
    ld de, SAVE_FLAGS
COPY_FLAGS:
    ld a, b
    or a
    jr z, 2f
1:  inc hl
    inc de
    djnz 1b
2:  ld a, c
    or a
    jr nz, 3f
    inc b
3:  ldir
    ret

CRC16:
    PUSH BC
    PUSH DE
    PUSH AF
    LD HL,$FFFF
    PUSH BC
.CRC16_Read:
    LD A,(DE)
    INC DE
    XOR H
    LD H,A
    LD B,8
.CRC16_CrcByte:
    ADD HL,HL
    JR NC, .CRC16_Next
    LD A,H
    XOR $10
    LD H,A
    LD A,L
    XOR $21
    LD L,A
.CRC16_Next:
    DJNZ .CRC16_CrcByte
    POP BC
    DEC BC
    PUSH BC
    LD A,B
    OR C
    JR NZ, .CRC16_Read
    POP BC
    POP AF
    POP DE
    POP BC
    ret

TEST_CHECKSUM:
    ld de, SAVE_START
    ld bc, SAVE_SIZE-2
    call CRC16
    ld de, (SAVE_CHECKSUM)
    ld a, l
    cp e
    ret nz
    ld a, h
    cp d
    ret

COMPARE_GAME_ID:
    ld de, SAVE_GAME_ID
    ld hl, GAME_ID
    ld b, 16
1:  ld a, (de)
    cp (hl)
    ret nz
    inc de
    inc hl
    djnz 1b
    xor a
    ret

; ---------------- Dandanator commands ----------------
; Same dual protocol as SET_DAN_BANK (bank_dan.asm): the command number is
; written as the VALUE to $0001 (ZEsarUX reads it there), as many times as the
; number itself (the real hardware counts the writes). The two data of a
; special command go to $0002 and $0003 the same way, and a write to $0000
; confirms it. Interrupts must be disabled while a command is sent.
PAUSELOOPSN EQU 64

; Footer of the MLD (its slot 0): the absolute EEPROM sectors that the ROM
; generator gave to the game for its saved games, one per save slot.
MLD_SECTOR_IDS EQU 16365

; B = value (and number of writes), HL = address to write it to
DAN_PULSES:
    ld a, b
.pulse:
    nop
    nop
    ld (hl), a
    djnz .pulse
    ld b, PAUSELOOPSN
.wait:
    djnz .wait
    ret

; A = absolute Dandanator slot [0..31] to map at $0000
DAN_SET_ABS_SLOT:
    inc a                     ; The commands count from 1
    ld b, a
    ld hl, DAN_CMD_ADDR
    jr DAN_PULSES

; Special command 48: D = data1, E = data2
DAN_SPECIAL_48:
    ld b, 48
    ld hl, DAN_CMD_ADDR
    call DAN_PULSES
    ld b, d
    ld hl, DAN_CMD_ADDR+1
    call DAN_PULSES
    ld b, e
    ld hl, DAN_CMD_ADDR+2
    call DAN_PULSES
    ld ($0000), a             ; Confirmation
    ld b, PAUSELOOPSN
.wait_s:
    djnz .wait_s
    ret

; Input: A = save slot [0..3]
; Output: A = absolute EEPROM sector [4..127] of that save slot; carry set if
;         the game has none (MLD not placed by a ROM generator: the sector is
;         0, and sectors 0-3 are the menu's slot). Leaves the MLD's slot 0
;         mapped at $0000.
GET_SAVE_SECTOR:
    and SAVE_SLOTS_MASK
    ld e, a
    ld d, 0
    xor a
    call SET_DAN_BANK         ; MLD slot 0: the footer
    ld hl, MLD_SECTOR_IDS
    add hl, de
    ld a, (hl)
    cp 4                      ; Carry if < 4
    ret

; Input: A = absolute sector [4..127]. Interrupts disabled.
DAN_EEPROM_ERASE_SECTOR:
    push af
    ld d, 16
    ld e, a
    call DAN_SPECIAL_48

    ; JEDEC sector erase sequence, using #1555 / #2AAA aliases.
    ; DE must point to an address inside the target 4KB quarter.
    pop af
    and %00000011
    rlca
    rlca
    rlca
    rlca
    ld d, a
    ld e, 0

    ld a, $AA
    ld ($1555), a
    rrca
    ld ($2AAA), a
    ld a, $80
    ld ($1555), a
    ld a, $AA
    ld ($1555), a
    rrca
    ld ($2AAA), a
    ld a, $30
    ld (de), a

.waitsec:
    ld a, (de)
    ld b, a
    ld a, (de)
    xor b
    jr nz, .waitsec
    ret

; Input: A = absolute sector [4..127], HL = source buffer (4KB).
; Interrupts disabled.
DAN_EEPROM_WRITE_SECTOR:
    push hl
    push af
    ld d, 32
    ld e, a
    call DAN_SPECIAL_48

    pop af
    and %00000011
    rlca
    rlca
    rlca
    rlca
    ld d, a
    ld e, 0
    pop hl

    ld bc, SAVE_SECTOR_SIZE
.write_loop:
    ld a, $AA
    ld ($1555), a
    rrca
    ld ($2AAA), a
    ld a, $A0
    ld ($1555), a
    ldi
    push bc
    push af                   ; P/V: more bytes left
    dec de
.prog_wait:                   ; Toggle bit: DQ6 changes while programming
    ld a, (de)
    ld b, a
    ld a, (de)
    xor b
    and $40
    jr nz, .prog_wait
    inc de
    pop af
    pop bc
    jp pe, .write_loop
    ret

; Input: A = absolute sector [4..127]. Interrupts disabled.
; Output: DAN_SAVE_BUFFER contains 4KB payload
DAN_READ_SECTOR_TO_BUFFER:
    push af
    rrca
    rrca
    and %00111111             ; Slot of the sector: 4 sectors per slot
    call DAN_SET_ABS_SLOT
    pop af
    and %00000011
    rlca
    rlca
    rlca
    rlca
    ld h, a
    ld l, 0
    ld de, DAN_SAVE_BUFFER
    ld bc, SAVE_SECTOR_SIZE
    ldir
    ret

; ------------------------------------------
; 0 <- Operation OK
; 1 <- Dandanator I/O error (or no save sectors given to the game)
DO_SAVE:
    push ix
    push hl

    ld a, (CURR_SAVE_SLOT)
    and SAVE_SLOTS_MASK
    ld (SAVE_SLOT), a
    ld (SAVE_NVARS), bc

    call RAMSAVE

    ld de, SAVE_GAME_ID
    ld hl, GAME_ID
    ld bc, 16
    ldir

    ld de, SAVE_START
    ld bc, SAVE_SIZE-2
    call CRC16
    ld (SAVE_CHECKSUM), hl

    ; Build fixed 4KB snapshot in DAN_SAVE_BUFFER
    ld hl, SAVE_START
    ld de, DAN_SAVE_BUFFER
    ld bc, SAVE_SIZE
    ldir
    ld hl, DAN_SAVE_BUFFER + SAVE_SIZE
    ld de, DAN_SAVE_BUFFER + SAVE_SIZE + 1
    ld bc, SAVE_SECTOR_SIZE - SAVE_SIZE - 1
    ld (hl), $FF
    ldir

    ld a, (SAVE_SLOT)
    call GET_SAVE_SECTOR
    jr c, .io_error
    di
    push af
    call DAN_EEPROM_ERASE_SECTOR
    pop af
    ld hl, DAN_SAVE_BUFFER
    call DAN_EEPROM_WRITE_SECTOR
    xor a
    jr .end
.io_error:
    ld a, 1

.end:
    ld (LAST_SAVE_RESULT), a
    ld a, (SCRIPT_BANK)
    call SET_DAN_BANK         ; The script's slot back at $0000; enables interrupts
    pop hl
    pop ix
    ret

; 0 <- Operation OK
; 1 <- Dandanator I/O error (or no save sectors given to the game)
; 2 <- GameId error
; 3 <- Slot error
; 4 <- Checksum error
DO_LOAD:
    push ix
    push hl

    ld a, (CURR_SAVE_SLOT)
    call GET_SAVE_SECTOR
    jr c, .io_error
    di
    call DAN_READ_SECTOR_TO_BUFFER

    ld hl, DAN_SAVE_BUFFER
    ld de, SAVE_START
    ld bc, SAVE_SIZE
    ldir

    call TEST_CHECKSUM
    jr nz, .chksum_error
    call COMPARE_GAME_ID
    jr nz, .gameid_error

    ld a, (CURR_SAVE_SLOT)
    and SAVE_SLOTS_MASK
    ld c, a
    ld a, (SAVE_SLOT)
    cp c
    jr nz, .slot_error

    ld bc, (SAVE_NVARS)
    call RAMLOAD
    xor a
    jr .end

.io_error:
    ld a, 1
    jr .end
.gameid_error:
    ld a, 2
    jr .end
.slot_error:
    ld a, 3
    jr .end
.chksum_error:
    ld a, 4

.end:
    ld (LAST_SAVE_RESULT), a
    ld a, (SCRIPT_BANK)
    call SET_DAN_BANK         ; The script's slot back at $0000; enables interrupts
    pop hl
    pop ix
    ret
