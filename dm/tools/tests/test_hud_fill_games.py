"""PEANUTS(personal build fold12): HUD fill engines of other games (dm/tools/hud_fill_games.py, hud_fill_engine botw|mk8) on small archives made here: an
edge pane moved with its TY keys, a centred one kept, a full-screen picture made taller, the members not edited kept byte for byte; make() choosing the engine
from the profile's rows; and, when the extracted files and the overlays validated on a Fold are on this machine, the same bytes as those at 1152."""
import struct
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools')); sys.path.insert(0, str(REPO / 'dm/games'))
import hud_fill   # noqa: E402
import hud_fill_games as G   # noqa: E402

WORK = REPO.parent   # the folders the two engines were first written in (tmp-botw-fill2, tmp-mk8-fill2), next to the repository on the build machine
BOTW_SRC, BOTW_REF = WORK / 'tmp-botw-fill2/romfs/Pack/Bootup.pack', WORK / 'tmp-botw-fill2/mod-lyt1/romfs/Pack/Bootup.pack'   # fold12: the pack seen right with the 2D code rows (lyt1 1280x1152)
MK8_SRC, MK8_REF = WORK / 'tmp-mk8-fill2/romfs/UI/cmn/race.sarc', WORK / 'tmp-mk8-fill2/MK8-HUD-Bords.zip'


def sec(magic, d=b''): return magic + struct.pack('<I', 8 + len(d)) + d


def pane(magic, name, tx=0.0, ty=0.0, w=30.0, h=40.0, vis=1, extra=b''):
    return sec(magic, bytes([vis, 0, 255, 0]) + name.encode().ljust(24, b'\0') + bytes(8) + struct.pack('<10f', tx, ty, 0, 0, 0, 0, 1, 1, w, h) + extra)


def part(name, layout, tx=0.0, ty=0.0, w=30.0, h=40.0):   # a prt1: the pane, then data ending with the layout it shows
    return pane(b'prt1', name, tx, ty, w, h, extra=bytes(8) + (layout.encode() + b'\0').ljust(32, b'\0'))


def head(magic, secs):
    body = b''.join(secs)
    return magic + b'\xff\xfe' + struct.pack('<HIIHH', 0x14, 0x08000000, 0x14 + len(body), len(secs), 0) + body


def flyt(*tree):
    return head(b'FLYT', [sec(b'lyt1', bytes(4) + struct.pack('<4f', 1280, 720, 0, 0)), pane(b'pan1', 'RootPane', w=1280, h=720), *tree])


def kids(*secs): return [sec(b'pas1'), *secs, sec(b'pae1')]


def flan(*curves):
    """A BFLAN with one pai1 entry per (pane, target, values): one FLPA tag, one hermite group each"""
    ents = []
    for name, tgt, vals in curves:
        group = struct.pack('<BBBBHHI', 0, tgt, 2, 0, len(vals), 0, 12) + b''.join(struct.pack('<3f', 10 * k, v, 0) for k, v in enumerate(vals))
        tag = b'FLPA' + bytes([1, 0, 0, 0]) + struct.pack('<I', 12) + group
        ents.append(name.encode().ljust(28, b'\0') + bytes([1, 0, 0, 0]) + struct.pack('<I', 36) + tag)
    table, at = b'', 20 + 4 * len(ents)
    for e in ents: table += struct.pack('<I', at); at += len(e)
    return head(b'FLAN', [sec(b'pai1', struct.pack('<HBBHHI', 10, 0, 0, 0, len(ents), 20) + table + b''.join(ents))])


