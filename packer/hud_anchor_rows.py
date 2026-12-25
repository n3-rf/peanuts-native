#!/usr/bin/env python3
"""PEANUTS(personal build fold14): a game's hud_pane rows (engine/host/hud_anchor.h), the HUD placed live with no overlay and no Prepare.

The profile's hud_fill rules (hud_fill_engine, hud_fill_layout, hud_edge...) stay the one place a game's HUD rules are written. This tool runs the
game's engine (packer/hud_fill.py, hud_fill_games.py) on the player's own files twice, once on a taller layer (1280 x 1152) and once on a wider one
(2240 x 720), compares every pane and animation key with the files as shipped, and prints what each changed pane does as one hud_pane row:

  hud_pane  <build>  <layout>  <parent>/<pane>  <actions>

<layout> is the layout's own name (its lyt1 section's, which the game's nn::ui2d::Layout keeps), <pane> <parent>/<name> (the parent's name, empty for
the root: Parts sub-layouts repeat pane names under the host layout's name), <actions> a comma list of
  up, down, right, left     the pane moves by the layer's extra half height (half width) toward that edge, its subtree with it
  auto_y, auto_x            the pane moves toward the edge it stands at, but only while it stands there (an element an animation slides into a
                            corner): |y| (|x|) of its place on the layer at least the row hud_anchor's thresholds
  stretch_y, stretch_x      a full-screen picture: the pane's matrix scaled by the layer's height / 720 (width / 1280), only while the pane's own size
                            is at least 360 tall (640 wide) on the 1280x720 layer (a picture an animation shrinks into a mini-map keeps its shape)
Nothing is written. Run it once per game version (the rows depend on the game's files, not on the screen) and paste the rows into the profile.

  hud_anchor_rows.py <romfs> --build <main build> [--game ID] [--only <RomFS path>]
"""
import argparse, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'games'))
sys.modules.setdefault('hud_fill', __import__('hud_fill'))
import hud_fill   # noqa: E402
from hud_fill import Error, yaz0_decode, pane_keys   # noqa: E402
import romfs   # noqa: E402

TALL, WIDE = (1280, 1152), (2240, 720)


def explode(b, path, out):
    """Every BFLYT and BFLAN inside b (Yaz0 and SARC unwrapped, nested): out[path] = bytes; a member without a name is its hash"""
    if b[:4] == b'Yaz0':
        try: b = yaz0_decode(b)
        except Exception: return
    if b[:4] == b'SARC':
        import hud_fill_games
        for nm, a, z in hud_fill_games.sarc_list(b):
            explode(bytes(b[a:z]), path + '/' + nm, out)
    elif b[:4] in (b'FLYT', b'FLAN'):
        out[path] = bytes(b)


def lyt1_name(b):
    """The layout's lyt1 name (nn::ui2d Layout::Build keeps a pointer to it, lyt1 + 0x1c), '' without one"""
    e = '>' if b[4:6] == b'\xfe\xff' else '<'
    nsec = struct.unpack_from(e + 'H', b, 16)[0]; o = struct.unpack_from(e + 'H', b, 6)[0]
    for _ in range(nsec):
        if b[o:o + 4] == b'lyt1':
            sz = struct.unpack_from(e + 'I', b, o + 4)[0]
            if sz <= 0x1c: return ''
            return bytes(b[o + 0x1c:o + sz]).split(b'\0')[0].decode('latin1')
        o += struct.unpack_from(e + 'I', b, o + 4)[0]
    return ''


def keys(b):
    """{(pane, target): [values]} of a BFLAN's hermite pane SRT curves"""
    e = '>' if b[4:6] == b'\xfe\xff' else '<'
    return {(n, t): [struct.unpack_from(e + 'f', b, ka + 12 * k + 4)[0] for k in range(nk)] for n, t, ka, nk in pane_keys(b)}


