"""A small Z80 interpreter, enough to run the engine's WyzTracker player
(wyz_player.asm + dzx0_turbo) as a reference for the C port. Not general:
raises on any opcode it doesn't know. Flags kept: S, Z, H (approx.), P/V
(parity/overflow where cheap), N, C."""

S_, Z_, H_, PV_, N_, C_ = 0x80, 0x40, 0x10, 0x04, 0x02, 0x01


def parity(v):
    v ^= v >> 4
    v ^= v >> 2
    v ^= v >> 1
    return (v & 1) == 0


class Z80:
    def __init__(self, mem):
        self.m = mem
        self.a = self.f = self.b = self.c = self.d = self.e = self.h = self.l = 0
        self.ix = self.iy = 0
        self.sp = 0xBFF0
        self.pc = 0
        self.out = []          # (port, value)

    # --- registers
    def r(self, i):
        return [self.b, self.c, self.d, self.e, self.h, self.l, None, self.a][i]

    def setr(self, i, v):
        v &= 0xFF
        if i == 0: self.b = v
        elif i == 1: self.c = v
        elif i == 2: self.d = v
        elif i == 3: self.e = v
        elif i == 4: self.h = v
        elif i == 5: self.l = v
        elif i == 7: self.a = v

    @property
    def bc(self): return self.b << 8 | self.c
    @bc.setter
    def bc(self, v): self.b, self.c = (v >> 8) & 0xFF, v & 0xFF
    @property
    def de(self): return self.d << 8 | self.e
    @de.setter
    def de(self, v): self.d, self.e = (v >> 8) & 0xFF, v & 0xFF
    @property
    def hl(self): return self.h << 8 | self.l
    @hl.setter
    def hl(self, v): self.h, self.l = (v >> 8) & 0xFF, v & 0xFF

    def rr16(self, i):
        return [self.bc, self.de, self.hl, self.sp][i]

    def setrr16(self, i, v):
        v &= 0xFFFF
        if i == 0: self.bc = v
        elif i == 1: self.de = v
        elif i == 2: self.hl = v
        else: self.sp = v

    # --- memory
    def rb(self, a): return self.m[a & 0xFFFF]
    def wb(self, a, v): self.m[a & 0xFFFF] = v & 0xFF
    def rw(self, a): return self.rb(a) | self.rb(a + 1) << 8
    def ww(self, a, v): self.wb(a, v); self.wb(a + 1, v >> 8)

    def fetch(self):
        v = self.rb(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        return v

    def fetchw(self):
        v = self.rw(self.pc)
        self.pc = (self.pc + 2) & 0xFFFF
        return v

    def push(self, v):
        self.sp = (self.sp - 2) & 0xFFFF
        self.ww(self.sp, v)

    def pop(self):
        v = self.rw(self.sp)
        self.sp = (self.sp + 2) & 0xFFFF
        return v

    # --- flags
    def szp(self, v):
        return (v & S_) | (Z_ if v == 0 else 0) | (PV_ if parity(v) else 0)

    def cond(self, cc):
        f = self.f
        return [not f & Z_, bool(f & Z_), not f & C_, bool(f & C_),
                not f & PV_, bool(f & PV_), not f & S_, bool(f & S_)][cc]

    # --- ALU
    def alu(self, op, v):
        a = self.a
        if op in (0, 1):                     # ADD, ADC
            c = (self.f & C_) if op == 1 else 0
            r = a + v + c
            self.f = (r & S_) | (Z_ if r & 0xFF == 0 else 0) | (C_ if r > 0xFF else 0) \
                | (PV_ if (~(a ^ v) & (a ^ r) & 0x80) else 0) | (((a & 15) + (v & 15) + c) & H_)
            self.a = r & 0xFF
        elif op in (2, 3, 7):                # SUB, SBC, CP
            c = (self.f & C_) if op == 3 else 0
            r = a - v - c
            f = (r & S_) | (Z_ if r & 0xFF == 0 else 0) | (C_ if r < 0 else 0) | N_ \
                | (PV_ if ((a ^ v) & (a ^ r) & 0x80) else 0)
            self.f = f
            if op != 7:
                self.a = r & 0xFF
        elif op == 4:
            self.a = a & v
            self.f = self.szp(self.a) | H_
        elif op == 5:
            self.a = a ^ v
            self.f = self.szp(self.a)
        elif op == 6:
            self.a = a | v
            self.f = self.szp(self.a)

    def rot(self, op, v):
        c = self.f & C_
        if op == 0:   r = (v << 1 | v >> 7) & 0xFF; nc = v >> 7          # RLC
        elif op == 1: r = (v >> 1 | v << 7) & 0xFF; nc = v & 1           # RRC
        elif op == 2: r = (v << 1 | c) & 0xFF; nc = v >> 7               # RL
        elif op == 3: r = (v >> 1 | c << 7) & 0xFF; nc = v & 1           # RR
        elif op == 4: r = (v << 1) & 0xFF; nc = v >> 7                   # SLA
        elif op == 5: r = (v >> 1 | (v & 0x80)) & 0xFF; nc = v & 1       # SRA
        elif op == 7: r = v >> 1; nc = v & 1                             # SRL
        else: raise NotImplementedError("SLL")
        self.f = self.szp(r) | (C_ if nc else 0)
        return r

    # --- one instruction
    def step(self):
        op = self.fetch()
        if op in (0xDD, 0xFD):
            return self.step_index(op)
        if op == 0xCB:
            return self.step_cb(None)
        if op == 0xED:
            return self.step_ed()
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        if x == 1:
            if op == 0x76:
                raise RuntimeError("HALT")
            v = self.rb(self.hl) if z == 6 else self.r(z)
            if y == 6: self.wb(self.hl, v)
            else: self.setr(y, v)
            return
        if x == 2:
            v = self.rb(self.hl) if z == 6 else self.r(z)
            return self.alu(y, v)
        if x == 0:
            if z == 0:
                if y == 0: return                                  # NOP
                if y == 1: raise NotImplementedError("EX AF")
                d = self.fetch(); d = d - 256 if d > 127 else d
                if y == 2:                                         # DJNZ
                    self.b = (self.b - 1) & 0xFF
                    if self.b: self.pc = (self.pc + d) & 0xFFFF
                    return
                if y == 3 or self.cond(y - 4):
                    self.pc = (self.pc + d) & 0xFFFF
                return
            if z == 1:
                p, q = y >> 1, y & 1
                if q == 0: return self.setrr16(p, self.fetchw())
                hl, v = self.hl, self.rr16(p)                     # ADD HL,rr
                r = hl + v
                self.f = (self.f & (S_ | Z_ | PV_)) | (C_ if r > 0xFFFF else 0)
                self.hl = r & 0xFFFF
                return
            if z == 2:
                if y == 0: return self.wb(self.bc, self.a)
                if y == 1: self.a = self.rb(self.bc); return
                if y == 2: return self.wb(self.de, self.a)
                if y == 3: self.a = self.rb(self.de); return
                if y == 4: return self.ww(self.fetchw(), self.hl)
                if y == 5: self.hl = self.rw(self.fetchw()); return
                if y == 6: return self.wb(self.fetchw(), self.a)
                self.a = self.rb(self.fetchw()); return
            if z == 3:
                p, q = y >> 1, y & 1
                self.setrr16(p, self.rr16(p) + (-1 if q else 1))
                return
            if z in (4, 5):
                v = self.rb(self.hl) if y == 6 else self.r(y)
                r = (v + (1 if z == 4 else -1)) & 0xFF
                self.f = (self.f & C_) | (r & S_) | (Z_ if r == 0 else 0) | (N_ if z == 5 else 0) \
                    | (PV_ if (z == 4 and r == 0x80) or (z == 5 and r == 0x7F) else 0)
                if y == 6: self.wb(self.hl, r)
                else: self.setr(y, r)
                return
            if z == 6:
                n = self.fetch()
                if y == 6: self.wb(self.hl, n)
                else: self.setr(y, n)
                return
            if z == 7:
                a, c = self.a, self.f & C_
                if y == 0: self.a = (a << 1 | a >> 7) & 0xFF; nc = a >> 7       # RLCA
                elif y == 1: self.a = (a >> 1 | a << 7) & 0xFF; nc = a & 1      # RRCA
                elif y == 2: self.a = (a << 1 | c) & 0xFF; nc = a >> 7          # RLA
                elif y == 3: self.a = (a >> 1 | c << 7) & 0xFF; nc = a & 1      # RRA
                elif y == 5: self.a = ~a & 0xFF; self.f |= H_ | N_; return      # CPL
                elif y == 6: self.f = (self.f & (S_ | Z_ | PV_)) | C_; return   # SCF
                elif y == 7: self.f = (self.f & (S_ | Z_ | PV_)) ^ 0 | ((self.f & C_) ^ 1); return  # CCF
                else: raise NotImplementedError(hex(op))
                self.f = (self.f & (S_ | Z_ | PV_)) | (C_ if nc else 0)
                return
        # x == 3
        if z == 0:
            if self.cond(y): self.pc = self.pop()
            return
        if z == 1:
            p, q = y >> 1, y & 1
            if q == 0:
                v = self.pop()
                if p == 3: self.a, self.f = v >> 8, v & 0xFF
                else: self.setrr16(p, v)
                return
            if p == 0: self.pc = self.pop(); return                # RET
            if p == 2: self.pc = self.hl; return                   # JP (HL)
            raise NotImplementedError(hex(op))
        if z == 2:
            nn = self.fetchw()
            if self.cond(y): self.pc = nn
            return
        if z == 3:
            if y == 0: self.pc = self.fetchw(); return              # JP nn
            if y == 2:                                             # OUT (n),A
                self.out.append((self.fetch() | self.a << 8, self.a)); return
            if y == 5:                                             # EX DE,HL
                self.de, self.hl = self.hl, self.de; return
            if y in (6, 7): return                                 # DI / EI
            raise NotImplementedError(hex(op))
        if z == 4:
            nn = self.fetchw()
            if self.cond(y): self.push(self.pc); self.pc = nn
            return
        if z == 5:
            p, q = y >> 1, y & 1
            if q == 0:
                v = (self.a << 8 | self.f) if p == 3 else self.rr16(p)
                self.push(v); return
            if p == 0:
                nn = self.fetchw(); self.push(self.pc); self.pc = nn; return
            raise NotImplementedError(hex(op))
        if z == 6:
            return self.alu(y, self.fetch())
        raise NotImplementedError(hex(op))

    def step_cb(self, addr):
        if addr is None:
            op = self.fetch()
        else:
            op = self.fetch()
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        if addr is None:
            v = self.rb(self.hl) if z == 6 else self.r(z)
            where = self.hl if z == 6 else None
        else:
            v = self.rb(addr)
            where = addr
        if x == 0:
            r = self.rot(y, v)
        elif x == 1:
            self.f = (self.f & C_) | H_ | (0 if v & (1 << y) else (Z_ | PV_)) | (v & S_ if y == 7 else 0)
            return
        elif x == 2:
            r = v & ~(1 << y) & 0xFF
        else:
            r = v | (1 << y)
        if where is not None: self.wb(where, r)
        else: self.setr(z, r)

    def step_ed(self):
        op = self.fetch()
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        if x == 1:
            p, q = y >> 1, y & 1
            if z == 1:
                if y == 6: raise NotImplementedError("OUT (C),0")
                self.out.append((self.bc, self.r(y))); return      # OUT (C),r
            if z == 2:
                hl, v, c = self.hl, self.rr16(p), self.f & C_
                if q == 0:                                         # SBC HL,rr
                    r = hl - v - c
                    self.f = N_ | (C_ if r < 0 else 0)
                else:                                              # ADC HL,rr
                    r = hl + v + c
                    self.f = C_ if r > 0xFFFF else 0
                r &= 0xFFFF
                self.f |= (r >> 8 & S_) | (Z_ if r == 0 else 0)
                self.hl = r
                return
            if z == 3:
                nn = self.fetchw()
                if q == 0: self.ww(nn, self.rr16(p))
                else: self.setrr16(p, self.rw(nn))
                return
            if z == 4:                                             # NEG
                a = self.a; self.a = 0; self.alu(2, a); return
        if x == 2 and y >= 4:
            if z == 0:                                             # LDI / LDIR
                while True:
                    self.wb(self.de, self.rb(self.hl))
                    self.hl += 1; self.de += 1; self.bc -= 1
                    self.hl &= 0xFFFF; self.de &= 0xFFFF; self.bc &= 0xFFFF
                    self.f = (self.f & (S_ | Z_ | C_)) | (PV_ if self.bc else 0)
                    if y == 4 or self.bc == 0: return
            if z == 1:                                             # CPI / CPIR
                while True:
                    v = self.rb(self.hl)
                    r = (self.a - v) & 0xFF
                    self.hl = (self.hl + 1) & 0xFFFF
                    self.bc = (self.bc - 1) & 0xFFFF
                    self.f = (self.f & C_) | N_ | (r & S_) | (Z_ if r == 0 else 0) | (PV_ if self.bc else 0)
                    if y == 4 or r == 0 or self.bc == 0: return
            if z == 3 and y == 4:                                  # OUTI
                v = self.rb(self.hl)
                self.b = (self.b - 1) & 0xFF
                self.out.append((self.bc, v))
                self.hl = (self.hl + 1) & 0xFFFF
                self.f = (self.f & C_) | N_ | (Z_ if self.b == 0 else 0)
                return
        raise NotImplementedError("ED " + hex(op))

    def step_index(self, prefix):
        reg = "ix" if prefix == 0xDD else "iy"
        ir = getattr(self, reg)
        op = self.fetch()

        def disp():
            d = self.fetch()
            return (ir + (d - 256 if d > 127 else d)) & 0xFFFF

        if op == 0xCB:
            a = disp()
            return self.step_cb(a)
        if op == 0x21: setattr(self, reg, self.fetchw()); return
        if op == 0x22: self.ww(self.fetchw(), ir); return
        if op == 0x2A: setattr(self, reg, self.rw(self.fetchw())); return
        if op == 0xE5: self.push(ir); return
        if op == 0xE1: setattr(self, reg, self.pop()); return
        if op in (0x09, 0x19, 0x29, 0x39):
            v = {0x09: self.bc, 0x19: self.de, 0x29: ir, 0x39: self.sp}[op]
            r = ir + v
            self.f = (self.f & (S_ | Z_ | PV_)) | (C_ if r > 0xFFFF else 0)
            setattr(self, reg, r & 0xFFFF); return
        if op in (0x23, 0x2B):
            setattr(self, reg, (ir + (1 if op == 0x23 else -1)) & 0xFFFF); return
        if op == 0x36:
            a = disp(); self.wb(a, self.fetch()); return
        if op in (0x34, 0x35):
            a = disp(); v = self.rb(a); r = (v + (1 if op == 0x34 else -1)) & 0xFF
            self.f = (self.f & C_) | (r & S_) | (Z_ if r == 0 else 0)
            self.wb(a, r); return
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        if x == 1 and (z == 6) != (y == 6):
            if z == 6: self.setr(y, self.rb(disp())); return       # LD r,(IX+d)
            self.wb(disp(), self.r(z)); return                     # LD (IX+d),r
        if x == 2 and z == 6:
            return self.alu(y, self.rb(disp()))
        raise NotImplementedError(f"{reg} {op:#x}")

    def call(self, addr, limit=2_000_000):
        """Calls addr and runs until it returns."""
        self.push(0x0000)
        self.pc = addr
        n = 0
        while self.pc != 0x0000:
            self.step()
            n += 1
            if n > limit:
                raise RuntimeError("runaway at %04X" % self.pc)
