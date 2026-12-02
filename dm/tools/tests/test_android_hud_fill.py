"""PEANUTS(personal build fold11): HUD fill. dm/tools/hud_fill.py on a small layout archive (an edge pane and its animation moved, a centred one and a Capture
source kept, a full-screen picture made taller, the Yaz0 read back), the profile rows, the pack step's rows, and the launcher's HudFill on the JVM (skipped without a JDK).
fold13: the wider layer (side panes along x with their TX keys, the fade made wider) and the sizes the pack step makes (profile rows, PN_HUD_SHAPES, hud_shapes.txt)."""
import io
import contextlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools')); sys.path.insert(0, str(REPO / 'dm/games'))
import hud_fill   # noqa: E402
import game   # noqa: E402
sys.path.insert(0, str(REPO / 'scripts'))
import pack_android   # noqa: E402
SRC = REPO / 'android/app/src/main/java/dev/nxnative/android'
TEST = REPO / 'android/app/src/jvmtest/java/dev/nxnative/android/HudFillJvmTest.java'


def sec(magic, d=b''): return magic + struct.pack('<I', 8 + len(d)) + d


def pane(magic, name, ty, w=30.0, h=40.0, tx=0.0):
    return sec(magic, bytes([1, 0, 255, 0]) + name.encode().ljust(24, b'\0') + bytes(8) + struct.pack('<10f', tx, ty, 0, 0, 0, 0, 1, 1, w, h))


def head(magic, secs):
    body = b''.join(secs)
    return magic + b'\xff\xfe' + struct.pack('<HIIHH', 0x14, 0x08020000, 0x14 + len(body), len(secs), 0) + body


def flyt():
    return head(b'FLYT', [sec(b'lyt1', bytes(4) + struct.pack('<4f', 1280, 720, 0, 0)), pane(b'pan1', 'RootPane', 0, 1280, 720), sec(b'pas1'),
                         pane(b'pan1', 'Capture00', 300), pane(b'pan1', 'All', 0), sec(b'pas1'),
                         pane(b'pic1', 'PicTop', 296), pane(b'pic1', 'PicMid', 40), pane(b'pic1', 'PicFade', 0, 1280, 720), sec(b'pae1'), sec(b'pae1')])


def flyt_wide():   # fold13: side panes: a corner pane at the root, one under All, one nearer the centre, the fade
    return head(b'FLYT', [sec(b'lyt1', bytes(4) + struct.pack('<4f', 1280, 720, 0, 0)), pane(b'pan1', 'RootPane', 0, 1280, 720), sec(b'pas1'),
                         pane(b'pan1', 'Capture00', 0, tx=600), pane(b'pan1', 'Coin', 296, tx=-600), pane(b'pan1', 'All', 0), sec(b'pas1'),
                         pane(b'pic1', 'PicTop', 296, tx=556), pane(b'pic1', 'PicName', -146, tx=-348), pane(b'pic1', 'PicFade', 0, 1280, 720), sec(b'pae1'), sec(b'pae1')])


def flan(name=b'PicTop', tgt=1, vals=(296, 300)):   # one pai1 entry with one FLPA curve (TY of PicTop), two hermite keys
    group = struct.pack('<BBBBHHI', 0, tgt, 2, 0, 2, 0, 12) + struct.pack('<6f', 0, vals[0], 0, 10, vals[1], 0)
    tag = b'FLPA' + bytes([1, 0, 0, 0]) + struct.pack('<I', 12) + group
    entry = name.ljust(28, b'\0') + bytes([1, 0, 0, 0]) + struct.pack('<I', 36) + tag
    # pai1 data: frames, flags, pad, textures, entries, the entry table's offset (from the section start: 8 + 12 = 20), then the table
    return head(b'FLAN', [sec(b'pai1', struct.pack('<HBBHHI', 10, 0, 0, 0, 1, 20) + struct.pack('<I', 24) + entry)])


