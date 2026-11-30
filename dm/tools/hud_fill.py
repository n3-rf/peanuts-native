#!/usr/bin/env python3
"""PEANUTS(personal build fold11): HUD fill overlays. A game whose 2D layers are drawn at a taller layer height than 720 (game.tsv aspect_plan layout_height_bl rows,
Game settings > Display > Fill on a screen taller than 16:9) draws its HUD at the right proportions but bunched in the middle of the screen: its nn::ui2d layouts
(BFLYT in a SARC in a Yaz0 .szs) place the edge elements at fixed offsets from the centre of a 1280x720 frame, every pane anchored to the centre of its parent.
This tool moves those elements to the edges of the taller layer: a pane away from the centre (|y| >= 140 in the 720 frame) is moved by (height - 720) / 2 toward
its edge, with the TY keys of the same pane in every animation (BFLAN) of the archive, which would otherwise put it back; a full-screen picture (fades) is made
the layer's height. The panes looked at are RootPane's children but Capture* (texture capture sources), and the children of an All pane at the centre.

Profile rows (dm/games/README.md): hud_fill <height> (one overlay per row), hud_fill_layout <RomFS path>... (the archives, one or more a row),
hud_fill_force <RomFS path> <pane> up|down (a child of RootPane moved whatever its place: an element that belongs with a moved one),
hud_fill_engine smo|botw|mk8 (PEANUTS(personal build fold12): the rules the files get; no row: smo, the rules above). botw and mk8 are other games' layouts
(dm/tools/hud_fill_games.py): Zelda: Breath of the Wild's Pack/Bootup.pack (its Layout/Common.sblarc) and Mario Kart 8 Deluxe's UI/cmn/race.sarc, each the
file its hud_fill_layout row names; hud_fill_force is smo's only.
Every field rewritten keeps its size: the SARC offsets stay and nothing is rebuilt; the archive is Yaz0-compressed again and checked against the edited bytes.
The overlay is a folder that mirrors the RomFS paths (<out>/<height>/LayoutData/...), made from the player's own files at Prepare (scripts/pack_android.py,
pack.tsv hud_fill rows) and passed by the launcher with DM_ROMFS_OVERLAY when Fill's layer height is about the overlay's (GameActivity, HudFill.java).

Usage:
  hud_fill.py <romfs> <out> [--game ID]          every overlay of the profile into <out>/<height>/
  hud_fill.py <romfs> --show [--game ID]         what would move, nothing written
<romfs> is a RomFS folder, a RomFS image or a .nup's <file>.nup:update/<version>/romfs (dm/tools/romfs.py). The game is --game, else DM_GAME. Exit 1 on error."""
import argparse, os, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'games'))
import romfs   # noqa: E402
import nup   # noqa: E402

THRESH = 140.0   # |y| in the 720 frame from which a pane is an edge element
PANES = (b'pan1', b'pic1', b'txt1', b'wnd1', b'bnd1', b'prt1', b'scr1', b'ali1', b'cpt1')


class Error(Exception): pass


# ---- Yaz0 ----

def yaz0_decode(b):
    if b[:4] != b'Yaz0': raise Error('not a Yaz0 file')
    size = struct.unpack('>I', b[4:8])[0]; out = bytearray(); i = 16
    while len(out) < size:
        code = b[i]; i += 1
        for bit in range(8):
            if len(out) >= size: break
            if code & (0x80 >> bit): out.append(b[i]); i += 1
            else:
                b1, b2 = b[i], b[i + 1]; i += 2
                dist = ((b1 & 0xF) << 8 | b2) + 1; n = b1 >> 4
                if n == 0: n = b[i] + 0x12; i += 1
                else: n += 2
                for _ in range(n): out.append(out[-dist])
    return bytes(out)


