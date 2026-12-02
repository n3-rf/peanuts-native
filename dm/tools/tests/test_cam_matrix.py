"""PEANUTS: cam_matrix rows (dm/host/fov_plan.h): the parser, the stub's words (Capstone) and the stub run on ARM64 (Unicorn) over projection
matrices of several engines: Fill (Hor+ on a wider screen, Vert+ on a taller one), field of view, View height, the orthographic and 1:1 filters,
the skip= filter, every register and NZCV kept.

Optional dependencies: capstone and unicorn (each test that needs one skips without it). CC=gcc names a compiler where there is no cc.
"""
import math
import os
import pathlib
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = os.environ.get('CC') or shutil.which('cc') or shutil.which('gcc')
try:
    import capstone
except ImportError:
    capstone = None
try:
    import unicorn as uc
    from unicorn import arm64_const as arm
except ImportError:
    uc = arm = None

BID = 'b424be150a8e7d78701cbe7a439d9ebf'
N169 = 16.0 / 9.0
BASE, PAGE, CODE = 0x10000000, 0x10400000, 0x10404000   # the image, the factor page and the stub page after it (as dm_module_arena_tail gives)
SITE = 0x1000
DRIVER = r'''
#include <stdio.h>
#include "fov_plan.h"
static unsigned char image[0x2000];
int main(int argc, char **argv) {
  struct fov_plan p;
  if (!strcmp(argv[1], "parse")) { printf("%d\n", fov_plan_parse(argv[2], argv[3], &p)); return 0; }
  if (!strcmp(argv[1], "page")) {   // w h pct shift: the page's first seven words as the loader writes them
    double shape = atoi(argv[3]) ? (double)atoi(argv[2]) / atoi(argv[3]) : 0;
    float v[7], k, rad;
    fov_values(atoi(argv[4]), &k, &rad);
    v[0] = k; v[1] = rad; v[2] = fov_shift_value(atoi(argv[5]));
    if (argc > 6 && !strcmp(argv[6], "native")) fov_cam_native(shape, v + 3);   // fold13l
    else if (argc > 6 && !strncmp(argv[6], "keep", 4)) fov_cam_keep(shape, !strcmp(argv[6], "keep"), v + 3);   // fold13v: keep / keepoff
    else if (argc > 6 && !strncmp(argv[6], "screen", 6)) fov_cam_screen(shape, !strcmp(argv[6], "screenkeep"), v + 3);   // fold13y: screen / screenkeep
    else fov_cam_values(shape, v + 3);
    for (unsigned i = 0; i < 7; i++) { uint32_t w; memcpy(&w, &v[i], 4); printf("%08x ", w); }
    printf("\n");
    return 0;
  }
  // apply <spec> <site word> <next word>: the parse count, apply's result, the site's word, then row 0's stub
  uint32_t site = (uint32_t)strtoul(argv[3], 0, 16), next = (uint32_t)strtoul(argv[4], 0, 16), st[FOV_STUB_WORDS] = {0}, w;
  memcpy(image + 0x1000, &site, 4); memcpy(image + 0x1004, &next, 4);
  int n = fov_plan_parse(argv[2], "b424be150a8e7d78701cbe7a439d9ebf", &p);
  int a = n < 0 ? n : fov_plan_apply(&p, image, sizeof image, 0x10000000, 0x10400000, 0x10404000, st);
  memcpy(&w, image + 0x1000, 4);
  printf("%d %d %08x", n, a, w);
  for (unsigned i = 0; i < FOV_STUB_WORDS; i++) printf(" %08x", st[i]);
  printf("\n");
  return 0;
}
'''


def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]
def bits(x): return struct.unpack('<I', struct.pack('<f', x))[0]
def fl(w): return struct.unpack('<f', struct.pack('<I', w))[0]
def le(w): return w.to_bytes(4, 'little').hex()
def row(site_word, layout='A', reg='x0', imm='0x1a0', *opts): return ','.join([BID, 'cam_matrix', 'm0x%x' % SITE, le(site_word), layout, reg, imm, *opts])


