# ==============================================================================
# Choose Your Destiny
#
# Copyright (c) 2026 Sergio Chico (Cronomantic)
#
# Same license as the rest of CYD (see LICENSE).
# ==============================================================================
"""The ZX-V target: packs an adventure onto the prebuilt CYD runtime.

ZX-V is a RISC-V machine: the Z80 engine doesn't run there. Its runtime is
the CYD virtual machine written in C (src/zxv), built once with the ZX-V SDK
and shipped as zxv/cyd_zxv.zxv, a .zxv program without an adventure. This
module adds the adventure to it as banks (the ZXVBANK1 format of the ZX-V
specification, §9.2), in pure Python: the author needs neither sjasmplus nor
the RISC-V toolchain.

Banks:
    cyd     the meta block: header, charset, widths and abbreviations
    c0..cN  the bytecode chunks, 16 KB at most, addressed from 0
    arr     the initial pool of the DIM arrays (moved out of the bytecode, so
            their writes survive a chunk leaving the cache)
    data    the DATA blob
    tN      music track N: the PT3 module as it is
    sfx     the BeepFx effects: [sfxData, 16 bits][the file assembled at 0]
    nat     the native routines the program CALLs: their names, NUL
            terminated, in the order of the indices in the CALL operands
    wyz     the WyzTracker bank as the engine builds it (player, instruments,
            compressed songs, at $C000): [count][addresses of WYZ_SYMBOLS]
            [the image from $C000]. The runtime has the player in C and works
            on this image with the same 16-bit addresses.
    sN      Spectrum picture N: the engine's .csc as it is (the runtime
            decompresses it with its own ZX0, like IMG_LOAD)
    iN, dN  native picture N (a PNG): its 40-byte header and its data, in the
            layout of the runtime's picture store (so it loads straight into it)

The layout of the meta block is cyd_meta in src/zxv/cyd.h: keep both in step.
"""

import os
import struct
import zlib

ZXV_MAGIC = b"ZXV1"
BANK_MAGIC = b"ZXVBANK1"
BANK_NAME_MAX = 15
BANK_MAX = 4096
BANK_DATA = 0
BANK_STORED, BANK_DEFLATE = 0, 1

META_MAGIC = b"CYD1"
META_VERSION = 1
META_HEAD = 64

CHUNK_SIZE = 16 * 1024
MAX_CHUNKS = 255

IMG_HEAD = 40
IMG_SPECTRUM, IMG_NATIVE = 0, 1
IMG_F_PALETTE = 0x01

# The colours of always (ZX-V spec 4.1), index = BRIGHT G R B like the INK.
STD_RGB = [
    (0, 0, 0), (0, 0, 215), (215, 0, 0), (215, 0, 215),
    (0, 215, 0), (0, 215, 215), (215, 215, 0), (215, 215, 215),
    (0, 0, 0), (0, 0, 255), (255, 0, 0), (255, 0, 255),
    (0, 255, 0), (0, 255, 255), (255, 255, 0), (255, 255, 255),
]


class ZxvError(Exception):
    pass


def runtime_path():
    """The prebuilt runtime, next to this module."""
    return os.path.join(os.path.abspath(os.path.dirname(__file__)), "zxv", "cyd_zxv.zxv")


def expand_tokens(tokens):
    """The abbreviations as plain text. In nested tables chr(128 + i) inside a
    token is token i: the runtime gets them already expanded, which prints the
    same (the Z80 engine flushes the words alike with either decoder)."""
    cache = {}

    def expand(i, depth=0):
        if i in cache:
            return cache[i]
        if depth > 64:
            raise ZxvError("abbreviations nested too deep")
        out = []
        for ch in tokens[i]:
            o = ord(ch)
            if o >= 128 and (o - 128) < len(tokens):
                out.append(expand(o - 128, depth + 1))
            else:
                out.append(ch)
        cache[i] = "".join(out)
        return cache[i]

    return [expand(i) for i in range(len(tokens))]


def _text_bytes(s):
    """A string of the engine's charset (0-255) as bytes."""
    return bytes(ord(c) & 0xFF for c in s)


META_F_LOADSCR = 0x01
META_F_TRACKS = 0x02
META_F_WYZ = 0x04


