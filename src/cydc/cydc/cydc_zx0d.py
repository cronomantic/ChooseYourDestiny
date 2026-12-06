# ==============================================================================
# Choose Your Destiny
#
# Copyright (c) 2026 Sergio Chico (Cronomantic)
#
# Same license as the rest of CYD (see LICENSE).
# ==============================================================================
"""ZX0 decompression in Python (the format of pyZX0's compress_data with
classic_mode False, the one the engine's dzx0_turbo reads).

Used by the zxv target to accept pictures given already compressed as .csc:
ZX-V has no ZX0 decompressor, so the compiler unpacks them."""


class _Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.mask = 0
        self.value = 0
        self.backtrack = False
        self.last_byte = 0

    def byte(self):
        b = self.data[self.pos]
        self.pos += 1
        self.last_byte = b
        return b

    def bit(self):
        if self.backtrack:
            self.backtrack = False
            return self.last_byte & 1
        self.mask >>= 1
        if self.mask == 0:
            self.mask = 128
            self.value = self.byte()
        return 1 if self.value & self.mask else 0

    def elias(self, inverted):
        value = 1
        while not self.bit():
            value = (value << 1) | (self.bit() ^ (1 if inverted else 0))
        return value


def decompress(data):
    """The original bytes of a ZX0 stream."""
    return decompress_at(data, 0)[0]


def decompress_at(data, start):
    """(original bytes, position after the stream) of the ZX0 stream that
    starts at data[start]: for files with several streams in a row."""
    r = _Reader(bytes(data))
    r.pos = start
    out = bytearray()
    last_offset = 1
    state = "literals"
    while True:
        if state == "literals":
            length = r.elias(False)
            for _ in range(length):
                out.append(r.byte())
            state = "new" if r.bit() else "last"
        elif state == "last":
            length = r.elias(False)
            for _ in range(length):
                out.append(out[-last_offset])
            state = "new" if r.bit() else "literals"
        else:
            msb = r.elias(True)
            if msb == 256:
                return bytes(out), r.pos
            last_offset = msb * 128 - (r.byte() >> 1)
            r.backtrack = True
            length = r.elias(False) + 1
            for _ in range(length):
                out.append(out[-last_offset])
            state = "new" if r.bit() else "literals"
