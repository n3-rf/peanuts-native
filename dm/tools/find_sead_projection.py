#!/usr/bin/env python3
"""PEANUTS(personal build fold13): candidate View height rows (fov_plan shift_add, and the word rows that make sead recompute its projections) for a sead game.

sead::PerspectiveProjection keeps, one after the other: near, far, fovy, sin, cos, tan (of half fovy), aspect, offset x, offset y. Its doUpdateMatrix
doubles near (ldr sT,[Xn,#near] ; fadd sT,sT,sT, a few instructions apart) and loads the offset as a pair (ldp sA,sB,[Xn,#near+0x1c]). The
screen-to-world helpers beside it double near the same way and load offset y alone (ldr s?,[Xn,#near+0x20]), before or after the FADD. sead::Projection's
getters check the dirty byte +0x8 (ldrb wT,[Xn,#8] ; cbz wT, Xn being x0 or a copy of it) before the virtual update (blr through the vtable), then
clear it with the device dirty byte set (strh) or check that byte +0x9. This prints those sites as game.tsv rows, sorted by address, to check by hand
(dm/games/FILL-HUD-FOV.md): it reads the main image as the packer leaves it (main.orig.bin / main.patched.bin / a decompressed NSO's text at 0).

  find_sead_projection.py <main image> --build <main build ID> [--text-end 0x...] [--rows]
"""
import argparse
import re
import struct
import sys

try:
    import capstone
    from capstone import arm64 as A64
except ImportError:
    sys.exit('[RED] needs capstone (pip install capstone)')

NOP = 0xd503201f
RET = 0xd65f03c0
FADD_WIN = 8     # instructions after the near load in which its FADD may come
FUNC_WIN = 64    # instructions searched before / after a site for the rest of its function (stops at RET)
DIRTY_WIN = 16   # instructions after the dirty check's branch in which the virtual update must come


def u32(img, a):
    return struct.unpack_from('<I', img, a)[0]


def fadd_shift(reg):
    """FADD Sreg,Sreg,S31"""
    return 0x1e3f2800 | (reg << 5) | reg


def le(w):
    return struct.pack('<I', w).hex()


def is_ldr_s(w):
    """LDR St,[Xn,#imm] (32-bit SIMD, unsigned offset): (t, n, offset)"""
    if (w & 0xffc00000) == 0xbd400000:
        return w & 31, (w >> 5) & 31, ((w >> 10) & 0xfff) * 4
    return None


def is_ldp_s(w):
    """LDP St,St2,[Xn,#imm] (32-bit SIMD, signed offset): (t, t2, n, offset)"""
    if (w & 0xffc00000) == 0x2d400000:
        off = (w >> 15) & 0x7f
        return w & 31, (w >> 10) & 31, (w >> 5) & 31, (off - 128 if off & 64 else off) * 4
    return None


_REG = re.compile(r'^([xwsdqbhv])(\d+)$')


def reg_key(name):
    """'x19'/'w19' -> 'x19', 's0'/'d0'/'q0'/'v0' -> 'v0', others as they are"""
    m = _REG.match(name)
    if not m:
        return name
    return ('x' if m.group(1) in 'xw' else 'v') + m.group(2)


class Image:
    def __init__(self, img, text_end):
        self.img = img
        self.end = min(text_end, len(img)) & ~3
        self.md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        self.md.detail = True

    def word(self, a):
        return u32(self.img, a) if 0 <= a and a + 4 <= self.end else None

    def ins(self, a):
        """the instruction at a, with detail (None if not decodable)"""
        if a < 0 or a + 4 > self.end:
            return None
        return next(self.md.disasm(self.img[a:a + 4], a), None)

    def writes(self, i):
        try:
            return {reg_key(i.reg_name(r)) for r in i.regs_access()[1]}
        except capstone.CsError:
            return set()

    def func_bounds(self, a):
        """[start, end) of the instructions around a, up to FUNC_WIN each way, cut at a RET (the previous function's, or this one's)"""
        s = a
        for _ in range(FUNC_WIN):
            w = self.word(s - 4)
            if w is None or w == RET:
                break
            s -= 4
        e = a + 4
        for _ in range(FUNC_WIN):
            w = self.word(e)
            if w is None:
                break
            e += 4
            if w == RET:
                break
        return s, e


