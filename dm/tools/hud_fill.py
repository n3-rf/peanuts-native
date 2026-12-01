#!/usr/bin/env python3
"""PEANUTS(personal build fold11): HUD fill overlays. A game whose 2D layers are drawn at a taller layer height than 720 (game.tsv aspect_plan layout_height_bl rows,
Game settings > Display > Fill on a screen taller than 16:9) draws its HUD at the right proportions but bunched in the middle of the screen: its nn::ui2d layouts
(BFLYT in a SARC in a Yaz0 .szs) place the edge elements at fixed offsets from the centre of a 1280x720 frame, every pane anchored to the centre of its parent.
This tool moves those elements to the edges of the taller layer: a pane away from the centre (|y| >= 140 in the 720 frame) is moved by (height - 720) / 2 toward
its edge, with the TY keys of the same pane in every animation (BFLAN) of the archive, which would otherwise put it back; a full-screen picture (fades) is made
the layer's height. The panes looked at are RootPane's children but Capture* (texture capture sources), and the children of an All pane at the centre.
PEANUTS(personal build fold13): a layer size (W, H) in place of a height. Fill draws a taller screen's layers 1280 x H and a wider screen's W x 720
(layer_size: s = w/h below 16/9 - 0.02: (1280, even(720 (16/9) / s)); above 16/9 + 0.02: (even(1280 s / (16/9)), 720); else no overlay). On a wider layer the
same walk goes along x: a pane with |x| >= 360 in the 1280 frame moves by (W - 1280) / 2 toward its side with its TX keys, a full-screen picture gets
w x W/1280 with its W keys; a corner pane moves along y on a taller layer and along x on a wider one. hud_fill_force (up|down) is a y rule: along x a forced
pane is looked at as one. A taller size makes the same bytes as before.

Profile rows (dm/games/README.md): hud_fill <height> (one overlay per row), hud_fill_layout <RomFS path>... (the archives, one or more a row),
hud_fill_force <RomFS path> <pane> up|down (a child of RootPane moved whatever its place: an element that belongs with a moved one),
hud_fill_engine smo|botw|mk8|w3ini (PEANUTS(personal build fold12): the rules the files get; no row: smo, the rules above). botw and mk8 are other games' layouts;
w3ini (fold13) The Witcher 3's rendering.ini, its renderer at the layer's size; w3 the same and its HUD anchors (startup.bundle) on a taller layer
(dm/tools/hud_fill_games.py): Zelda: Breath of the Wild's Pack/Bootup.pack (its Layout/Common.sblarc) and Mario Kart 8 Deluxe's UI/cmn/race.sarc, each the
file its hud_fill_layout row names; hud_fill_force is smo's only.
Every field rewritten keeps its size: the SARC offsets stay and nothing is rebuilt; the archive is Yaz0-compressed again and checked against the edited bytes.
The overlay is a folder that mirrors the RomFS paths (<out>/<height>/LayoutData/... for a profile row's height, <out>/<W>x<H>/... for a layer size), made
from the player's own files at Prepare (scripts/pack_android.py hud_overlays: the profile's heights and one size per screen shape of the device, from
PN_HUD_SHAPES or <files>/hud_shapes.txt; pack.tsv hud_fill rows) and passed by the launcher with DM_ROMFS_OVERLAY when Fill's layer is about the overlay's
(GameActivity, HudFill.java).

Usage:
  hud_fill.py <romfs> <out> [--game ID]          every overlay of the profile into <out>/<height>/
  hud_fill.py <romfs> <out> --shape 20:9 [--size 1600x720] ...   the overlays of these screen shapes / layer sizes into <out>/<W>x<H>/
  hud_fill.py <romfs> --show [--game ID] [--shape w:h]           what would move, nothing written
<romfs> is a RomFS folder, a RomFS image or a .nup's <file>.nup:update/<version>/romfs (dm/tools/romfs.py). The game is --game, else DM_GAME. Exit 1 on error."""
import argparse, os, struct, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'games'))
import romfs   # noqa: E402
import nup   # noqa: E402

