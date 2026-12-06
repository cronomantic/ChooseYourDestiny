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
    iN, dN  picture N: its 40-byte header and its data, in the layout of the
            runtime's picture store (so it loads straight into it)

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


def make_meta(mode, num_chunks, tokens, chars, charw, data_len, arr_len, game_id, pause_start,
              flags=0):
    tok = bytearray()
    for t in tokens:
        b = _text_bytes(t)
        if len(b) > 255:
            raise ZxvError("abbreviation too long")
        tok.append(len(b))
        tok += b
    gid = game_id.encode("ascii", "replace")[:16].ljust(16, b"\0")
    head = struct.pack(
        "<4sHBBHHII16sHH24s",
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
        b"\0" * 24,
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


def _rev8(b):
    b = ((b & 0xF0) >> 4) | ((b & 0x0F) << 4)
    b = ((b & 0xCC) >> 2) | ((b & 0x33) << 2)
    return ((b & 0xAA) >> 1) | ((b & 0x55) << 1)


def image_from_csc(csc, mode):
    """(header, data) of a Spectrum picture given as the engine's .csc: the
    same pixels and attributes the Spectrum gets (IMG_LOAD in
    screen_manager_tape.asm, mirror included), in the runtime's layout."""
    from cydc_zx0d import decompress_at

    lines = csc[2]
    att = csc[3]
    mirror = bool(att & 0x80)
    att_rows = att & 0x7F
    pix, pos = decompress_at(csc, 4)
    attrs, _ = decompress_at(csc, pos)
    pix = bytearray(pix[: 32 * 192].ljust(32 * 192, b"\0"))
    attrs = bytearray(attrs[: 32 * 24].ljust(32 * 24, b"\0"))
    if mirror:
        for y in range(lines):
            row = pix[y * 32 : y * 32 + 32]
            for i in range(16):
                pix[y * 32 + 31 - i] = _rev8(row[i])
        for y in range(att_rows):
            row = attrs[y * 32 : y * 32 + 32]
            for i in range(16):
                attrs[y * 32 + 31 - i] = row[i]
    cols, height, rows = geometry(mode)
    bits = bytearray(height * cols)
    for y in range(192):
        bits[y * cols : y * cols + 32] = pix[y * 32 : y * 32 + 32]
    cells = bytearray(rows * cols)
    for y in range(24):
        cells[y * cols : y * cols + 32] = attrs[y * 32 : y * 32 + 32]
    head = struct.pack("<BBHHBB32s", IMG_SPECTRUM, cols, lines, att_rows, 0, 0, b"\0" * 32)
    return head, bytes(bits) + bytes(cells)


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
    head = struct.pack("<BBHHBB32s", IMG_NATIVE, cols, height, att_rows, flags, 0, pal)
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


def array_pool(codegen, chunks):
    """The initial pool of the relocated arrays: each [len-1][data] record
    copied from its chunk to its place in the pool."""
    pool = bytearray(codegen.arr_pool_size)
    for (_name, chunk, sym_off, pool_off, nbytes) in codegen.arr_init_table:
        pool[pool_off : pool_off + nbytes] = bytes(chunks[chunk][sym_off : sym_off + nbytes])
    return bytes(pool)


def build_zxv(codegen, code, tokens, font, output_file, name, slice_text, pause_start,
              show_bytecode=False, mode=0, runtime=None, images=(), load_scr=None):
    """images: (number, header, data) of each picture (image_from_csc,
    image_from_png); load_scr: the .scr of the loading screen, or None."""
    """Generate the bytecode for ZX-V and write the .zxv. Returns a summary
    dict (chunks, sizes) for the messages."""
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
        flags=META_F_LOADSCR if load_scr is not None else 0,
    )

    items = [("cyd", meta)]
    items += [(f"c{i}", bytes(ch)) for i, ch in enumerate(chunks)]
    if arr:
        items.append(("arr", arr))
    if data:
        items.append(("data", data))
    for n, head, body in images:
        items.append((f"i{n}", head))
        items.append((f"d{n}", body))

    screen = loading_screen(load_scr) if load_scr is not None else None
    prog, prog_crc, image_size = read_runtime(runtime or runtime_path(), screen=screen, mode=mode)
    out = prog + pack_banks(items, len(prog), prog_crc, image_size)
    with open(output_file, "wb") as f:
        f.write(out)
    return {
        "chunks": len(chunks),
        "bytecode": sum(len(c) for c in chunks),
        "size": len(out),
    }