def actions(orig, tall, wide, log=None):
    """{(layout, pane): set(actions)} from the files as shipped and the two edited sets (path -> bytes)"""
    acts = {}
    def add(lay, pane, a): acts.setdefault((lay, pane), set()).add(a)
    for path, b in orig.items():
        if b[:4] != b'FLYT': continue
        name = lyt1_name(b) or path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        if not lyt1_name(b) and log is not None: log.append(f'[warn] {path}: no lyt1 name: the row uses the file name, which the game does not see')
        ps0, _e = hud_fill.panes(b, 0)
        par = {p['name']: (ps0[p['parent']]['name'] if p['parent'] >= 0 else '') + '/' + p['name'] for p in ps0}   # the stub's key: parent/pane
        folder, base = path.rsplit('/', 1)[0], path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        anims = [p for p in orig if orig[p][:4] == b'FLAN' and p.rsplit('/', 1)[0].rsplit('/', 1)[0] == folder.rsplit('/', 1)[0] and
                 (p.rsplit('/', 1)[-1].startswith(base + '_') or sum(1 for q in orig if orig[q][:4] == b'FLYT' and q.rsplit('/', 1)[0] == folder) == 1)]
        for ed, axis in ((tall, 'y'), (wide, 'x')):
            nb = ed.get(path, b)
            ps1, _e = hud_fill.panes(nb, 0)
            if len(ps1) != len(ps0): raise Error(f'{path}: the engine changed the pane count')
            moved = set()
            for p0, p1 in zip(ps0, ps1):
                e = '>' if b[4:6] == b'\xfe\xff' else '<'
                t0 = struct.unpack_from(e + '2f', b, p0['d'] + 36); t1 = struct.unpack_from(e + '2f', nb, p1['d'] + 36)
                s0 = struct.unpack_from(e + '2f', b, p0['d'] + 60); s1 = struct.unpack_from(e + '2f', nb, p1['d'] + 60)
                k = 1 if axis == 'y' else 0
                d = t1[k] - t0[k]
                if abs(d) > 0.5:
                    add(name, par[p0['name']], ('up' if d > 0 else 'down') if axis == 'y' else ('right' if d > 0 else 'left')); moved.add(p0['name'])
                sz = (p0['h'], p1['h']) if axis == 'y' else (p0['w'], p1['w'])
                if abs(sz[1] - sz[0]) > 0.5 or abs(s1[k] - s0[k]) > 1e-4:
                    add(name, par[p0['name']], 'stretch_' + axis)
            tgt = 1 if axis == 'y' else 0
            for ap in anims:
                k0, k1 = keys(orig[ap]), keys(ed.get(ap, orig[ap]))
                for (pn, t), v0 in k0.items():
                    if t != tgt: continue
                    v1 = k1.get((pn, t), v0)
                    ch = [abs(x - y) > 0.5 for x, y in zip(v0, v1)]
                    if any(ch) and (pn not in moved or not all(ch)):   # keys moved on a pane that stays, or only some of a moved pane's keys
                        if pn not in par: continue   # an animation of another layout's pane
                        a = acts.get((name, par[pn]), set())
                        a -= {'up', 'down'} if axis == 'y' else {'right', 'left'}
                        acts[(name, par[pn])] = a | {'auto_' + axis}
    return acts


def main():
    ap = argparse.ArgumentParser(description='hud_pane rows (live HUD placement, engine/host/hud_anchor.h) from the profile\'s hud_fill rules and the game\'s files')
    ap.add_argument('romfs'); ap.add_argument('--build', required=True, help='the main NSO build ID the rows name (32 hex)')
    ap.add_argument('--game', help='the profile (default: DM_GAME)')
    ap.add_argument('--only', action='append', default=[], help='only this hud_fill_layout path (repeatable; a file missing from your RomFS dump)')
    a = ap.parse_args()
    import game
    try:
        try: g = game.load(a.game)
        except SystemExit as e: raise Error(str(e)) from None
        en = hud_fill.engine(g); ls = hud_fill.layouts(g); fo = hud_fill.forces(g)
        if a.only: ls = [p for p in ls if p in a.only]
        if en == 'smo': edit = lambda raw, size, p: hud_fill.rewrite(raw, size, fo.get(p, {}), [], p)
        else:
            import hud_fill_games
            ru = hud_fill.rules(g)
            edit = lambda raw, size, p: hud_fill_games.ENGINES[en](raw, size, [], p, ru)
        orig, tall, wide = {}, {}, {}
        for p in ls:
            with romfs.open(str(Path(a.romfs) / p), 'rb') as f: raw = f.read()
            explode(raw, p, orig)
            explode(edit(raw, TALL, p)[0], p, tall)
            explode(edit(raw, WIDE, p)[0], p, wide)
        log = []
        acts = actions(orig, tall, wide, log)
        for l in log: print('# ' + l)
        for (lay, pane), s in sorted(acts.items()):
            pa, _s, pn = pane.partition('/')
            if pane.count('/') != 1 or not all(0x21 <= ord(ch) <= 0x7e and ch not in ',;"\\' for ch in lay + pa + pn) or not lay or not pn or len(lay) > 63 or len(pa) > 24 or len(pn) > 24:
                print(f'# [warn] {lay} / {pane}: a name the profile cannot carry (not printable ASCII, a space, , ; " \\ /, or too long): left out'); continue
            if s: print(f'hud_pane\t{a.build}\t{lay}\t{pane}\t{",".join(sorted(s))}')
    except (Error, OSError) as e: sys.exit(f'[RED] {e}')


if __name__ == '__main__':
    main()