THRESH = 140.0   # |y| in the 720 frame from which a pane is an edge element
XTHRESH = 360.0   # PEANUTS(personal build fold13): |x| in the 1280 frame from which a pane is a side element (TalkMessage's Name at -348 stays with its box,
                  # PlayGuideSkip's picture at 382 goes with its text at 582)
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
    """The panes of the BFLYT at b[a:]: dicts with kind, name, d (the pane's data offset), tx, ty, w, h, parent (index, -1 for the root), and the byte order"""
    if b[a:a + 4] != b'FLYT': raise Error(f'no FLYT at {a:#x}')
    e = '>' if b[a + 4:a + 6] == b'\xfe\xff' else '<'
    nsec = struct.unpack(e + 'H', b[a + 16:a + 18])[0]; o = a + struct.unpack(e + 'H', b[a + 6:a + 8])[0]
    out = []; stack = [-1]; last = -1
    for _ in range(nsec):
        m = bytes(b[o:o + 4]); sz = struct.unpack(e + 'I', b[o + 4:o + 8])[0]; d = o + 8
        if m in PANES:
            name = bytes(b[d + 4:d + 28]).split(b'\0')[0].decode('latin1')
            tx, ty = struct.unpack(e + '2f', b[d + 36:d + 44]); w, h = struct.unpack(e + '2f', b[d + 68:d + 76])
            out.append(dict(kind=m.decode(), name=name, d=d, tx=tx, ty=ty, w=w, h=h, parent=stack[-1])); last = len(out) - 1
        elif m == b'pas1': stack.append(last)
        elif m == b'pae1': stack.pop()
        o += sz
    return out, e


def pane_keys(b):
    """(pane, target, key offset in b, key count) of every hermite FLPA (pane SRT) curve of a BFLAN: target 0 is TX, 1 TY, 8 W, 9 H"""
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


ENGINES = ('smo', 'botw', 'mk8', 'w3ini', 'w3')


class Rules:
    """PEANUTS(personal build fold13u): what a profile says of its HUD, for the botw and mk8 engines (two ways nn::ui2d layouts are laid out, not two games):
    edge: the layouts whose edge panes move (hud_edge rows: names, a trailing * a prefix; None without a row: every layout); keys: {layout: panes} whose
    animation keys at an edge move with the edge (hud_keys rows: an element the game's animation slides into a corner, the mini-map); hold: name parts of
    panes the game's code places, which a block of panes beside them stays with (hud_hold rows); at: (y, x) from which a pane is at an edge, in the 1280x720
    frame (hud_edge_at row; None: the engine's own); member: the layout archive inside a pack (hud_fill_member row; None: the pack's one layout archive);
    capture: the layouts whose full-screen capture pictures (a frozen picture of the game behind a menu) are made the layer's size as the other full-screen
    pictures (hud_capture rows; botw engine; none without a row: a capture stays 1280x720)"""
    def __init__(self, edge=None, keys=None, hold=(), at=None, member=None, capture=()):
        self.edge, self.keys, self.hold, self.at, self.member, self.capture = edge, dict(keys or {}), tuple(hold), at, member, tuple(capture)

    def is_capture(self, layout):
        return any(layout.startswith(e[:-1]) if e.endswith('*') else layout == e for e in self.capture)

    def is_edge(self, layout):
        if self.edge is None: return True
        return any(layout.startswith(e[:-1]) if e.endswith('*') else layout == e for e in self.edge)

    def held(self, name): return any(h in name for h in self.hold)