def make_meta(mode, num_chunks, tokens, chars, charw, data_len, arr_len, game_id, pause_start,
              flags=0, track_max=0):
    tok = bytearray()
    for t in tokens:
        b = _text_bytes(t)
        if len(b) > 255:
            raise ZxvError("abbreviation too long")
        tok.append(len(b))
        tok += b
    gid = game_id.encode("ascii", "replace")[:16].ljust(16, b"\0")
    head = struct.pack(
        "<4sHBBHHII16sHHI20s",
        META_MAGIC,
        META_VERSION,
        mode,
        flags,
        num_chunks,
        len(tokens),
        data_len,
        arr_len,
        gid,
        0xFFFF if pause_start is None else pause_start,
        len(tok),
        track_max,
        b"\0" * 20,
    )
    assert len(head) == META_HEAD
    charset = bytes(chars[: 256 * 8]).ljust(256 * 8, b"\0")
    widths = bytes(charw[:256]).ljust(256, b"\0")
    return head + charset + widths + bytes(tok)


def read_runtime(path, screen=None, mode=None):
    """(header + loading screen + image, prog_crc, image_size) of the runtime,
    without any banks it might carry; with `screen`, that loading screen in
    place of the runtime's, and with `mode`, that initial screen mode."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:4] != ZXV_MAGIC:
        raise ZxvError(f"{path} is not a ZX-V program")
    hsize = struct.unpack_from("<H", raw, 4)[0]
    image_size = struct.unpack_from("<I", raw, 0x10)[0]
    crc = struct.unpack_from("<I", raw, 0x20)[0]
    old_screen = struct.unpack_from("<I", raw, 0x40)[0]
    end = hsize + old_screen + image_size
    if len(raw) < end:
        raise ZxvError(f"{path} is truncated")
    head = bytearray(raw[:hsize])
    if mode is not None:
        head[0x1C] = mode
    if screen is None:
        screen = raw[hsize : hsize + old_screen]
    struct.pack_into("<I", head, 0x40, len(screen))
    image = raw[end - image_size : end]
    return bytes(head) + bytes(screen) + image, crc, image_size


def pack_banks(items, at, prog_crc, image_size):
    """The banks (name, bytes) as they go after the program, at file offset
    `at`: their data, the index and the ZXVBANK1 tail."""
    if len(items) > BANK_MAX:
        raise ZxvError(f"too many banks (at most {BANK_MAX})")
    data = bytearray()
    entries = bytearray()
    for name, raw in items:
        if not (0 < len(name) <= BANK_NAME_MAX):
            raise ZxvError(f"bad bank name {name}")
        raw = bytes(raw)
        stored, method = raw, BANK_STORED
        if raw:
            c = zlib.compressobj(9, zlib.DEFLATED, -15)
            z = c.compress(raw) + c.flush()
            if len(z) < len(raw):
                stored, method = z, BANK_DEFLATE
        entries += struct.pack(
            "<16sBBBBIIIIIII",
            name.encode("ascii"),
            BANK_DATA,
            method,
            0,
            0,
            at + len(data),
            len(stored),
            len(raw),
            zlib.crc32(raw) & 0xFFFFFFFF,
            0,
            0,
            0,
        )
        data += stored
    index = struct.pack("<IIII", len(items), prog_crc, image_size, zlib.crc32(entries) & 0xFFFFFFFF) + entries
    tail = BANK_MAGIC + struct.pack("<II", at + len(data), len(index))
    return bytes(data) + index + tail


def geometry(mode):
    """(columns, pixel lines, character rows) of a screen mode."""
    return (64, 384, 48) if mode == 1 else (32, 192, 24)


def _std_index(rgb):
    """The colour of always that rgb is, or None. Accepts the usual Spectrum
    palettes: each channel off (up to 0x40) or on, all lit ones at the same
    level, bright from 0xEC up."""
    r, g, b = rgb
    on = [c for c in rgb if c > 0x40]
    if any(0x40 < c < 0x90 for c in rgb):
        return None
    if not on:
        return 0
    bright = all(c >= 0xEC for c in on)
    if not bright and any(c >= 0xEC for c in on):
        return None
    return (8 if bright else 0) | (4 if g > 0x40 else 0) | (2 if r > 0x40 else 0) | (1 if b > 0x40 else 0)


def _rgb565(rgb):
    """RGB888 to RGB565 with the curve of the ZX-V spec (4.1)."""
    def ch(c, top, mul):
        if c <= 215:
            return (c * top + 107) // 215
        return top + ((c - 215) * mul + 20) // 40
    r, g, b = rgb
    return (ch(r, 27, 4) << 11) | (ch(g, 54, 9) << 5) | ch(b, 27, 4)


def image_from_png(data, mode, name="picture"):
    """(header, data) of a picture without colour clash: every pixel any of 16
    colours. Those of always, or the PNG's own (then the picture carries its
    palette, which DISPLAY applies to the whole screen)."""
    from cydc_png import read_png

    width, height, pixels, plte = read_png(data)
    cols, scr_h, _rows = geometry(mode)
    if width > cols * 8 or height > scr_h:
        raise ZxvError(f"{name}: {width}x{height} is bigger than the screen ({cols * 8}x{scr_h})")
    # Every pixel as an index 0-15 and, if needed, the palette.
    flags = 0
    palette = list(STD_RGB)
    if plte is not None:
        used = sorted({p for row in pixels for p in row if p is not None})
        std = {i: _std_index(plte[i]) for i in used}
        if all(v is not None for v in std.values()):
            table = std
        elif max(used, default=0) < 16:
            table = {i: i for i in used}
            for i in used:
                palette[i] = plte[i]
            flags |= IMG_F_PALETTE
        else:
            raise ZxvError(f"{name}: uses palette entries above 15")
        idx = [[0 if p is None else table[p] for p in row] for row in pixels]
    else:
        colours = []
        for row in pixels:
            for p in row:
                if p is not None and p not in colours:
                    colours.append(p)
        std = {c: _std_index(c) for c in colours}
        if all(v is not None for v in std.values()):
            table = std
        elif len(colours) <= 16:
            table = {c: i for i, c in enumerate(colours)}
            for c, i in table.items():
                palette[i] = c
            flags |= IMG_F_PALETTE
        else:
            raise ZxvError(f"{name}: has {len(colours)} colours, at most 16")
        idx = [[0 if p is None else table[p] for p in row] for row in pixels]
    out = bytearray(height * cols * 4)
    for y, row in enumerate(idx):
        for x in range(0, width, 2):
            lo = row[x]
            hi = row[x + 1] if x + 1 < width else 0
            out[y * cols * 4 + x // 2] = lo | (hi << 4)
    pal = b"".join(struct.pack("<H", _rgb565(c)) for c in palette)
    att_rows = (height + 7) // 8
    # Byte 7, its width in cells: DISPLAY covers only those columns.
    head = struct.pack("<BBHHBB32s", IMG_NATIVE, cols, height, att_rows, flags, (width + 7) // 8, pal)
    return head, bytes(out)


def loading_screen(scr, border=0):
    """The .zxv loading screen (a screen object of the ZX-V spec, 9.2): a
    Spectrum .scr as the ROM shows it while the program loads, mode 0."""
    out = bytearray(256 * 192 // 2)
    for y in range(192):
        third, rest = divmod(y, 64)
        crow, prow = divmod(rest, 8)
        for cx in range(32):
            b = scr[third * 2048 + prow * 256 + crow * 32 + cx]
            a = scr[6144 + (y // 8) * 32 + cx]
            br = 8 if a & 0x40 else 0
            ink, paper = (a & 7) | br, ((a >> 3) & 7) | br
            for i in range(0, 8, 2):
                c0 = ink if b & (0x80 >> i) else paper
                c1 = ink if b & (0x80 >> (i + 1)) else paper
                out[y * 128 + cx * 4 + i // 2] = c0 | (c1 << 4)
    return bytes([0, border, 0, 0]) + bytes(out)


def assemble_sfx(sfx_asm, sjasmplus_path, work_path):
    """The BeepFx file (with its player, as the engine takes it) assembled at
    0 with sjasmplus, for the "sfx" bank: [sfxData][the bytes]. The runtime
    has the player rewritten in C and only reads the data."""
    import re
    from cydc_utils import run_assembler

    sfx_asm = re.sub(r"org\s+\d{1,6}", "", sfx_asm, flags=re.IGNORECASE)
    binp = os.path.join(work_path, "zxv_sfx.bin").replace("\\", "/")
    sym = os.path.join(work_path, "zxv_sfx.sym")
    asm = (
        "    DEVICE NOSLOT64K\n    ORG 0\nBEEPFX:\n"
        + sfx_asm
        + f'\nCYD_SFX_END:\n    SAVEBIN "{binp}", 0, CYD_SFX_END\n'
    )
    run_assembler(sjasmplus_path, asm, os.path.join(work_path, "zxv_sfx.asm"),
                  listing=False, capture_output=True, sym=sym)
    addr = None
    with open(sym, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.replace(":", " ").split()
            if len(parts) >= 3 and parts[0].lower() == "sfxdata" and parts[1].upper() == "EQU":
                addr = int(parts[2].replace("0x", "").replace("$", ""), 16)
    if addr is None:
        raise ZxvError("the sound effects file has no sfxData label (is it from BeepFx?)")
    with open(binp, "rb") as f:
        body = f.read()
    return struct.pack("<H", addr) + body


# The player's variables and tables the C player (src/zxv/wyz.c) uses, in
# this order: keep both lists in step.
WYZ_SYMBOLS = [
    "INTERR", "SONG", "TEMPO", "TTEMPO",
    "PUNTERO_A", "PUNTERO_B", "PUNTERO_C",
    "CANAL_A", "CANAL_B", "CANAL_C",
    "PUNTERO_P_A", "PUNTERO_P_B", "PUNTERO_P_C",
    "PUNTERO_P_A0", "PUNTERO_P_DECA", "PUNTERO_DECA",
    "REG_NOTA_A", "VOL_INST_A", "PUNTERO_L_DECA",
    "PUNTERO_P", "CANAL_P", "PUNTERO_P_DECP", "PUNTERO_DECP", "PUNTERO_L_DECP",
    "SFX_L", "SFX_H", "SFX_V", "SFX_MIX", "PUNTERO_SONIDO",
    "PSG_REG", "PSG_REG_SEC", "ENVOLVENTE", "ENVOLVENTE_BACK",
    "TABLA_SONG", "TABLA_PAUTAS", "TABLA_SONIDOS", "DATOS_NOTAS", "TABLA_DATOS_CANAL_SFX",
    "BUFFER_CANAL_A", "BUFFER_CANAL_B", "BUFFER_CANAL_C", "BUFFER_CANAL_P", "BUFFER_UNPACK",
    "PUNTERO_DECB", "PUNTERO_DECC", "PUNTERO_P_DECB", "PUNTERO_P_DECC",
    "PUNTERO_L_DECB", "PUNTERO_L_DECC",
]


def _read_sym(path):
    """{label: address} of a sjasmplus --sym file."""
    out = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.replace(":", " ").split()
            if len(parts) >= 3 and parts[1].upper() == "EQU":
                try:
                    out[parts[0]] = int(parts[2].replace("0x", "").replace("$", ""), 16)
                except ValueError:
                    pass
    return out


def wyz_bank(image, sym_path):
    """The "wyz" bank from the engine's WyzTracker bank and its symbols."""
    sym = _read_sym(sym_path)
    missing = [n for n in WYZ_SYMBOLS if n not in sym]
    if missing:
        raise ZxvError("WyzTracker bank without " + ", ".join(missing))
    head = struct.pack("<H", len(WYZ_SYMBOLS)) + b"".join(struct.pack("<H", sym[n]) for n in WYZ_SYMBOLS)
    return head + bytes(image)