def yaz0_encode(src, align=b'\0\0\0\0'):
    """Greedy with hash chains (window 4096, matches 3..273)"""
    n = len(src); out = bytearray(b'Yaz0' + struct.pack('>I', n) + align + b'\0\0\0\0')
    head = {}; prev = [0] * n; i = 0
    def insert(p):
        if p + 3 <= n:
            k = src[p:p + 3]; prev[p] = head.get(k, -1); head[k] = p
    while i < n:
        flag_pos = len(out); out.append(0); flag = 0
        for bit in range(8):
            if i >= n: break
            best_len = best_pos = 0
            if i + 3 <= n:
                c = head.get(src[i:i + 3], -1); tries = 0
                while c >= 0 and i - c <= 4096 and tries < 64:
                    l, m = 3, min(273, n - i)
                    while l < m and src[c + l] == src[i + l]: l += 1
                    if l > best_len: best_len, best_pos = l, c
                    if l == m: break
                    c = prev[c]; tries += 1
            if best_len >= 3:
                dist = i - best_pos - 1
                out += bytes([dist >> 8, dist & 0xff, best_len - 0x12]) if best_len >= 0x12 else bytes([((best_len - 2) << 4) | (dist >> 8), dist & 0xff])
                for p in range(i, i + best_len): insert(p)
                i += best_len
            else:
                flag |= 0x80 >> bit; out.append(src[i]); insert(i); i += 1
        out[flag_pos] = flag
    return bytes(out)


# ---- SARC, BFLYT, BFLAN (read where they are) ----

def sarc_entries(b, base=0):
    """(name, start, end) of every file of the SARC at b[base:], nested SARCs walked (name 'outer/inner')"""
    if b[base:base + 4] != b'SARC': raise Error(f'no SARC at {base:#x}')
    e = '<' if b[base + 6:base + 8] == b'\xff\xfe' else '>'
    hl = struct.unpack(e + 'H', b[base + 4:base + 6])[0]; doff = struct.unpack(e + 'I', b[base + 12:base + 16])[0]
    o = base + hl; cnt = struct.unpack(e + 'H', b[o + 6:o + 8])[0]
    names = o + 12 + 16 * cnt + 8
    for i in range(cnt):
        _h, attr, s, en = struct.unpack(e + 'IIII', b[o + 12 + 16 * i:o + 28 + 16 * i])
        no = names + (attr & 0xffff) * 4; name = bytes(b[no:b.index(b'\0', no)]).decode()
        a, z = base + doff + s, base + doff + en
        if b[a:a + 4] == b'SARC': yield from ((name + '/' + n, x, y) for n, x, y in sarc_entries(b, a))
        else: yield name, a, z


def panes(b, a):
    """The panes of the BFLYT at b[a:]: dicts with kind, name, d (the pane's data offset), ty, w, h, parent (index, -1 for the root), and the byte order"""
    if b[a:a + 4] != b'FLYT': raise Error(f'no FLYT at {a:#x}')
    e = '>' if b[a + 4:a + 6] == b'\xfe\xff' else '<'
    nsec = struct.unpack(e + 'H', b[a + 16:a + 18])[0]; o = a + struct.unpack(e + 'H', b[a + 6:a + 8])[0]
    out = []; stack = [-1]; last = -1
    for _ in range(nsec):
        m = bytes(b[o:o + 4]); sz = struct.unpack(e + 'I', b[o + 4:o + 8])[0]; d = o + 8
        if m in PANES:
            name = bytes(b[d + 4:d + 28]).split(b'\0')[0].decode('latin1')
            ty = struct.unpack(e + 'f', b[d + 40:d + 44])[0]; w, h = struct.unpack(e + '2f', b[d + 68:d + 76])
            out.append(dict(kind=m.decode(), name=name, d=d, ty=ty, w=w, h=h, parent=stack[-1])); last = len(out) - 1
        elif m == b'pas1': stack.append(last)
        elif m == b'pae1': stack.pop()
        o += sz
    return out, e


