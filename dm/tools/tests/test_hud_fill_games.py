"""PEANUTS(personal build fold12): HUD fill engines of other games (dm/tools/hud_fill_games.py, hud_fill_engine botw|mk8) on small archives made here: an
edge pane moved with its TY keys, a centred one kept, a full-screen picture made taller, the members not edited kept byte for byte; make() choosing the engine
from the profile's rows; and, when the extracted files and the overlays validated on a Fold are on this machine, the same bytes as those at 1152.
fold13: the wider layer (side panes moved along x with their TX keys, full-screen pictures made wider, botw's lyt1 W x 720), hud_fill.layer_size, and the
blocks of siblings the rule cut (botw: the block beside the mini-map stays, with what other layouts draw beside it; a block without a fixed member moves).
fold13t: botw's mini-map keys (BOTW_MAP_KEYS) move again, and the block beside the mini-map with them."""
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
import game   # noqa: E402

# fold13u: the rules each engine reads from its game's profile (hud_edge, hud_keys, hud_hold, hud_edge_at, hud_fill_member rows), as the engines get them at Prepare
RULE_KEYS = ('hud_edge', 'hud_keys', 'hud_hold', 'hud_edge_at', 'hud_fill_member', 'hud_capture')
BOTW_G, MK8_G = game.Game(REPO / 'dm/games/01007EF00011E000'), game.Game(REPO / 'dm/games/0100152000022000')
BR, MR = hud_fill.rules(BOTW_G), hud_fill.rules(MK8_G)
BOTW_ROWS, MK8_ROWS = ([(k, v) for k, v in g.rows if k in RULE_KEYS] for g in (BOTW_G, MK8_G))

WORK = REPO.parent   # the folders the two engines were first written in (tmp-botw-fill2, tmp-mk8-fill2), next to the repository on the build machine
BOTW_SRC, BOTW_REF = WORK / 'tmp-botw-fill2/romfs/Pack/Bootup.pack', WORK / 'tmp-botw-fill2/mod-lyt1/romfs/Pack/Bootup.pack'   # fold12: the pack seen right with the 2D code rows (lyt1 1280x1152)
MK8_SRC, MK8_REF = WORK / 'tmp-mk8-fill2/romfs/UI/cmn/race.sarc', WORK / 'tmp-mk8-fill2/MK8-HUD-Bords.zip'


def sec(magic, d=b''): return magic + struct.pack('<I', 8 + len(d)) + d


def pane(magic, name, tx=0.0, ty=0.0, w=30.0, h=40.0, vis=1, extra=b''):
    return sec(magic, bytes([vis, 0, 255, 0]) + name.encode().ljust(24, b'\0') + bytes(8) + struct.pack('<10f', tx, ty, 0, 0, 0, 0, 1, 1, w, h) + extra)


def part(name, layout, tx=0.0, ty=0.0, w=30.0, h=40.0, props=(), tail=b''):   # a prt1: the pane, its property count and magnify, the property table
    table = b''.join(p.encode().ljust(24, b'\0') + bytes(16) for p in props)   # (0x28 each), the layout it shows, then the properties' data (tail)
    return pane(b'prt1', name, tx, ty, w, h, extra=struct.pack('<I2f', len(props), 1, 1) + table + (layout.encode() + b'\0').ljust(32, b'\0') + tail)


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


def botw_part(name, layout, tx=0.0, ty=0.0, w=30.0, h=40.0):   # a botw prt1: the pane, no property, the magnify, then the layout it shows
    return pane(b'prt1', name, tx, ty, w, h, extra=struct.pack('<I2f', 0, 1, 1) + (layout.encode() + b'\0').ljust(24, b'\0'))