# The native routines the runtime has in C (src/zxv/natives.c): the cores of
# the libraries in lib/, by "library:routine". An ASM block says which
# library it is with a "; zxv-native: <library>" line; CALL then goes to the
# C routine of that name. Keep in step with natives.c.
NATIVES = {
    "math16_32": ["nat_add16", "nat_add32", "nat_sub16", "nat_sub32", "nat_cmp16", "nat_cmp32",
                  "nat_shl16", "nat_shl32", "nat_shr16", "nat_shr32", "nat_mul32", "nat_mul1632",
                  "nat_div32", "nat_print16", "nat_print32"],
    "strings": ["nat_strClear", "nat_strLen", "nat_strPrint", "nat_strCopy", "nat_strCmp"],
    "sprites": ["nat_sprdraw", "nat_sprxor", "nat_sprsave", "nat_sprrestore"],
    "sprites_px": ["nat_sprdraw", "nat_sprxor", "nat_sprsave", "nat_sprrestore"],
}
NATIVE_BANK = 0xFD          # the bank byte of a CALL operand on zxv: a native


def native_library(body):
    """The library an ASM block says it is ("; zxv-native: <library>"), or None."""
    import re
    m = re.search(r";\s*zxv-native:\s*([A-Za-z0-9_]+)", body or "")
    return m.group(1) if m else None