def pane_keys(b):
    """(pane, target, key offset in b, key count) of every hermite FLPA (pane SRT) curve of a BFLAN: target 1 is TY, 9 is H"""
    e = '>' if b[4:6] == b'\xfe\xff' else '<'
    nsec = struct.unpack(e + 'H', b[16:18])[0]; o = struct.unpack(e + 'H', b[6:8])[0]
    for _ in range(nsec):
        magic = b[o:o + 4]; sz = struct.unpack(e + 'I', b[o + 4:o + 8])[0]
        if magic == b'pai1':
            nent, eoff = struct.unpack(e + 'HI', b[o + 14:o + 20])
            for i in range(nent):
                eo = o + struct.unpack(e + 'I', b[o + eoff + 4 * i:o + eoff + 4 * i + 4])[0]
                name = b[eo:eo + 28].split(b'\0')[0].decode('latin1')
                for t in range(b[eo + 28]):
                    to = eo + struct.unpack(e + 'I', b[eo + 32 + 4 * t:eo + 36 + 4 * t])[0]
                    if b[to:to + 4] != b'FLPA': continue
                    for g in range(b[to + 4]):
                        go = to + struct.unpack(e + 'I', b[to + 8 + 4 * g:to + 12 + 4 * g])[0]
                        _idx, tgt, dt, _x, nk, _y, ko = struct.unpack(e + 'BBBBHHI', b[go:go + 12])
                        if dt == 2: yield name, tgt, go + ko, nk
        o += sz


# ---- The rows and the overlay ----

def heights(g):
    hs = []
    for v in g.values('hud_fill'):
        try: h = int(v[0])
        except (IndexError, ValueError): raise Error(f'{g.id}: hud_fill row {v}: not a height') from None
        if not 720 < h <= 4096 or h % 2: raise Error(f'{g.id}: hud_fill {h}: an even height above 720')
        hs.append(h)
    return hs


def layouts(g):
    return [p for v in g.values('hud_fill_layout') for p in ' '.join(v).split()]


def forces(g):
    f = {}
    for v in g.values('hud_fill_force'):
        if len(v) < 3 or v[2] not in ('up', 'down'): raise Error(f'{g.id}: hud_fill_force row {v}: <RomFS path> <pane> up|down')
        f.setdefault(v[0], {})[v[1]] = 1 if v[2] == 'up' else -1
    return f


ENGINES = ('smo', 'botw', 'mk8')


def engine(g):
    """PEANUTS(personal build fold12): the profile's hud_fill_engine, smo without the row"""
    vs = list(g.values('hud_fill_engine'))
    if not vs: return 'smo'
    if len(vs) > 1 or len(vs[0]) != 1 or vs[0][0] not in ENGINES: raise Error(f'{g.id}: hud_fill_engine rows {vs}: one row, ' + '|'.join(ENGINES))
    return vs[0][0]


def plan(ps, force):
    """{pane index: +1 (up) or -1 (down)} and [full-screen picture indices] of one layout"""
    kids = {}
    for i, p in enumerate(ps): kids.setdefault(p['parent'], []).append(i)
    root = kids[-1][0]; move = {}; full = []
    cands = []
    for i in kids.get(root, []):
        p = ps[i]
        if p['name'].startswith('Capture'): continue
        if p['name'] in force: move[i] = force[p['name']]; continue
        if p['name'] == 'All' and abs(p['ty']) < THRESH: cands += [(k, p['ty']) for k in kids.get(i, [])]
        else: cands.append((i, 0.0))
    for i, base in cands:
        p = ps[i]; y = base + p['ty']
        if p['w'] >= 1280 and p['h'] >= 700 and abs(y) < 1 and p['kind'] in ('pic1', 'wnd1') and not p['name'].startswith('PicCaptureUse'): full.append(i)
        elif abs(y) >= THRESH: move[i] = 1 if y > 0 else -1
    return move, full


