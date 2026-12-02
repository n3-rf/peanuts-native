"""The HUD placed live (dm/host/hud_anchor.h): the UI library's fields are declared by each game's hud_anchor row, none is built into the host.

- Breath of the Wild 1.9.0, Super Mario Odyssey 1.4.1 and Mario Kart 8 Deluxe 4.0.1 (nn::ui2d, now declared in their game.tsv) give the same stubs and
  the same page, word for word, as the generator before the fields were declared (its digests below; and, when this clone's history has it, that
  generator itself, built from git, with the profiles of that commit).
- A layout descriptor that is not nn::ui2d's (an id for a name, a translation as a vec2 in another register's matrix, a layout name in a resource,
  no parent, no flags, no stretch rows): the stub is run in Unicorn and moves the object it names, and only it.
- Malformed rows are refused, the trace's names (strings or ids) give back the stub's key.
"""
import hashlib
import os
import pathlib
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
HOST = ROOT / 'dm' / 'host'
CC = os.environ.get('CC') or shutil.which('cc') or shutil.which('gcc')
GAMES = {'0100000000010000': 'b424be150a8e7d78701cbe7a439d9ebf',   # Super Mario Odyssey 1.4.1
         '0100152000022000': '158c0c7399aabd7bf83795c2ef3484c7',   # Mario Kart 8 Deluxe 4.0.1
         '01007EF00011E000': 'cd57b23fa4bbad65803d9788c01821ee'}   # Breath of the Wild 1.9.0
PRE_CHANGE = '6d918a7d'   # the last commit with nn::ui2d's offsets in the host
# sha256 of the harness's output (every stub word at two page alignments, the page at four shapes) with the generator and profiles of PRE_CHANGE
GOLDEN = {'0100000000010000': 'cb94926b69de23d287d0165a669beeb00dd9684b83a6c82ddb4c2b04cb0db110',
          '0100152000022000': 'b04d2ebb8b2501f82d42bfd3fe4aa9bad8f25f4db2b1458a58fb0c3ff7b85810',
          '01007EF00011E000': 'bee2dcd76b430b1953bea2422944b68479c1272a19c33b3c5e03714b2d08db22'}

HARNESS = r'''
#include "hud_anchor.h"
#include <inttypes.h>
static char buf[1 << 20];
static uint32_t pg[HUD_PAGE_BYTES / 4];
int main(int argc, char **argv) {
  if (argc >= 5 && !strcmp(argv[1], "key")) { printf("%08x\n", hud_key(argv[2], argv[3], argv[4])); return 0; }
  FILE *f = fopen(argv[2], "r");
  size_t n = fread(buf, 1, sizeof buf - 1, f);
  fclose(f);
  buf[n] = 0;
  while (n && buf[n - 1] == '\n') buf[--n] = 0;
  static struct hud_plan p;
  int r = hud_plan_parse(buf, argv[3], &p);
  if (!strcmp(argv[1], "dump")) {   // the stubs at fixed addresses (two page alignments), the page at four shapes
    printf("parse %d na %u nw %u np %u axes %u edge %g %g min %g %g\n", r, p.na, p.nw, p.np, p.axes, p.edge_y, p.edge_x, p.min_y, p.min_x);
    uint64_t base = 0x80000000u, code = 0x84000000u, page = 0x84010000u;
    for (unsigned i = 0; i < p.na; i++)
      for (unsigned lo = 0; lo < 0x200; lo += 0x120) {
        uint32_t w[HUD_STUB_WORDS] = {0};
        int ok = hud_stub(w, code + 4 * HUD_STUB_WORDS * i, &p.a[i], base + p.a[i].off, page + lo);
        printf("stub %u %x %d:", i, lo, ok);
        for (unsigned k = 0; k < HUD_STUB_WORDS; k++) printf(" %08x", w[k]);
        printf("\n");
      }
    double shapes[] = {0, 0.5, 1.1, 2.4};
    for (int s = 0; s < 4; s++) {
      hud_page_fill(&p, pg, shapes[s]);
      uint32_t h = 2166136261u;
      for (unsigned k = 0; k < HUD_PAGE_BYTES / 4; k++) h = (h ^ pg[k]) * 16777619u;
      printf("page %g %08x\n", shapes[s], h);
    }
    return 0;
  }
  // emu <spec> <build> <shape> <base> <code> <page> <page file>: the stubs (one line each) and the page written to a file
  printf("parse %d %u\n", r, p.na);
  if (r <= 0) return 0;
  uint64_t base = strtoull(argv[5], NULL, 0), code = strtoull(argv[6], NULL, 0), page = strtoull(argv[7], NULL, 0);
  for (unsigned i = 0; i < p.na; i++) {
    uint32_t w[HUD_STUB_WORDS] = {0};
    int ok = hud_stub(w, code + 4 * HUD_STUB_WORDS * i, &p.a[i], base + p.a[i].off, page);
    printf("stub %d %" PRIx64, ok, (uint64_t)p.a[i].off);
    for (unsigned k = 0; k < HUD_STUB_WORDS; k++) printf(" %08x", w[k]);
    printf("\n");
  }
  hud_page_fill(&p, pg, atof(argv[4]));
  f = fopen(argv[8], "wb");
  fwrite(pg, 1, sizeof pg, f);
  fclose(f);
  return 0;
}
'''


