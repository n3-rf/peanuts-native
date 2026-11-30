#!/usr/bin/env python3
"""PEANUTS(personal build fold13): candidate View height rows (fov_plan shift_add, and the word rows that make sead recompute its projections) for a sead game.

sead::PerspectiveProjection keeps, one after the other: near, far, fovy, sin, cos, tan (of half fovy), aspect, offset x, offset y. Its doUpdateMatrix
starts by doubling near (ldr s1,[x0,#near] ; fadd s1,s1,s1) and loads tan with the word after it, then the offset as a pair (ldp sA,sB,[x0,#near+0x1c]).
The screen-to-world helpers beside it double near the same way and load offset y alone (ldr s?,[x0,#near+0x20]). sead::Projection's getters check the
dirty byte +0x8 (ldrb w8,[x0,#8] ; cbz w8) before a virtual call. This prints those sites as game.tsv rows, to check by hand (dm/games/FILL-HUD-FOV.md):
it reads the main image as the packer leaves it (main.orig.bin / main.patched.bin / a decompressed NSO's text at 0).

  find_sead_projection.py <main image> --build <main build ID> [--text-end 0x...]
"""
import argparse
import struct
import sys

try:
    import capstone
except ImportError:
    sys.exit('[RED] needs capstone (pip install capstone)')


def u32(img, a):
    return struct.unpack_from('<I', img, a)[0]


def fadd_shift(reg):
    """FADD Sreg,Sreg,S31"""
    return 0x1e3f2800 | (reg << 5) | reg


def le(w):
    return struct.pack('<I', w).hex()


def scan(img, text_end):
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    md.detail = False
    rows = []
    n = min(text_end, len(img)) // 4
    for i in range(n - 12):
        a = i * 4
        w = u32(img, a)
        # ldr sT,[x0,#imm] (32-bit SIMD, unsigned offset, base x0) followed by fadd sT,sT,sT: near doubled
        if (w & 0xffc003e0) == 0xbd400000:
            t = w & 31
            near = ((w >> 10) & 0xfff) * 4
            if u32(img, a + 4) != (0x1e202800 | (t << 16) | (t << 5) | t):
                continue
            for j in range(2, 12):
                b = a + 4 * j
                x = u32(img, b)
                if (x & 0xffc003e0) == 0x2d400000:   # LDP S,S,[x0,#imm] (signed offset)
                    off = ((x >> 15) & 0x7f)
                    off = (off - 128 if off & 64 else off) * 4
                    if off == near + 0x1c:
                        rows.append(('shift_add', b, x, fadd_shift((x >> 10) & 31), 'doUpdateMatrix: offset x, y'))
                        break
                if (x & 0xffc003e0) == 0xbd400000 and ((x >> 10) & 0xfff) * 4 == near + 0x20:   # LDR S,[x0,#offset y]
                    rows.append(('shift_add', b, x, fadd_shift(x & 31), 'screen-to-world: offset y'))
                    break
        # ldrb w8,[x0,#8] then a cbz w8 within 4 words, then the virtual update (blr x8) and the dirty flags' store: sead::Projection's getters
        if w == 0x39402008:
            for j in range(1, 5):
                b = a + 4 * j
                x = u32(img, b)
                if (x & 0xff00001f) == 0x34000008:   # CBZ W8
                    body = img[b + 4:b + 4 + 40]
                    ins = [k.mnemonic + ' ' + k.op_str for k in md.disasm(body, b + 4)]
                    # sead's own: after the virtual doUpdateMatrix, dirty off and device-dirty on in one store (mov w8,#0x100 ; strh w8,[xN,#8])
                    if any(s.startswith('blr x8') for s in ins) and 'mov w8, #0x100' in ins and any(s.startswith('strh w8, [x') and s.endswith(', #8]') for s in ins):
                        rows.append(('word', b, x, 0xd503201f, 'Projection dirty check: always recompute'))
                    break
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('image')
    ap.add_argument('--build', required=True, help='the main build ID (32 hex, lower case)')
    ap.add_argument('--text-end', type=lambda v: int(v, 0), default=None, help='the end of the text (default: the whole file)')
    a = ap.parse_args()
    img = open(a.image, 'rb').read()
    rows = scan(img, a.text_end or len(img))
    if not rows:
        sys.exit('no sead projection sites found: another engine, or another sead layout')
    for kind, off, old, new, what in rows:
        print(f'# {what}')
        print(f'fov_plan\t{a.build}\t{kind}\tm0x{off:x}\t{le(old)}\t{le(new)}')


if __name__ == '__main__':
    main()