def rewrite(raw, height, force, log, what):
    """The archive (a Yaz0 .szs) with its edge panes moved for the layer height: (new bytes, number of panes changed)"""
    dy = (height - 720) / 2.0; q = height / 720.0
    b = bytearray(yaz0_decode(raw)); ents = list(sarc_entries(b)); changed = 0
    for fn, a, _z in ents:
        if not fn.endswith('.bflyt'): continue
        ps, e = panes(b, a)
        move, full = plan(ps, force)
        ty_of, h_of = {}, {}
        for i, s in move.items():
            p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + 40, p['ty'] + s * dy); ty_of[p['name']] = s * dy
            log.append(f'  {what}: {p["kind"]} {p["name"]} y {p["ty"]:.0f} -> {p["ty"] + s * dy:.0f}')
        for i in full:
            p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + 72, p['h'] * q); h_of[p['name']] = q
            log.append(f'  {what}: {p["kind"]} {p["name"]} h {p["h"]:.0f} -> {p["h"] * q:.0f}')
        changed += len(move) + len(full)
        for fn2, a2, z2 in ents:
            if not fn2.endswith('.bflan'): continue
            for name, tgt, ka, nk in list(pane_keys(bytes(b[a2:z2]))):
                if tgt == 1 and name in ty_of: f = lambda v, d=ty_of[name]: v + d
                elif tgt == 9 and name in h_of: f = lambda v, k=h_of[name]: v * k
                else: continue
                for k in range(nk):
                    at = a2 + ka + 12 * k + 4; v = struct.unpack(e + 'f', b[at:at + 4])[0]
                    struct.pack_into(e + 'f', b, at, f(v))
                log.append(f'    {fn2.rsplit("/", 1)[-1]}: {name} {"TY" if tgt == 1 else "H"} ({nk} keys)')
    new = yaz0_encode(bytes(b), raw[8:12])
    if yaz0_decode(new) != bytes(b): raise Error(f'{what}: the Yaz0 frame does not read back')
    return new, changed


def write_atomic(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.partial'); tmp.write_bytes(data); os.replace(tmp, path)


def make(root, out, g, show=False):
    """Every hud_fill overlay of the profile into <out>/<height>/<RomFS path> → [(height, files)]. Error when a layout is missing or not a layout archive"""
    hs, ls, fo, en = heights(g), layouts(g), forces(g), engine(g)
    if not hs or not ls: raise Error(f'{g.id}: the profile has no hud_fill or no hud_fill_layout row')
    if en == 'smo': edit = rewrite
    else:   # PEANUTS(personal build fold12): another game's rules (hud_fill_games.py)
        if fo: raise Error(f'{g.id}: hud_fill_force is for hud_fill_engine smo only')
        import hud_fill_games
        def edit(raw, h, _force, log, what, f=hud_fill_games.ENGINES[en]): return f(raw, h, log, what)
    raws = {}
    for p in ls:
        src = os.path.join(root, p)
        if not romfs.exists(src): raise Error(f'{src}: missing (the profile\'s hud_fill_layout names it)')
        raws[p] = romfs.open(src, 'rb').read()
    made = []
    for h in hs:
        log = []; n = 0
        for p in ls:
            try: new, c = edit(raws[p], h, fo.get(p, {}), log, p)
            except Error: raise
            except Exception as e: raise Error(f'{p}: {type(e).__name__}: {e}') from None
            if not show: write_atomic(Path(out) / str(h) / p, new)
            n += c
        print(f'  {h}: {len(ls)} layouts, {n} panes' + ''.join('\n' + l for l in log), flush=True)
        made.append((h, len(ls)))
    return made


def main():
    ap = argparse.ArgumentParser(description='HUD fill overlays: the HUD layouts\' edge elements moved to the edges of a taller 2D layer')
    ap.add_argument('romfs', help='the RomFS: a folder, a RomFS image, or <file>.nup:update/<version>/romfs')
    ap.add_argument('out', nargs='?', help='the folder the overlays go into (one folder per height)')
    ap.add_argument('--game', help='the profile (default: DM_GAME)')
    ap.add_argument('--show', action='store_true', help='print what moves and write nothing')
    a = ap.parse_args()
    import game
    try:
        try: g = game.load(a.game)
        except SystemExit as e: raise Error(str(e)) from None
        if not a.show and not a.out: raise Error('no output folder (or --show)')
        made = make(a.romfs, a.out, g, a.show)
        print(f'done: {len(made)} overlays' + ('' if a.show else f' in {a.out}'))
    except (Error, OSError, nup.Error) as e: sys.exit(f'[RED] {e}')


if __name__ == '__main__':
    sys.modules.setdefault('hud_fill', sys.modules[__name__])   # hud_fill_games imports this module: one Error class
    main()