def botw_blocks_pack():
    """fold13: MainScreen_00 with the block beside the mini-map (two gauges and a centred part whose content is by them), a block cut at the threshold
    (P_Up_00 moves, P_Near_00 beside it does not), and Time_00, another HUD layout drawn by the first block"""
    common = sarc([
        ('blyt/MainScreen_00.bflyt', flyt(*kids(pane(b'pan1', 'N_All_00', 0, 0, 1280, 720), *kids(
            pane(b'pic1', 'P_Sensor_00', 390, -240, 60, 40), pane(b'pic1', 'P_Clock_00', 340, -280, 80, 30), botw_part('Pa_W_00', 'PaW_00'),
            pane(b'pic1', 'P_Up_00', -400, 150, 30, 40), pane(b'pic1', 'P_Near_00', -440, 110, 40, 40), pane(b'pic1', 'P_Far_00', -100, 100, 20, 20))))),
        ('anim/MainScreen_00_In.bflan', flan(('P_Sensor_00', 1, [-240, -230]), ('P_Near_00', 1, [110]))),
        ('blyt/PaW_00.bflyt', flyt(*kids(pane(b'pic1', 'P_Weather_00', 360, -300, 100, 40)))),
        ('blyt/Time_00.bflyt', flyt(*kids(pane(b'pan1', 'N_InOut_00', 0, 0), *kids(pane(b'wnd1', 'W_Base_00', 442, -294, 246, 32),
                                                                                    pane(b'txt1', 'T_Time_00', 478, -294, 120, 28))))),
        ('blyt/Rupee_00.bflyt', flyt(*kids(pane(b'pic1', 'P_Rupee_00', 480, 280)))),
        ('blyt/AppMap_00.bflyt', flyt(*kids(pane(b'pan1', 'N_Cut_00', 0, 0, 1500, 720), pane(b'pan1', 'N_Other_00', 0, 0)))),   # fold13t: the mini-map
        ('anim/AppMap_00_MiniMap.bflan', flan(('N_Cut_00', 0, [0, 510]), ('N_Cut_00', 1, [0, -240]), ('N_Other_00', 0, [0, 510]), ('N_Other_00', 1, [0, -240]))),
    ])
    return sarc([('Layout/Common.sblarc', hud_fill.yaz0_encode(common, b'\0\0\x10\0'))], align=0x2000)


def botw_pack(wide=False):
    common = sarc([
        ('blyt/MainScreen_00.bflyt', flyt(*kids(pane(b'pan1', 'N_All_00', 3, -2, 1280, 720), *kids(
            pane(b'pic1', 'P_Heart_00', -500, 300), pane(b'pic1', 'P_Champ_00', -500, 100), pane(b'pic1', 'P_Mid_00', 200, 40),
            pane(b'pic1', 'P_Hidden_00', 0, -300, vis=0), pane(b'pan1', 'N_Map_00', 450, -250), *kids(pane(b'pic1', 'P_MapIcon_00', 0, 20)))))),
        ('anim/MainScreen_00_In.bflan', flan(('P_Heart_00', 1, [300, 330]), ('P_Mid_00', 1, [40, 60]), *([('P_Heart_00', 0, [-500, -480]), ('P_Mid_00', 0, [200])] if wide else []))),
        ('blyt/Fade_00.bflyt', flyt(*kids(pane(b'pic1', 'P_Black_00', 0, 0, 1280, 720), pane(b'pic1', 'P_CaptureMask_00', 0, 0, 1280, 720),
                                          pane(b'pic1', 'P_Top_00', 0, 300)))),
        ('anim/Fade_00_In.bflan', flan(('P_Black_00', 9, [720, 360]), *([('P_Black_00', 8, [1280, 640])] if wide else []))),
        ('blyt/PaGauge_00.bflyt', flyt(*kids(pane(b'pic1', 'P_Full_00', 0, 0, 1280, 720)))),
    ])
    blarc = bytearray(hud_fill.yaz0_encode(common, b'\0\0\x10\0'))
    return sarc([('Actor/Before.bin', b'before' * 40), ('Layout/Common.sblarc', bytes(blarc)), ('Z/After.bin', b'after' * 33)], align=0x2000), common


def mk8_race(wide=False):
    view = sarc([('', flyt(*kids(pane(b'pan1', 'N_Item_00', 0, 261), *kids(pane(b'pan1', 'N_Back_00', 0, -261)), pane(b'pic1', 'P_Mid_00', 0, 40),
                              pane(b'pic1', 'P_BG_00', 0, 0, 1280, 720), part('L_Fade_00', 'cm_Fade_00', 0, 0, 1280, 720),
                              part('L_Alarm_00', 'rc_L_Alarm_00', 0, -150), part('L_Alarm_01', 'rc_L_Alarm_00', 0, 0),
                              part('L_Other_00', 'rc_L_Other_00', 300, 0),
                              *([pane(b'wnd1', 'W_Bar_00', 0, 318, 880, 44), *kids(pane(b'pan1', 'N_Btn_00', -304, 0)),
                                 pane(b'pic1', 'P_Line_00', 320, 0, 4, 720), pane(b'pan1', 'N_Left_00', -500, 0), *kids(pane(b'pic1', 'P_Back_00', 500, 0))] if wide else [])))),
                 ('', flan(('N_Item_00', 1, [261, 0, 261]), ('P_BG_00', 9, [720]),
                           *([('L_Other_00', 0, [300, 0]), ('P_BG_00', 8, [1280])] if wide else [])))], named=False)
    pause = sarc([('', flyt(*kids(pane(b'pic1', 'P_Top_00', 0, 300), pane(b'pic1', 'P_BG_00', 0, 0, 1280, 720))))], named=False)
    other = sarc([('', flyt(*kids(pane(b'pic1', 'P_Edge_00', 0, 300), pane(b'pic1', 'P_BG_00', 0, 0, 1280, 720))))], named=False)
    alarm = sarc([('', flyt(*kids(pane(b'pic1', 'P_A_00', 0, 0))))], named=False)
    files = [('rc_RaceView_1P_00.szs', view), ('rc_Page_RacePause.szs', pause), ('rc_L_Other_00.szs', other), ('rc_L_Alarm_00.szs', alarm)]
    return sarc([(n, hud_fill.yaz0_encode(d, b'\0\0\0\x80')) for n, d in files], align=0x80), dict(files)