def rows(text, key):
    return [l.split('\t') for l in text.splitlines() if l.startswith(key + '\t')]


def spec_of(text):
    """DM_HUD_PLAN from a game.tsv's rows, as android/app/build.gradle's hudPlanOf joins them"""
    an = rows(text, 'hud_anchor')
    out = [','.join([c[1], 'anchor'] + c[2:]) for c in an]
    out += [','.join([c[1], 'word'] + c[2:]) for c in rows(text, 'hud_word')]
    out += [','.join([c[1], 'pane', c[2], c[3], c[4].replace(',', '+')]) for c in rows(text, 'hud_pane')]
    builds = list(dict.fromkeys(c[1] for c in an))
    for key, kind in (('hud_edge_at', 'edge_at'), ('hud_stretch_min', 'stretch_min')):
        for c in rows(text, key):
            v = c[1].split() if len(c) == 2 else c[1:]
            out += [','.join([b, kind, v[0], v[1]]) for b in builds]
    return ';'.join(out)


def build(d, header_dir):
    src = pathlib.Path(d) / 'h.c'
    src.write_text(HARNESS, encoding='utf-8')
    exe = pathlib.Path(d) / ('h_' + pathlib.Path(header_dir).name)
    subprocess.run([CC, '-O1', '-Wall', '-Wno-unused-function', '-I', str(header_dir), '-o', str(exe), str(src), '-lm'], check=True)
    return exe


def run(exe, *args):
    return subprocess.run([str(exe), *map(str, args)], check=True, capture_output=True, text=True).stdout


def git(*args):
    r = subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True)
    return r.stdout if r.returncode == 0 else None