def resolve_natives(codegen, chunks):
    """Points every CALL of the bytecode to a native routine of the runtime:
    the operand becomes [NATIVE_BANK, index lo, index hi]. Returns the "nat"
    bank (the names, in index order), or None if there are no CALLs."""
    if not codegen.extern_calls:
        return None
    names = []
    index = {}
    for (callable_name, chunk, pos) in codegen.extern_calls:
        block = codegen.extern_exports.get(callable_name)
        d = codegen.externs.get(block, {})
        src = d.get("source", (None, None))
        lib = native_library(src[1]) if src[0] == "inline" else None
        if lib is None:
            raise ZxvError(
                f"CALL {callable_name}: the native routine (block {block}) is Z80 code; "
                "on ZX-V and on the web only the routines of the libraries in lib/ exist"
            )
        if callable_name not in NATIVES.get(lib, []):
            raise ZxvError(f"CALL {callable_name}: the runtime has no {lib}:{callable_name}")
        key = f"{lib}:{callable_name}"
        if key not in index:
            index[key] = len(names)
            names.append(key)
        i = index[key]
        chunks[chunk][pos] = NATIVE_BANK
        chunks[chunk][pos + 1] = i & 0xFF
        chunks[chunk][pos + 2] = i >> 8
    return b"".join(n.encode("ascii") + b"\0" for n in names)