class Botw(unittest.TestCase):
    def test_pack(self):
        pack, common = botw_pack()
        log = []
        new, n = G.botw(pack, 1152, log, 'Pack/Bootup.pack', BR)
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
        b = hud_fill.yaz0_decode(members(G.botw(pack, 1000, [], 'P', BR)[0])['Layout/Common.sblarc'])
        ents = {k: (a, z) for k, a, z in G.sarc_list(b)}
        self.assertEqual(pane_map(b, ents['blyt/MainScreen_00.bflyt'][0])['P_Heart_00']['ty'], 440.0)
        self.assertAlmostEqual(pane_map(b, ents['blyt/Fade_00.bflyt'][0])['P_Black_00']['h'], 1000.0, 3)

    def test_wide(self):   # fold13: 1600 x 720 (20:9): side panes move by 160 with their TX keys, the fade gets w 1600, the frame 1600 x 720, y kept
        pack, common = botw_pack(wide=True)
        log = []
        new, n = G.botw(pack, (1600, 720), log, 'P', BR)
        b = hud_fill.yaz0_decode(members(new)['Layout/Common.sblarc'])
        self.assertEqual(len(b), len(common))
        ents = {k: (a, z) for k, a, z in G.sarc_list(b)}
        ps = pane_map(b, ents['blyt/MainScreen_00.bflyt'][0])
        got = {k: (ps[k]['tx'], ps[k]['ty']) for k in ('N_All_00', 'P_Heart_00', 'P_Champ_00', 'P_Mid_00', 'P_Hidden_00', 'N_Map_00', 'P_MapIcon_00')}
        self.assertEqual(got, {'N_All_00': (3.0, -2.0), 'P_Heart_00': (-660.0, 300.0), 'P_Champ_00': (-660.0, 100.0), 'P_Mid_00': (200.0, 40.0),
                               'P_Hidden_00': (0.0, -300.0), 'N_Map_00': (610.0, -250.0), 'P_MapIcon_00': (0.0, 20.0)}, log)
        self.assertEqual(keys(b, *ents['anim/MainScreen_00_In.bflan']), {('P_Heart_00', 1): [300.0, 330.0], ('P_Mid_00', 1): [40.0, 60.0],
                                                                         ('P_Heart_00', 0): [-660.0, -640.0], ('P_Mid_00', 0): [200.0]})
        ps = pane_map(b, ents['blyt/Fade_00.bflyt'][0])
        self.assertEqual((ps['P_Black_00']['w'], ps['P_Black_00']['h'], ps['P_CaptureMask_00']['w'], ps['P_Top_00']['tx']), (1600.0, 720.0, 1280.0, 0.0))
        self.assertEqual(keys(b, *ents['anim/Fade_00_In.bflan']), {('P_Black_00', 9): [720.0, 360.0], ('P_Black_00', 8): [1600.0, 800.0]})
        for lay in ('MainScreen_00', 'Fade_00'): self.assertEqual(G.lyt_panes(b, ents[f'blyt/{lay}.bflyt'][0])[1], (1600.0, 720.0), lay)
        self.assertEqual(G.lyt_panes(b, ents['blyt/PaGauge_00.bflyt'][0])[1], (1280.0, 720.0), 'parts left')
        self.assertEqual(n, 6)   # 4 panes, 2 frames

    def test_blocks(self):   # fold13: a block cut by the rule: one decision for all its members
        pack = botw_blocks_pack()
        for size, ax, d in ((1152, 'ty', 216.0), ((1600, 720), 'tx', 160.0)):
            log = []
            b = hud_fill.yaz0_decode(members(G.botw(pack, size, log, 'P', BR)[0])['Layout/Common.sblarc'])
            ents = {k: (a, z) for k, a, z in G.sarc_list(b)}
            ps = pane_map(b, ents['blyt/MainScreen_00.bflyt'][0])
            dx, dy = (d, 0.0) if ax == 'tx' else (0.0, d)   # fold13t: the block goes with the mini-map, along x and along y
            self.assertEqual((ps['P_Sensor_00']['ty'], ps['P_Sensor_00']['tx'], ps['P_Clock_00']['ty'], ps['P_Clock_00']['tx'], ps['Pa_W_00']['tx'], ps['Pa_W_00']['ty']),
                             (-240.0 - dy, 390.0 + dx, -280.0 - dy, 340.0 + dx, dx, -dy),
                             f'{size}: the block beside the mini-map goes with it (the part at the centre draws by it)\n' + '\n'.join(log))
            self.assertEqual(keys(b, *ents['anim/MainScreen_00_In.bflan'])[('P_Sensor_00', 1)], [-240.0 - dy, -230.0 - dy])
            k = keys(b, *ents['anim/AppMap_00_MiniMap.bflan'])
            self.assertEqual((k[('N_Cut_00', 0)], k[('N_Cut_00', 1)], k[('N_Other_00', 0)], k[('N_Other_00', 1)]), ([0.0, 510.0 + dx], [0.0, -240.0 - dy], [0.0, 510.0], [0.0, -240.0]),
                             'the mini-map: its key at the edge moves, the full-screen map (key at the centre) stays, another pane of AppMap_00 is left')
            up, near = ps['P_Up_00'], ps['P_Near_00']
            if ax == 'ty':
                self.assertEqual((up['ty'], near['ty'], ps['P_Far_00']['ty']), (150.0 + d, 110.0 + d, 100.0), 'the block moves as one, a pane apart stays')
                self.assertEqual(keys(b, *ents['anim/MainScreen_00_In.bflan'])[('P_Near_00', 1)], [110.0 + d])
            else: self.assertEqual((up['tx'], near['tx'], ps['P_Far_00']['tx']), (-400.0 - d, -440.0 - d, -100.0))
            t = pane_map(b, ents['blyt/Time_00.bflyt'][0])
            self.assertEqual((t['W_Base_00'][ax], t['T_Time_00'][ax]), ((442.0 + d, 478.0 + d) if ax == 'tx' else (-294.0 - d, -294.0 - d)), 'another layout drawn by the block goes with it')
            r = pane_map(b, ents['blyt/Rupee_00.bflyt'][0])['P_Rupee_00']
            self.assertEqual(r[ax], (280.0 if ax == 'ty' else 480.0) + d, 'a corner away from the block moves')
            self.assertIn(f'  MainScreen_00: block along {ax[1]}, move: P_Sensor_00* P_Clock_00* Pa_W_00', log)
            if ax == 'ty': self.assertIn('  MainScreen_00: block along y, move: P_Up_00* P_Near_00', log)
            else: self.assertFalse([l for l in log if 'P_Up_00' in l and 'block' in l], 'both beyond 250 along x: not cut')

    def test_make(self):
        pack, _common = botw_pack()
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); (d / 'romfs/Pack').mkdir(parents=True); (d / 'romfs/Pack/Bootup.pack').write_bytes(pack)
            g = Profile([('hud_fill', ['1152']), ('hud_fill_engine', ['botw']), ('hud_fill_layout', ['Pack/Bootup.pack']), *BOTW_ROWS])
            self.assertEqual(hud_fill.make(str(d / 'romfs'), d / 'out', g), [(1152, 1)])
            self.assertEqual((d / 'out/1152/Pack/Bootup.pack').read_bytes(), G.botw(pack, 1152, [], 'P', BR)[0])
            self.assertEqual(sorted(p.name for p in (d / 'out/1152/Pack').iterdir()), ['Bootup.pack'], 'no .partial left')
            g.rows.append(('hud_fill_force', ['Pack/Bootup.pack', 'N_All_00', 'up']))
            with self.assertRaises(hud_fill.Error): hud_fill.make(str(d / 'romfs'), d / 'out', g)

    # fold13t: what the Fold's overlay (made before the mini-map was found) did not move: the mini-map's keys and the centred part that draws the weather
    # icon beside it (the block beside the mini-map, which that overlay had moved down, goes down again with the map)
    MOVED = {'MainScreen_00': ('Pa_Weather_00',), 'AppMap_00': ('N_Cut_00', 'N_Cut_01'), 'AppMapDungeon_00': ('N_MiniMap_00',)}

    @unittest.skipUnless(BOTW_SRC.is_file() and BOTW_REF.is_file(), 'no BOTW 1.9.0 Bootup.pack and its Fold overlay here')
    def test_reference(self):
        src = BOTW_SRC.read_bytes()
        t = time.time(); log = []; new, _n = G.botw(src, 1152, log, 'Pack/Bootup.pack', BR); dt = time.time() - t
        ref = BOTW_REF.read_bytes()
        a, b = members(new), members(ref)
        self.assertEqual(list(a), list(b))
        for k in a:
            if k != G.BOTW_MEMBER: self.assertEqual(a[k], b[k], k)
        got, want, orig = (bytearray(hud_fill.yaz0_decode(m[G.BOTW_MEMBER])) for m in (a, b, members(src)))
        ents = {k: (x, y) for k, x, y in G.sarc_list(want)}
        changed = []
        for lay, names in self.MOVED.items():   # the reference with those panes and their TY keys as the tool makes them
            ps, pg = pane_map(want, ents[f'blyt/{lay}.bflyt'][0]), pane_map(got, ents[f'blyt/{lay}.bflyt'][0])
            for nm in names:
                if ps[nm]['ty'] != pg[nm]['ty']: struct.pack_into('<f', want, ps[nm]['d'] + 40, pg[nm]['ty']); changed.append(f'{lay} {nm} y {ps[nm]["ty"]:.0f} -> {pg[nm]["ty"]:.0f}')
            for k, (x, y) in ents.items():
                if not (k.startswith(f'anim/{lay}_') and k.endswith('.bflan')): continue
                for nm, tgt, ka, nk in hud_fill.pane_keys(bytes(want[x:y])):
                    if tgt == 1 and nm in names and want[x + ka:x + ka + 12 * nk] != got[x + ka:x + ka + 12 * nk]:
                        want[x + ka:x + ka + 12 * nk] = got[x + ka:x + ka + 12 * nk]; changed.append(f'  {k} {nm} TY ({nk} keys)')
        for lay in ('Message_00', 'MessageSp_00'):   # fold13r: the talk windows moved down
            for k, (x, y) in ents.items():
                if k == f'blyt/{lay}.bflyt' or (k.startswith(f'anim/{lay}_') and k.endswith('.bflan')):
                    if want[x:y] != got[x:y]: want[x:y] = got[x:y]; changed.append(f'{k} (fold13r)')
        x = ents['blyt/MainShortCut_00.bflyt'][0]   # fold13u: hud_capture MainShortCut_00, its capture pictures at the layer's size
        ps, pg = pane_map(want, x), pane_map(got, x)
        for nm in ('P_Capture_00', 'P_Capture_01'):
            self.assertEqual((ps[nm]['w'], ps[nm]['h'], pg[nm]['w'], pg[nm]['h']), (1280.0, 720.0, 1280.0, 1152.0), nm)
            struct.pack_into('<f', want, ps[nm]['d'] + 72, 1152.0); changed.append(f'MainShortCut_00 {nm} h 720 -> 1152 (fold13u)')
        self.assertEqual(bytes(got), bytes(want), '\n'.join(l for l in log if 'block' in l or 'stays' in l))
        print(f'\n  BOTW Bootup.pack at 1152: {dt:.1f} s, the reference but for the mini-map (fold13t):\n    ' + '\n    '.join(changed), file=sys.stderr)