def sarc(files, align=16, named=True):
    names, nodes, data, noff = b'', b'', b'', 0
    for n, d in files:
        while len(data) % align: data += b'\0'
        nodes += struct.pack('<IIII', 0x1000 + len(nodes), (0x01000000 | noff // 4) if named else 0, len(data), len(data) + len(d)); data += d
        if named:
            nm = n.encode() + b'\0'; nm = nm.ljust((len(nm) + 3) // 4 * 4, b'\0'); names += nm; noff += len(nm)
    doff = (0x14 + 12 + len(nodes) + 8 + len(names) + align - 1) // align * align
    return (b'SARC' + struct.pack('<HHIIHH', 0x14, 0xfeff, doff + len(data), doff, 0x100, 0) + b'SFAT' + struct.pack('<HHI', 12, len(files), 0x65) + nodes
            + b'SFNT' + struct.pack('<HH', 8, 0) + names).ljust(doff, b'\0') + data


def members(b): return {n: bytes(b[a:z]) for n, a, z in G.sarc_list(b)}


def pane_map(b, a): return {p['name']: p for p in G.lyt_panes(b, a)[0]}


def keys(b, a, z):
    return {(n, t): [struct.unpack_from('<f', b, a + ka + 12 * k + 4)[0] for k in range(nk)] for n, t, ka, nk in hud_fill.pane_keys(bytes(b[a:z]))}


class Profile:   # what make() reads of a profile
    def __init__(self, rows): self.id, self.rows = 'T', rows
    def values(self, key): return [v for k, v in self.rows if k == key]


def botw_pack():
    common = sarc([
        ('blyt/MainScreen_00.bflyt', flyt(*kids(pane(b'pan1', 'N_All_00', 3, -2, 1280, 720), *kids(
            pane(b'pic1', 'P_Heart_00', -500, 300), pane(b'pic1', 'P_Champ_00', -500, 100), pane(b'pic1', 'P_Mid_00', 200, 40),
            pane(b'pic1', 'P_Hidden_00', 0, -300, vis=0), pane(b'pan1', 'N_Map_00', 450, -250), *kids(pane(b'pic1', 'P_MapIcon_00', 0, 20)))))),
        ('anim/MainScreen_00_In.bflan', flan(('P_Heart_00', 1, [300, 330]), ('P_Mid_00', 1, [40, 60]))),
        ('blyt/Fade_00.bflyt', flyt(*kids(pane(b'pic1', 'P_Black_00', 0, 0, 1280, 720), pane(b'pic1', 'P_CaptureMask_00', 0, 0, 1280, 720),
                                          pane(b'pic1', 'P_Top_00', 0, 300)))),
        ('anim/Fade_00_In.bflan', flan(('P_Black_00', 9, [720, 360]))),
        ('blyt/PaGauge_00.bflyt', flyt(*kids(pane(b'pic1', 'P_Full_00', 0, 0, 1280, 720)))),
    ])
    blarc = bytearray(hud_fill.yaz0_encode(common, b'\0\0\x10\0'))
    return sarc([('Actor/Before.bin', b'before' * 40), ('Layout/Common.sblarc', bytes(blarc)), ('Z/After.bin', b'after' * 33)], align=0x2000), common


def mk8_race():
    view = sarc([('', flyt(*kids(pane(b'pan1', 'N_Item_00', 0, 261), *kids(pane(b'pan1', 'N_Back_00', 0, -261)), pane(b'pic1', 'P_Mid_00', 0, 40),
                              pane(b'pic1', 'P_BG_00', 0, 0, 1280, 720), part('L_Fade_00', 'cm_Fade_00', 0, 0, 1280, 720),
                              part('L_Alarm_00', 'rc_L_Alarm_00', 0, -150), part('L_Alarm_01', 'rc_L_Alarm_00', 0, 0),
                              part('L_Other_00', 'rc_L_Other_00', 300, 0)))),
                 ('', flan(('N_Item_00', 1, [261, 0, 261]), ('P_BG_00', 9, [720])))], named=False)
    pause = sarc([('', flyt(*kids(pane(b'pic1', 'P_Top_00', 0, 300), pane(b'pic1', 'P_BG_00', 0, 0, 1280, 720))))], named=False)
    other = sarc([('', flyt(*kids(pane(b'pic1', 'P_Edge_00', 0, 300), pane(b'pic1', 'P_BG_00', 0, 0, 1280, 720))))], named=False)
    alarm = sarc([('', flyt(*kids(pane(b'pic1', 'P_A_00', 0, 0))))], named=False)
    files = [('rc_RaceView_1P_00.szs', view), ('rc_Page_RacePause.szs', pause), ('rc_L_Other_00.szs', other), ('rc_L_Alarm_00.szs', alarm)]
    return sarc([(n, hud_fill.yaz0_encode(d, b'\0\0\0\x80')) for n, d in files], align=0x80), dict(files)


class Botw(unittest.TestCase):
    def test_pack(self):
        pack, common = botw_pack()
        log = []
        new, n = G.botw(pack, 1152, log, 'Pack/Bootup.pack')
        old_m, new_m = members(pack), members(new)
        self.assertEqual(list(old_m), list(new_m))
        for k in ('Actor/Before.bin', 'Z/After.bin'): self.assertEqual(old_m[k], new_m[k], k)
        self.assertEqual(new_m['Layout/Common.sblarc'][8:12], b'\0\0\x10\0', 'the Yaz0 header word kept')
        for (_n, a, _z), (_m, b2, _y) in zip(G.sarc_list(pack), G.sarc_list(new)): self.assertEqual((b2 - a) % 0x2000, 0, 'alignment kept')
        b = hud_fill.yaz0_decode(new_m['Layout/Common.sblarc'])
        self.assertEqual(len(b), len(common), 'sizes kept')
        ents = {k: (a, z) for k, a, z in G.sarc_list(b)}
        ps = pane_map(b, ents['blyt/MainScreen_00.bflyt'][0])
        got = {k: ps[k]['ty'] for k in ('N_All_00', 'P_Heart_00', 'P_Champ_00', 'P_Mid_00', 'P_Hidden_00', 'N_Map_00', 'P_MapIcon_00')}
        self.assertEqual(got, {'N_All_00': -2.0, 'P_Heart_00': 516.0, 'P_Champ_00': 316.0, 'P_Mid_00': 40.0, 'P_Hidden_00': -300.0,
                               'N_Map_00': -466.0, 'P_MapIcon_00': 20.0}, log)   # the column follows, the subtree moves as one, hidden left
        self.assertEqual(keys(b, *ents['anim/MainScreen_00_In.bflan']), {('P_Heart_00', 1): [516.0, 546.0], ('P_Mid_00', 1): [40.0, 60.0]})
        ps = pane_map(b, ents['blyt/Fade_00.bflyt'][0])
        self.assertEqual((ps['P_Black_00']['h'], ps['P_CaptureMask_00']['h'], ps['P_Top_00']['ty']), (1152.0, 720.0, 300.0), 'not a HUD layout: only the fade')
        self.assertEqual(keys(b, *ents['anim/Fade_00_In.bflan']), {('P_Black_00', 9): [1152.0, 576.0]})
        self.assertEqual(pane_map(b, ents['blyt/PaGauge_00.bflyt'][0])['P_Full_00']['h'], 720.0, 'parts left')
        self.assertEqual(n, 6)   # fold12: 4 panes, and the lyt1 frame of the two non-part layouts
        a, z = ents['blyt/PaGauge_00.bflyt']; ca, cz = {k: (x, y) for k, x, y in G.sarc_list(common)}['blyt/PaGauge_00.bflyt']
        self.assertEqual(b[a:z], common[ca:cz])

    def test_height(self):   # another layer height: the offset is (h - 720) / 2, the full-screen height h
        pack, _common = botw_pack()
        b = hud_fill.yaz0_decode(members(G.botw(pack, 1000, [], 'P')[0])['Layout/Common.sblarc'])
        ents = {k: (a, z) for k, a, z in G.sarc_list(b)}
        self.assertEqual(pane_map(b, ents['blyt/MainScreen_00.bflyt'][0])['P_Heart_00']['ty'], 440.0)
        self.assertAlmostEqual(pane_map(b, ents['blyt/Fade_00.bflyt'][0])['P_Black_00']['h'], 1000.0, 3)

    def test_make(self):
        pack, _common = botw_pack()
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); (d / 'romfs/Pack').mkdir(parents=True); (d / 'romfs/Pack/Bootup.pack').write_bytes(pack)
            g = Profile([('hud_fill', ['1152']), ('hud_fill_engine', ['botw']), ('hud_fill_layout', ['Pack/Bootup.pack'])])
            self.assertEqual(hud_fill.make(str(d / 'romfs'), d / 'out', g), [(1152, 1)])
            self.assertEqual((d / 'out/1152/Pack/Bootup.pack').read_bytes(), G.botw(pack, 1152, [], 'P')[0])
            self.assertEqual(sorted(p.name for p in (d / 'out/1152/Pack').iterdir()), ['Bootup.pack'], 'no .partial left')
            g.rows.append(('hud_fill_force', ['Pack/Bootup.pack', 'N_All_00', 'up']))
            with self.assertRaises(hud_fill.Error): hud_fill.make(str(d / 'romfs'), d / 'out', g)

    @unittest.skipUnless(BOTW_SRC.is_file() and BOTW_REF.is_file(), 'no BOTW 1.9.0 Bootup.pack and its Fold overlay here')
    def test_reference(self):
        t = time.time(); new, _n = G.botw(BOTW_SRC.read_bytes(), 1152, [], 'Pack/Bootup.pack'); dt = time.time() - t
        ref = BOTW_REF.read_bytes()
        a, b = members(new), members(ref)
        self.assertEqual(list(a), list(b))
        for k in a:
            if k == G.BOTW_MEMBER: self.assertEqual(hud_fill.yaz0_decode(a[k]), hud_fill.yaz0_decode(b[k]), k)
            else: self.assertEqual(a[k], b[k], k)
        self.assertEqual(new, ref)
        print(f'\n  BOTW Bootup.pack at 1152: {dt:.1f} s, identical to the reference', file=sys.stderr)


class Mk8(unittest.TestCase):
    def test_race(self):
        race, files = mk8_race()
        log = []
        new, n = G.mk8(race, 1152, log, 'UI/cmn/race.sarc')
        old_m, new_m = members(race), members(new)
        self.assertEqual(list(old_m), list(new_m))
        for k in ('rc_L_Other_00.szs', 'rc_L_Alarm_00.szs'): self.assertEqual(old_m[k], new_m[k], k + ': not screen space, kept')
        for _n, a, _z in G.sarc_list(new): self.assertEqual(a % 0x80, 0)
        d = hud_fill.yaz0_decode(new_m['rc_RaceView_1P_00.szs']); self.assertEqual(len(d), len(files['rc_RaceView_1P_00.szs']))
        (_a, fa, fz), (_b, na, nz) = G.sarc_list(d)
        ps = pane_map(d, fa)
        self.assertEqual({k: ps[k]['ty'] for k in ('N_Item_00', 'N_Back_00', 'P_Mid_00', 'L_Alarm_00', 'L_Other_00')},
                         {'N_Item_00': 477.0, 'N_Back_00': -477.0, 'P_Mid_00': 40.0, 'L_Alarm_00': -150.0, 'L_Other_00': 0.0}, log)
        self.assertEqual(ps['P_BG_00']['h'], 1152.0)
        self.assertAlmostEqual(ps['L_Fade_00']['sy'], 1.6, 6)
        self.assertEqual(keys(d, na, nz), {('N_Item_00', 1): [477.0, 0.0, 477.0], ('P_BG_00', 9): [1152.0]}, 'a key at the centre stays there')
        ps = pane_map(hud_fill.yaz0_decode(new_m['rc_Page_RacePause.szs']), G.sarc_list(files['rc_Page_RacePause.szs'])[0][1])
        self.assertEqual((ps['P_Top_00']['ty'], ps['P_BG_00']['h']), (300.0, 1152.0), 'a menu: its background only')
        self.assertEqual(n, 5)
        self.assertIn('  rc_RaceView_1P_00: lists left in place: L_Alarm*', log)

    def test_height(self):   # 1000: the projection shows 720 x 1000/720, edge panes move by 140
        race, _files = mk8_race()
        d = hud_fill.yaz0_decode(members(G.mk8(race, 1000, [], 'R')[0])['rc_RaceView_1P_00.szs'])
        ps = pane_map(d, G.sarc_list(d)[0][1])
        self.assertAlmostEqual(ps['N_Item_00']['ty'], 401.0, 3)
        self.assertAlmostEqual(ps['P_BG_00']['h'], 1000.0, 3)

    def test_make(self):
        race, _files = mk8_race()
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); (d / 'romfs/UI/cmn').mkdir(parents=True); (d / 'romfs/UI/cmn/race.sarc').write_bytes(race)
            g = Profile([('hud_fill', ['1152']), ('hud_fill_engine', ['mk8']), ('hud_fill_layout', ['UI/cmn/race.sarc'])])
            self.assertEqual(hud_fill.make(str(d / 'romfs'), d / 'out', g), [(1152, 1)])
            self.assertEqual((d / 'out/1152/UI/cmn/race.sarc').read_bytes(), G.mk8(race, 1152, [], 'R')[0])

    def test_engine_rows(self):
        self.assertEqual(hud_fill.engine(Profile([])), 'smo')
        self.assertEqual(hud_fill.engine(Profile([('hud_fill_engine', ['mk8'])])), 'mk8')
        for rows in ([('hud_fill_engine', ['zelda'])], [('hud_fill_engine', ['mk8']), ('hud_fill_engine', ['botw'])], [('hud_fill_engine', [])]):
            with self.assertRaises(hud_fill.Error): hud_fill.engine(Profile(rows))

    @unittest.skipUnless(MK8_SRC.is_file() and MK8_REF.is_file(), 'no MK8DX 4.0.1 race.sarc and its Fold overlay here')
    def test_reference(self):
        t = time.time(); new, _n = G.mk8(MK8_SRC.read_bytes(), 1152, [], 'UI/cmn/race.sarc'); dt = time.time() - t
        with zipfile.ZipFile(MK8_REF) as z: ref = z.read('atmosphere/contents/0100152000022000/romfs/UI/cmn/race.sarc')
        a, b = members(new), members(ref)
        self.assertEqual(list(a), list(b))
        for k in a: self.assertEqual(hud_fill.yaz0_decode(a[k]), hud_fill.yaz0_decode(b[k]), k)
        self.assertEqual(new, ref)
        print(f'\n  MK8 race.sarc at 1152: {dt:.1f} s, identical to the reference', file=sys.stderr)


if __name__ == '__main__':
    unittest.main()