def rules(g):
    """PEANUTS(personal build fold13u): the profile's Rules (hud_edge, hud_keys, hud_hold, hud_edge_at, hud_fill_member, hud_capture rows)"""
    edge = None
    for v in g.values('hud_edge'):
        v = ' '.join(v).split()
        if not v: raise Error(f'{g.id}: an empty hud_edge row: name the layouts (no row: every layout)')
        edge = (edge or []) + v
    keys = {}
    for v in g.values('hud_keys'):
        v = ' '.join(v).split()
        if len(v) < 2: raise Error(f'{g.id}: hud_keys row {v}: <layout> <pane>...')
        keys[v[0]] = keys.get(v[0], ()) + tuple(v[1:])
    hold = tuple(n for v in g.values('hud_hold') for n in ' '.join(v).split())
    at = None
    if len(g.values('hud_edge_at')) > 1: raise Error(f'{g.id}: several hud_edge_at rows: one row')
    for v in g.values('hud_edge_at'):
        v = ' '.join(v).split()
        if len(v) != 2: raise Error(f'{g.id}: hud_edge_at row {v}: <y> <x> in the 1280x720 frame')
        try: at = (float(v[0]), float(v[1]))
        except (IndexError, ValueError): raise Error(f'{g.id}: hud_edge_at row {v}: <y> <x> in the 1280x720 frame') from None
        if not (0 < at[0] < 360 and 0 < at[1] < 640): raise Error(f'{g.id}: hud_edge_at {v}: 0 < y < 360, 0 < x < 640')
    ms = [' '.join(v).strip() for v in g.values('hud_fill_member')]
    if len(ms) > 1: raise Error(f'{g.id}: hud_fill_member rows {ms}: one row')
    if any(not ' '.join(v).split() for v in g.values('hud_capture') + g.values('hud_hold')): raise Error(f'{g.id}: an empty hud_capture or hud_hold row')
    capture = tuple(n for v in g.values('hud_capture') for n in ' '.join(v).split())
    return Rules(edge, keys, hold, at, ms[0] if ms else None, capture)


def engine(g):
    """PEANUTS(personal build fold12): the profile's hud_fill_engine, smo without the row"""
    vs = list(g.values('hud_fill_engine'))
    if not vs: return 'smo'
    if len(vs) > 1 or len(vs[0]) != 1 or vs[0][0] not in ENGINES: raise Error(f'{g.id}: hud_fill_engine rows {vs}: one row, ' + '|'.join(ENGINES))
    return vs[0][0]


def even(v): return int(round(v / 2.0)) * 2


def layer_size(shape):
    """PEANUTS(personal build fold13): the 2D layer (W, H) Fill draws on a screen of this shape ("w:h" or w/h): (1280, H) on a taller screen, (W, 720) on a
    wider one, None within 0.02 of 16:9 (no overlay)"""
    try:
        if isinstance(shape, str):
            w, h = shape.strip().split(':'); s = float(w) / float(h)
        else: s = float(shape)
    except (ValueError, ZeroDivisionError): raise Error(f'screen shape {shape!r}: not w:h') from None
    r = 16 / 9
    if not 0.2 < s < 10: raise Error(f'screen shape {shape!r}: out of range')
    if s < r - 0.02: return (1280, even(720 * r / s))
    if s > r + 0.02: return (even(1280 * s / r), 720)
    return None


def size_of(size):
    """(W, H) of an overlay size: a height (the profile's hud_fill rows: 1280 x height) or (W, H)"""
    if isinstance(size, int): return (1280, size)
    w, h = size
    return (int(w), int(h))


def size_name(size):
    """The overlay's folder and pack.tsv name: <height> for a profile row's height, <W>x<H> for a layer size"""
    return str(size) if isinstance(size, int) else '%dx%d' % size_of(size)


# The two directions: (axis, translation offset, size offset, translation target, size target, translation key, size key, translation label, size label)
AXES = {'y': ('y', 40, 72, 1, 9, 'ty', 'h', 'TY', 'H'), 'x': ('x', 36, 68, 0, 8, 'tx', 'w', 'TX', 'W')}