class LayerSize(unittest.TestCase):   # fold13
    def test_layer_size(self):
        self.assertEqual(hud_fill.layer_size('20:9'), (1600, 720))
        self.assertEqual(hud_fill.layer_size(20 / 9), (1600, 720))
        self.assertEqual(hud_fill.layer_size('4:3'), (1280, 960))
        self.assertEqual(hud_fill.layer_size('2176:1812'), (1280, 1066))
        self.assertEqual(hud_fill.layer_size('21:9'), (1680, 720))
        self.assertIsNone(hud_fill.layer_size('16:9'))
        self.assertIsNone(hud_fill.layer_size('2400:1340'))   # 1.791: within 0.02
        self.assertIsNone(hud_fill.layer_size('2400:1360'))
        for bad in ('x', '1:0', '0:1', ''):
            with self.assertRaises(hud_fill.Error): hud_fill.layer_size(bad)
        self.assertEqual([hud_fill.size_name(s) for s in (1152, (1600, 720), (1280, 1066))], ['1152', '1600x720', '1280x1066'])


class Mk8(unittest.TestCase):
    def test_race(self):
        race, files = mk8_race()
        log = []
        new, n = G.mk8(race, 1152, log, 'UI/cmn/race.sarc', MR)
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
        d = hud_fill.yaz0_decode(members(G.mk8(race, 1000, [], 'R', MR)[0])['rc_RaceView_1P_00.szs'])
        ps = pane_map(d, G.sarc_list(d)[0][1])
        self.assertAlmostEqual(ps['N_Item_00']['ty'], 401.0, 3)
        self.assertAlmostEqual(ps['P_BG_00']['h'], 1000.0, 3)

    def test_wide(self):   # fold13: 1600 x 720: side panes along x (a centred window keeps its buttons), full-screen pictures wider, a divider at its fraction
        race, files = mk8_race(wide=True)
        log = []
        new, n = G.mk8(race, (1600, 720), log, 'R', MR)
        new_m = members(new)
        d = hud_fill.yaz0_decode(new_m['rc_RaceView_1P_00.szs']); self.assertEqual(len(d), len(files['rc_RaceView_1P_00.szs']))
        (_a, fa, _fz), (_b, na, nz) = G.sarc_list(d)
        ps = pane_map(d, fa)
        self.assertEqual({k: ps[k]['tx'] for k in ('N_Item_00', 'L_Other_00', 'N_Btn_00', 'P_Line_00', 'N_Left_00', 'P_Back_00', 'L_Alarm_00')},
                         {'N_Item_00': 0.0, 'L_Other_00': 460.0, 'N_Btn_00': -304.0, 'P_Line_00': 400.0, 'N_Left_00': -660.0, 'P_Back_00': 660.0,
                          'L_Alarm_00': 0.0}, log)
        self.assertEqual({k: ps[k]['ty'] for k in ('N_Item_00', 'N_Back_00')}, {'N_Item_00': 261.0, 'N_Back_00': -261.0}, 'y kept')
        self.assertEqual((ps['P_BG_00']['w'], ps['P_BG_00']['h']), (1600.0, 720.0))
        self.assertAlmostEqual(ps['L_Fade_00']['sx'], 1.25, 6)
        k = keys(d, na, nz)
        self.assertEqual((k[('L_Other_00', 0)], k[('P_BG_00', 8)], k[('N_Item_00', 1)]), ([460.0, 0.0], [1600.0], [261.0, 0.0, 261.0]), 'a key at the centre stays there')
        ps = pane_map(hud_fill.yaz0_decode(new_m['rc_Page_RacePause.szs']), G.sarc_list(files['rc_Page_RacePause.szs'])[0][1])
        self.assertEqual((ps['P_Top_00']['tx'], ps['P_BG_00']['w']), (0.0, 1600.0), 'a menu: its background only')
        self.assertEqual(members(race)['rc_L_Other_00.szs'], new_m['rc_L_Other_00.szs'])

    def test_make(self):
        race, _files = mk8_race()
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); (d / 'romfs/UI/cmn').mkdir(parents=True); (d / 'romfs/UI/cmn/race.sarc').write_bytes(race)
            g = Profile([('hud_fill', ['1152']), ('hud_fill_engine', ['mk8']), ('hud_fill_layout', ['UI/cmn/race.sarc']), *MK8_ROWS])
            self.assertEqual(hud_fill.make(str(d / 'romfs'), d / 'out', g), [(1152, 1)])
            self.assertEqual((d / 'out/1152/UI/cmn/race.sarc').read_bytes(), G.mk8(race, 1152, [], 'R', MR)[0])

    def test_parts_name(self):   # fold14: the layout a part shows is read after its property table, not as the last xx_ string of the section
        fl = flyt(*kids(part('L_SwitchBtnT_00', 'rc_L_SwitchBtnText_00', props=('T_BtnText_00',),
                             tail=sec(b'txt1', bytes(4) + b'T_BtnText_00'.ljust(24, b'\0'))),   # the txt1 override after the name (read 'xt_00' before)
                        part('L_Plain_00', 'rc_L_Plain_00'), part('L_Two_00', 'cm_L_Two_00', props=('T_A_00', 'N_B_00'))))
        self.assertEqual(G.mk8_parts(fl), [('L_SwitchBtnT_00', 'rc_L_SwitchBtnText_00'), ('L_Plain_00', 'rc_L_Plain_00'), ('L_Two_00', 'cm_L_Two_00')])
        # a part whose property table runs past its section: no name, not a piece of a property's
        bad = bytearray(flyt(*kids(part('L_Bad_00', 'rc_L_Bad_00'))))
        at = bytes(bad).index(b'L_Bad_00') - 4 + 0x4c; struct.pack_into('<I', bad, at, 50)
        self.assertEqual(G.mk8_parts(bytes(bad)), [('L_Bad_00', '?')])

    def test_live_rows(self):   # fold14: mk8_live: the stub's keys under the layout the game calculates, split-screen moves along x left out
        def flyt_wh(w, h, *tree):
            return head(b'FLYT', [sec(b'lyt1', bytes(4) + struct.pack('<4f', w, h, 0, 0)), pane(b'pan1', 'RootPane', w=w, h=h), *tree])
        timer = sarc([('', flyt(*kids(pane(b'pan1', 'N_All_00', 0, 300), *kids(pane(b'pic1', 'P_A_00', 500, 0)))))], named=False)
        page = sarc([('', flyt(*kids(part('L_Timer_00', 'rc_L_Timer_00', 0, 0, 1280, 720))))], named=False)
        view = sarc([('', flyt_wh(640, 720, *kids(pane(b'pic1', 'P_Edge_00', 250, 300))))], named=False)
        files = [('rc_L_Timer_00.szs', timer), ('rc_Page_X.szs', page), ('rc_RaceView_2P_Ml.szs', view)]
        race = sarc([(n, hud_fill.yaz0_encode(d, b'\0\0\0\x80')) for n, d in files], align=0x80)
        self.assertEqual(G.mk8_live(race, MR, own=()), {('rc_Page_X', 'L_Timer_00/N_All_00'): {'up'}, ('rc_Page_X', 'N_All_00/P_A_00'): {'right'},
                                                         ('rc_RaceView_2P_Ml', 'RootPane/P_Edge_00'): {'up'}})
        self.assertEqual(G.mk8_live(race, MR, own=('rc_L_Timer_00',))[('rc_L_Timer_00', 'RootPane/N_All_00')], {'up'}, 'a part the game also loads by itself')
        # fold15: a part's full-screen picture is stretched under its holder's name, through a part off the frame's centre too (a stretch is the picture's own)
        fade = sarc([('', flyt(*kids(pane(b'pic1', 'P_F_00', 0, 0, 1280, 720), pane(b'pic1', 'P_Icon_00', 500, -300))))], named=False)
        host = sarc([('', flyt(*kids(part('L_Fade_00', 'cm_Fade_X', 0, 0, 1280, 720), part('L_Half_00', 'cm_Fade_X', 300, 0, 1280, 720))))], named=False)
        common = sarc([(n, hud_fill.yaz0_encode(d, b'\0\0\0\x80')) for n, d in (('cm_Fade_X.szs', fade), ('cm_Page_Y.szs', host))], align=0x80)
        got = G.mk8_live(common, MR, own=())
        self.assertEqual(got, {('cm_Page_Y', 'L_Fade_00/P_F_00'): {'stretch_x', 'stretch_y'}, ('cm_Page_Y', 'L_Half_00/P_F_00'): {'stretch_x', 'stretch_y'}})

    def test_merge(self):   # fold14: mk8_merge: one row on a null pane for its children's same plain move; not for one child, a stretch, or the root
        fl = flyt(*kids(pane(b'pan1', 'N_A', 0, -300), *kids(pane(b'pic1', 'P_1', -50, 0), pane(b'pic1', 'P_2', 50, 0)),
                        pane(b'pan1', 'N_B', 0, 300), *kids(pane(b'pic1', 'P_3', 0, 0))))
        down, st = {'down'}, {'stretch_x'}
        self.assertEqual(G.mk8_merge({('L', 'N_A/P_1'): down, ('L', 'N_A/P_2'): down, ('L', 'N_B/P_3'): {'up'}}, {'L': fl}, ()),
                         {('L', 'RootPane/N_A'): down, ('L', 'N_B/P_3'): {'up'}})
        for rows in ({('L', 'N_A/P_1'): down, ('L', 'N_A/P_2'): {'up'}}, {('L', 'N_A/P_1'): st, ('L', 'N_A/P_2'): st},
                     {('L', 'N_A/P_1'): down}, {('L', 'RootPane/N_A'): down, ('L', 'RootPane/N_B'): down}):
            self.assertEqual(G.mk8_merge(rows, {'L': fl}, ()), rows)

    def test_engine_rows(self):
        self.assertEqual(hud_fill.engine(Profile([])), 'smo')
        self.assertEqual(hud_fill.engine(Profile([('hud_fill_engine', ['mk8'])])), 'mk8')
        for rows in ([('hud_fill_engine', ['zelda'])], [('hud_fill_engine', ['mk8']), ('hud_fill_engine', ['botw'])], [('hud_fill_engine', [])]):
            with self.assertRaises(hud_fill.Error): hud_fill.engine(Profile(rows))

    @unittest.skipUnless(MK8_SRC.is_file() and MK8_REF.is_file(), 'no MK8DX 4.0.1 race.sarc and its Fold overlay here')
    def test_reference(self):
        t = time.time(); new, _n = G.mk8(MK8_SRC.read_bytes(), 1152, [], 'UI/cmn/race.sarc', MR); dt = time.time() - t
        with zipfile.ZipFile(MK8_REF) as z: ref = z.read('atmosphere/contents/0100152000022000/romfs/UI/cmn/race.sarc')
        a, b = members(new), members(ref)
        self.assertEqual(list(a), list(b))
        for k in a: self.assertEqual(hud_fill.yaz0_decode(a[k]), hud_fill.yaz0_decode(b[k]), k)
        self.assertEqual(new, ref)
        print(f'\n  MK8 race.sarc at 1152: {dt:.1f} s, identical to the reference', file=sys.stderr)



