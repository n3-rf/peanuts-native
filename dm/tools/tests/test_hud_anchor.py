"""The HUD placed live (dm/host/hud_anchor.h): the UI library's fields are declared by each game's hud_anchor row, none is built into the host.

- Breath of the Wild 1.9.0, Super Mario Odyssey 1.4.1 and Mario Kart 8 Deluxe 4.0.1 (nn::ui2d, now declared in their game.tsv) give the same stubs and
  the same page, word for word, as the generator before the fields were declared (its digests below; and, when this clone's history has it, that
  generator itself, built from git, with the profiles of that commit).
- A layout descriptor that is not nn::ui2d's (an id for a name, a translation as a vec2 in another register's matrix, a layout name in a resource,
  no parent, no flags, no stretch rows): the stub is run in Unicorn and moves the object it names, and only it.
- default=centre with no name (a matrix on the game's stack, the unit read through scale=), run in Unicorn: every object moved by the growth half
  times the unit, a skipped one and 16:9 left alone.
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
#ifdef HUD_ROW_FIELDS
  if (argc >= 9 && !strcmp(argv[1], "place")) {   // place <own_scale> <picture> <screen> <live> <asp_live> <asp_layers>: hud_place_decide
    double sh;
    int r = hud_place_decide(atoi(argv[2]), atof(argv[3]), atof(argv[4]), atoi(argv[5]), atoi(argv[6]), atoi(argv[7]), &sh);
    printf("%d %.4f\n", r, sh);
    return 0;
  }
#endif
#ifdef HUD_NAME_PATH
  if (argc >= 5 && !strcmp(argv[1], "walk")) {   // walk <form> <resource file> <index>: the object's + 0xc0 points at the resource, its + 0x358 is the index
    struct hud_name n;
    static uint8_t obj[0x400], res[0x4000];
    memset(&n, 0, sizeof n);
    if (!hud_name_form(argv[2], 63, &n)) { printf("refused\n"); return 0; }
    FILE *rf = fopen(argv[3], "rb");
    if (!fread(res, 1, sizeof res, rf)) return 1;
    fclose(rf);
    uint8_t *rp = res; int32_t ix = atoi(argv[4]);
    memcpy(obj + 0xc0, &rp, 8); memcpy(obj + 0x358, &ix, 4);
    uint64_t at = hud_name_at(&n, (uint64_t)(uintptr_t)obj, NULL);
    const char *s = at ? (const char *)(uintptr_t)at : NULL;
    printf("%s\n", s ? s : "(none)");
    return 0;
  }
#endif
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
        int ok = hud_stub(w, code + 4 * 192 * i, &p.a[i], base + p.a[i].off, page + lo);   // the stubs 192 words apart, as when the digests were taken
        printf("stub %u %x %d:", i, lo, ok);
        for (unsigned k = 0; k < 192; k++) printf(" %08x", w[k]);   // 192: HUD_STUB_WORDS when the digests were taken; the stub words, then zeros
        for (unsigned k = 192; k < HUD_STUB_WORDS; k++) if (w[k]) printf(" long");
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
    out += [','.join([c[1], 'pane', *c[2:4], *(x.replace(',', '+') for x in c[4:])]) for c in rows(text, 'hud_pane')]
    builds = list(dict.fromkeys(c[1] for c in an))
    for key, kind in (('hud_edge_at', 'edge_at'), ('hud_stretch_min', 'stretch_min')):
        for c in rows(text, key):
            v = c[1].split() if len(c) == 2 else c[1:]
            out += [','.join([b, kind, *v]) for b in builds]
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


XC_PATH = '@*0xc0.r0x3c.b.r0x0.i0x358*0x1c<b0x4.br0x18:63'   # Xenoblade's layer groups (layer::LayerDataAccGrp::getGroupName, main 1.1.2 0x89df10)
GROUPS = [b'party_plate', b'arts_palette', b'enemy_plate', b'mini_map']


def group_resource(rel=0x100, names=GROUPS):
    """A resource laid out as that layer library's: + 0x3c the u32 offset of R, R + 0 the u32 offset (from R) of 0x1c-byte entries, R + 4 their count,
    entry + 0x18 the u32 offset (from R) of the group's name. Synthetic: no game's data"""
    r = bytearray(0x4000)
    struct.pack_into('<I', r, 0x3c, rel)
    R = 0x100
    struct.pack_into('<II', r, R, 0x40, len(names))
    no = 0x400
    for k, n in enumerate(names):
        struct.pack_into('<7I', r, R + 0x40 + 0x1c * k, *(0xdead0000 + 16 * k + j for j in range(6)), no)
        r[R + no:R + no + len(n) + 1] = n + b'\0'
        no += 0x20
    return bytes(r)


# Xenoblade Chronicles 1.1.2's centred roots beside TopGrp blocks named by their file (layout id) and group index (name id), glued to edges
# (the rows of the profile being written, 2026-12-02): nameless default=centre anchors and named ones in one plan
XC_ROWS = """hud_anchor	92c78bb3dcbbc3f7a3caf601d7b85f7a	m0x8a7f24	680240f9	x19	pos=sp:0x8	default=centre	skip=0xad:3	scale=m0x13e5530/*0x0/*0x0/*0x48/0x5c0:4	axes=xy
hud_anchor	92c78bb3dcbbc3f7a3caf601d7b85f7a	m0x8b4e4c	68324339	x19	pos=sp:0x38	default=centre	skip=0xad:3	scale=m0x13e5530/*0x0/*0x0/*0x48/0x5c0:4	axes=xy
hud_anchor	92c78bb3dcbbc3f7a3caf601d7b85f7a	m0x8b6d94	e8630091	x19	pos=sp:0x18	default=centre	skip=0xad:3	scale=m0x13e5530/*0x0/*0x0/*0x48/0x5c0:4	axes=xy
hud_anchor	92c78bb3dcbbc3f7a3caf601d7b85f7a	m0x8bfc3c	e8630091	x19	pos=sp:0x18	default=centre	skip=0xad:3	scale=m0x13e5530/*0x0/*0x0/*0x48/0x5c0:4	axes=xy
hud_anchor	92c78bb3dcbbc3f7a3caf601d7b85f7a	m0x8bd59c	68324339	x19	pos=0x1fc	name=id:0x358	layout=x19/*0xc0/id:0x3c	default=centre	skip=0xad:3	scale=m0x13e5530/*0x0/*0x0/*0x48/0x5c0:4	axes=xy	ydown=1
hud_anchor	92c78bb3dcbbc3f7a3caf601d7b85f7a	m0x8bd70c	e8030091	x19	pos=sp:0x0	name=id:0x358	layout=x19/*0xc0/id:0x3c	default=centre	skip=0xad:3	scale=m0x13e5530/*0x0/*0x0/*0x48/0x5c0:4	axes=xy	ydown=1
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#0000fb65	/#00000000	up,left
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#00009630	/#00000000	up,left
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#00015b56	/#00000000	up
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#0002151f	/#00000000	up
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#00000a0d	/#00000000	up
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#000147b7	/#00000000	down
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#000066d3	/#00000000	up,right
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#0000115a	/#00000000	up,right
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#00003d25	/#00000000	down,right
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#00004689	/#00000000	right
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#00001484	/#00000000	down
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#000083ca	/#00000000	down,right
hud_pane	92c78bb3dcbbc3f7a3caf601d7b85f7a	#00000ab4	/#00000000	down,left
"""


GROOVY_JARS = sorted(pathlib.Path(os.environ.get('GRADLE_HOME', '/opt/gradle')).glob('lib/groovy-3*.jar'))
JAVA = shutil.which('java')
GROOVY_MAIN = r'''
class GradleException extends RuntimeException { GradleException(String m) { super(m) } }
def TEXT = [:]
def tsvRows = { String game, String key -> TEXT[game].readLines().findAll { it.startsWith(key + '\t') }.collect { it.split('\t') } }
%s
new File(args[0]).getText('UTF-8').split('\u0002', -1).each { t ->
    TEXT['g'] = t
    try { println('OK\t' + hudPlanOf('g')) } catch (GradleException e) { println('BAD\t' + e.message) }
}
'''


def gradle_hud_plan(texts, d):
    """build.gradle's hudPlanOf itself (cut out of the file, run by the Groovy that Gradle ships) on each game.tsv text: ('OK', spec) or ('BAD', why)"""
    g = (ROOT / 'android' / 'app' / 'build.gradle').read_text(encoding='utf-8')
    i = g.index('def hudPlanOf = { String game ->')
    j = g.index('\n}\n', i) + 2
    (d / 'plan.groovy').write_text(GROOVY_MAIN % g[i:j], encoding='utf-8')
    (d / 'corpus.txt').write_text('\u0002'.join(texts), encoding='utf-8')
    r = subprocess.run([JAVA, '-cp', os.pathsep.join(map(str, GROOVY_JARS)), 'groovy.ui.GroovyMain', str(d / 'plan.groovy'), str(d / 'corpus.txt')],
                       capture_output=True, text=True, check=True)
    out = [l.split('\t', 1) for l in r.stdout.splitlines() if l.startswith(('OK\t', 'BAD\t'))]
    assert len(out) == len(texts), r.stdout[-2000:] + r.stderr[-2000:]
    return out



def parity_corpus():
    """game.tsv texts, each a hud plan the host and build.gradle must both take or both refuse"""
    b, b2 = 'a' * 32, 'b' * 32
    base = dict(pos='pos=0x7c:16', name='name=0xb8:24', layout='layout=x21/*0xc0/*0x30:64')
    def anchor(*fields, build=b, site='m0x10', word='f6030032', obj='x19'):
        return '\t'.join(['hud_anchor', build, site, word, obj, *fields])
    pane = lambda l='L', n='/P', a='up', build=b: f'hud_pane\t{build}\t{l}\t{n}\t{a}'
    T = lambda *rows: '\n'.join(rows) + '\n'
    out = []
    ok_fields = list(base.values())
    def vary(key, value, rows=None):
        f = dict(base); f[key] = value
        out.append(T(anchor(*[v for v in f.values() if v]), *(rows or [pane()])))
    for v in ('pos=0x7c', 'pos=124:16', 'pos=0:16', 'pos=x8:0x0:4', 'pos=sp:0x18', 'pos=0x7e', 'pos=0x7c:0', 'pos=x9:0x0', 'pos=x31:0', 'pos=040:16',
              'pos=0x7C:16', 'pos=16380:4', 'pos=16376:4', 'pos=sp:16200:4', 'pos=sp:16208:4', 'pos=x01:0', 'pos=x30:0', 'pos=', 'pos=x8', 'pos=0x7c:6',
              'pos=99999999999:4', 'pos=0x7c:16:4'):
        vary('pos', v)
    for v in ('name=0xb8:0', 'name=0xb8:64', 'name=0xb8:63', 'name=*0xb4:24', 'name=*0xb8:24', 'name=id:0x358', 'name=id:0x359', 'name=4095:8',
              'name=4096:8', 'name=*32760:8', XC_PATH.join(('name=', '')), 'name=@*0xc0:63', 'name=@:8', 'name=@b..b:8', 'name=@+0:8', 'name=@i0x358*0x1c:8',
              'name=@i0x358*0x1c<b0x4.i0x0*4<9:8', 'name=@b.b.b.b.b.b.b.b:8', 'name=@b.b.b.b.b.b.b.b.b:8', 'name=@r0x3e:8', 'name=@i0x358*0x1c<0:8',
              'name=@i0x358*0x1c<b0:8', 'name=@x:8', 'name=0xb8', 'name='):
        vary('name', v)
    for v in ('layout=x21/*0xc0/*0x30:65', 'layout=x21/*0xc0/*0x30:64', 'layout=x21/0x30:64', 'layout=x21/*0xc0/*0xc8/*0xd0/*0x30:64',
              'layout=x21/*0xc0/*0xc8/*0xd0/*0xd8/*0x30:64', 'layout=x21', 'layout=x9/*0x30:64', 'layout=x21//*0x30:64', 'layout=x21/*0xc4/*0x30:64',
              'layout=x19/*0xc0/id:0x3c', 'layout=x21/*0xc0/@*0x8.r0x0:64'):
        vary('layout', v, [pane('#0000fb65' if 'id:' in v else 'L')])
    for extra in ('gate=w22', 'gate=w31', 'gate=w30', 'gate=w022', 'gate=x22', 'parent=0x18', 'parent=0x14', 'rows=0x70:16', 'rows=0x78:16', 'rows=0x70:0',
                  'size=0x50', 'size=0x52', 'size=16380', 'axes=xy', 'axes=yx', 'default=centre', 'default=left', 'ydown=1', 'ydown=0', 'skip=0x58:6',
                  'skip=0x58:8', 'skip=0xcb:eq2', 'skip=0xcb:eq256', 'skip=0xcb:ne0', 'skip=0xcb:lt2', 'scale=m0x800/*0x0/0x5c0:4', 'scale=x9/0x5c0:4',
                  'scale=x20/0x5c0', 'scale=x20/0x5c2:4', 'scale=m0x800/0x5c0:4', 'scale=m0x800', 'scale=m0X800/0x5c0:4', 'scale=m0x123456789/0x0:4',
                  'scale=x20/*0x8/*0x8/*0x8/*0x8/0x10:4', 'scale=x20/*0x8/*0x8/*0x8/*0x8/*0x8/0x10:4', 'bogus=1', 'gate', 'name=0xb8:24'):
        out.append(T(anchor(*ok_fields, extra), pane()))
    for extra in ('mat=0x8.0x14/0xc.0x10', 'mat=0x8.0x14/0xc.0x10/corner', 'mat=8/12', 'mat=0x8/', 'mat=/0xc', 'mat=0x8.0x14/0xc.0x10/centre',
                  'mat=0x8.0x14/0xc.0x10/corner/', 'mat=0x8.0x14/0xc.0x10/corner/x', 'mat=0x8..0x14/0xc', 'mat=.0x8/0xc', 'mat=0x8./0xc', 'mat=0/0xc',
                  'mat=0x6/0xc', 'mat=4096/0xc', 'mat=4092/0xc', 'mat=8.12.20.24/28', 'mat=8.20.24.28.32/36', 'mat=8.20.24.28/32.36.40.44', 'mat=8/8',
                  'mat=16/8', 'mat=0x8.0x14/0xc.0x18', 'mat=0x08/0xc', 'mat=0X8/0xc', 'mat=8', 'mat=8/12' + '.4' * 20):
        out.append(T(anchor(*ok_fields, extra), pane()))
    out.append(T(anchor(*ok_fields, 'rows=0x70:16', 'mat=8/12'), pane()))   # mat= and rows= together
    out.append(T(anchor(*ok_fields, 'mat=8/12', 'mat=8/12'), pane()))
    for pos, m in (('pos=sp:16192:4', 'mat=8/12'), ('pos=sp:16192:4', 'mat=8/16'), ('pos=16000:4', 'mat=380/8'), ('pos=16000:4', 'mat=384/8'),
                   ('pos=sp:0x0', 'mat=0x8.0x14/0xc.0x10/corner'), ('pos=x8:0x0:4', 'mat=0x8.0x14/0xc.0x10')):
        out.append(T(anchor(pos, 'name=id:0x358', 'layout=x20/*0xc0/id:0x3c', m), pane('#000001c4', '/#00000001', 'stretch_x,stretch_y')))
    out.append(T(anchor('pos=sp:0x0', 'default=centre', 'mat=0x8.0x14/0xc.0x10/corner'), pane('-', '/', 'stretch_x,stretch_y')))
    out.append(T(anchor(*ok_fields, 'skip=1:2', 'skip=2:3', 'skip=3:eq4', 'skip=4:ne5'), pane()))
    out.append(T(anchor(*ok_fields, 'skip=1:2', 'skip=2:3', 'skip=3:eq4', 'skip=4:ne5', 'skip=5:1'), pane()))
    longest = ['pos=sp:0x0:4', 'name=@r0x0.r0x0.r0x0.r0x0.br0x0.br0x0.br0x0.i0x0*65535<b0x4:63', 'parent=0x18',
               'layout=x21/*0x8/*0x8/*0x8/@r0x0.r0x0.r0x0.r0x0.br0x0.br0x0.br0x0.i0x0*65535<b0x4:64', 'skip=1:eq2', 'skip=2:eq3', 'skip=3:ne4', 'skip=4:5',
               'rows=0x70:16', 'size=0x50', 'gate=w22', 'axes=xy', 'default=centre', 'ydown=1', 'scale=m0x800/*0x8/*0x8/*0x8/*0x8/0x10:4']
    out.append(T(anchor(*longest), pane()))
    out.append(T(anchor(*longest, 'axes=y'), pane()))
    for site, word, obj in (('m0x10', '1f090071', 'x19'), ('m0x12', 'f6030032', 'x19'), ('m0x10', 'f603003', 'x19'), ('m0x10', 'F6030032', 'x19'),
                            ('m0X10', 'f6030032', 'x19'), ('m0x10', 'f3030032', 'x19'), ('m0x10', '750240f9', 'x19'), ('m0x10', 'ff430091', 'x19'),
                            ('m0x10', 'f6030032', 'x9'), ('m0x123456789', 'f6030032', 'x19'), ('m0x10', '14000000', 'x19')):
        out.append(T(anchor(*ok_fields, site=site, word=word, obj=obj), pane()))
    sp = lambda word: T(anchor('pos=sp:0x18', 'default=centre', word=word))
    out += [sp(w) for w in ('1f090071', '1f0040b9', 'ff030caa', 'e8630091', 'ff430091', 'ff030032', 'e08f40f8')]
    for l, n, a in (('L', '/P', 'up+down'), ('L', '/P', 'up,down'), ('L', '/P', 'up,up'), ('L', '/P', 'up,,left'), ('L', '/P', 'north'), ('L', '/P', ''),
                    ('L', 'P', 'up'), ('L', '/P/Q', 'up'), ('L', '/' + 'P' * 24, 'up'), ('L', '/' + 'P' * 25, 'up'), ('L' * 64, '/P', 'up'), ('L' * 65, '/P', 'up'),
                    ('L', 'Q/P', 'up'), ('-', '/P', 'up'), ('L', '/', 'up'), ('L', '/#0000002a', 'up'), ('L x', '/P', 'up'), ('L"', '/P', 'up'),
                    ('L', '/P', 'up,left,stretch_y,auto_x')):
        out.append(T(anchor(*ok_fields), pane(l, n, a)))
    out.append(T(anchor(*ok_fields, 'parent=0x18'), pane('L', 'Q/P')))
    out.append(T(anchor(*ok_fields), pane(), pane('L', '/P', 'down')))   # one pane, two actions
    out.append(T(anchor(*ok_fields), pane(), pane('L', '/P', 'up')))
    out.append(T(anchor(*ok_fields)))   # no pane, no default=centre
    out.append(T(anchor('pos=0x7c', 'default=centre')))
    out.append(T(anchor('pos=0x7c', 'default=centre'), pane('-', '/', 'up')))
    out.append(T(anchor(*ok_fields), anchor('pos=0x7c', 'default=centre', site='m0x20'), pane()))   # a nameless anchor beside a named one
    out.append(T(anchor(*ok_fields), anchor('pos=0x7c', 'default=centre', 'layout=x19/*0xc0/id:0x3c', site='m0x20'), pane(), pane('#0000fb65', '/', 'up,left')))
    out.append(T(anchor(*ok_fields), pane(build=b2)))   # a pane row of a build with no anchor
    out.append(T(anchor(*ok_fields), anchor(*ok_fields, build=b2), pane(), pane(build=b2)))
    out.append(T(anchor(*ok_fields), f'hud_word\t{b}\tm0x20\t1f2003d5\td503201f', pane()))
    out.append(T(anchor(*ok_fields), f'hud_word\t{b2}\tm0x20\t1f2003d5\td503201f', pane()))
    out.append(T(anchor(*ok_fields), f'hud_word\t{b}\tm0x22\t1f2003d5\td503201f', pane()))
    out.append(T(anchor(*ok_fields), f'hud_word\t{b}\tm0x20\t1F2003d5\td503201f', pane()))
    out.append(T(*[anchor(*ok_fields, site=f'm0x{16 * k:x}') for k in range(1, 10)], pane()))   # 9 anchors for a build
    out.append(T(*[anchor(*ok_fields, site=f'm0x{16 * k:x}') for k in range(1, 9)], pane()))
    for e in ('140 360', '0 360', '140 640', '140.5 360', '1e2 360', '140', '140 360 1'):
        out.append(T(anchor(*ok_fields), pane(), 'hud_edge_at\t' + e))
    for e in ('360 640', '720 1280', '721 0', '0 0', '-1 0'):
        out.append(T(anchor(*ok_fields), pane(), 'hud_stretch_min\t' + e))
    # review round 2: scale= on all anchors or none; two rows over one word; floats as strtof rounds them; the host's 1000 counts rows
    sc = 'scale=m0x800/*0x0/0x5c0:4'
    out.append(T(anchor(*ok_fields, sc), anchor('pos=0x7c', 'default=centre', site='m0x20'), pane()))
    out.append(T(anchor(*ok_fields, sc), anchor('pos=0x7c', 'default=centre', sc, site='m0x20'), pane()))
    out.append(T(anchor(*ok_fields), anchor('pos=0x7c', 'default=centre'), pane()))   # two anchors over one word
    out.append(T(anchor(*ok_fields), f'hud_word\t{b}\tm0x10\tf6030032\td503201f', pane()))   # a word over the anchor's
    out.append(T(anchor(*ok_fields), f'hud_word\t{b}\tm0x20\t1f2003d5\td503201f', f'hud_word\t{b}\tm0x20\t1f2003d5\td503201f', pane()))
    for e in ('359.99999 360', '140 639.99999', '0.' + '0' * 50 + '1 360', '359.9999 360'):
        out.append(T(anchor(*ok_fields), pane(), 'hud_edge_at\t' + e))
    out.append(T(anchor(*ok_fields), pane(), 'hud_stretch_min\t720.00001 0'))
    out.append(T(anchor(*ok_fields), *[pane('L', f'/P{k}') for k in range(999)], pane('L', '/P0'), pane('L', '/P1')))   # 1001 rows, 999 keys
    out.append(T(anchor(*ok_fields), *[pane('L', f'/P{k}') for k in range(999)], pane('L', '/P0')))   # 1000 rows
    out.append(XC_ROWS)
    return out + profile_plans()


def profile_plans():
    """the hud_ rows of every profile that has an anchor, one text per game"""
    out = []
    for g in sorted((ROOT / 'dm' / 'games').glob('*/game.tsv')):
        t = g.read_text(encoding='utf-8')
        if '\nhud_anchor\t' in t: out.append(''.join(l + '\n' for l in t.splitlines() if l.startswith('hud_')))
    return out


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
        ok = f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=0xb8:24;{b},pane,-,/P,up'
        self.assertEqual(self.parse(ok), 'parse 1 1')
        for bad in (f'{b},anchor,m0x10,f6030032,x19,x21,axes=xy;{b},pane,-,/P,up',   # the old positional DrawInfo: no default offsets any more
                    f'{b},anchor,m0x10,f6030032,x19,name=0xb8:24;{b},pane,-,/P,up',   # no pos
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16;{b},pane,-,/P,up',   # no name
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7e,name=0xb8:24;{b},pane,-,/P,up',   # a float not 4-aligned
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=*0xb4:24;{b},pane,-,/P,up',   # a pointer not 8-aligned
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:64;{b},pane,-,/P,up',   # names up to 63
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,name=0xb8:24;{b},pane,-,/P,up',   # a field twice
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,rows=0x78:16;{b},pane,-,/P,up',   # rows not 16-aligned
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,skip=0x58:8;{b},pane,-,/P,up',   # a byte's bit
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,layout=x21/*0xc0/*0xc8/*0xd0/*0xd8/*0x30:64;{b},pane,L,/P,up',   # 5 pointers (3 and the name's)
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,layout=x21;{b},pane,L,/P,up',   # no name form
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,layout=x21/*0xc0/*0x30;{b},pane,L,/P,up',   # a pointer without <max>
                    f'{b},anchor,m0x10,f6030032,x19,pos=x9:0x0,name=0xb8:24;{b},pane,-,/P,up',   # the stub's own register
                    f'{b},anchor,m0x10,08004079,x19,pos=x8:0x0,name=id:0x358;{b},pane,-,/#0000002a,up',   # the site loads the translation's register (ldrh w8,[x0])
                    f'{b},anchor,m0x10,750240f9,x19,pos=0x7c,name=0xb8:24,layout=x21/*0x30:64;{b},pane,L,/P,up',   # the site loads the layout's register (ldr x21,[x19])
                    f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:4;{b},pane,-,/Panes,up',   # a name longer than the anchor reads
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
        orr = lambda l: [w for w in l.split()[3:] if w == '2a0c016b']
        movz = lambda l: [w for w in l.split()[3:] if (int(w, 16) & 0xffe0001f) == 0x52a0000c]
        self.assertEqual([len(orr(l)) for l in out[1:]], [0, 0, 1], 'names read alike: the first anchor\'s; read otherwise: its own index in the trace')
        self.assertEqual(movz(out[3]), ['52a8000c'], 'movz w12, #0x4000, lsl #16 (2 << 29): anchor 2')

    def test_name_path(self):
        """name=@...: the host's walk (the trace's) reads the group names, an index out of bounds, a negative one, a 2^24 offset or a null pointer: none"""
        rf = self.d / 'res.bin'
        rf.write_bytes(group_resource())
        w = lambda form, ix, f=rf: run(self.exe, 'walk', form, f, ix).strip()
        for k, n in enumerate(GROUPS): self.assertEqual(w(XC_PATH, k), n.decode())
        self.assertEqual(w(XC_PATH, 4), '(none)', 'the index at the count')
        self.assertEqual(w(XC_PATH, -1), '(none)', 'a negative index (unsigned: past the count)')
        self.assertEqual(w('@*0xc0.r0x3c.b.r0x0.i0x358*0x1c<3.br0x18:63', 3), '(none)', 'a constant bound')
        self.assertEqual(w('@*0xc0.r0x3c.b.r0x0.i0x358*0x1c<3.br0x18:63', 2), 'enemy_plate')
        self.assertEqual(w('@*0xc0.r0x3c.b.r0x0.i0x358*0x1c<b0x4.br0x18.+4:63', 1), '_palette', 'a constant step')
        self.assertEqual(w('@*0xc8:63', 0), '(none)', 'a null pointer')
        big = self.d / 'big.bin'
        big.write_bytes(group_resource(rel=0x1000000))
        self.assertEqual(w(XC_PATH, 0, big), '(none)', 'an offset of 16 MiB or more')
        for bad in ('@:63', '@*0xc0:0', '@*0xc0:64', '@*0xc4:8', '@r0x3e:8', '@*0xc0..b:8', '@.b:8', '@b.:8', '@x:8', '@+0:8', '@+4096:8',
                    '@i0x358*0x1c:8', '@i0x358*0<4:8', '@i0x358*4<0:8', '@i0x358*4<b0x6:8', '@i0x0*4<9.i0x4*4<9:8', '@i0x358*65536<4:8',
                    '@b.b.b.b.b.b.b.b.b:8', '@*0xc0'):
            self.assertEqual(w(bad, 0), 'refused', bad)
        self.assertEqual(w('@b.b.b.b.b.b.b.b:8', 0), '', 'eight ops: the most (the object itself, read as a string)')
        b = 'a' * 32
        ok = f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name={XC_PATH},layout=x21/*0xc0/{XC_PATH.replace(":63", ":64")};{b},pane,L,/P,up'
        self.assertEqual(self.parse(ok), 'parse 1 1', 'a path for the name and the layout\'s')

    def test_skip_clauses(self):
        b = 'a' * 32
        row = f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=0xb8:24'
        out = lambda extra: run(self.exe, 'emu', self.spec_file('s.txt', f'{row}{extra};{b},pane,-,/P,up'), b, 0, 0x80000000, 0x84000000, 0x84010000,
                                self.d / 'pg.bin').splitlines()
        o = out(',skip=0xad:3,skip=0xcb:eq2,skip=0x10:ne255,skip=0x11:eq0')
        self.assertEqual(o[0], 'parse 1 1')
        words = o[1].split()[3:]
        ldrb = lambda o: '%08x' % (0x39400009 | o << 10 | 19 << 5)   # ldrb w9, [x19, #o]
        cmp = lambda v: '%08x' % (0x7100013f | v << 10)   # cmp w9, #v
        i = words.index(ldrb(0xad))
        self.assertEqual([words[i + k] for k in (0, 2, 3, 5, 6, 8, 9)], [ldrb(0xad), ldrb(0xcb), cmp(2), ldrb(0x10), cmp(255), ldrb(0x11), cmp(0)])
        self.assertEqual(int(words[i + 1], 16) & 0xfff8001f, 0x37180009, 'tbnz w9, #3')
        self.assertEqual(int(words[i + 4], 16) & 0xff00001f, 0x54000000, 'b.eq')
        self.assertEqual(int(words[i + 7], 16) & 0xff00001f, 0x54000001, 'b.ne')
        self.assertEqual(int(words[i + 10], 16) & 0xff00001f, 0x54000000, 'b.eq')
        for bad in (',skip=0xad:8', ',skip=0xad:eq256', ',skip=0xad:ne', ',skip=0xad:lt2', ',skip=4096:eq1', ',skip=1:1' * 5):
            self.assertTrue(out(bad)[0].startswith('parse -1 '), bad)

    def test_longest_row_fits(self):
        """Every key at once, each at its longest (8-op paths of the costliest ops, 3 layout steps, 4 skips, 4 scale steps): parsed, and its stub fits
        HUD_STUB_WORDS (so no row the grammar takes is refused for its length: build.gradle need not count words)"""
        b = 'a' * 32
        W = '@r0x0.r0x0.r0x0.r0x0.br0x0.br0x0.br0x0.i0x0*65535<b0x4'
        longest = (f'{b},anchor,m0x10,f6030032,x19,pos=sp:0x0:4,name={W}:63,parent=0x18,layout=x21/*0x8/*0x8/*0x8/{W}:64,skip=1:eq2,skip=2:eq3,'
                   f'skip=3:ne4,skip=4:5,rows=0x70:16,size=0x50,gate=w22,axes=xy,default=centre,ydown=1,scale=m0x800/*0x8/*0x8/*0x8/*0x8/0x10:4')
        self.assertEqual(len(longest.split(',')), 20, 'HUD_ROW_FIELDS')
        self.assertEqual(self.parse(f'{longest};{b},pane,L,/P,up'), 'parse 1 1')
        ui2d = 'pos=0x7c:16,rows=0x70:16,size=0x50,skip=0x58:6,parent=0x18,name=0xb8:24,layout=x21/*0xc0/*0xc8/*0x30:64'
        self.assertEqual(self.parse(f'{b},anchor,m0x10,f6030032,x19,{ui2d},default=centre,scale=m0x800/*0x0/0x5c0:4;{b},pane,L,/P,up'), 'parse 1 1',
                         'nn::ui2d\'s fields with a 3-step layout, default=centre and scale=')
        self.assertTrue(self.parse(f'{longest},axes=y;{b},pane,L,/P,up').startswith('parse -1 '), 'one field more than HUD_ROW_FIELDS')
        mat = longest.replace('rows=0x70:16', 'mat=0x8.0xc.0x10.0x14/0x18.0x1c.0x20.0x24/corner')
        self.assertEqual(self.parse(f'{mat};{b},pane,L,/P,up'), 'parse 1 1', 'mat= with 8 terms in place of rows=')

    def test_numbers(self):
        b = 'a' * 32
        row = lambda pos: self.parse(f'{b},anchor,m0x10,f6030032,x19,pos={pos},name=0xb8:24;{b},pane,-,/P,up')
        self.assertEqual(row('124:16'), 'parse 1 1')
        self.assertEqual(row('0x7c:0x10'), 'parse 1 1')
        self.assertEqual(row('0:16'), 'parse 1 1')
        for bad in ('0124:16', '0x7C:16', '0X7c:16', '+124:16', '0x:16', '124:016', '00:16', '12345678901:4'):
            self.assertTrue(row(bad).startswith('parse -1 '), f'{bad}: hex 0x.. lower-case or decimal without a leading 0')
        self.assertTrue(self.parse(f'{b},anchor,m0x10,f6030032,x19,pos=0x7c,name=0xb8:24,gate=w022;{b},pane,-,/P,up').startswith('parse -1 '))

    def test_mixed_anchors(self):
        """Nameless default=centre anchors beside named ones: each pane row is keyed as the anchors that can give it sum it, and refused only when none can"""
        out = run(self.exe, 'dump', self.spec_file('xc.txt', spec_of(XC_ROWS)), '92c78bb3dcbbc3f7a3caf601d7b85f7a').splitlines()
        self.assertTrue(out[0].startswith('parse 1 na 6 nw 0 np 13 '), out[0])
        b = 'a' * 32
        named = f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=0xb8:24,layout=x21/*0x30:64'
        nameless = f'{b},anchor,m0x20,f6030032,x19,pos=0x7c:16,default=centre'
        byid = f'{b},anchor,m0x30,f6030032,x19,pos=0x7c:16,default=centre,layout=x19/*0xc0/id:0x3c'
        ok = lambda *rows: self.parse(';'.join(rows))
        self.assertEqual(ok(named, nameless, f'{b},pane,L,/P,up'), 'parse 1 2')
        self.assertEqual(ok(named, byid, f'{b},pane,L,/P,up', f'{b},pane,#0000fb65,/,up+left'), 'parse 1 2', 'a root matched by its layout id alone')
        self.assertEqual(ok(nameless, f'{b},pane,-,/,up'), 'parse 1 1', 'no layout, no name: every object of that anchor')
        for bad in ((named, nameless, f'{b},pane,L,/Pane_that_is_much_longer_than_24,up'),   # longer than the named anchor reads
                    (named, f'{b},pane,#0000fb65,/,up'),   # an empty name: only a nameless anchor gives it
                    (named, f'{b},pane,-,/P,up'),   # no layout: only an anchor without layout= gives it
                    (byid, f'{b},pane,btl_hud,/,up'),   # a string where the anchor reads an id
                    (nameless, f'{b},pane,-,P/,up')):   # a parent: only with parent=
            self.assertTrue(ok(*bad).startswith('parse -1 '), bad)
        self.assertEqual(ok(f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=0xb8:24,layout=x21/*0x30:64', f'{b},pane,{"L" * 64},/P,up'), 'parse 1 1',
                         'a layout name of 64 characters, as layout= reads and the key sums')

    def test_id_text_only_for_id_anchors(self):
        """A name spelt #<8 hex> is an id only for an anchor that reads ids: a string anchor sums its 9 characters"""
        b = 'a' * 32
        def key_of(rows):
            p = self.spec_file('k.txt', ';'.join(rows))
            run(self.exe, 'emu', p, b, 1.0, 0x80000000, 0x84000000, 0x84010000, self.d / 'pk.bin')
            t = (self.d / 'pk.bin').read_bytes()[64:64 + 8 * 2048]
            return {struct.unpack_from('<I', t, 8 * j)[0] for j in range(2048)} - {0}
        fnv = lambda bs: (lambda h: h or 1)(__import__('functools').reduce(lambda h, c: ((h ^ c) * 0x01000193) & 0xffffffff, bs, 0x811c9dc5))
        s = key_of([f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=0xb8:24,layout=x21/*0x30:64', f'{b},pane,L,/#0000002a,up'])
        self.assertEqual(s, {fnv(b'L//#0000002a')})
        i = key_of([f'{b},anchor,m0x10,f6030032,x19,pos=0x7c:16,name=id:0x358,layout=x21/*0x30:64', f'{b},pane,L,/#0000002a,up'])
        self.assertEqual(i, {fnv(b'L//' + struct.pack('<I', 0x2a))})

    def test_sp_and_zero_register(self):
        """Register 31 is SP or the zero register by class: with pos=sp: a CMP (SUBS to WZR), a load into WZR or a MOV to XZR is a site; a
        write to SP or a write-back to SP is not"""
        b = 'a' * 32
        row = lambda word, pos='sp:0x18': self.parse(f'{b},anchor,m0x10,{word},x19,pos={pos},default=centre')
        for word in ('1f090071', '1f0040b9', 'ff030caa', 'e8630091'):   # cmp w8,#2; ldr wzr,[x0]; mov xzr,x12; add x8,sp,#0x18
            self.assertEqual(row(word), 'parse 1 1', word)
        for word in ('ff430091', 'ff030032', 'e08f40f8', 'f3030032'):   # add sp,sp,#0x10; orr wsp,wzr,#1; ldr x0,[sp,#8]!; mov w19,#1 (the object's register)
            self.assertTrue(row(word).startswith('parse -1 '), word)
        self.assertEqual(row('e08f40f8', pos='0x10'), 'parse 1 1', 'a write-back to SP when the stub reads no SP')

    def test_place_decide(self):
        """scale= plans (the layer is its render target's size) are placed only with screen render; the others as before"""
        d = lambda *a: run(self.exe, 'place', *a, 'x').split()
        self.assertEqual(d(1, 1.105, 0, 1, 1, 0), ['0', '0.0000'], 'own unit, screen render off: the game renders 1280x720, nothing moves')
        self.assertEqual(d(1, 1.105, 0, 0, 0, 1), ['0', '0.0000'])
        self.assertEqual(d(1, 1.105, 1.1, 0, 0, 0), ['1', '1.1000'], 'own unit, screen render on: its image\'s shape, no layer rows needed')
        self.assertEqual(d(1, 0, 1.7778, 0, 0, 0), ['0', '0.0000'], 'a 16:9 image: nothing')
        self.assertEqual(d(0, 1.105, 0, 0, 0, 1), ['1', '1.1050'], 'layout units: the picture\'s shape, the aspect rows grow the layer')
        self.assertEqual(d(0, 1.105, 0, 0, 0, 0), ['-1', '1.1050'], 'no aspect row grows the layers')
        self.assertEqual(d(0, 0, 0, 1, 1, 1), ['1', '0.0000'], 'Fit now, a later change followed')
        self.assertEqual(d(0, 0, 0, 1, 0, 1), ['0', '0.0000'], 'Fit, layers that cannot follow')
        self.assertEqual(d(0, 0, 0, 0, 1, 1), ['0', '0.0000'], '16:9 and nothing live')

    @unittest.skipUnless(JAVA and GROOVY_JARS, 'no java or no Groovy (Gradle\'s lib)')
    def test_gradle_parity(self):
        """build.gradle's hudPlanOf and the host's parser take and refuse the same plans (one corpus to both), and give the same spec"""
        corpus = parity_corpus()
        g = gradle_hud_plan(corpus, self.d)
        verdicts, diff = [], []
        for k, text in enumerate(corpus):
            spec = spec_of(text) if '\nhud_anchor\t' in '\n' + text else ''
            builds = sorted({l.split('\t')[1] for l in text.splitlines() if l.startswith('hud_') and len(l.split('\t')) > 1 and len(l.split('\t')[1]) == 32})
            rs = [int(self.parse(spec, bd).split()[1]) for bd in builds] if spec else [0]
            c_ok = all(r >= 0 for r in rs)
            verdicts.append(c_ok)
            if (g[k][0] == 'OK') != c_ok: diff.append(f'case {k}: gradle {g[k]}, host {rs}:\n{text}')
            elif c_ok and g[k][1] != spec: diff.append(f'case {k}: gradle hands the host another spec:\n{g[k][1]}\n{spec}')
        self.assertEqual(diff, [])
        for t in profile_plans():   # every profile's rows: both take them (the corpus ends with them)
            self.assertTrue(verdicts[corpus.index(t)], t[:200])
        self.assertGreater(verdicts.count(True), 40)
        self.assertGreater(verdicts.count(False), 60)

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

    def run_group(self, st, page, idx, res=None, null=False):
        """name=@...: the block (x20) a layer group whose name is only in its resource (+ 0xc0), its index at + 0x358; the layout's name a string its
        + 0x8 points at; the translation a vec2 x8 points at (the site stores its y)"""
        mu = U.Uc(U.UC_ARCH_ARM64, U.UC_MODE_ARM)
        for a, n in ((self.BASE, 0x10000), (self.CODE, 0x10000), (self.PAGE, len(page)), (self.OBJ, 0x1000), (self.RES, 0x4000), (self.MAT, 0x1000), (self.STACK - 0x10000, 0x10000)):
            mu.mem_map(a, n)
        mu.reg_write(A.UC_ARM64_REG_CPACR_EL1, 3 << 20)
        (off, words), = st
        mu.mem_write(self.CODE, struct.pack(f'<{len(words)}I', *words))
        mu.mem_write(self.BASE + off, struct.pack('<I', 0x14000000 | (((self.CODE - (self.BASE + off)) // 4) & 0x3ffffff)))
        mu.mem_write(self.PAGE, page)
        mu.mem_write(self.RES, res or group_resource())
        mu.mem_write(self.MAT + 0x800, b'btl_hud\0')
        mu.mem_write(self.OBJ + 0x8, struct.pack('<Q', self.MAT + 0x800))
        mu.mem_write(self.OBJ + 0xc0, struct.pack('<Q', 0 if null else self.RES))
        mu.mem_write(self.OBJ + 0x358, struct.pack('<i', idx))
        mu.mem_write(self.MAT, struct.pack('<2f', 100.0, 50.0))
        mu.reg_write(A.UC_ARM64_REG_X20, self.OBJ)
        mu.reg_write(A.UC_ARM64_REG_X8, self.MAT)
        mu.reg_write(A.UC_ARM64_REG_SP, self.STACK - 0x100)
        keep = {r: 0x1111 * (i + 1) for i, r in enumerate((A.UC_ARM64_REG_X9, A.UC_ARM64_REG_X10, A.UC_ARM64_REG_X11, A.UC_ARM64_REG_X12, A.UC_ARM64_REG_X13,
                                                           A.UC_ARM64_REG_X16, A.UC_ARM64_REG_X17))}
        for r, v in keep.items(): mu.reg_write(r, v)
        mu.reg_write(A.UC_ARM64_REG_Q1, struct.unpack('<I', struct.pack('<f', 60.0))[0])
        mu.emu_start(self.BASE + off, self.BASE + self.END, count=3000)   # an unmapped read raises: the bounds keep every read in the resource
        self.assertEqual(mu.reg_read(A.UC_ARM64_REG_PC), self.BASE + self.END)
        for r, v in keep.items(): self.assertEqual(mu.reg_read(r), v)
        return struct.unpack('<2f', mu.mem_read(self.MAT, 8))

    def test_group_name_path(self):
        b = 'd' * 32
        spec = (f'{b},anchor,m0x{self.SITE:x},010500bd,x20,pos=x8:0x0:4,name={XC_PATH},layout=x20/*0x8/0x0:16,axes=xy;'
                f'{b},pane,btl_hud,/party_plate,up;{b},pane,btl_hud,/arts_palette,down')
        st, page = self.stubs(spec, b, 1.0)   # 280 along y
        self.assertEqual(self.run_group(st, page, 0), (100.0, 60.0 + 280.0), 'party_plate: up')
        self.assertEqual(self.run_group(st, page, 1), (100.0, 60.0 - 280.0), 'arts_palette: down')
        self.assertEqual(self.run_group(st, page, 2), (100.0, 60.0), 'enemy_plate: no row')
        for what, kw in (('index at the count', dict(idx=4)), ('negative index', dict(idx=-1)), ('a 2^24 offset', dict(idx=0, res=group_resource(rel=0x1000000))),
                         ('null resource', dict(idx=0, null=True))):
            self.assertEqual(self.run_group(st, page, **kw), (100.0, 60.0), f'{what}: no name, read as the empty name (no row here: left alone)')
        centre = spec.replace(',axes=xy;', ',axes=xy,default=centre;')
        st, page = self.stubs(centre, b, 1.0)
        self.assertEqual(self.run_group(st, page, 0), (100.0, 60.0 + 560.0), 'default=centre and up')
        self.assertEqual(self.run_group(st, page, 2), (100.0, 60.0 + 280.0), 'default=centre alone')
        self.assertEqual(self.run_group(st, page, 7), (100.0, 60.0 + 280.0), 'no name: centred all the same')

    def test_root_by_layout_id(self):
        """A nameless default=centre anchor whose layout key is an id in the object's resource: a pane row '#<id>' '/' moves that root, every
        other root only centred"""
        b = 'e' * 32
        spec = (f'{b},anchor,m0x{self.SITE:x},010500bd,x20,pos=x8:0x0:4,layout=x20/*0xc0/id:0x20,default=centre,axes=xy;'
                f'{b},pane,#0000fb65,/,up')
        st, page = self.stubs(spec, b, 1.0)
        self.assertEqual(self.run_site(st, page, 0, layout=struct.pack('<I', 0xfb65)), (100.0, 60.0 + 560.0), 'its row: centred, then up')
        self.assertEqual(self.run_site(st, page, 0, layout=struct.pack('<I', 0x9630)), (100.0, 60.0 + 280.0), 'another root: centred')

    def run_centre(self, st, page, skip=0, unit=(0.5, 0.25), sp_word=0xe8630091, cb=0, m=(100.0, 60.0, 1.0, 0.0, 0.0, 1.0), idx=0):
        """default=centre, no name: the site is add x8, sp, #0x18 (or mov x8, sp) and the translation a matrix on the game's stack (pos=sp:);
        the unit (scale=) two floats at + 0x5c0 of the object, found from a pointer in the module (m0x800 -> + 0 -> + 0x10 -> it) or from x19"""
        mu = U.Uc(U.UC_ARCH_ARM64, U.UC_MODE_ARM)
        for a, n in ((self.BASE, 0x10000), (self.CODE, 0x10000), (self.PAGE, len(page)), (self.OBJ, 0x1000), (self.RES, 0x1000), (self.STACK - 0x10000, 0x10000)):
            mu.mem_map(a, n)
        mu.reg_write(A.UC_ARM64_REG_CPACR_EL1, 3 << 20)
        (off, words), = st
        mu.mem_write(self.BASE + off, struct.pack('<I', sp_word))
        mu.mem_write(self.CODE, struct.pack(f'<{len(words)}I', *words))
        mu.mem_write(self.BASE + off, struct.pack('<I', 0x14000000 | (((self.CODE - (self.BASE + off)) // 4) & 0x3ffffff)))
        mu.mem_write(self.PAGE, page)
        mu.mem_write(self.BASE + 0x800, struct.pack('<Q', self.RES))
        mu.mem_write(self.RES + 0x10, struct.pack('<Q', self.OBJ))
        mu.mem_write(self.OBJ + 0x5c0, struct.pack('<2f', *unit))
        mu.mem_write(self.OBJ + 0xad, bytes([skip]))
        mu.mem_write(self.OBJ + 0xcb, bytes([cb]))
        sp = self.STACK - 0x100
        mu.mem_write(sp + 0x18, struct.pack('<6f', *m))
        mu.mem_write(self.OBJ + 0x358, struct.pack('<I', idx))
        mu.reg_write(A.UC_ARM64_REG_X19, self.OBJ)
        mu.reg_write(A.UC_ARM64_REG_SP, sp)
        mu.reg_write(A.UC_ARM64_REG_X8, 0x5555)
        mu.emu_start(self.BASE + off, self.BASE + off + 4, count=2000)
        self.assertEqual(mu.reg_read(A.UC_ARM64_REG_SP), sp)
        self.assertEqual(mu.reg_read(A.UC_ARM64_REG_X8), sp + 0x18 if sp_word == 0xe8630091 else sp, 'the site\'s own instruction ran')
        return struct.unpack('<6f', mu.mem_read(sp + 0x18, 24))

    def test_centre_default(self):
        b = 'c' * 32
        row = f'{b},anchor,m0x{self.SITE:x},e8630091,x19,pos=sp:0x18,default=centre,skip=0xad:3,scale=m0x800/*0x0/*0x10/0x5c0:4,axes=xy'
        st, page = self.stubs(row, b, 1.0)   # taller: 280 along y (layout units), times the unit
        self.assertEqual(self.run_centre(st, page)[:3], (100.0, 60.0 + 280.0 * 0.25, 1.0), 'every object moved by the growth half, in the unit\'s scale')
        self.assertEqual(self.run_centre(st, page, skip=8)[:2], (100.0, 60.0), 'skip bit set: left alone')
        st, page = self.stubs(row + ',skip=0xcb:eq2', b, 1.0)
        self.assertEqual(self.run_centre(st, page, cb=2)[:2], (100.0, 60.0), 'a second skip clause: the byte at + 0xcb is 2')
        self.assertEqual(self.run_centre(st, page, cb=1)[:2], (100.0, 60.0 + 70.0), 'the byte is 1: moved')
        self.assertEqual(self.run_centre(st, page, skip=8, cb=1)[:2], (100.0, 60.0), 'the first clause alone')
        st, page = self.stubs(row, b, 2.4)
        self.assertEqual(self.run_centre(st, page)[:2], (100.0 + 224.0 * 0.5, 60.0))
        st, page = self.stubs(row.replace('axes=xy', 'axes=xy,ydown=1'), b, 1.0)
        self.assertEqual(self.run_centre(st, page)[:2], (100.0, 60.0 + 280.0 * 0.25), 'ydown turns only the up / down rows: the centre is +y either way')
        st, page = self.stubs(row, b, 0)
        self.assertEqual(self.run_centre(st, page)[:2], (100.0, 60.0), '16:9: nothing')
        st, page = self.stubs(row.replace('e8630091', 'e8030091'), b, 1.0)
        self.assertEqual(self.run_centre(st, page, sp_word=0xe8030091)[:2], (100.0, 60.0 + 70.0), 'a mov x8, sp site')
        st, page = self.stubs(row.replace('scale=m0x800/*0x0/*0x10/0x5c0:4', 'scale=x19/0x5c0:4'), b, 1.0)
        self.assertEqual(self.run_centre(st, page)[:2], (100.0, 60.0 + 70.0), 'the unit from a register')
        for bad in (row.replace(',default=centre', ''),   # no name, no default
                    row + ',parent=0x18',   # a parent needs a name
                    row.replace('e8630091', 'ff430091'),   # add sp, sp, #0x10: moves the stack
                    row.replace('scale=m0x800/*0x0/*0x10/0x5c0:4', 'scale=m0x800/0x5c2:4'),   # a float not 4-aligned
                    row.replace('default=centre', 'default=left')):
            (self.d / 'bad.txt').write_text(bad + '\n', encoding='utf-8')
            out = run(self.exe, 'emu', self.d / 'bad.txt', b, 0, self.BASE, self.CODE, self.PAGE, self.d / 'pg.bin').splitlines()[0]
            self.assertTrue(out.startswith('parse -1 '), (bad, out))

    def test_mat_stretch(self):
        """mat=: a 2x3 matrix (tx, ty, then x' = tx + a x + d y, y' = ty + c x + b y: the x terms at + 8 and + 0x14, the y terms at + 0xc and + 0x10)
        stretched after the moves, the translation with it (corner: less the growth half first): a 16:9 cover becomes the whole layer"""
        b = 'c' * 32
        f32 = lambda v: struct.unpack('<f', struct.pack('<f', v))[0]
        row = (f'{b},anchor,m0x{self.SITE:x},e8630091,x19,pos=sp:0x18,default=centre,skip=0xad:3,scale=m0x800/*0x0/*0x10/0x5c0:4,axes=xy,'
               f'mat=0x8.0x14/0xc.0x10/corner')
        cover = (0.0, 0.0, 0.5, 0.25, 0.0, 0.0)   # a cover at 16:9: the frame, 1280 x 720 layout units at the unit (0.5, 0.25)
        st, page = self.stubs(row + f';{b},pane,-,/,stretch_x+stretch_y', b, 1.0)   # taller: 280 along y, qy = 1280 / 720
        qx, qy = struct.unpack_from('<2f', page, 8)
        self.assertEqual((qx, qy), (1.0, f32(1280 / 720)))
        r = self.run_centre(st, page, m=cover)
        self.assertEqual(r, (0.0, 0.0, 0.5, f32(0.25 * qy), 0.0, 0.0), 'centred, then stretched about the screen\'s centre: from the top to the bottom')
        y0, y1 = r[1], r[1] + 720 * r[3]
        self.assertEqual((y0, round(y1, 3)), (0.0, round(1280 * 0.25, 3)), 'the layer (1280 x 1280 units) covered')
        r = self.run_centre(st, page, m=(100.0, 60.0, 1.0, 2.0, 3.0, 4.0))
        self.assertEqual(r, (100.0, f32(qy * 60.0), 1.0, f32(2.0 * qy), f32(3.0 * qy), 4.0), 'each term along its axis; the translation (60 + 70 - 70) x qy')
        self.assertEqual(self.run_centre(st, page, m=cover, skip=8), cover, 'skipped: left alone')
        st, page = self.stubs(row + f';{b},pane,-,/,stretch_x', b, 2.4)   # wider: 224 along x, qx = 1.35
        qx = struct.unpack_from('<f', page, 8)[0]
        r = self.run_centre(st, page, m=(100.0, 60.0, 1.0, 2.0, 3.0, 4.0))
        self.assertEqual(r, (f32(qx * 100.0), 60.0, f32(qx), 2.0, 3.0, f32(4.0 * qx)), 'stretch_x only: y left as it was (no growth along y)')
        st, page = self.stubs(row + f';{b},pane,-,/,stretch_x+stretch_y', b, 0)
        self.assertEqual(self.run_centre(st, page, m=(100.0, 60.0, 1.0, 2.0, 3.0, 4.0)), (100.0, 60.0, 1.0, 2.0, 3.0, 4.0), '16:9: nothing')
        st, page = self.stubs(row.replace('/corner', '') + f';{b},pane,-,/,stretch_y', b, 1.0)
        qy = struct.unpack_from('<f', page, 12)[0]
        self.assertEqual(self.run_centre(st, page, m=cover)[1], f32(70.0 * qy), 'no corner: about the layer\'s origin, the centre move kept')
        st, page = self.stubs(row.replace('axes=xy', 'axes=xy,ydown=1') + f';{b},pane,-,/,up', b, 1.0)
        self.assertEqual(self.run_centre(st, page, m=cover), cover, 'no stretch row: the moves only (centred, then up: back at the top)')
        # a child site: no default=centre, the parent's centre move already in its world matrix; only a named group moves, and only by its stretch
        child = (f'{b},anchor,m0x{self.SITE:x},e8630091,x19,pos=sp:0x18,name=id:0x358,skip=0x358:eq0,scale=m0x800/*0x0/*0x10/0x5c0:4,axes=xy,ydown=1,'
                 f'mat=0x8.0x14/0xc.0x10/corner;{b},pane,-,/#00000001,stretch_x+stretch_y;{b},pane,-,/#00000003,down+left')
        st, page = self.stubs(child, b, 1.0)
        qy = struct.unpack_from('<f', page, 12)[0]
        moved = (0.0, 70.0, 0.5, 0.25, 0.0, 0.0)   # under a centred root
        self.assertEqual(self.run_centre(st, page, m=moved, idx=1), (0.0, 0.0, 0.5, f32(0.25 * qy), 0.0, 0.0), 'the cover under a centred root: the whole layer')
        self.assertEqual(self.run_centre(st, page, m=moved, idx=3), (0.0, 140.0, 0.5, 0.25, 0.0, 0.0), 'down: its own move only, on top of its parent\'s centring (glued to the bottom)')
        self.assertEqual(self.run_centre(st, page, m=moved, idx=2), moved, 'no row: as its parent left it (not centred again)')
        self.assertEqual(self.run_centre(st, page, m=moved, idx=0), moved, 'index 0 (a file\'s root reached here): skipped')


if __name__ == '__main__':
    unittest.main()