def plan(ps, force, wide=False):
    """{pane index: +1 (up / right) or -1 (down / left)} and [full-screen picture indices] of one layout; wide: the sides of a wider layer (else the top and bottom)"""
    kids = {}
    for i, p in enumerate(ps): kids.setdefault(p['parent'], []).append(i)
    root = kids[-1][0]; move = {}; full = []
    cands = []
    if wide:   # PEANUTS(personal build fold13): the same walk along x; hud_fill_force (up|down) is a y rule: a forced pane is looked at as one
        for i in kids.get(root, []):
            p = ps[i]
            if p['name'].startswith('Capture'): continue
            if p['name'] == 'All' and abs(p['tx']) < XTHRESH and p['name'] not in force: cands += [(k, p['tx'], p['ty']) for k in kids.get(i, [])]
            else: cands.append((i, 0.0, 0.0))
        for i, bx, by in cands:
            p = ps[i]; x, y = bx + p['tx'], by + p['ty']
            if p['w'] >= 1280 and p['h'] >= 700 and abs(x) < 1 and abs(y) < 1 and p['kind'] in ('pic1', 'wnd1') and not p['name'].startswith('PicCaptureUse'): full.append(i)
            elif abs(x) >= XTHRESH: move[i] = 1 if x > 0 else -1
        return move, full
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


def rewrite(raw, size, force, log, what):
    """The archive (a Yaz0 .szs) with its edge panes moved for the layer size (a height, or (W, H)): (new bytes, number of panes changed)"""
    W, H = size_of(size)
    b = bytearray(yaz0_decode(raw)); ents = list(sarc_entries(b)); changed = 0
    for fn, a, _z in ents:
        if not fn.endswith('.bflyt'): continue
        ps, e = panes(b, a)
        for ax, base in (('y', 720), ('x', 1280)):
            if (H if ax == 'y' else W) == base: continue
            _a, t_off, s_off, t_tgt, s_tgt, t_key, s_key, t_lab, s_lab = AXES[ax]
            length = H if ax == 'y' else W
            dd = (length - base) / 2.0; q = length / float(base)
            move, full = plan(ps, force, ax == 'x')
            t_of, s_of = {}, {}
            for i, s in move.items():
                p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + t_off, p[t_key] + s * dd); t_of[p['name']] = s * dd
                log.append(f'  {what}: {p["kind"]} {p["name"]} {ax} {p[t_key]:.0f} -> {p[t_key] + s * dd:.0f}')
            for i in full:
                p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + s_off, p[s_key] * q); s_of[p['name']] = q
                log.append(f'  {what}: {p["kind"]} {p["name"]} {s_key} {p[s_key]:.0f} -> {p[s_key] * q:.0f}')
            changed += len(move) + len(full)
            for fn2, a2, z2 in ents:
                if not fn2.endswith('.bflan'): continue
                for name, tgt, ka, nk in list(pane_keys(bytes(b[a2:z2]))):
                    if tgt == t_tgt and name in t_of: f = lambda v, d=t_of[name]: v + d
                    elif tgt == s_tgt and name in s_of: f = lambda v, k=s_of[name]: v * k
                    else: continue
                    for k in range(nk):
                        at = a2 + ka + 12 * k + 4; v = struct.unpack(e + 'f', b[at:at + 4])[0]
                        struct.pack_into(e + 'f', b, at, f(v))
                    log.append(f'    {fn2.rsplit("/", 1)[-1]}: {name} {t_lab if tgt == t_tgt else s_lab} ({nk} keys)')
    new = yaz0_encode(bytes(b), raw[8:12])
    if yaz0_decode(new) != bytes(b): raise Error(f'{what}: the Yaz0 frame does not read back')
    return new, changed