def array_pool(codegen, chunks):
    """The initial pool of the relocated arrays: each [len-1][data] record
    copied from its chunk to its place in the pool."""
    pool = bytearray(codegen.arr_pool_size)
    for (_name, chunk, sym_off, pool_off, nbytes) in codegen.arr_init_table:
        pool[pool_off : pool_off + nbytes] = bytes(chunks[chunk][sym_off : sym_off + nbytes])
    return bytes(pool)


# --------------------------------------------------------------- samples --

SMP_MEM = 0x18000               # the sound memory for samples: 96 KB (spec 5.6)
SMP_BANK = 16 * 1024            # the samples go in banks of this size
SMP_PCM8, SMP_ADPCM = 0, 1
ADPCM_BLOCK, ADPCM_BYTES = 64, 36
ADPCM_MAX_RATE = 96000          # ADPCM steps up to 2.0 of the 48 kHz output

IMA_INDEX = [-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8]
IMA_STEP = [
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
    50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
    253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
    1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
    3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
    11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794,
    32767,
]


def read_wav(path):
    """(rate, samples) of a PCM .wav: 16-bit signed, mono (channels mixed)."""
    import wave
    try:
        with wave.open(str(path), "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError) as e:
        raise ZxvError(f"{path}: not a PCM WAV file ({e})")
    out = []
    frame = ch * width
    for f in range(n):
        acc = 0
        for c in range(ch):
            b = raw[f * frame + c * width: f * frame + (c + 1) * width]
            acc += (b[0] - 128) << 8 if width == 1 else int.from_bytes(b, "little", signed=True) >> (8 * (width - 2))
        out.append(int(acc / ch))
    return rate, out


def _ima_decode(pred, index, nib):
    step = IMA_STEP[index]
    diff = step >> 3
    if nib & 4:
        diff += step
    if nib & 2:
        diff += step >> 1
    if nib & 1:
        diff += step >> 2
    pred = max(-32768, min(32767, pred - diff if nib & 8 else pred + diff))
    return pred, max(0, min(88, index + IMA_INDEX[nib]))


def adpcm_encode(samples):
    """IMA ADPCM in independent blocks of 64 samples, 36 bytes each (spec
    5.6): the first sample and the step index in the header, the other 63
    in 4 bits. The index goes on from block to block."""
    out = bytearray()
    index = 0
    for b0 in range(0, len(samples), ADPCM_BLOCK):
        blk = samples[b0:b0 + ADPCM_BLOCK]
        o = bytearray(ADPCM_BYTES)
        pred = blk[0]
        o[0], o[1], o[2] = pred & 0xFF, (pred >> 8) & 0xFF, index
        for j in range(1, len(blk)):
            diff, step = blk[j] - pred, IMA_STEP[index]
            nib = 0
            if diff < 0:
                nib, diff = 8, -diff
            if diff >= step:
                nib |= 4
                diff -= step
            if diff >= step >> 1:
                nib |= 2
                diff -= step >> 1
            if diff >= step >> 2:
                nib |= 1
            pred, index = _ima_decode(pred, index, nib)    # as the decoder will
            o[4 + (j - 1) // 2] |= nib << ((j - 1) & 1) * 4
        out += o
    return bytes(out)


def adpcm_decode(data, n):
    """The samples the hardware gets from adpcm_encode (for the tests)."""
    s = []
    for b0 in range(0, len(data), ADPCM_BYTES):
        o = data[b0:b0 + ADPCM_BYTES]
        pred, index = int.from_bytes(o[0:2], "little", signed=True), o[2]
        s.append(pred)
        for j in range(1, ADPCM_BLOCK):
            nib = (o[4 + (j - 1) // 2] >> ((j - 1) & 1) * 4) & 15
            pred, index = _ima_decode(pred, index, nib)
            s.append(pred)
    return s[:n]


def sample_banks(samples):
    """The banks of SAMPLE n: samples is {n: (rate, 16-bit samples)}. All of
    them in 8-bit PCM if they fit in the sound memory, else all in ADPCM (a
    quarter: 36 bytes each 64 samples). Bank "smp", the index:
      u8 format, u8 0, u16 slots, u32 bytes in all,
      and per slot u32 offset (0xFFFFFFFF: none), u32 samples, u32 rate;
    and banks "sm0", "sm1"... with the data, SMP_BANK bytes each, every
    sample from a multiple of 4 (the upload goes by words)."""
    if not samples:
        return []
    pad = lambda b: b + bytes(-len(b) % 4)
    pcm = {n: pad(bytes((v >> 8) & 0xFF for v in s)) for n, (_r, s) in samples.items()}
    fmt = SMP_PCM8
    data = pcm
    if sum(len(b) for b in pcm.values()) > SMP_MEM:
        fmt = SMP_ADPCM
        for n, (rate, _s) in samples.items():
            if rate > ADPCM_MAX_RATE:
                raise ZxvError(f"sample {n:03d}: {rate} Hz, at most {ADPCM_MAX_RATE} in ADPCM")
        data = {n: pad(adpcm_encode(s)) for n, (_r, s) in samples.items()}
    total = sum(len(b) for b in data.values())
    if total > SMP_MEM:
        raise ZxvError(f"the samples take {total} bytes in ADPCM, more than the {SMP_MEM} of the sound memory")
    slots = max(samples) + 1
    index = bytearray(struct.pack("<BBHI", fmt, 0, slots, total))
    blob = bytearray()
    for n in range(slots):
        if n in samples:
            index += struct.pack("<III", len(blob), len(samples[n][1]), samples[n][0])
            blob += data[n]
        else:
            index += struct.pack("<III", 0xFFFFFFFF, 0, 0)
    banks = [("smp", bytes(index))]
    banks += [(f"sm{i}", bytes(blob[o:o + SMP_BANK])) for i, o in enumerate(range(0, len(blob), SMP_BANK))]
    return banks


def zxv_items(codegen, code, tokens, font, name, slice_text, pause_start,
              show_bytecode=False, mode=0, images=(), csc_images=(),
              load_scr=None, tracks=(), sfx=None, wyz=None, wyz_tracks=(), samples=(), afb=None):
    """csc_images: (number, .csc bytes) of each Spectrum picture; images:
    (number, header, data) of each native one (image_from_png); load_scr: the
    .scr of the loading screen, or None; tracks: (number, PT3 bytes); sfx:
    the "sfx" bank (assemble_sfx), or None; wyz: the "wyz" bank (wyz_bank)
    and wyz_tracks the numbers of its songs, or None; samples: the banks of
    sample_banks; afb: the AYFX bank (.afb as it is), or None.

    Generates the bytecode and returns (banks, summary): the banks as
    (name, bytes), and a dict (chunks, bytecode) for the messages. The zxv
    target puts them after the runtime (build_zxv), the web one in a page
    (cydc_web.build_web)."""
    # Chunks addressed from 0, as on MLD: a label is [chunk, address] and the
    # runtime loads a chunk wherever its cache has room.
    codegen.set_bank_offset_list([0, 0])
    codegen.set_bank_size_list([CHUNK_SIZE, CHUNK_SIZE])
    chunks = codegen.generate_code(
        code=code,
        slice_text=slice_text,
        show_debug=show_bytecode,
        relocate_arrays_resident=True,
    )
    if len(chunks) > MAX_CHUNKS:
        raise ZxvError(f"the adventure has {len(chunks)} blocks of bytecode, at most {MAX_CHUNKS}")
    for i, ch in enumerate(chunks):
        if len(ch) > CHUNK_SIZE:
            raise ZxvError(f"block {i} is too big")

    nat = resolve_natives(codegen, chunks)
    data = bytes(codegen.data_blob) if codegen.data_len > 0 else b""
    arr = array_pool(codegen, chunks) if codegen.arr_init_table else b""

    meta = make_meta(
        mode=mode,
        num_chunks=len(chunks),
        tokens=expand_tokens(tokens or []),
        chars=font.font_chars,
        charw=font.font_sizes,
        data_len=len(data),
        arr_len=len(arr),
        game_id=name or "",
        pause_start=pause_start,
        flags=(META_F_LOADSCR if load_scr is not None else 0)
        | (META_F_TRACKS if (tracks or wyz) else 0)
        | (META_F_WYZ if wyz else 0),
        track_max=max((len(t) for _n, t in tracks), default=0),
    )

    items = [("cyd", meta)]
    items += [(f"c{i}", bytes(ch)) for i, ch in enumerate(chunks)]
    if arr:
        items.append(("arr", arr))
    if data:
        items.append(("data", data))
    for n, track in tracks:
        items.append((f"t{n}", bytes(track)))
    if nat:
        items.append(("nat", nat))
    if sfx:
        items.append(("sfx", sfx))
    items += list(samples)
    if afb:
        items.append(("afb", bytes(afb)))
    if wyz:
        items.append(("wyz", wyz))
        # TRACK n must find song n; the player's table has them in order.
        items.append(("wyzt", bytes(sorted(wyz_tracks))))
    for n, csc in csc_images:
        items.append((f"s{n}", bytes(csc)))
    for n, head, body in images:
        items.append((f"i{n}", head))
        items.append((f"d{n}", body))

    return items, {"chunks": len(chunks), "bytecode": sum(len(c) for c in chunks)}


def build_zxv(codegen, code, tokens, font, output_file, name, slice_text, pause_start,
              show_bytecode=False, mode=0, runtime=None, load_scr=None, **resources):
    """Generate the bytecode for ZX-V and write the .zxv (the runtime and the
    banks of zxv_items, which takes the resources). Returns a summary dict
    (chunks, sizes) for the messages."""
    items, info = zxv_items(codegen, code, tokens, font, name, slice_text, pause_start,
                            show_bytecode=show_bytecode, mode=mode, load_scr=load_scr,
                            **resources)
    screen = loading_screen(load_scr) if load_scr is not None else None
    prog, prog_crc, image_size = read_runtime(runtime or runtime_path(), screen=screen, mode=mode)
    out = prog + pack_banks(items, len(prog), prog_crc, image_size)
    with open(output_file, "wb") as f:
        f.write(out)
    info["size"] = len(out)
    return info