@unittest.skipUnless(CC, 'no C compiler')
class HudAnchor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = pathlib.Path(cls.tmp.name)
        cls.exe = build(cls.d, HOST)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def spec_file(self, name, spec):
        p = self.d / name
        p.write_text(spec + '\n', encoding='utf-8')
        return p

    def dump(self, game, exe=None, text=None):
        text = text if text is not None else (ROOT / 'dm' / 'games' / game / 'game.tsv').read_text(encoding='utf-8')
        return run(exe or self.exe, 'dump', self.spec_file(f'spec_{game}.txt', spec_of(text)), GAMES[game])

    def test_ui2d_profiles_unchanged(self):
        for game in GAMES:
            out = self.dump(game)
            self.assertTrue(out.startswith('parse 1 '), out[:80])
            self.assertNotIn(' 0:', ''.join(l[:20] for l in out.splitlines() if l.startswith('stub')), 'every stub made')
            self.assertEqual(hashlib.sha256(out.encode()).hexdigest(), GOLDEN[game], f'{game}: stubs or page differ from the pre-change generator')

    @unittest.skipUnless(shutil.which('git'), 'no git')
    def test_against_pre_change_generator(self):
        old = git('show', f'{PRE_CHANGE}:dm/host/hud_anchor.h')
        if old is None: self.skipTest(f'{PRE_CHANGE} not in this clone')
        od = self.d / 'old'
        od.mkdir(exist_ok=True)
        (od / 'hud_anchor.h').write_bytes(old)
        (od / 'fpslocker_plan.h').write_bytes(git('show', f'{PRE_CHANGE}:dm/host/fpslocker_plan.h'))
        oexe = build(self.d, od)
        for game in GAMES:
            otext = git('show', f'{PRE_CHANGE}:dm/games/{game}/game.tsv').decode('utf-8')
            self.assertIn('\tx19\tx21', otext, 'the old rows: x<pane> x<drawinfo>')
            a, b = self.dump(game, oexe, otext), self.dump(game)
            self.assertEqual(a, b, f'{game}: the declared fields give other stub words than the old generator')
            self.assertEqual(hashlib.sha256(a.encode()).hexdigest(), GOLDEN[game])

    def test_no_ui2d_constant_in_host(self):
        h = (HOST / 'hud_anchor.h').read_text(encoding='utf-8')
        for gone in ('HUD_PANE_FLAGS', 'HUD_PANE_NAME', 'HUD_PANE_PARENT', 'HUD_PANE_MTX', 'HUD_PANE_SIZE', 'HUD_DI_LAYOUT', 'HUD_LAYOUT_NAME'):
            self.assertNotIn(gone, h)
        for game in GAMES:
            t = (ROOT / 'dm' / 'games' / game / 'game.tsv').read_text(encoding='utf-8')
            for c in rows(t, 'hud_anchor'):
                self.assertIn('name=0xb8:24', c)
                self.assertIn('layout=x21/*0xc0/*0x30:64', c)

    def parse(self, spec, b='a' * 32):
        return run(self.exe, 'emu', self.spec_file('p.txt', spec), b, 0, 0x80000000, 0x84000000, 0x84010000, self.d / 'pg.bin').splitlines()[0]

    def test_refused(self):
        b = 'a' * 32
        ok = f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=0xb8:24;{b},pane,L,/P,up'
        self.assertEqual(self.parse(ok), 'parse 1 1')
        for bad in (f'{b},anchor,m0x10,f6030032,x19,x21,axes=xy;{b},pane,L,/P,up',   # the old positional DrawInfo: no default offsets any more
                    f'{b},anchor,m0x10,f6030032,x19,name=0xb8:24;{b},pane,L,/P,up',   # no pos
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16;{b},pane,L,/P,up',   # no name
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7e,name=0xb8:24;{b},pane,L,/P,up',   # a float not 4-aligned
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=*0xb4:24;{b},pane,L,/P,up',   # a pointer not 8-aligned
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:64;{b},pane,L,/P,up',   # names up to 63
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,name=0xb8:24;{b},pane,L,/P,up',   # a field twice
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,rows=0x78:16;{b},pane,L,/P,up',   # rows not 16-aligned
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,skip=0x58:8;{b},pane,L,/P,up',   # a byte's bit
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,layout=x21/*0xc0/*0xc8/*0xd0/*0xd8/*0x30:64;{b},pane,L,/P,up',   # 5 pointers (3 and the name's)
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,layout=x21;{b},pane,L,/P,up',   # no name form
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,layout=x21/*0xc0/*0x30;{b},pane,L,/P,up',   # a pointer without <max>
                    f'{b},anchor,m0x10,f6030032,x19,pos=x9:0x0,name=0xb8:24;{b},pane,L,/P,up',   # the stub's own register
                    f'{b},anchor,m0x10,08004079,x19,pos=x8:0x0,name=id:0x358;{b},pane,L,/#0000002a,up',   # the site loads the translation's register (ldrh w8,[x0])
                    f'{b},anchor,m0x10,750240f9,x19,pos=0x7c,name=0xb8:24,layout=x21/*0x30:64;{b},pane,L,/P,up',   # the site loads the layout's register (ldr x21,[x19])
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:4;{b},pane,L,/Panes,up',   # a name longer than the anchor reads
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,layout=x21/0x30:4;{b},pane,Layout,/P,up'):   # a layout name longer than it reads
            self.assertTrue(self.parse(bad).startswith('parse -1 '), bad)

    def test_longest_and_trace_desc(self):
        b = 'a' * 32
        full = 'pos=x8:0x0:4,name=*0x10:63,parent=0x18,layout=x21/*0xc0/*0xc8/*0xd0/id:0x30,skip=0x58:6,rows=0x70:16,size=0x50,gate=w22,axes=xy'
        spec = (f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=0xb8:24,parent=0x18,layout=x21/*0xc0/*0x30:64;'
                f'{b},anchor,m0x20,f6030032,x19,pos=0x7c:16,name=0xb8:24,parent=0x18,layout=x21/*0xc0/*0x30:64,gate=w22;'
                f'{b},anchor,m0x30,f6030032,x19,{full};{b},pane,L,/P,up')
        out = run(self.exe, 'emu', self.spec_file('t.txt', spec), b, 0, 0x80000000, 0x84000000, 0x84010000, self.d / 'pg.bin').splitlines()
        self.assertEqual(out[0], 'parse 1 3', 'every field at once still fits the stub')
        orr = lambda l: [w for w in l.split()[3:] if (int(w, 16) & 0xff80ffff) == 0x3200016b]
        self.assertEqual([len(orr(l)) for l in out[1:]], [0, 0, 1], 'names read alike: the first anchor\'s; read otherwise: its own index in the trace')
        self.assertEqual(orr(out[3]), ['3201016b'], 'orr w11, w11, #0x80000000: anchor 2')

    def test_keys(self):
        k = lambda *a: int(run(self.exe, 'key', *a), 16)
        def fnv(bs):
            h = 0x811c9dc5
            for c in bs: h = ((h ^ c) * 0x01000193) & 0xffffffff
            return h or 1
        self.assertEqual(k('LayoutA', 'Root', 'N_Pane_00'), fnv(b'LayoutA/Root/N_Pane_00'))
        self.assertEqual(k('', '', '#0000002a'), fnv(b'//' + struct.pack('<I', 0x2a)), 'an id: its 4 bytes, low first, NULs included')
        self.assertEqual(k('#deadbeef', 'P', '#00000001'), fnv(struct.pack('<I', 0xdeadbeef) + b'/P/' + struct.pack('<I', 1)))
        self.assertEqual(k('L', '', '#12345'), fnv(b'L//#12345'), 'not 8 hex digits: a plain name')


try:
    import unicorn as U
    from unicorn import arm64_const as A
except ImportError:
    U = None


@unittest.skipUnless(CC and U, 'no C compiler or no unicorn')
class HudAnchorEmu(unittest.TestCase):
    """A library that is not nn::ui2d, run in Unicorn: a block (object x20) whose name is a 32-bit id at + 0x358, its layout's name a string in its
    resource (+ 0xc0 -> + 0x20), its world translation a vec2 the game builds in a matrix x8 points at (the site stores its y)."""
    BASE, CODE, PAGE = 0x10000000, 0x14000000, 0x14010000
    OBJ, RES, MAT, STACK = 0x20000000, 0x20010000, 0x20020000, 0x20100000
    SITE = 0x40   # str s1, [x8, #4]
    END = 0x44

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        self.exe = build(self.d, HOST)

    def tearDown(self):
        self.tmp.cleanup()

    def stubs(self, spec, b, shape):
        (self.d / 's.txt').write_text(spec + '\n', encoding='utf-8')
        out = run(self.exe, 'emu', self.d / 's.txt', b, shape, self.BASE, self.CODE, self.PAGE, self.d / 'pg.bin').splitlines()
        self.assertTrue(out[0].startswith('parse 1 '), out[0])
        st = []
        for l in out[1:]:
            f = l.split()
            self.assertEqual(f[1], '1', 'stub made')
            st.append((int(f[2], 16), [int(x, 16) for x in f[3:]]))
        return st, (self.d / 'pg.bin').read_bytes()

    def run_site(self, st, page, obj_id, layout=b'btl_hud', tx=100.0, ty=50.0, s1=60.0):
        mu = U.Uc(U.UC_ARCH_ARM64, U.UC_MODE_ARM)
        for a, n in ((self.BASE, 0x10000), (self.CODE, 0x10000), (self.PAGE, len(page)), (self.OBJ, 0x1000), (self.RES, 0x1000), (self.MAT, 0x1000), (self.STACK - 0x10000, 0x10000)):
            mu.mem_map(a, n)
        mu.reg_write(A.UC_ARM64_REG_CPACR_EL1, 3 << 20)
        (off, words), = st
        self.assertEqual(off, self.SITE)
        mu.mem_write(self.CODE, struct.pack(f'<{len(words)}I', *words))
        d = (self.CODE - (self.BASE + off)) // 4
        mu.mem_write(self.BASE + off, struct.pack('<I', 0x14000000 | (d & 0x3ffffff)))   # the site made a B to the stub, as hud_plan_apply writes it
        mu.mem_write(self.PAGE, page)
        mu.mem_write(self.OBJ + 0x358, struct.pack('<I', obj_id))
        mu.mem_write(self.OBJ + 0xc0, struct.pack('<Q', self.RES))
        mu.mem_write(self.RES + 0x20, layout + b'\0')
        mu.mem_write(self.MAT, struct.pack('<2f', tx, ty))
        mu.reg_write(A.UC_ARM64_REG_X20, self.OBJ)
        mu.reg_write(A.UC_ARM64_REG_X8, self.MAT)
        mu.reg_write(A.UC_ARM64_REG_SP, self.STACK - 0x100)
        keep = {r: 0x1111 * (i + 1) for i, r in enumerate((A.UC_ARM64_REG_X9, A.UC_ARM64_REG_X10, A.UC_ARM64_REG_X11, A.UC_ARM64_REG_X12, A.UC_ARM64_REG_X13,
                                                           A.UC_ARM64_REG_X16, A.UC_ARM64_REG_X17))}
        for r, v in keep.items(): mu.reg_write(r, v)
        mu.reg_write(A.UC_ARM64_REG_NZCV, 0x60000000)
        mu.reg_write(A.UC_ARM64_REG_Q1, struct.unpack('<I', struct.pack('<f', s1))[0])
        mu.reg_write(A.UC_ARM64_REG_Q30, 0x1234)
        mu.emu_start(self.BASE + off, self.BASE + self.END, count=2000)
        self.assertEqual(mu.reg_read(A.UC_ARM64_REG_PC), self.BASE + self.END, 'back after the site')
        for r, v in keep.items(): self.assertEqual(mu.reg_read(r), v)
        self.assertEqual(mu.reg_read(A.UC_ARM64_REG_SP), self.STACK - 0x100)
        self.assertEqual(mu.reg_read(A.UC_ARM64_REG_NZCV), 0x60000000)
        self.assertEqual(mu.reg_read(A.UC_ARM64_REG_Q30), 0x1234)
        return struct.unpack('<2f', mu.mem_read(self.MAT, 8))

    def test_layer_like_descriptor(self):
        b = 'b' * 32
        spec = (f'{b},anchor,m0x{self.SITE:x},010500bd,x20,pos=x8:0x0:4,name=id:0x358,layout=x20/*0xc0/0x20:16,axes=xy;'
                f'{b},pane,btl_hud,/#0000002a,up+left;{b},pane,btl_hud,/#0000002c,down;{b},pane,other,/#0000002b,right')
        st, page = self.stubs(spec, b, 1.0)   # square, taller than 16:9: the layer grows (1280 x 1280) by 280 each side along y
        dx, dy = struct.unpack_from('<2f', page, 0)
        self.assertEqual((dx, dy), (0.0, 280.0))
        self.assertEqual(self.run_site(st, page, 0x2a), (100.0, 60.0 + 280.0), 'up: the y the site stored, plus the growth')
        self.assertEqual(self.run_site(st, page, 0x2c), (100.0, 60.0 - 280.0), 'down')
        self.assertEqual(self.run_site(st, page, 0x2b), (100.0, 60.0), 'a row of another layout: left alone')
        self.assertEqual(self.run_site(st, page, 0x2b, layout=b'other'), (100.0, 60.0), 'right, but the layer grows along y only')
        self.assertEqual(self.run_site(st, page, 0x2d), (100.0, 60.0), 'no row: left alone')
        st, page = self.stubs(spec, b, 2.4)   # wider: 1280 x 2.4 / (16/9) = 1728, 224 each side along x
        self.assertEqual(struct.unpack_from('<2f', page, 0), (224.0, 0.0))
        self.assertEqual(self.run_site(st, page, 0x2a), (100.0 - 224.0, 60.0), 'left')
        self.assertEqual(self.run_site(st, page, 0x2b, layout=b'other'), (100.0 + 224.0, 60.0), 'right')
        st, page = self.stubs(spec, b, 0)   # 16:9: nothing
        self.assertEqual(self.run_site(st, page, 0x2a), (100.0, 60.0))


if __name__ == '__main__':
    unittest.main()