STR_Q3 = 0x3d800000 | ((0x1d0 // 16) << 10) | (0 << 5) | 3   # str q3,[x0,#0x1d0]: the matrix's last 16 bytes (x0 + 0x1a0 + 48), the site's own store
RET = 0xd65f03c0
NEXT = 0xd503201f   # a NOP after the site: where the stub comes back


def persp(fovy_deg, aspect, near, far, layout, kind='gl', t0=0.0, jitter=(0.0, 0.0)):
    """A perspective projection as the engine keeps it in memory (16 floats). gl: right-handed, clip.w = -z (sead, Unity); d3d: left-handed
    row-vector, clip.w = z, depth 0..1; ue: Unreal's reversed-Z infinite far, row vector."""
    f = 1.0 / math.tan(math.radians(fovy_deg) / 2)
    M = [[0.0] * 4 for _ in range(4)]   # M[r][c] in the clip = M . v sense
    M[0][0] = f / aspect; M[1][1] = f; M[1][2] = t0; M[0][2] = jitter[0]
    if kind == 'gl':
        M[1][2] += jitter[1]
        M[2][2] = -(far + near) / (far - near); M[2][3] = -2 * far * near / (far - near); M[3][2] = -1.0
    elif kind == 'd3d':
        M[1][2] += jitter[1]
        M[2][2] = far / (far - near); M[2][3] = -near * far / (far - near); M[3][2] = 1.0
    else:   # ue
        M[1][2] += jitter[1]
        M[2][2] = 0.0; M[2][3] = near; M[3][2] = 1.0
    return store(M, layout)


def ortho(w, h, near, far, layout):
    M = [[0.0] * 4 for _ in range(4)]
    M[0][0] = 2 / w; M[1][1] = 2 / h; M[2][2] = -2 / (far - near); M[2][3] = -(far + near) / (far - near); M[3][3] = 1.0
    return store(M, layout)


def store(M, layout):
    """Layout A: M[r][c] at r*4+c (sead's rows, column vector). Layout B: at c*4+r (Unity's column-major; D3D / Unreal row vectors keep the transpose by rows)."""
    if layout == 'A':
        return [f32(M[r][c]) for r in range(4) for c in range(4)]
    return [f32(M[r][c]) for c in range(4) for r in range(4)]


def math_of(mem, layout):
    return [[mem[r * 4 + c] if layout == 'A' else mem[c * 4 + r] for c in range(4)] for r in range(4)]


def expect(mem, layout, page, ysign=False):
    """What the stub must leave, float for float as the AArch64 instructions round (each division and product correctly rounded in f32)."""
    k, shift, ax, ay, lo, hi = fl(page[0]), fl(page[2]), fl(page[3]), fl(page[4]), fl(page[5]), fl(page[6])
    out = list(mem)
    if mem[15] != 0.0:
        return out
    ratio = f32(abs(f32(mem[5] / mem[0])))
    if not (lo <= ratio <= hi):
        return out
    out[0] = f32(mem[0] * f32(ax / k)); out[5] = f32(mem[5] * f32(ay / k))
    if shift != 0.0:
        T, W = (6, 14) if layout == 'A' else (9, 11)
        d = f32(shift + shift)
        out[T] = f32(mem[T] + d * mem[W]) if ysign else f32(mem[T] - d * mem[W])   # one rounding (FMADD / FMSUB), exact here: W is +-1
    return out


def ndc(mem, layout, v):
    M = math_of(mem, layout)
    c = [sum(M[r][i] * v[i] for i in range(4)) for r in range(4)]
    return c[0] / c[3], c[1] / c[3]


@unittest.skipUnless(CC, 'no C compiler')
class CamMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        src = pathlib.Path(cls.tmp.name) / 'd.c'; src.write_text(DRIVER)
        cls.exe = str(pathlib.Path(cls.tmp.name) / 'd')
        subprocess.run([CC, '-std=c11', '-D_GNU_SOURCE', '-Wall', '-Werror', '-I', str(ROOT / 'dm/host'), str(src), '-lm', '-o', cls.exe], check=True)

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def drv(self, *a): return subprocess.run([self.exe, *a], check=True, capture_output=True, text=True).stdout.split()
    def parse(self, spec, build=BID): return int(self.drv('parse', spec, build)[0])

    def apply(self, spec, site_word, next_word=NEXT):
        out = self.drv('apply', spec, '%08x' % site_word, '%08x' % next_word)
        n, a, site = int(out[0]), int(out[1]), int(out[2], 16)
        return n, a, site, [int(w, 16) for w in out[3:]]

    def page(self, w, h, pct=100, shift=0, native=False, mode=None): return [int(x, 16) for x in self.drv('page', str(w), str(h), str(pct), str(shift), *(['native'] if native else [mode] if mode else []))]

    # 1. the row's fields
    def test_parse(self):
        ok = [row(STR_Q3), row(RET, 'B', 'x19', '64'), row(STR_Q3, 'A', 'x30', '0', 'ysign=-'), row(STR_Q3, 'A', 'x8', '0x1a0', 'skip=0xa0:1', 'skip=164:10000'),
              row(STR_Q3, 'B', 'x15', '4092', 'skip=0:-2.5e1'), row(0xad000c02), row(0xbd001a3d),
              row(0xa94153f3, 'B', 'x21'), row(0xf84107f3, 'B', 'x0')]   # fold13u: a load or write-back of another register
        for s in ok:
            self.assertEqual(self.parse(s), 1, s)
            self.assertEqual(self.parse(s, 'd' * 32), 0, s)   # a row of another build: checked, left out
        bad = [row(STR_Q3, 'C'), row(STR_Q3, 'a'), row(STR_Q3, 'A', 'x16'), row(STR_Q3, 'A', 'x17'), row(STR_Q3, 'A', 'sp'), row(STR_Q3, 'A', 'x31'),
               row(STR_Q3, 'A', 'w0'), row(STR_Q3, 'A', 'x05'), row(STR_Q3, 'A', 'x'), row(STR_Q3, 'A', 'x0', '0x1a2'), row(STR_Q3, 'A', 'x0', '4096'),
               row(STR_Q3, 'A', 'x0', '#0x1a0'), row(STR_Q3, 'A', 'x0', '-4'), row(STR_Q3, 'A', 'x0', '0x1a0', 'ysign=+'),
               row(STR_Q3, 'A', 'x0', '0x1a0', 'ysign=-', 'ysign=-'), row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=0xa1:1'), row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=0xa0:'),
               row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=0xa0:nan'), row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=0xa0:inf'), row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=0xa0:1x'),
               row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=0:1', 'skip=4:1', 'skip=8:1'), row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=16384:1'),
               ','.join([BID, 'cam_matrix', 'm0x1000', le(STR_Q3), 'A', 'x0']),   # the offset missing
               row(0x94000005), row(0x90000008), row(0x36000048), row(0x58000040), row(0x1e211800), row(0xd65f0200), row(0xd61f0100),   # BL, ADRP, TBZ, LDR literal, FDIV, RET x16, BR
               row(0xf9400400), row(0xa94153f3, 'B', 'x19'), row(0xa94153f3, 'B', 'x20'), row(0xf84107f3, 'B', 'x19')]   # fold13u: the moved word changes Xn (a load into it, a write-back)
        for s in bad:
            self.assertEqual(self.parse(s), -1, s)
        self.assertEqual(self.parse(','.join([BID, 'cam_matrix', 'm0x1002', le(STR_Q3), 'A', 'x0', '0'])), -1)   # word aligned
        self.assertEqual(self.parse(','.join([BID, 'shift_add', 'm0x404', '0494562d', 'a5283f1e', 'A'])), -1)   # other kinds keep five fields
        # the expected word is checked at load, nothing written otherwise; the site becomes a B to row 0's stub
        n, a, site, st = self.apply(row(STR_Q3), STR_Q3)
        self.assertEqual((n, a), (1, 1)); self.assertEqual(site, 0x14000000 | ((CODE - (BASE + SITE)) // 4))
        n, a, site, st = self.apply(row(STR_Q3), STR_Q3 ^ 1)
        self.assertEqual((n, a, site), (1, -2, STR_Q3 ^ 1))

    def test_page_values(self):
        n = N169
        lo, hi = f32(n * 0.99), f32(n * 1.01)
        for (w, h), (ax, ay) in {(16, 9): (1.0, 1.0), (0, 0): (1.0, 1.0), (21, 9): (f32(n / (21 / 9)), 1.0), (313, 282): (1.0, f32((313 / 282) / n)),
                                 (282, 313): (1.0, f32((282 / 313) / n)), (4, 3): (1.0, f32((4 / 3) / n))}.items():
            p = self.page(w, h, 150, -25)
            self.assertEqual([fl(x) for x in p], [1.5, f32(1.5 * math.pi / 180), -0.25, ax, ay, lo, hi], (w, h))

    # 2. the stub's words, disassembled
    @unittest.skipUnless(capstone, 'optional dependency: capstone')
    def test_words(self):
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        def listing(spec, word):
            n, a, site, st = self.apply(spec, word)
            self.assertEqual((n, a), (1, 1))
            body = st[:next(i for i in range(len(st) - 1, -1, -1) if st[i]) + 1]
            ins = list(md.disasm(b''.join(struct.pack('<I', w) for w in body), CODE))
            return [f'{i.mnemonic} {i.op_str}'.strip() for i in ins], body
        got, body = listing(row(STR_Q3, 'A', 'x8', '0x1a0', 'ysign=-', 'skip=0xa0:1', 'skip=0xa4:10000'), STR_Q3)
        back = BASE + SITE + 4
        want = ['str q3, [x0, #0x1d0]', 'sub sp, sp, #0x50', 'stp x16, x17, [sp]', 'mrs x16, nzcv', 'str x16, [sp, #0x10]', 'stp q30, q31, [sp, #0x20]',
                'str q29, [sp, #0x40]', 'add x17, x8, #0x1a0', f'adrp x16, #{PAGE:#x}', 'ldr s31, [x17, #0x3c]', 'fcmp s31, #0.0', 'b.ne #OUT',
                'ldr s30, [x17]', 'ldr s29, [x17, #0x14]', 'fdiv s29, s29, s30', 'fabs s29, s29', 'ldp s30, s31, [x16, #0x14]', 'fcmp s29, s30', 'b.lt #OUT',
                'fcmp s29, s31', 'b.gt #OUT', 'ldr s29, [x8, #0xa0]', 'ldr s30, #LIT0', 'fcmp s29, s30', 'b.ne #SCALE', 'ldr s29, [x8, #0xa4]', 'ldr s30, #LIT1',
                'fcmp s29, s30', 'b.eq #OUT', 'ldr s29, [x16]', 'ldr s31, [x16, #0xc]', 'fdiv s31, s31, s29', 'ldr s30, [x17]', 'fmul s30, s30, s31',
                'str s30, [x17]', 'ldr s31, [x16, #0x10]', 'fdiv s31, s31, s29', 'ldr s30, [x17, #0x14]', 'fmul s30, s30, s31', 'str s30, [x17, #0x14]',
                'ldr s31, [x16, #8]', 'fcmp s31, #0.0', 'b.eq #OUT', 'fadd s31, s31, s31', 'ldr s30, [x17, #0x38]', 'ldr s29, [x17, #0x18]',
                'fmadd s29, s31, s30, s29', 'str s29, [x17, #0x18]', 'ldr q29, [sp, #0x40]', 'ldp q30, q31, [sp, #0x20]', 'ldr x16, [sp, #0x10]',
                'msr nzcv, x16', 'ldp x16, x17, [sp]', 'add sp, sp, #0x50', f'b #{back:#x}']
        out = CODE + 4 * want.index('ldr q29, [sp, #0x40]'); lit = CODE + 4 * len(want)
        want = [w.replace('#OUT', f'#{out:#x}').replace('#SCALE', f'#{CODE + 4 * want.index("ldr s29, [x16]"):#x}').replace('#LIT0', f'#{lit:#x}').replace('#LIT1', f'#{lit + 4:#x}') for w in want]
        self.assertEqual(got[:len(want)], want)
        self.assertEqual(body[len(want):], [bits(1.0), bits(10000.0)])   # the skip values after the code
        self.assertLessEqual(len(body), 64)
        # layout B, no option: T at +36, W at +44, FMSUB; the RET form ends with the RET and has no moved word
        got, _ = listing(row(STR_Q3, 'B'), STR_Q3)
        self.assertIn('ldr s30, [x17, #0x2c]', got); self.assertIn('ldr s29, [x17, #0x24]', got); self.assertIn('fmsub s29, s31, s30, s29', got)
        self.assertEqual(got[-1], f'b #{back:#x}'); self.assertEqual(len(got), 47)
        got, _ = listing(row(RET, 'B', 'x0', '0x1a0'), RET)
        self.assertEqual(got[0], 'sub sp, sp, #0x50'); self.assertEqual(got[-1], 'ret'); self.assertEqual(len(got), 46)

    # 3. the stub run on sample matrices
    @unittest.skipUnless(uc, 'optional ARM64 execution dependency: unicorn')
    def test_execution(self):
        sead = persp(50.0, N169, 10.0, 50000.0, 'A', 'gl', t0=0.0)
        sead_off = persp(50.0, N169, 10.0, 50000.0, 'A', 'gl', t0=0.05)
        d3d = persp(60.0, N169, 0.1, 1000.0, 'B', 'd3d', jitter=(0.0003, -0.0002))
        ue = persp(70.0, N169, 10.0, 0.0, 'B', 'ue', jitter=(0.0004, 0.0001))
        unity = persp(60.0, N169, 0.3, 1000.0, 'B', 'gl', t0=-0.02)
        orthoA = ortho(1280, 720, 0, 1, 'A'); orthoB = ortho(1280, 720, 0, 1, 'B')
        cube = persp(90.0, 1.0, 0.1, 100.0, 'A', 'gl'); cubeB = persp(90.0, 1.0, 0.1, 100.0, 'B', 'd3d')
        shapes = [(16, 9), (7, 3), (313, 282), (282, 313), (4, 3)]
        cases = [('sead', 'A', sead), ('sead off-centre', 'A', sead_off), ('d3d', 'B', d3d), ('unreal reversed-Z', 'B', ue), ('unity', 'B', unity),
                 ('ortho A', 'A', orthoA), ('ortho B', 'B', orthoB), ('cubemap', 'A', cube), ('cubemap B', 'B', cubeB)]
        runs = 0
        for name, layout, mem in cases:
            for ret in (False, True):
                spec = row(RET if ret else STR_Q3, layout, 'x0', '0x1a0')
                n, a, site, st = self.apply(spec, RET if ret else STR_Q3)
                self.assertEqual((n, a), (1, 1))
                for (w, h) in shapes:
                    for pct, shift in ((100, 0), (150, 0), (100, 25), (100, -25), (150, 25)):
                        page = self.page(w, h, pct, shift)
                        got = self.run_stub(site, st, page, mem, ret=ret)
                        want = expect(mem, layout, page)
                        self.assertEqual([bits(x) for x in got], [bits(x) for x in want], (name, ret, w, h, pct, shift))
                        runs += 1
                        if name.startswith(('ortho', 'cube')) or ((w, h) == (16, 9) and pct == 100 and shift == 0):
                            self.assertEqual([bits(x) for x in got], [bits(x) for x in mem], (name, w, h, pct, shift))   # untouched, bit for bit
                        else:
                            self.check_meaning(name, layout, mem, got, w / h, pct / 100, shift / 100)
        self.assertEqual(runs, len(cases) * 2 * len(shapes) * 5)

    # fold13l: the game renders at the screen's shape (a native row and its HUD overlay): the stub takes matrices of that shape
    @unittest.skipUnless(uc, 'optional ARM64 execution dependency: unicorn')
    def test_native(self):
        n = N169
        for (w, h) in ((7, 3), (313, 282), (282, 313), (4, 3)):
            s = w / h
            p = self.page(w, h, 100, 0, native=True)
            f = f32(s / n) if s < n else 1.0
            self.assertEqual([fl(x) for x in p[3:]], [f, f, f32(s * 0.99), f32(s * 1.01)], (w, h))
        runs = 0
        for name, layout, kind in (('d3d', 'B', 'd3d'), ('sead', 'A', 'gl'), ('witcher-like', 'B', 'd3d')):
            spec = row(STR_Q3, layout, 'x0', '0x1a0')
            n_, a, site, st = self.apply(spec, STR_Q3)
            self.assertEqual((n_, a), (1, 1))
            for (w, h) in ((7, 3), (313, 282), (282, 313)):
                s = w / h
                mem = persp(55.0, s, 0.2, 2000.0, layout, kind, jitter=(0.0002, -0.0003) if kind == 'd3d' else (0.0, 0.0))
                for pct, shift in ((100, 0), (150, 0), (100, 20), (130, -15)):
                    page = self.page(w, h, pct, shift, native=True)
                    got = self.run_stub(site, st, page, mem)
                    self.assertEqual([bits(x) for x in got], [bits(x) for x in expect(mem, layout, page)], (name, w, h, pct, shift))
                    tx0, ty0, tx, ty = 1 / abs(mem[0]), 1 / abs(mem[5]), 1 / abs(got[0]), 1 / abs(got[5])
                    z = pct / 100
                    if s < n:   # Vert+: the 16:9 width at the game's vertical angle, the height gained
                        self.assertAlmostEqual(tx, ty0 * n * z, places=4, msg=(name, w, h))
                        self.assertAlmostEqual(ty, ty0 * (n / s) * z, places=4, msg=(name, w, h))
                    else:   # already Hor+: only the field of view
                        self.assertAlmostEqual(ty, ty0 * z, places=5, msg=(name, w, h)); self.assertAlmostEqual(tx, tx0 * z, places=5, msg=(name, w, h))
                    runs += 1
                # a 16:9 matrix in native mode (another camera): left alone
                mem169 = persp(55.0, n, 0.2, 2000.0, layout, kind)
                if abs(s - n) > 0.05:
                    got = self.run_stub(site, st, self.page(w, h, 150, 20, native=True), mem169)
                    self.assertEqual([bits(x) for x in got], [bits(x) for x in mem169], (name, 'a 16:9 matrix', w, h))
        self.assertEqual(runs, 36)

    # fold13y: screen render (DM_SCREEN_RENDER=1): the game renders an image of the screen's shape s (asp_render_size), its cameras build matrices of shape s:
    # the band is s, no second aspect correction (ax = ay = 1), the field of view and View height act; keep width scales P00 and P11 by s / (16/9) on a taller
    # screen (as fov_cam_native); a 16:9 matrix (another camera) is left alone
    @unittest.skipUnless(uc, 'optional ARM64 execution dependency: unicorn')
    def test_screen_render(self):
        n = N169
        for (w, h) in ((1008, 912), (856, 1072), (1280, 720), (7, 3)):
            s = w / h
            self.assertEqual([fl(x) for x in self.page(w, h, 150, 20, mode='screen')[3:]], [1.0, 1.0, f32(s * 0.99), f32(s * 1.01)], (w, h))
            f = f32(s / n) if s < n else 1.0
            self.assertEqual([fl(x) for x in self.page(w, h, 150, 20, mode='screenkeep')[3:]], [f, f, f32(s * 0.99), f32(s * 1.01)], (w, h))
            self.assertEqual(self.page(w, h, 100, 0, mode='screenkeep'), self.page(w, h, 100, 0, native=True), 'keep width is the native page')
        self.assertEqual([fl(x) for x in self.page(0, 0, 100, 0, mode='screen')[3:]], [1.0, 1.0, 0.0, 0.0], 'no shape: off')
        runs = 0
        for name, layout, kind in (('d3d', 'B', 'd3d'), ('sead', 'A', 'gl'), ('ue', 'B', 'ue')):
            n_, a, site, st = self.apply(row(STR_Q3, layout, 'x0', '0x1a0'), STR_Q3)
            self.assertEqual((n_, a), (1, 1))
            for (w, h) in ((1008, 912), (856, 1072), (7, 3)):
                s = w / h
                mem = persp(55.0, s, 0.2, 2000.0, layout, kind)
                for pct, shift in ((100, 0), (150, 0), (100, 20), (130, -15)):
                    for mode in ('screen', 'screenkeep'):
                        page = self.page(w, h, pct, shift, mode=mode)
                        got = self.run_stub(site, st, page, mem)
                        self.assertEqual([bits(x) for x in got], [bits(x) for x in expect(mem, layout, page)], (name, w, h, pct, shift, mode))
                        tx0, ty0, tx, ty = 1 / abs(mem[0]), 1 / abs(mem[5]), 1 / abs(got[0]), 1 / abs(got[5])
                        z = pct / 100
                        if mode == 'screenkeep' and s < n:   # Vert+: the 16:9 width at the game's vertical angle
                            self.assertAlmostEqual(tx, ty0 * n * z, places=4, msg=(name, w, h))
                            self.assertAlmostEqual(ty, ty0 * (n / s) * z, places=4, msg=(name, w, h))
                        else:   # the game's own shape, only the field of view
                            self.assertAlmostEqual(tx, tx0 * z, places=5, msg=(name, w, h)); self.assertAlmostEqual(ty, ty0 * z, places=5, msg=(name, w, h))
                        runs += 1
                mem169 = persp(55.0, n, 0.2, 2000.0, layout, kind)
                got = self.run_stub(site, st, self.page(w, h, 150, 20, mode='screen'), mem169)
                self.assertEqual([bits(x) for x in got], [bits(x) for x in mem169], (name, 'a 16:9 matrix', w, h))
        self.assertEqual(runs, 72)

    # fold13v: Fill keep width ("fill" rows): the camera already has the screen's shape s from aspect_plan rows (Hor-); keep width on scales P00 and
    # P11 by s / (16/9) on a taller screen (the 16:9 width back, more above and below), leaves a wider one (already Hor+), and never applies the
    # field of view or View height (the plan's own rows do); off, or at Fit, every matrix is left as the game made it
    @unittest.skipUnless(uc, 'optional ARM64 execution dependency: unicorn')
    def test_keep_width(self):
        n = N169
        self.assertEqual(self.parse(row(STR_Q3, 'A', 'x19', '0xc', 'fill', 'skip=0x98:1', 'skip=0x9c:10000')), 1)
        self.assertEqual(self.parse(row(STR_Q3, 'A', 'x19', '0xc', 'fill', 'fill')), -1)
        for (w, h) in ((313, 282), (7, 3)):
            s = w / h
            p = self.page(w, h, 150, 20, mode='keep')
            f = f32(s / n) if s < n else 1.0
            self.assertEqual([fl(x) for x in p[3:]], [f, f, f32(s * 0.99), f32(s * 1.01)], (w, h))
            self.assertEqual([fl(x) for x in self.page(w, h, 150, 20, mode='keepoff')[3:]], [1.0, 1.0, 0.0, 0.0])
        self.assertEqual([fl(x) for x in self.page(0, 0, 100, 0, mode='keep')[3:]], [1.0, 1.0, 0.0, 0.0], 'Fit: off')
        spec = row(STR_Q3, 'A', 'x0', '0x1a0', 'fill', 'skip=0xa0:1', 'skip=0xa4:10000')
        n_, a, site, st = self.apply(spec, STR_Q3)
        self.assertEqual((n_, a), (1, 1))
        runs = 0
        for (w, h) in ((313, 282), (282, 313), (4, 3), (7, 3)):
            s = w / h
            mem = persp(55.0, s, 0.2, 2000.0, 'A', 'gl', t0=0.03)   # the camera at the screen's shape (aspect_plan rows)
            for pct, shift in ((100, 0), (150, 25)):   # the page's field of view and View height: not this row's
                page = self.page(w, h, pct, shift, mode='keep')
                got = self.run_stub(site, st, page, mem)
                want = list(mem)
                if s < n:
                    want[0] = f32(mem[0] * f32(s / n)); want[5] = f32(mem[5] * f32(s / n))
                    self.assertAlmostEqual(1 / got[0], (1 / mem[5]) * n, places=4, msg=(w, h))   # the 16:9 width at the game's vertical angle
                    self.assertAlmostEqual(got[5] / got[0], mem[5] / mem[0], places=5)   # still the screen's shape
                self.assertEqual([bits(x) for x in got], [bits(x) for x in want], (w, h, pct, shift))
                self.assertEqual([bits(x) for x in self.run_stub(site, st, self.page(w, h, pct, shift, mode='keepoff'), mem)], [bits(x) for x in mem], 'off')
                self.assertEqual([bits(x) for x in self.run_stub(site, st, page, mem, obj_extra={0xa0: 1.0, 0xa4: 10000.0})], [bits(x) for x in mem], 'the HUD camera')
                runs += 1
            mem169 = persp(55.0, n, 0.2, 2000.0, 'A', 'gl')   # another camera left at 16:9, an orthographic one
            self.assertEqual([bits(x) for x in self.run_stub(site, st, self.page(w, h, 100, 0, mode='keep'), mem169)], [bits(x) for x in mem169])
            o = ortho(1280, 720, 0.0, 1.0, 'A')
            self.assertEqual([bits(x) for x in self.run_stub(site, st, self.page(w, h, 100, 0, mode='keep'), o)], [bits(x) for x in o])
        self.assertEqual(runs, 8)

    # fold13x: fovy_keep rows (Fill keep width at the camera's angle): a BL or B site, s0..s7, and the plan's fn_tanf / fn_atanf rows. The stub is run on
    # the three games' own code by tmp-fill-pr/keepemu/kemu.py (their mains are not in the repository)
    def test_fovy_keep_parse(self):
        fn = f'{BID},fn_tanf,m0x1800,d03e00b0,d03e00b0;{BID},fn_atanf,m0x1810,d03e0090,d03e0090'
        ok = lambda site, reg: f'{BID},fovy_keep,m0x1000,{site},{reg};' + fn
        self.assertEqual(self.parse(ok('6f1bf797', 's0')), 3)   # a BL
        self.assertEqual(self.parse(ok('c23f0614', 's2')), 3)   # a B (a tail call)
        self.assertEqual(self.parse(ok('6f1bf797', 's8')), -1)
        self.assertEqual(self.parse(ok('1f2003d5', 's0')), -1, 'not a branch')
        self.assertEqual(self.parse(f'{BID},fovy_keep,m0x1000,6f1bf797,s0'), -1, 'no tanf / atanf rows')

    def check_meaning(self, name, layout, mem, got, s, z, p, ysign=False):
        """The formulas' meaning: tan of the half angles (1 / P00, 1 / P11) Hor+ / Vert+ times z, the picture's shape s, and NDC y moved by -2p."""
        tx0, ty0, tx, ty = 1 / abs(mem[0]), 1 / abs(mem[5]), 1 / abs(got[0]), 1 / abs(got[5])
        self.assertAlmostEqual(tx / ty, s if abs(s - N169) > 1e-9 else tx0 / ty0, places=4, msg=name)
        if s >= N169:
            self.assertAlmostEqual(ty / ty0, z, places=5, msg=(name, s))   # Hor+: the vertical field of view kept (times z)
        if s <= N169:
            self.assertAlmostEqual(tx / tx0, z, places=5, msg=(name, s))   # Vert+: the 16:9 horizontal kept (times z), height gained
        v = [0.3, -0.7, -5.0 if 'unreal' not in name and 'd3d' not in name else 5.0, 1.0]
        y1 = ndc(got, layout, v)[1]
        # the shift alone: compare with the matrix that has only the scale
        scaled = list(got); T, W = (6, 14) if layout == 'A' else (9, 11); scaled[T] = mem[T]
        dy = y1 - ndc(scaled, layout, v)[1]
        self.assertAlmostEqual(dy, (2 * p if ysign else -2 * p), places=5, msg=(name, p))

    def run_stub(self, site, stub, page, mem, ret=False, obj_extra=None, rng=None, twice=False, page_after=None):
        """Runs the site's B and the stub with every register random; checks x0-x30, q0-q31, SP and NZCV come back as they were (but the
        site's own store); returns the matrix after."""
        rng = rng or random.Random(1)
        u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        u.mem_map(BASE, 0x10000); u.mem_map(PAGE, 0x8000)
        obj, stack, lr = 0x20000000, 0x30000000, BASE + 0x8000
        u.mem_map(obj, 0x10000); u.mem_map(stack, 0x10000)
        u.reg_write(arm.UC_ARM64_REG_CPACR_EL1, 3 << 20)
        u.mem_write(BASE + SITE, struct.pack('<II', site, NEXT))
        u.mem_write(CODE, struct.pack('<64I', *stub))
        u.mem_write(PAGE, struct.pack('<7I', *page))
        raw = struct.pack('<16f', *mem)
        u.mem_write(obj + 0x1a0, raw[:48] if not ret else raw)   # the site's store writes the last row
        for off, val in (obj_extra or {}).items():
            u.mem_write(obj + off, struct.pack('<f', val))
        xs = [rng.getrandbits(64) for _ in range(31)]
        xs[0] = obj; xs[30] = lr
        for i in range(29):
            u.reg_write(arm.UC_ARM64_REG_X0 + i, xs[i])
        u.reg_write(arm.UC_ARM64_REG_X29, xs[29]); u.reg_write(arm.UC_ARM64_REG_X30, xs[30])
        qs = [rng.getrandbits(128) for _ in range(32)]
        qs[3] = int.from_bytes(raw[48:], 'little')
        for i in range(32):
            u.reg_write(arm.UC_ARM64_REG_Q0 + i, qs[i])
        nzcv = rng.choice([0x0, 0x60000000, 0x90000000, 0xf0000000, 0x30000000])
        u.reg_write(arm.UC_ARM64_REG_NZCV, nzcv)
        sp = stack + 0x8000; u.reg_write(arm.UC_ARM64_REG_SP, sp)
        guard = bytes(rng.getrandbits(8) for _ in range(0x100)); u.mem_write(sp, guard)   # the caller's frame above SP: untouched
        end = lr if ret else BASE + SITE + 4
        u.emu_start(BASE + SITE, end, count=200)
        self.assertEqual(u.reg_read(arm.UC_ARM64_REG_PC), end)
        if twice or page_after:
            if page_after: u.mem_write(PAGE, struct.pack('<7I', *page_after))
            u.emu_start(BASE + SITE, end, count=200)
        for i in range(29):
            self.assertEqual(u.reg_read(arm.UC_ARM64_REG_X0 + i), xs[i], f'x{i}')
        self.assertEqual(u.reg_read(arm.UC_ARM64_REG_X29), xs[29]); self.assertEqual(u.reg_read(arm.UC_ARM64_REG_X30), xs[30])
        for i in range(32):
            self.assertEqual(u.reg_read(arm.UC_ARM64_REG_Q0 + i), qs[i], f'q{i}')
        self.assertEqual(u.reg_read(arm.UC_ARM64_REG_NZCV), nzcv, 'nzcv')
        self.assertEqual(u.reg_read(arm.UC_ARM64_REG_SP), sp)
        self.assertEqual(bytes(u.mem_read(sp, 0x100)), guard)
        return list(struct.unpack('<16f', bytes(u.mem_read(obj + 0x1a0, 64))))

    @unittest.skipUnless(uc, 'optional ARM64 execution dependency: unicorn')
    def test_options_and_hazards(self):
        sead = persp(50.0, N169, 10.0, 50000.0, 'A', 'gl', t0=0.05)
        page = self.page(313, 282, 100, 25)
        # ysign=-: the other way
        n, a, site, st = self.apply(row(STR_Q3, 'A', 'x0', '0x1a0', 'ysign=-'), STR_Q3)
        got = self.run_stub(site, st, page, sead)
        self.assertEqual([bits(x) for x in got], [bits(x) for x in expect(sead, 'A', page, ysign=True)])
        self.check_meaning('sead ysign', 'A', sead, got, 313 / 282, 1.0, 0.25, ysign=True)
        # skip=: sead's perspective HUD (near 1, far 10000 in the object) left alone; near 1 with another far is a camera
        spec = row(STR_Q3, 'A', 'x0', '0x1a0', 'skip=0xa0:1', 'skip=0xa4:10000')
        n, a, site, st = self.apply(spec, STR_Q3)
        self.assertEqual([bits(x) for x in self.run_stub(site, st, page, sead, obj_extra={0xa0: 1.0, 0xa4: 10000.0})], [bits(x) for x in sead])
        self.assertEqual([bits(x) for x in self.run_stub(site, st, page, sead, obj_extra={0xa0: 1.0, 0xa4: 5000.0})], [bits(x) for x in expect(sead, 'A', page)])
        self.assertEqual([bits(x) for x in self.run_stub(site, st, page, sead, obj_extra={0xa0: 2.0, 0xa4: 10000.0})], [bits(x) for x in expect(sead, 'A', page)])
        # the page rewritten between two frames (a fold): each frame's matrix is the producer's fresh one, so the second run uses the new numbers
        n, a, site, st = self.apply(row(STR_Q3), STR_Q3)
        p2 = self.page(7, 3, 100, 0)
        self.assertEqual([bits(x) for x in self.run_stub(site, st, p2, sead)], [bits(x) for x in expect(sead, 'A', p2)])
        # cumulation (camera.md pitfall 1): the same matrix run twice. Fill alone is caught by the 16:9 filter (the second run sees the new shape)...
        fill = self.page(313, 282, 100, 0)
        once = expect(sead, 'A', fill)
        self.assertEqual([bits(x) for x in self.run_stub(site, st, fill, sead, twice=True)], [bits(x) for x in once])
        # ...but a field of view alone keeps 16:9 and is applied again: a site on a reader of a matrix nobody rewrites would zoom out every frame
        fov = self.page(16, 9, 150, 0)
        twice = self.run_stub(site, st, fov, sead, twice=True)
        self.assertNotEqual(bits(twice[0]), bits(expect(sead, 'A', fov)[0]))
        self.assertEqual([bits(x) for x in twice], [bits(x) for x in expect(expect(sead, 'A', fov), 'A', fov)])
        # a y flipped in the matrix (negative P11) is still 16:9
        flipped = list(sead); flipped[5] = -flipped[5]
        self.assertEqual([bits(x) for x in self.run_stub(site, st, fill, flipped)], [bits(x) for x in expect(flipped, 'A', fill)])
        self.assertNotEqual(bits(expect(flipped, 'A', fill)[5]), bits(flipped[5]))
        # a matrix just outside the 1 % band (a split-screen 16:18 view, a 1.8 ratio) untouched
        for asp in (16 / 18, 1.80, 1.76):
            m = persp(50.0, asp, 10.0, 500.0, 'A', 'gl')
            r = self.run_stub(site, st, fill, m)
            self.assertEqual([bits(x) for x in r], [bits(x) for x in (m if abs(asp / N169 - 1) > 0.01 else expect(m, 'A', fill))], asp)

    def test_profile_rows_and_wiring(self):
        """Every cam_matrix row in dm/games has the fields build.gradle takes; the launcher, the app and the loader know the kind."""
        for tsv in sorted((ROOT / 'dm/games').glob('*/game.tsv')):
            for line in tsv.read_text(encoding='utf-8').splitlines():
                r = line.split('\t')
                if r[0] == 'fov_plan' and len(r) > 2 and r[2] == 'cam_matrix':
                    self.assertEqual(self.parse(','.join(r[1:]), r[1]), 1, f'{tsv}: {line}')
        gradle = (ROOT / 'android/app/build.gradle').read_text(encoding='utf-8')
        self.assertIn("'cam_matrix'", gradle)
        prof = (ROOT / 'android/app/src/main/java/dev/nxnative/android/Profile.java').read_text(encoding='utf-8')
        self.assertIn('camMatrixMatches(mainBuild)', prof)
        loader = (ROOT / 'dm/host/loader.c').read_text(encoding='utf-8')
        self.assertIn('return g_asp_live || g_cam_live;', loader); self.assertIn('cam_aspect_set(shape)', loader)
        self.assertIn('fill|hfov|skip=', gradle); self.assertIn('keepWidthMatches', prof); self.assertIn('nxhost_keep_width_set', loader)   # fold13v


if __name__ == '__main__':
    unittest.main()