def sarc(files):
    names, nodes, data, noff = b'', b'', b'', 0
    for n, d in files:
        while len(data) % 16: data += b'\0'
        nodes += struct.pack('<IIII', 0, 0x01000000 | noff // 4, len(data), len(data) + len(d)); data += d
        nm = n.encode() + b'\0'; nm = nm.ljust((len(nm) + 3) // 4 * 4, b'\0'); names += nm; noff += len(nm)
    doff = (0x14 + 12 + len(nodes) + 8 + len(names) + 15) // 16 * 16
    return (b'SARC' + struct.pack('<HHIIHH', 0x14, 0xfeff, doff + len(data), doff, 0x100, 0) + b'SFAT' + struct.pack('<HHI', 12, len(files), 0x65) + nodes
            + b'SFNT' + struct.pack('<HH', 8, 0) + names).ljust(doff, b'\0') + data


class Tool(unittest.TestCase):
    def test_rewrite(self):
        raw = hud_fill.yaz0_encode(sarc([('layout.lyarc', sarc([('blyt/T.bflyt', flyt()), ('anim/T_Wait.bflan', flan())]))]))
        log = []
        new, n = hud_fill.rewrite(raw, 1152, {}, log, 'T')
        b = hud_fill.yaz0_decode(new)
        self.assertEqual(len(b), len(hud_fill.yaz0_decode(raw)), 'sizes kept')
        ents = {k: (a, z) for k, a, z in hud_fill.sarc_entries(b)}
        a, _z = ents['layout.lyarc/blyt/T.bflyt']
        ps = {p['name']: p for p in hud_fill.panes(b, a)[0]}
        self.assertEqual((ps['PicTop']['ty'], ps['PicMid']['ty'], ps['Capture00']['ty'], ps['PicFade']['h']), (512.0, 40.0, 300.0, 1152.0), log)
        self.assertEqual(n, 2)
        a, z = ents['layout.lyarc/anim/T_Wait.bflan']
        (name, tgt, ka, nk), = list(hud_fill.pane_keys(b[a:z]))
        self.assertEqual((name, tgt), ('PicTop', 1))
        self.assertEqual([struct.unpack('<f', b[a + ka + 12 * k + 4:a + ka + 12 * k + 8])[0] for k in range(nk)], [512.0, 516.0])
        new2, _ = hud_fill.rewrite(raw, 1152, {'All': -1}, [], 'T')   # a forced pane: All itself moves down, its children with it
        b2 = hud_fill.yaz0_decode(new2); a, _z = {k: (x, y) for k, x, y in hud_fill.sarc_entries(b2)}['layout.lyarc/blyt/T.bflyt']
        ps = {p['name']: p for p in hud_fill.panes(b2, a)[0]}
        self.assertEqual((ps['All']['ty'], ps['PicTop']['ty']), (-216.0, 296.0))

    def test_rewrite_wide(self):   # fold13: 1600 x 720: |x| >= 360 moves by 160 toward its side, TX keys with it, the fade 1600 wide, y kept
        raw = hud_fill.yaz0_encode(sarc([('layout.lyarc', sarc([('blyt/T.bflyt', flyt_wide()), ('anim/T_Wait.bflan', flan(b'PicTop', 0, (556, 600)))]))]))
        log = []
        new, n = hud_fill.rewrite(raw, (1600, 720), {}, log, 'T')
        b = hud_fill.yaz0_decode(new)
        self.assertEqual(len(b), len(hud_fill.yaz0_decode(raw)))
        ents = {k: (a, z) for k, a, z in hud_fill.sarc_entries(b)}
        ps = {p['name']: p for p in hud_fill.panes(b, ents['layout.lyarc/blyt/T.bflyt'][0])[0]}
        self.assertEqual({k: (ps[k]['tx'], ps[k]['ty']) for k in ('Capture00', 'Coin', 'All', 'PicTop', 'PicName')},
                         {'Capture00': (600.0, 0.0), 'Coin': (-760.0, 296.0), 'All': (0.0, 0.0), 'PicTop': (716.0, 296.0), 'PicName': (-348.0, -146.0)}, log)
        self.assertEqual((ps['PicFade']['w'], ps['PicFade']['h']), (1600.0, 720.0))
        self.assertEqual(n, 3)
        a, z = ents['layout.lyarc/anim/T_Wait.bflan']
        (name, tgt, ka, nk), = list(hud_fill.pane_keys(b[a:z]))
        self.assertEqual((name, tgt, [struct.unpack('<f', b[a + ka + 12 * k + 4:a + ka + 12 * k + 8])[0] for k in range(nk)]), ('PicTop', 0, [716.0, 760.0]))
        b2 = hud_fill.yaz0_decode(hud_fill.rewrite(raw, (1600, 720), {'All': -1}, [], 'T')[0])   # a forced pane (a y rule) is looked at as one along x
        ps = {p['name']: p for p in hud_fill.panes(b2, {k: x for k, x, _y in hud_fill.sarc_entries(b2)}['layout.lyarc/blyt/T.bflyt'])[0]}
        self.assertEqual((ps['All']['tx'], ps['PicTop']['tx']), (0.0, 556.0))
        raw2 = hud_fill.yaz0_encode(sarc([('layout.lyarc', sarc([('blyt/T.bflyt', flyt()), ('anim/T_Wait.bflan', flan())]))]))
        self.assertEqual(hud_fill.rewrite(raw2, 1152, {}, [], 'T'), hud_fill.rewrite(raw2, (1280, 1152), {}, [], 'T'), 'a height is 1280 x height')

    def test_smo_rows(self):
        g = game.load('0100000000010000')
        self.assertEqual(hud_fill.heights(g), [1152])
        self.assertEqual(len(hud_fill.layouts(g)), 26)
        self.assertEqual(hud_fill.forces(g), {'LayoutData/PlayGuideCamera.szs': {'All': 1}})
        self.assertEqual(sum(r[1] in ('layout_height_bl', 'call_layer_h') for r in g.values('aspect_plan')), 2, "the layers' height rows go with hud_fill")   # fold13: call_layer_h (live)

    def test_wiring(self):
        pk = (REPO / 'scripts/pack_android.py').read_text(encoding='utf-8')
        self.assertIn("huds = hud_overlays(g, romfs, out, ids.get('main'))", pk)   # fold15: the overlay unless a hud_anchor row names the pack's build
        self.assertIn("('hud_fill', f'{h}\\t{p}')", pk)
        self.assertIn('rows.getOrDefault("hud_fill"', (SRC / 'Pack.java').read_text(encoding='utf-8'))
        act = (SRC / 'GameActivity.java').read_text(encoding='utf-8')
        self.assertIn('HudFill.envLine(env, pack.huds, packDir, runFill && runScreenRender == null ? runShape : null', act)   # fold13y: none with screen render
        self.assertLess(act.index('if (modOverlay != null) env.add(modOverlay);'), act.index('HudFill.envLine('), 'after the mods\' line, whose chain it keeps')


class Sizes(unittest.TestCase):   # fold13: pack_android.hud_sizes, the overlays made at Prepare
    class G:
        id = 'T'
        def __init__(self, *hs): self.hs = hs
        def values(self, key): return [[str(h)] for h in self.hs] if key == 'hud_fill' else []

    def sizes(self, g, out, env):
        with contextlib.redirect_stdout(io.StringIO()) as o: r = pack_android.hud_sizes(g, out, env)
        return r, o.getvalue()

    def test_env(self):
        r, o = self.sizes(self.G(1152), Path('x'), {'PN_HUD_SHAPES': '20:9, 4:3,16:9,2184:1968,19.5:9,21:9,abc,2176:1812'})
        # 2184:1968 is 1280x1154 (merged into the profile's 1152), 19.5:9 1560x720 (into 1600x720), 2176:1812 1280x1066 (kept: 106 lines from 960)
        self.assertEqual(r, [1152, (1600, 720), (1280, 960), (1680, 720), (1280, 1066)])
        self.assertIn('[RED] HUD fill: screen shape', o)
        self.assertEqual(self.sizes(self.G(1152), Path('x'), {'PN_HUD_SHAPES': ''})[0], [1152], 'set and empty: none from the device')
        self.assertEqual(self.sizes(self.G(), Path('x'), {'PN_HUD_SHAPES': '2184:1968,2176:1812'})[0], [(1280, 1154), (1280, 1066)])

    def test_file(self):
        with tempfile.TemporaryDirectory() as t:
            files = Path(t) / 'files'; out = files / 'packs' / '01007EF00011E000'; out.mkdir(parents=True)
            self.assertEqual(self.sizes(self.G(1152), out, {})[0], [1152], 'no file')
            (files / 'hud_shapes.txt').write_text('# the screens of this phone\n2184:1968   # inner\n\n20:9\n', encoding='utf-8')
            self.assertEqual(self.sizes(self.G(1152), out, {})[0], [1152, (1600, 720)])
            self.assertEqual(self.sizes(self.G(1152), out, {'PN_HUD_SHAPES': '4:3'})[0], [1152, (1280, 960)], 'the variable first')

    def test_overlays(self):   # the folders and names hud_overlays gives pack.tsv
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); (d / 'romfs/L').mkdir(parents=True)
            (d / 'romfs/L/T.szs').write_bytes(hud_fill.yaz0_encode(sarc([('layout.lyarc', sarc([('blyt/T.bflyt', flyt_wide())]))])))
            class G2(self.G):
                def values(self, key): return {'hud_fill': [['1152']], 'hud_fill_layout': [['L/T.szs']]}.get(key, [])
            old = os.environ.get('PN_HUD_SHAPES'); os.environ['PN_HUD_SHAPES'] = '20:9'
            try:
                with contextlib.redirect_stdout(io.StringIO()): got = pack_android.hud_overlays(G2(), d / 'romfs', d / 'pack')
            finally:
                if old is None: del os.environ['PN_HUD_SHAPES']
                else: os.environ['PN_HUD_SHAPES'] = old
            self.assertEqual(got, [('1152', 'hud_fill/1152'), ('1600x720', 'hud_fill/1600x720')])
            for _n, f in got: self.assertTrue((d / 'pack' / f / 'L/T.szs').is_file(), f)
            class G3(G2):   # fold15: hud_anchor rows for another build keep the overlay; for the pack's build (or an unknown one) none
                def values(self, key): return [['b' * 32, 'm0x10', '00000000', 'x19', 'x21']] if key == 'hud_anchor' else super().values(key)
            os.environ['PN_HUD_SHAPES'] = '20:9'
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(pack_android.hud_overlays(G3(), d / 'romfs', d / 'pack', 'a' * 32), got)
                    self.assertEqual(pack_android.hud_overlays(G3(), d / 'romfs', d / 'pack', 'B' * 32), [])
                    self.assertEqual(pack_android.hud_overlays(G3(), d / 'romfs', d / 'pack'), [])
            finally:
                if old is None: del os.environ['PN_HUD_SHAPES']
                else: os.environ['PN_HUD_SHAPES'] = old


@unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'no JDK')
class Jvm(unittest.TestCase):
    def test_jvm(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            srcs = [SRC / f'{n}.java' for n in ('HudFill', 'ScreenShape')]
            r = subprocess.run(['javac', '-Xlint:all,-try', '-Werror', '-encoding', 'UTF-8', '-d', str(d / 'classes'), *map(str, srcs), str(TEST)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = subprocess.run(['java', '-cp', str(d / 'classes'), 'dev.nxnative.android.HudFillJvmTest', str(d / 'run')], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(r.stdout.startswith('ok '), r.stdout)


if __name__ == '__main__':
    unittest.main()