def find_shift_add(im):
    """doUpdateMatrix / screen-to-world sites: {address: (old, new, what)}"""
    out = {}
    img, end = im.img, im.end
    for a in range(0, end - 4, 4):
        w = u32(img, a)
        if (w & 0xffc00000) != 0xbd400000:
            continue
        t, n, near = is_ldr_s(w)
        if n == 31:
            continue
        fadd = 0x1e202800 | (t << 16) | (t << 5) | t
        # the FADD that doubles near, within FADD_WIN instructions, sT untouched in between
        fa = None
        for j in range(1, FADD_WIN + 1):
            x = im.word(a + 4 * j)
            if x is None:
                break
            if x == fadd:
                fa = a + 4 * j
                break
            if x == RET:
                break
        if fa is None:
            continue
        if any(('v%d' % t) in im.writes(im.ins(b)) for b in range(a + 4, fa, 4) if im.ins(b)):
            continue
        # the function also loads tan (near +0x14) on that base and multiplies the doubled near by it (FMUL S?,S2near,Stan, either order):
        # that leaves out the 3 x 4 matrices and other float blocks whose first word happens to be doubled
        s, e = im.func_bounds(a)
        tans = []
        for b in range(s, e, 4):
            x = u32(img, b)
            p, r = is_ldp_s(x), is_ldr_s(x)
            if p and p[2] == n and p[3] == near + 0x14:
                tans.append((b, p[0]))
            elif p and p[2] == n and p[3] == near + 0x10:
                tans.append((b, p[1]))
            elif r and r[1] == n and r[2] == near + 0x14:
                tans.append((b, r[0]))
        if not any((x & 0xffe0fc00) == 0x1e200800 and {(x >> 5) & 31, (x >> 16) & 31} == {t, tr}
                   for tb, tr in tans for b in range(max(fa, tb) + 4, e, 4) for x in (u32(img, b),)):
            continue
        # the offset load on the same base, anywhere in the function
        for b in range(s, e, 4):
            x = u32(img, b)
            p = is_ldp_s(x)
            if p and p[2] == n and p[3] == near + 0x1c and p[1] != 31:
                out.setdefault(b, (x, fadd_shift(p[1]), 'doUpdateMatrix: offset x, y (near +0x%x)' % near))
            r = is_ldr_s(x)
            if r and r[1] == n and r[2] == near + 0x20 and r[0] != 31:
                out.setdefault(b, (x, fadd_shift(r[0]), 'screen-to-world: offset y (near +0x%x)' % near))
    return out


def x0_alias(im, a, n):
    """whether Xn holds the function's x0 at a: n is 0, or a MOV Xn,X0 comes before in the function and nothing writes Xn in between"""
    s, _ = im.func_bounds(a)
    b = a - 4
    while b >= s:
        x = u32(im.img, b)
        if x == (0xaa0003e0 | n):   # MOV Xn,X0
            return True
        i = im.ins(b)
        if i is None:
            return False
        if 'sp' in im.writes(i) or 'x29' in im.writes(i):   # the prologue: the function's start (a frame set up before)
            return n == 0
        if i.mnemonic in ('bl', 'blr'):   # a call in between: x0 is not the function's any more
            return False
        if ('x%d' % n) in im.writes(i):
            return False
        b -= 4
    return n == 0


