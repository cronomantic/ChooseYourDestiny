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


def make_meta(mode, num_chunks, tokens, chars, charw, data_len, arr_len, game_id, pause_start):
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
        0,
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


def read_runtime(path):
    """(header + loading screen + image, prog_crc, image_size) of the runtime,
    without any banks it might carry."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:4] != ZXV_MAGIC:
        raise ZxvError(f"{path} is not a ZX-V program")
    hsize = struct.unpack_from("<H", raw, 4)[0]
    image_size = struct.unpack_from("<I", raw, 0x10)[0]
    crc = struct.unpack_from("<I", raw, 0x20)[0]
    screen = struct.unpack_from("<I", raw, 0x40)[0]
    end = hsize + screen + image_size
    if len(raw) < end:
        raise ZxvError(f"{path} is truncated")
    return raw[:end], crc, image_size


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


def array_pool(codegen, chunks):
    """The initial pool of the relocated arrays: each [len-1][data] record
    copied from its chunk to its place in the pool."""
    pool = bytearray(codegen.arr_pool_size)
    for (_name, chunk, sym_off, pool_off, nbytes) in codegen.arr_init_table:
        pool[pool_off : pool_off + nbytes] = bytes(chunks[chunk][sym_off : sym_off + nbytes])
    return bytes(pool)


def build_zxv(codegen, code, tokens, font, output_file, name, slice_text, pause_start,
              show_bytecode=False, mode=0, runtime=None):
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
    )

    items = [("cyd", meta)]
    items += [(f"c{i}", bytes(ch)) for i, ch in enumerate(chunks)]
    if arr:
        items.append(("arr", arr))
    if data:
        items.append(("data", data))

    prog, prog_crc, image_size = read_runtime(runtime or runtime_path())
    out = prog + pack_banks(items, len(prog), prog_crc, image_size)
    with open(output_file, "wb") as f:
        f.write(out)
    return {
        "chunks": len(chunks),
        "bytecode": sum(len(c) for c in chunks),
        "size": len(out),
    }
