/*
 * Choose Your Destiny - the interpreter for the web: ZX0 decompression.
 *
 * Port of src/zxv/zx0.c: the format of the engine's pictures (.csc), ZX0 as
 * pyZX0 writes it. Returns { n, used } (bytes written and compressed bytes
 * taken), or null if the stream is broken.
 */

function zx0_decompress(inp, out, out_max) {
    let pos = 0, mask = 0, value = 0, last = 0, backtrack = false;
    const rd_byte = () => {
        if (pos >= inp.length)
            return -1;
        last = inp[pos++];
        return last;
    };
    const rd_bit = () => {
        if (backtrack) {
            backtrack = false;
            return last & 1;
        }
        mask >>= 1;
        if (!mask) {
            mask = 0x80;
            const b = rd_byte();
            if (b < 0)
                return -1;
            value = b;
        }
        return (value & mask) ? 1 : 0;
    };
    const rd_elias = (inverted) => {
        let v = 1;
        for (;;) {
            let b = rd_bit();
            if (b < 0)
                return -1;
            if (b)
                return v;
            b = rd_bit();
            if (b < 0 || v > 0x7FFFFF)
                return -1;
            v = (v << 1) | (b ^ inverted);
        }
    };
    let n = 0, last_offset = 1;
    let state = 0;          /* 0 literals, 1 last offset, 2 new offset */
    for (;;) {
        let len;
        if (state === 0) {
            len = rd_elias(0);
            if (len < 0 || n + len > out_max)
                return null;
            while (len--) {
                const b = rd_byte();
                if (b < 0)
                    return null;
                out[n++] = b;
            }
            const b = rd_bit();
            if (b < 0)
                return null;
            state = b ? 2 : 1;
            continue;
        }
        if (state === 2) {
            const msb = rd_elias(1);
            if (msb < 0)
                return null;
            if (msb === 256)
                return { n, used: pos };
            const lsb = rd_byte();
            if (lsb < 0)
                return null;
            last_offset = msb * 128 - (lsb >> 1);
            backtrack = true;
            len = rd_elias(0);
            if (len < 0)
                return null;
            len++;
        } else {
            len = rd_elias(0);
            if (len < 0)
                return null;
        }
        if (last_offset === 0 || last_offset > n || n + len > out_max)
            return null;
        while (len--) {
            out[n] = out[n - last_offset];
            n++;
        }
        const b = rd_bit();
        if (b < 0)
            return null;
        state = b ? 2 : 0;
    }
}