def write_atomic(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.partial'); tmp.write_bytes(data); os.replace(tmp, path)


def make(root, out, g, show=False, sizes=None):
    """Every overlay into <out>/<name>/<RomFS path> → [(size, files)]: sizes are heights (<name> is the height) and (W, H) layer sizes (<name> W x H), the
    profile's hud_fill heights when None. A size made twice is edited once. Error when a layout is missing or not a layout archive"""
    ls, fo, en = layouts(g), forces(g), engine(g)
    hs = heights(g) if sizes is None else list(sizes)
    if not hs or not ls: raise Error(f'{g.id}: no layer size (hud_fill rows) or no hud_fill_layout row')
    if en == 'smo': edit = rewrite
    else:   # PEANUTS(personal build fold12): another game's rules (hud_fill_games.py)
        if fo: raise Error(f'{g.id}: hud_fill_force is for hud_fill_engine smo only')
        import hud_fill_games
        ru = rules(g)
        def edit(raw, h, _force, log, what, f=hud_fill_games.ENGINES[en]): return f(raw, h, log, what, ru)
    raws = {}
    for p in ls:
        src = os.path.join(root, p)
        if not romfs.exists(src): raise Error(f'{src}: missing (the profile\'s hud_fill_layout names it)')
        with romfs.open(src, 'rb') as f: raws[p] = f.read()
    for h in hs:
        w_, h_ = size_of(h)
        if w_ < 1280 or h_ < 720 or (w_, h_) == (1280, 720) or max(w_, h_) > 4096 or w_ % 2 or h_ % 2:
            raise Error(f'{g.id}: layer size {w_}x{h_}: even, wider than 1280 or taller than 720, at most 4096')
    made = []; done = {}
    for h in hs:
        log = []; n = 0; t = time.time(); wh = size_of(h)
        for p in ls:
            if (wh, p) in done: new, c = done[wh, p]
            else:
                try: new, c = edit(raws[p], h, fo.get(p, {}), log, p)
                except Error: raise
                except Exception as e: raise Error(f'{p}: {type(e).__name__}: {e}') from None
                done[wh, p] = new, c
            if not show and new is not raws[p]: write_atomic(Path(out) / size_name(h) / p, new)   # fold13: a file an engine leaves as it is is not copied
            n += c
        print(f'  {size_name(h)} (layer {wh[0]}x{wh[1]}): {len(ls)} layouts, {n} panes, {time.time() - t:.1f} s' + ''.join('\n' + l for l in log), flush=True)
        made.append((h, len(ls)))
    return made


def main():
    ap = argparse.ArgumentParser(description='HUD fill overlays: the HUD layouts\' edge elements moved to the edges of a taller 2D layer')
    ap.add_argument('romfs', help='the RomFS: a folder, a RomFS image, or <file>.nup:update/<version>/romfs')
    ap.add_argument('out', nargs='?', help='the folder the overlays go into (one folder per height)')
    ap.add_argument('--game', help='the profile (default: DM_GAME)')
    ap.add_argument('--show', action='store_true', help='print what moves and write nothing')
    ap.add_argument('--shape', action='append', default=[], help='a screen shape w:h: the overlay of its layer size, in <out>/<W>x<H>/ (repeatable; in place of the profile\'s heights)')
    ap.add_argument('--size', action='append', default=[], help='a layer size WxH (repeatable; in place of the profile\'s heights)')
    a = ap.parse_args()
    import game
    try:
        try: g = game.load(a.game)
        except SystemExit as e: raise Error(str(e)) from None
        if not a.show and not a.out: raise Error('no output folder (or --show)')
        sizes = None
        if a.shape or a.size:
            sizes = [s for s in map(layer_size, a.shape) if s]
            for v in a.size:
                try: w, h = (int(x) for x in v.lower().split('x'))
                except ValueError: raise Error(f'--size {v}: not WxH') from None
                sizes.append((w, h))
            if not sizes: raise Error('every --shape is 16:9: no overlay')
        made = make(a.romfs, a.out, g, a.show, sizes)
        print(f'done: {len(made)} overlays' + ('' if a.show else f' in {a.out}'))
    except (Error, OSError, nup.Error) as e: sys.exit(f'[RED] {e}')


if __name__ == '__main__':
    sys.modules.setdefault('hud_fill', sys.modules[__name__])   # hud_fill_games imports this module: one Error class
    main()