class Rules(unittest.TestCase):   # fold13u
    def test_profiles_hold_what_the_code_had(self):
        """The two profiles' rows say what the engines had in code before fold13u: same layouts, keys, held names, thresholds and pack member"""
        self.assertEqual(sorted(BR.edge), sorted(G.BOTW_HUD))
        self.assertEqual(BR.keys, G.BOTW_MAP_KEYS)
        self.assertEqual(set(BR.hold), {'MiniMap', 'TvMap'}); self.assertEqual(BR.at, (G.BOTW_THRESH, G.BOTW_XTHRESH)); self.assertEqual(BR.member, G.BOTW_MEMBER)
        self.assertEqual(sorted(e.rstrip('*') for e in MR.edge), sorted(G.MK8_MOVE)); self.assertTrue(all(e.endswith('*') for e in MR.edge))
        self.assertEqual(set(MR.hold), {'MiniMap', 'TvMap'}); self.assertEqual((MR.at[0] / 720, MR.at[1] / 1280), (G.MK8_THR, G.MK8_THR))

    def test_capture(self):
        """A capture picture of a hud_capture layout gets the layer's height (and width) as the other full-screen pictures; elsewhere it stays"""
        common = sarc([('blyt/Menu_00.bflyt', flyt(*kids(pane(b'pic1', 'P_Capture_00', 0, 0, 1280, 720)))),
                       ('anim/Menu_00_In.bflan', flan(('P_Capture_00', 9, [720])))])
        pack = sarc([('Layout/Common.sblarc', hud_fill.yaz0_encode(common, b'\0\0\x10\0'))], align=0x2000)
        for cap, want_h, want_w in ((('Menu_00',), 1152.0, 1600.0), ((), 720.0, 1280.0)):
            r = hud_fill.Rules(capture=cap)
            for size, k, want in ((1152, 'h', want_h), ((1600, 720), 'w', want_w)):
                b = hud_fill.yaz0_decode(members(G.botw(pack, size, [], 'P', r)[0])['Layout/Common.sblarc'])
                a = {n: x for n, x, _y in G.sarc_list(b)}['blyt/Menu_00.bflyt']
                self.assertEqual(pane_map(b, a)['P_Capture_00'][k], want, (cap, size))

    def test_is_edge(self):
        r = hud_fill.Rules(edge=['A_00', 'rc_B*'])
        self.assertTrue(r.is_edge('A_00')); self.assertFalse(r.is_edge('A_001')); self.assertTrue(r.is_edge('rc_B_1P')); self.assertFalse(r.is_edge('rc_C'))
        self.assertTrue(hud_fill.Rules().is_edge('anything'))

    def test_bad_rows(self):
        for rows in ([('hud_keys', ['AppMap_00'])], [('hud_edge_at', ['400', '250'])], [('hud_edge_at', ['x'])], [('hud_edge', [''])],
                     [('hud_edge_at', ['140', '250', '3'])], [('hud_edge_at', ['140', '250']), ('hud_edge_at', ['150', '250'])],
                     [('hud_fill_member', ['a']), ('hud_fill_member', ['b'])]):
            with self.assertRaises(hud_fill.Error): hud_fill.rules(Profile(rows))

    def test_pack_member_found(self):
        """Without a hud_fill_member row the pack's one layout archive is edited; two of them and no row is an error"""
        pack, _c = botw_pack()
        r = hud_fill.Rules(BR.edge, BR.keys, BR.hold, BR.at, None)
        self.assertEqual(G.botw(pack, 1152, [], 'P', r)[0], G.botw(pack, 1152, [], 'P', BR)[0])
        two = sarc([(n, members(pack)[n]) for n in members(pack)] + [('Layout/Other.sblarc', members(pack)['Layout/Common.sblarc'])], align=0x2000)
        with self.assertRaises(hud_fill.Error): G.botw(two, 1152, [], 'P', r)

if __name__ == '__main__':
    unittest.main()