def find_dirty(im):
    """sead::Projection's dirty checks: {address of the CBZ/TBZ: (old, NOP, what)}"""
    out = {}
    img, end = im.img, im.end
    for a in range(0, end - 4, 4):
        w = u32(img, a)
        if (w & 0xfffffc00) != 0x39402000:   # LDRB Wt,[Xn,#8]
            continue
        t, n = w & 31, (w >> 5) & 31
        if n == 31 or t == 31:
            continue
        # the branch on the dirty byte: CBZ Wt or TBZ Wt,#0, within 4 instructions, wT untouched in between
        br = None
        for j in range(1, 5):
            b = a + 4 * j
            x = im.word(b)
            if x is None:
                break
            if (x & 0xff00001f) == (0x34000000 | t) or (x & 0xfff8001f) == (0x36000000 | t):
                br = b
                break
            i = im.ins(b)
            if i is None or ('x%d' % t) in im.writes(i) or i.mnemonic in ('b', 'bl', 'blr', 'br', 'ret'):
                break
        if br is None:
            continue
        if not x0_alias(im, a, n):
            continue
        # after it (the branch not taken): ldr Xv,[A] ; ldr Xv,[Xv,#slot] ; blr Xv with A a copy of Xn, then the dirty byte cleared
        # (strh/strb [A,#8]) or the device dirty byte checked (ldrb [A,#9])
        alias = {'x%d' % n}
        for b in range(a + 4, br, 4):   # mov x19,x0 between the LDRB and the branch (sead's getters keep this in a callee-saved register)
            x = u32(img, b)
            if (x & 0xffe0ffe0) == 0xaa0003e0 and 'x%d' % ((x >> 16) & 31) in alias:
                alias.add('x%d' % (x & 31))
        vt = {}
        called = False
        clear = False
        for b in range(br + 4, br + 4 + 4 * DIRTY_WIN, 4):
            i = im.ins(b)
            if i is None or i.mnemonic in ('ret', 'br'):
                break
            ops = i.operands
            if i.mnemonic == 'mov' and len(ops) == 2 and ops[1].type == A64.ARM64_OP_REG and reg_key(i.reg_name(ops[1].reg)) in alias:
                alias.add(reg_key(i.reg_name(ops[0].reg)))
                continue
            if i.mnemonic == 'ldr' and len(ops) == 2 and ops[1].type == A64.ARM64_OP_MEM and ops[0].type == A64.ARM64_OP_REG:
                d, base, disp = reg_key(i.reg_name(ops[0].reg)), reg_key(i.reg_name(ops[1].mem.base)), ops[1].mem.disp
                if base in alias and disp == 0 and d.startswith('x'):
                    vt[d] = 'vtable'
                    continue
                if vt.get(base) == 'vtable' and d.startswith('x'):
                    vt[d] = 'slot'
                    continue
            if i.mnemonic in ('bl', 'blr') and not called:
                # sead's getter calls the update first thing: another call before it is some other class's dirty flag
                if i.mnemonic == 'blr' and vt.get(reg_key(i.reg_name(ops[0].reg))) == 'slot':
                    called = True
                    continue
                break
            if i.mnemonic in ('strh', 'ldrb') and len(ops) == 2 and ops[1].type == A64.ARM64_OP_MEM:
                # dirty off and device dirty on in one store (strh [A,#8]), or the device dirty byte checked (ldrb [A,#9])
                base, disp = reg_key(i.reg_name(ops[1].mem.base)), ops[1].mem.disp
                if base in alias and (disp == 8 and i.mnemonic == 'strh' or disp == 9 and i.mnemonic == 'ldrb') and called:
                    clear = True
                    break
            wr = im.writes(i)
            for r in list(alias):
                if r in wr:
                    alias.discard(r)
            if i.mnemonic in ('bl', 'blr'):
                alias = {r for r in alias if r in ('x%d' % k for k in range(19, 29))}
        # the device dirty check may also come at the branch's target (the not-dirty path)
        if called and not clear:
            x = u32(img, br)
            tgt = br + (((x >> 5) & 0x7ffff) * 4 if (x & 0x7e000000) == 0x34000000 else ((x >> 5) & 0x3fff) * 4)
            i = im.ins(tgt)
            if i and i.mnemonic == 'ldrb' and i.operands[1].mem.disp == 9 and reg_key(i.reg_name(i.operands[1].mem.base)) == 'x%d' % n:
                clear = True
        if called and clear:
            out.setdefault(br, (u32(img, br), NOP, 'Projection dirty check (ldrb +0x8 on x%d at 0x%x): always recompute' % (n, a)))
    return out


def scan(img, text_end):
    """[(kind, offset, old word, new word, comment)] sorted by offset, each site once"""
    im = Image(img, text_end)
    rows = {}
    for off, (old, new, what) in find_dirty(im).items():
        rows[off] = ('word', off, old, new, what)
    for off, (old, new, what) in find_shift_add(im).items():
        rows.setdefault(off, ('shift_add', off, old, new, what))
    return [rows[k] for k in sorted(rows)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('image')
    ap.add_argument('--build', required=True, help='the main build ID (32 hex, lower case)')
    ap.add_argument('--text-end', type=lambda v: int(v, 0), default=None, help='the end of the text (default: the whole file)')
    ap.add_argument('--rows', action='store_true', help='only the game.tsv rows, no comment lines')
    a = ap.parse_args()
    img = open(a.image, 'rb').read()
    rows = scan(img, a.text_end or len(img))
    if not rows:
        sys.exit('no sead projection sites found: another engine, or another sead layout')
    for kind, off, old, new, what in rows:
        if not a.rows:
            print(f'# {what}')
        print(f'fov_plan\t{a.build}\t{kind}\tm0x{off:x}\t{le(old)}\t{le(new)}')


if __name__ == '__main__':
    main()
