#!/usr/bin/env python3
"""PEANUTS(personal build fold12): HUD fill engines for games whose layouts are not Super Mario Odyssey's (dm/tools/hud_fill.py, profile row
hud_fill_engine botw|mk8). Each engine takes the RomFS file a hud_fill_layout row names and the layer height of a hud_fill row, and returns the file with the HUD's
edge elements moved toward the edges of a layer that tall. Every field rewritten keeps its size; a Yaz0 archive is compressed again and checked against the edited
bytes; the files around it are kept byte for byte.

botw: The Legend of Zelda: Breath of the Wild 1.9.0, Pack/Bootup.pack (an uncompressed SARC) whose Layout/Common.sblarc (Yaz0, the header's +8 word kept) holds
  every layout (blyt/<layout>.bflyt, anim/<layout>_*.bflan). In the HUD layouts (HUD below) the panes sit in null panes at the centre (N_All_00, N_InOut_00...):
  the walk goes down through null pan1 panes at about their parent's centre; a pane whose absolute |y| is >= 140 in the 720 frame is moved by (height - 720) / 2
  toward its edge with its whole subtree, a pane nearer the centre stays with its children, a hidden pane stays; the siblings at the same x on the same side
  of a moved pane follow it (a column). In every layout but the parts (Pa*), a full-screen picture or window (700 <= h <= 1300, w >= 400, centred, not a
  capture) gets h x height/720. The TY / H keys of those panes in anim/<layout>_*.bflan get the same change. Common.sblarc may grow: the members after it move
  by a multiple of 0x2000 (their alignment kept), the SFAT and SFNT stay.
mk8: Mario Kart 8 Deluxe 4.0.1, UI/cmn/race.sarc (an uncompressed SARC of Yaz0 layout archives, one BFLYT each, inner files unnamed). The 2D projection shows
  each layout at W x (height/720)H. Screen-space layouts: those no other layout uses, and those used as a part placed at (0,0), scale 1, with the parent's
  layout size. In the race HUD's layouts (MOVE below) the highest pane whose screen |y| is >= 0.19 H moves by sign(y) (height/720 - 1) / 2 H with its whole
  subtree (216 in a 720 frame at 1152); a child that cancels its parent's offset stays at the centre; a list of siblings (the same name less _NN) moves together
  or not at all; panes under a Capture pane stay. Everywhere: full-screen pictures / windows (and the split-screen divider lines) get h x height/720, a
  full-screen part from another archive (cm_Fade_00) its scale Y. The TY keys of a moved pane go through the same screen rule (a key at the centre stays).
  The outer SARC is rebuilt: same header, SFAT order and names, data at 0x80 as in the original.
Validated on a Galaxy Z Fold (layer height 1152); the rules are the height's, the lists of layouts are the games' own.
PEANUTS(personal build fold13): a layer size (W, H) in place of the height (hud_fill.layer_size). Wider (W x 720): botw moves a pane with |x| >= 250 by
(W - 1280) / 2 toward its side (a row of siblings at the same y follows), widens the full-screen pictures that span the width and sets lyt1 W x 720; mk8 moves
the highest pane with screen |x| >= 0.19 W (the walk goes down through null panes only), widens the full-screen pictures, scales X of a full-screen part
from another archive, and puts a split-screen divider at its fraction of the width; TX / W / SX keys go with them. Both engines, both directions: a block
of siblings the rule cuts (their content boxes, a part's drawn from its own layout, in one quadrant, within 24 of each other) gets one decision: it stays
when a member left is fixed (a pane at its parent's centre whose content is at the edge, or the mini-map), else moves as a whole. botw: the block beside the
mini-map (Pa_Sensor, Pa_SoundGauge, Pa_TempMeter, Pa_Time with Pa_Weather's content) stays along y, as the mini-map does, and so do panes of other HUD
layouts in that corner beside it (EnergyMeterDLC_00, Time_00), along x as along y (fold13r: the mini-map's keys, BOTW_MAP_KEYS, are no longer moved:
moved, the Fold showed no mini-map). fold13t: the mini-map's keys move again (BOTW_MAP_KEYS) and the block beside it goes with it, along x as along y;
it needs the game's aspect_plan rows of fold13t (sub_f66f0c, the ScissorOn panes' scissor in the 2D projection's frame): without them the game
computes the scissor of N_Cut_00 / N_Cut_01 in the 1280x720 frame buffer and skips a window below y -360 (the map drew nothing)."""
import re
import struct

import hud_fill
from hud_fill import Error, yaz0_decode, yaz0_encode, pane_keys


# ---- Helpers: SARC with or without names, panes with x, visibility and lyt1 ----

def sarc_list(b, base=0):
    """(name, start, end) of every member of the SARC at b[base:], not walked into; an unnamed member is its hash in hex"""
    if b[base:base + 4] != b'SARC': raise Error(f'no SARC at {base:#x}')
    e = '<' if b[base + 6:base + 8] == b'\xff\xfe' else '>'
    hl = struct.unpack_from(e + 'H', b, base + 4)[0]; doff = struct.unpack_from(e + 'I', b, base + 12)[0]
    o = base + hl
    if b[o:o + 4] != b'SFAT': raise Error(f'no SFAT at {o:#x}')
    cnt = struct.unpack_from(e + 'H', b, o + 6)[0]; names = o + 12 + 16 * cnt + 8
    out = []
    for i in range(cnt):
        h, attr, s, en = struct.unpack_from(e + 'IIII', b, o + 12 + 16 * i)
        if attr >> 24:
            no = names + (attr & 0xffff) * 4; name = bytes(b[no:b.index(b'\0', no)]).decode('latin1')
        else: name = '%08x' % h
        out.append((name, base + doff + s, base + doff + en))
    return out


def lyt_panes(b, a):
    """hud_fill.panes of the BFLYT at b[a:] with tx, vis (flag bit 0) and sx, sy, and the lyt1 size: (panes, (w, h), byte order)"""
    ps, e = hud_fill.panes(b, a)
    for p in ps:
        p['tx'] = struct.unpack_from(e + 'f', b, p['d'] + 36)[0]; p['vis'] = b[p['d']] & 1; p['org'] = b[p['d'] + 1]
        p['sx'], p['sy'] = struct.unpack_from(e + '2f', b, p['d'] + 60)
    nsec = struct.unpack_from(e + 'H', b, a + 16)[0]; o = a + struct.unpack_from(e + 'H', b, a + 6)[0]; wh = None
    for _ in range(nsec):
        if b[o:o + 4] == b'lyt1': wh = struct.unpack_from(e + '2f', b, o + 12); break
        o += struct.unpack_from(e + 'I', b, o + 4)[0]
    return ps, wh, e


def scale_keys(b, a2, z2, e, fn_of, targets):
    """Every hermite FLPA key of the BFLAN at b[a2:z2] whose (pane, target) fn_of maps, through that function: [(pane, target, old values, new values)]"""
    done = []; snap = bytes(b[a2:z2])   # the values as they were before this pass: two curves sharing keys change them once
    for name, tgt, ka, nk in list(pane_keys(snap)):
        f = fn_of(name, tgt) if tgt in targets else None
        if f is None: continue
        old, new = [], []
        for k in range(nk):
            v = struct.unpack_from(e + 'f', snap, ka + 12 * k + 4)[0]
            old.append(v); new.append(f(v)); struct.pack_into(e + 'f', b, a2 + ka + 12 * k + 4, new[-1])
        done.append((name, tgt, old, new))
    return done


def content_box(ps, kids, i, x0, y0, sub, depth=0):
    """PEANUTS(personal build fold13): the box (x0, y0, x1, y1) of what pane i of a layout draws, from its parent's absolute position (x0, y0): its own box for
    a picture, window or text (its origin flags), the boxes of its visible children, and for a part the content of the layout it shows (sub(pane) → (panes,
    children) or None); None when it draws nothing visible"""
    p = ps[i]
    if not p['vis']: return None
    x, y = x0 + p['tx'], y0 + p['ty']; bx = []
    if p['kind'] in ('pic1', 'wnd1', 'txt1'):
        ox, oy = p.get('org', 0) & 3, (p.get('org', 0) >> 2) & 3; w, h = p['w'] * p['sx'], p['h'] * p['sy']
        cx = x + (w / 2 if ox == 1 else -w / 2 if ox == 2 else 0); cy = y + (-h / 2 if oy == 1 else h / 2 if oy == 2 else 0)
        bx.append((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
    if p['kind'] == 'prt1' and depth < 3:
        s = sub(p)
        if s:
            sps, skids = s
            bx += [r for k in skids.get(skids[-1][0], []) for r in [content_box(sps, skids, k, x, y, sub, depth + 1)] if r]
    bx += [r for k in kids.get(i, []) for r in [content_box(ps, kids, k, x, y, sub, depth)] if r]
    if not bx: return None
    return (min(r[0] for r in bx), min(r[1] for r in bx), max(r[2] for r in bx), max(r[3] for r in bx))


GROUP_GAP = 24.0   # two boxes nearer than this (in x and in y) are one block


def side_groups(members, box, moved, fixed):
    """PEANUTS(personal build fold13): the blocks of sibling panes some of which move and some not (a block: boxes in one quadrant of the frame, each within
    GROUP_GAP of another): [(block, 'stay' | 'move')]. A block with a fixed member left (a pane at its parent's centre whose content sits at the edge, or one
    the code places) stays as a whole; another moves as a whole"""
    def quad(r): return None if r is None or (r[0] < 0 < r[2]) or (r[1] < 0 < r[3]) else (r[0] > 0, r[1] > 0)
    m = [i for i in members if quad(box(i))]
    up = {i: i for i in m}

    def top(i):
        while up[i] != i: i = up[i]
        return i
    for n, i in enumerate(m):
        for k in m[n + 1:]:
            r, s = box(i), box(k)
            if quad(r) == quad(s) and max(r[0], s[0]) - min(r[2], s[2]) <= GROUP_GAP and max(r[1], s[1]) - min(r[3], s[3]) <= GROUP_GAP: up[top(k)] = top(i)
    blocks = {}
    for i in m: blocks.setdefault(top(i), []).append(i)
    out = []
    for c in blocks.values():
        n = sum(1 for i in c if i in moved)
        if 0 < n < len(c): out.append((c, 'stay' if any(i not in moved and fixed(i) for i in c) else 'move'))
    return out


def anchored(p, hold=()):   # placed by the code (the mini-map: the profile's hud_hold rows), or a pane at its parent's centre that holds content away from it
    return any(h in p['name'] for h in hold) or (abs(p['tx']) < 20 and abs(p['ty']) < 20)


def reencode(raw, dec, what):
    new = yaz0_encode(bytes(dec), raw[8:12])
    if yaz0_decode(new) != bytes(dec): raise Error(f'{what}: the Yaz0 frame does not read back')
    return new


# ---- Zelda: Breath of the Wild ----

BOTW_THRESH = 140.0   # fold13u: the engine's default; a profile's hud_edge_at row sets its own
BOTW_XTHRESH = 250.0   # fold13: the sides of a wider layer (MessageTipsRunTime_00's box at 314 goes with its guide at 503, DoCommand_00 at 80 stays)
# fold13u: what follows is Breath of the Wild's, and now lives in its profile (game.tsv hud_edge, hud_keys, hud_hold, hud_fill_member rows); kept here as the
# record of what those rows were made from and for the tests that check the two are the same
BOTW_MEMBER = 'Layout/Common.sblarc'
BOTW_HUD = ('MainScreen_00', 'MainScreenMS_00', 'MainScreenHeartIchigekiDLC_00', 'MainShortCut_00', 'DoCommand_00', 'Rupee_00', 'KologNum_00',
            'AkashiNum_00', 'MamoNum_00', 'Time_00', 'SousaGuide_00', 'EnergyMeterDLC_00', 'MainHardMode_00', 'WolfLinkHeartGauge_00',
            'MessageTipsRunTime_00', 'MainHorse_00', 'Message_00', 'MessageSp_00')   # fold13r: the talk windows at the bottom edge too   # MainScreen3D_00 (placed by code), messages and menus left on purpose
# fold13: the mini-map is the pause map's layout shrunk into the corner by its MiniMap animation (no code names N_Cut_00 / N_Cut_01 or holds 510):
# AppMap_00_MiniMap.bflan N_Cut_00 / N_Cut_01 TX 0 -> 510 (TY 0 -> -240), AppMapDungeon_00_MiniMap.bflan N_MiniMap_00 TX 0, 0 -> 410 (TY -216).
# On a wider layer their keys at a side (|x| >= 250) move with the side panes, on a taller one (fold13f) their keys low (|y| >= 140) go down with the
# bottom panes and the block beside the mini-map goes with it (the Fold showed the map high and the sensors low); the keys at the centre (the full-screen
# map) stay. fold13r stopped it (the map vanished), fold13t moves them again with the scissor rows (game.tsv, sub_f66f0c)
BOTW_MAP_KEYS = {'AppMap_00': ('N_Cut_00', 'N_Cut_01'), 'AppMapDungeon_00': ('N_MiniMap_00',)}


def botw_plan(ps, hud, dy, q, sub=None, blocks=None, th=BOTW_THRESH, hold=(), cap=False):
    """({pane: dy}, {pane: new h}, [skipped]) of one layout. sub (a part's layout, content_box): the blocks of siblings cut by the rule are made one
    (side_groups; fold13), each listed in blocks"""
    kids = {}
    for i, p in enumerate(ps): kids.setdefault(p['parent'], []).append(i)
    shift, resize, skipped = {}, {}, []
    stops = []

    def visit(i, base):
        p = ps[i]; ay = base + p['ty']; ch = kids.get(i, [])
        if p['kind'] in ('pic1', 'wnd1') and 700 <= p['h'] <= 1300 and p['w'] >= 400 and abs(ay) < 1:
            if 'Capture' in p['name'] and not cap: skipped.append(f"{p['name']} {p['w']:.0f}x{p['h']:.0f} (capture, not resized)")
            else: resize[i] = p['h'] * q   # fold13u: a capture too in a hud_capture layout
            return
        if not hud:
            for k in ch: visit(k, ay)
            return
        if p['kind'] == 'pan1' and abs(p['tx']) < 20 and abs(p['ty']) < 20 and ch:   # a null pane at about its parent's centre: look inside
            for k in ch: visit(k, ay)
            return
        if abs(ay) >= th:
            if not p['vis']: skipped.append(f"{p['name']} y {ay:.0f} (hidden, left)"); return
            shift[i] = dy if ay > 0 else -dy
        # a pane near the centre: it and its children stay together
        if p['vis']: stops.append(i)
    visit(kids[-1][0], 0.0)
    for i in list(shift):   # a column: a visible sibling at the same x on the same side follows (the champion icons under the hearts)
        for k in kids.get(ps[i]['parent'], []):
            if k not in shift and k not in resize and abs(ps[k]['tx'] - ps[i]['tx']) < 1 and ps[k]['vis'] and ps[k]['ty'] * shift[i] > 0: shift[k] = shift[i]
    if sub: botw_blocks(ps, kids, stops, shift, sub, blocks, held=False, hold=hold)   # fold13t: the block moves with the mini-map (its keys moved, hud_keys)
    return shift, resize, skipped


def botw_plan_x(ps, hud, dx, q, sub=None, blocks=None, th=BOTW_XTHRESH, hold=(), cap=False):
    """PEANUTS(personal build fold13): botw_plan along x for a wider layer: ({pane: dx}, {pane: new w}, [skipped]). The same walk; a pane whose absolute |x| is
    >= 250 (140 x 640/360) moves toward its side with its subtree, a visible sibling at the same y on the same side follows (a row); a full-screen picture or
    window that spans the width (w >= 1216, centred) gets w x width/1280, a full-height one beside the centre (the cold edges) is a side element"""
    kids = {}
    for i, p in enumerate(ps): kids.setdefault(p['parent'], []).append(i)
    shift, resize, skipped = {}, {}, []
    stops = []

    def visit(i, bx, by):
        p = ps[i]; ax, ay = bx + p['tx'], by + p['ty']; ch = kids.get(i, [])
        if p['kind'] in ('pic1', 'wnd1') and 700 <= p['h'] <= 1300 and p['w'] >= 400 and abs(ay) < 1 and abs(ax) < 1 and p['w'] >= 1216:
            if 'Capture' in p['name'] and not cap: skipped.append(f"{p['name']} {p['w']:.0f}x{p['h']:.0f} (capture, not resized)")
            else: resize[i] = p['w'] * q
            return
        if not hud:
            for k in ch: visit(k, ax, ay)
            return
        if p['kind'] == 'pan1' and abs(p['tx']) < 20 and abs(p['ty']) < 20 and ch:
            for k in ch: visit(k, ax, ay)
            return
        if abs(ax) >= th:
            if not p['vis']: skipped.append(f"{p['name']} x {ax:.0f} (hidden, left)"); return
            shift[i] = dx if ax > 0 else -dx
        if p['vis']: stops.append(i)
    visit(kids[-1][0], 0.0, 0.0)
    for i in list(shift):   # a row: a visible sibling at the same y on the same side follows
        for k in kids.get(ps[i]['parent'], []):
            if k not in shift and k not in resize and abs(ps[k]['ty'] - ps[i]['ty']) < 1 and ps[k]['vis'] and ps[k]['tx'] * shift[i] > 0: shift[k] = shift[i]
    if sub: botw_blocks(ps, kids, stops, shift, sub, blocks, held=False, hold=hold)   # fold13t: as along y
    return shift, resize, skipped


def botw_blocks(ps, kids, stops, shift, sub, blocks, held=True, hold=()):
    """fold13: one decision for each block of siblings the rule cut (side_groups): the block left of the mini-map (sensor, sound, temperature, time, and the
    weather a centred part draws beside them) stays with the mini-map along y (held), moves with it along x; the champions' column moves as one"""
    absx, absy = {}, {}
    for i, p in enumerate(ps):
        px, py = (absx[p['parent']], absy[p['parent']]) if p['parent'] >= 0 else (0.0, 0.0)
        absx[i], absy[i] = px + p['tx'], py + p['ty']
    boxes = blocks.setdefault('boxes', {})
    for i in stops:
        p = ps[i]; par = p['parent']
        boxes[i] = content_box(ps, kids, i, absx.get(par, 0.0), absy.get(par, 0.0), sub)
    by_parent = {}
    for i in stops: by_parent.setdefault(ps[i]['parent'], []).append(i)
    for par, mem in by_parent.items():
        for block, what in side_groups(mem, boxes.get, shift, lambda i: held and anchored(ps[i], hold)):
            d = next(shift[i] for i in block if i in shift)   # * the panes the rule moved
            blocks.setdefault('text', []).append(f"{what}: " + ' '.join(ps[i]['name'] + ('*' if i in shift else '') for i in block))
            if what == 'stay': blocks.setdefault('stay', []).append(union(boxes[i] for i in block))
            for i in block:
                if what == 'stay': shift.pop(i, None)
                else: shift[i] = d


def union(rs):
    rs = list(rs)
    return (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))


def near(r, s, gap=GROUP_GAP):
    return max(r[0], s[0]) - min(r[2], s[2]) <= gap and max(r[1], s[1]) - min(r[3], s[3]) <= gap


def botw_blarc(b, size, log, r=None):
    """The decompressed Common SARC (a bytearray) edited in place for the layer size (a height, or (W, H)) and the profile's rules (hud_fill.Rules): number
    of panes changed"""
    W, H = hud_fill.size_of(size)
    r = r or hud_fill.Rules()
    TH, XTH = r.at or (BOTW_THRESH, BOTW_XTHRESH)
    ents = sarc_list(b); changed = 0
    blyt = {n[5:-6]: a for n, a, _z in ents if n.startswith('blyt/') and n.endswith('.bflyt')}; parts = {}

    def sub(p):   # the layout a part shows: its name after the part's property table
        cnt = struct.unpack_from('<I', b, p['d'] + 76)[0]; no = p['d'] + 88 + 40 * cnt
        name = bytes(b[no:b.index(b'\0', no)]).decode('latin1')
        if name not in blyt: return None
        if name not in parts:
            sps = lyt_panes(b, blyt[name])[0]; sk = {}
            for k, q in enumerate(sps): sk.setdefault(q['parent'], []).append(k)
            parts[name] = (sps, sk)
        return parts[name]
    plans = []; stay = {'y': [], 'x': []}   # fold13: every layout's plan first, then the blocks that stay hold the panes of other layouts beside them
    for n, a, _z in ents:
        if not (n.startswith('blyt/') and n.endswith('.bflyt')): continue
        lay = n[5:-6]
        if lay.startswith('Pa'): continue   # parts: placed by the layouts that use them
        ps, wh, e = lyt_panes(b, a)
        if wh != (1280.0, 720.0): log.append(f'  {lay}: lyt1 {wh}, left'); continue
        for ax in ('y', 'x'):
            if (H if ax == 'y' else W) == (720 if ax == 'y' else 1280): continue
            blocks = {}
            if ax == 'y': pl = botw_plan(ps, r.is_edge(lay), (H - 720) / 2.0, H / 720.0, sub, blocks, TH, r.hold, r.is_capture(lay))
            else: pl = botw_plan_x(ps, r.is_edge(lay), (W - 1280) / 2.0, W / 1280.0, sub, blocks, XTH, r.hold, r.is_capture(lay))
            for t in blocks.get('text', []): log.append(f'  {lay}: block along {ax}, {t}')
            stay[ax] += [(lay, r) for r in blocks.get('stay', [])]
            plans.append((lay, a, ps, e, ax, pl, blocks.get('boxes', {})))
    for lay, a, ps, e, ax, (shift, _r, _s), boxes in plans:   # a moved pane beside a block that stays (in the same corner, this layout or another) stays too
        held = []
        for i in sorted(shift):
            bx = boxes.get(i)
            if not bx or abs(bx[0] + bx[2]) / 2 < XTH or abs(bx[1] + bx[3]) / 2 < TH: continue   # in a corner only (DoCommand_00 below the centre moves)
            for lay2, s2 in stay[ax]:
                if near(bx, s2) and (bx[0] + bx[2]) * (s2[0] + s2[2]) > 0 and (bx[1] + bx[3]) * (s2[1] + s2[3]) > 0:
                    log.append(f"  {lay}: {ps[i]['name']} stays beside {lay2}'s block along {ax}"); shift.pop(i); held.append(i); break
        grew = bool(held)
        while grew:   # and its siblings beside it (Time_00's text on its base)
            grew = False
            for i in sorted(shift):
                if any(ps[j]['parent'] == ps[i]['parent'] and boxes.get(i) and boxes.get(j) and near(boxes[i], boxes[j]) for j in held):
                    log.append(f"  {lay}: {ps[i]['name']} stays with its block along {ax}"); shift.pop(i); held.append(i); grew = True
    done = set()
    for lay, a, ps, e, ax, (shift, resize, skipped), _boxes in plans:
        if a not in done:
            # fold12: the layout's frame is the taller layer's (lyt1 1280 x height), as the Fold's working pack had it: the code draws the 2D layers
            # 360 * tall high (aspect_plan page_ldp_h360 / page_ldr_h360), and the frame follows; fold13: W x 720 on a wider layer
            done.add(a); l1 = b.index(b'lyt1', a)
            if H != 720: struct.pack_into(e + 'f', b, l1 + 16, float(H))
            if W != 1280: struct.pack_into(e + 'f', b, l1 + 12, float(W))
            changed += 1
        _a, t_off, s_off, t_tgt, s_tgt, t_key, s_key, t_lab, s_lab = hud_fill.AXES[ax]
        # fold13t: the mini-map's keys at the edge move (fold13r had stopped it: N_Cut_00 / N_Cut_01 are ScissorOn panes, whose scissor the game computed in
        # the 1280x720 frame buffer and not in the taller projection, so a window below y -360 was skipped; the aspect_plan rows of sub_f66f0c fix that)
        side_keys = r.keys.get(lay, ())
        if not (shift or resize or skipped or side_keys): continue
        dy_by, sh_by = {}, {}
        for i, d in sorted(shift.items()):
            p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + t_off, p[t_key] + d); dy_by[p['name']] = d
            log.append(f"  {lay}: {p['kind']} {p['name']} {ax} {p[t_key]:.0f} -> {p[t_key] + d:.0f}")
        for i, nh in sorted(resize.items()):
            p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + s_off, nh); sh_by[p['name']] = nh / p[s_key]
            log.append(f"  {lay}: {p['kind']} {p['name']} {s_key} {p[s_key]:.0f} -> {nh:.0f}")
        for t in skipped: log.append(f'  {lay}: skipped {t}')
        changed += len(shift) + len(resize)

        def fn_of(name, tgt, t_tgt=t_tgt, s_tgt=s_tgt, dy_by=dy_by, sh_by=sh_by, side_keys=side_keys, d=((W - 1280) if ax == 'x' else (H - 720)) / 2.0,
                  th=XTH if ax == 'x' else TH):
            if tgt == t_tgt and name in dy_by: return lambda v, d=dy_by[name]: v + d
            if tgt == t_tgt and name in side_keys: return lambda v: v + d if v >= th else v - d if v <= -th else v
            if tgt == s_tgt and name in sh_by: return lambda v, k=sh_by[name]: v * k
            return None
        for n2, a2, z2 in ents:
            if not (n2.startswith('anim/' + lay + '_') and n2.endswith('.bflan')): continue
            for name, tgt, old, new in scale_keys(b, a2, z2, e, fn_of, (t_tgt, s_tgt)):
                log.append(f"    anim {n2[5:]} {name} {t_lab if tgt == t_tgt else s_lab} {[round(v) for v in old]} -> {[round(v) for v in new]}")
    return changed


def repack(d, name, new):
    """The SARC d with its member name's data replaced by new, every other byte kept: the data after it moves by a multiple of 0x2000 (alignments kept)"""
    if d[6:8] != b'\xff\xfe': raise Error('the pack is not a little-endian SARC')
    hl = struct.unpack_from('<H', d, 4)[0]; doff = struct.unpack_from('<I', d, 0xc)[0]; n = struct.unpack_from('<H', d, hl + 6)[0]
    ents = [list(struct.unpack_from('<IIII', d, hl + 12 + 16 * i)) for i in range(n)]
    lst = sarc_list(d); idx = [i for i, (nm, _a, _z) in enumerate(lst) if nm == name][0]
    s0 = ents[idx][2]
    nxt = min([e[2] for e in ents if e[2] > s0], default=len(d) - doff)
    room = nxt - s0; need = len(new)
    shift = 0 if need <= room else ((need - room) + 0x1fff) // 0x2000 * 0x2000
    out = bytearray(d[:doff + s0]) + new + bytes(room + shift - need) + d[doff + nxt:]
    for e in ents:
        if e[2] > s0: e[2] += shift; e[3] += shift
    ents[idx][3] = s0 + need
    for i, e in enumerate(ents): struct.pack_into('<IIII', out, hl + 12 + 16 * i, *e)
    struct.pack_into('<I', out, 8, len(out))
    lst2 = sarc_list(out)   # the check: every other member byte for byte, at its alignment
    for (a, o1, z1), (b2, o2, z2) in zip(lst, lst2):
        if a != b2: raise Error(f'repack: member {a} became {b2}')
        if a == name:
            if bytes(out[o2:z2]) != new: raise Error(f'repack: {name} does not read back')
        elif d[o1:z1] != out[o2:z2] or (o2 - o1) % 0x2000: raise Error(f'repack: {a} not kept')
    return bytes(out)


def layout_members(raw):
    """fold13u: the members of a pack that are Yaz0 layout archives (a SARC with blyt/ files)"""
    out = []
    for nm, a, z in sarc_list(raw):
        if raw[a:a + 4] != b'Yaz0': continue
        try: d = yaz0_decode(raw[a:z])
        except Exception: continue
        if d[:4] == b'SARC' and any(n.startswith('blyt/') for n, _x, _y in sarc_list(d)): out.append(nm)
    return out


def botw(raw, height, log, what, r=None):
    """A pack (an uncompressed SARC, Breath of the Wild's Pack/Bootup.pack) or a layout archive itself (a Yaz0 file) for the layer height: (new bytes, number
    of panes changed). The pack's layout archive: the profile's hud_fill_member row, else its one Yaz0 member with layouts (fold13u)"""
    r = r or hud_fill.Rules()
    if raw[:4] == b'Yaz0':
        b = bytearray(yaz0_decode(raw)); n = botw_blarc(b, height, log, r)
        return reencode(raw, b, what), n
    ents = {nm: (a, z) for nm, a, z in sarc_list(raw)}
    member = r.member
    if member is None:
        ls = layout_members(raw)
        if len(ls) != 1: raise Error(f'{what}: {len(ls)} layout archives in it ({" ".join(ls[:6])}): name one with a hud_fill_member row')
        member = ls[0]
    if member not in ents: raise Error(f'{what}: no {member} in it')
    a, z = ents[member]; inner = raw[a:z]
    b = bytearray(yaz0_decode(inner)); n = botw_blarc(b, height, log, r)
    new = reencode(inner, b, what + ':' + member)
    out = repack(raw, member, new)
    log.append(f'  {member}: {len(inner)} -> {len(new)} bytes, {what} {len(raw)} -> {len(out)} bytes')
    return out, n


# ---- Mario Kart 8 Deluxe ----

MK8_THR = 0.19   # fold13u: the engine's default (a fraction of the layout's size; a profile's hud_edge_at row sets its own, in the 1280x720 frame)
# fold13u: Mario Kart 8 Deluxe's own list, now in its profile (hud_edge rows); kept as the record and for the tests
MK8_MOVE = ('rc_RaceView_', 'rc_L_Timer_00', 'rc_Highlight_00', 'rc_Control_00', 'rc_L_WatchGameLiveText_00', 'rc_Intro_00',
            'rc_L_RaceInfo_00', 'rc_TitleSceneWait_00', 'rc_L_RTGO_00', 'rc_L_RTFinish_00')   # the race HUD; pause menus and results get their backgrounds only


def mk8_parts(fl):
    """(part pane, layout it shows) of every prt1 of a BFLYT: the name after the pane (0x4c bytes), its property count and magnify (12) and the
    property table (0x28 each), as hud_inventory.parse reads it. fold14: no longer the last xx_Name string of the section,
    which a part holding a txt1 override (rc_Pause_Sg_00's L_SwitchBtnT_00..03, T_BtnText_00) read as 'xt_00'"""
    nsec = struct.unpack_from('<H', fl, 16)[0]; o = struct.unpack_from('<H', fl, 6)[0]; res = []
    for _ in range(nsec):
        m = fl[o:o + 4]; sz = struct.unpack_from('<I', fl, o + 4)[0]
        if m == b'prt1':
            d = o + 8
            pname = fl[d + 4:d + 28].split(b'\0')[0].decode('latin1')
            cnt = struct.unpack_from('<I', fl, d + 0x4c)[0] if d + 0x50 <= o + sz else 0
            po = d + 0x4c + 12 + 0x28 * cnt
            ln = bytes(fl[po:o + sz]).split(b'\0')[0].decode('latin1') if po < o + sz else ''
            res.append((pname, ln if re.fullmatch(r'[A-Za-z0-9_]+', ln) else '?'))
        o += sz
    return res


def mk8_absolute(ps):
    """(abs x, abs y, cumulative scale x, y) of each pane, the pane's own scale included"""
    out = []
    for p in ps:
        if p['parent'] < 0: out.append((p['tx'], p['ty'], p['sx'], p['sy'])); continue
        ax, ay, psx, psy = out[p['parent']]
        out.append((ax + psx * p['tx'], ay + psy * p['ty'], psx * p['sx'], psy * p['sy']))
    return out


def mk8_screen_layouts(info):
    """The layouts (names without .szs) whose coordinates are screen space; info: {layout: (flyt bytes, panes, lyt1 size)}"""
    used = {}
    for k, (fl, _ps, _wh) in info.items():
        for pn, ln in mk8_parts(fl): used.setdefault(ln, []).append((k, pn))
    scr = {k for k in info if k not in used}
    grew = True
    while grew:
        grew = False
        for k, (fl, ps, wh) in info.items():
            if k not in scr: continue
            ab = mk8_absolute(ps); pmap = dict(mk8_parts(fl))
            for i, p in enumerate(ps):
                if p['kind'] != 'prt1': continue
                ln = pmap.get(p['name'])
                if ln in info and ln not in scr and abs(ab[i][0]) < 1 and abs(ab[i][1]) < 1 and \
                        abs(ab[i][2] - 1) < 1e-3 and abs(ab[i][3] - 1) < 1e-3 and info[ln][2] == wh:
                    scr.add(ln); grew = True
    return scr


def mk8_plan(fl, ps, wh, in_sarc, move_ok, dropped, tymap, k_h, sub=None, blocks=None, frac=MK8_THR, hold=()):
    """({pane: TY delta}, {pane: new h}, {pane: new scale y}) of one screen-space layout; tymap gets the TY key rule of each moved pane"""
    W, H = wh
    thr, dy = frac * H, (k_h - 1) / 2 * H
    ab = mk8_absolute(ps); pmap = dict(mk8_parts(fl))
    skip = set()   # panes under a Capture pane: left as they are
    for i, p in enumerate(ps):
        if 'Capture' in p['name'] or (p['parent'] >= 0 and p['parent'] in skip): skip.add(i)
    cand = {}   # rigid: the highest pane whose screen |y| >= thr moves with its whole subtree

    def walk(i):
        for k, q in enumerate(ps):
            if q['parent'] != i or k in skip: continue
            if move_ok and abs(ab[k][1]) >= thr: cand[k] = dy if ab[k][1] > 0 else -dy
            else: walk(k)
    walk([i for i, p in enumerate(ps) if p['parent'] < 0][0])
    if sub: mk8_blocks(ps, ab, cand, skip, sub, blocks, hold)
    grp = {}   # siblings of one list (the same name less the _NN suffix, the same parent) move together or not at all
    for i, p in enumerate(ps): grp.setdefault((p['parent'], re.sub(r'_?\d+$', '', p['name'])), []).append(i)
    for key, mem in grp.items():
        if len(mem) > 1 and any(m in cand for m in mem) and not all(m in cand for m in mem):
            for m in mem: cand.pop(m, None)
            dropped.append(key[1] + '*')
    moves, grows, scales = {}, {}, {}

    def fmap(i):   # a TY key of a moved pane, through the same screen rule (a key at the centre stays there)
        pa, psy = ab[ps[i]['parent']][1], ab[ps[i]['parent']][3]

        def g(v):
            y = pa + psy * v
            return (y + (dy if y > 0 else -dy) - pa) / psy if abs(y) >= thr else v
        return g
    for i, dv in cand.items():
        moves[i] = dv / ab[ps[i]['parent']][3]; tymap[ps[i]['name']] = fmap(i)
        for k, q in enumerate(ps):   # a child that cancels its parent's offset (back at the centre) stays there
            if q['parent'] == i and abs(ab[k][1]) < 1: moves[k] = -dv / ab[i][3]
    for i, p in enumerate(ps):
        if p['parent'] < 0 or i in skip: continue
        w_, h_ = p['w'] * ab[i][2], p['h'] * ab[i][3]
        full = (w_ >= 0.95 * W and h_ >= 0.95 * H) or (p['kind'] == 'pic1' and w_ <= 8 and h_ >= 0.95 * H)   # the screen, or a divider line
        if full and abs(ab[i][1]) < 1:
            if p['kind'] in ('pic1', 'wnd1'): grows[i] = p['h'] * k_h
            elif p['kind'] == 'prt1' and pmap.get(p['name']) not in in_sarc: scales[i] = p['sy'] * k_h
    return moves, grows, scales


def mk8_plan_x(fl, ps, wh, in_sarc, move_ok, dropped, txmap, k_w, sub=None, blocks=None, frac=MK8_THR, hold=()):
    """PEANUTS(personal build fold13): mk8_plan along x for a wider layer: ({pane: TX delta}, {pane: new w}, {pane: new scale x}). The highest pane whose
    screen |x| is >= 0.19 W moves by sign(x) (width/1280 - 1) / 2 W with its subtree; the walk goes down through null panes only (a centred window keeps its
    buttons: rc_Control_00); lists, Capture panes and a child back at the centre as along y. Full-screen pictures / windows (and a horizontal divider line)
    get w x width/1280, a full-screen part from another archive its scale X"""
    W, H = wh
    thr, dx = frac * W, (k_w - 1) / 2 * W
    ab = mk8_absolute(ps); pmap = dict(mk8_parts(fl))
    skip = set()
    for i, p in enumerate(ps):
        if 'Capture' in p['name'] or (p['parent'] >= 0 and p['parent'] in skip): skip.add(i)
    cand = {}; lines = {}

    def walk(i):
        for k, q in enumerate(ps):
            if q['parent'] != i or k in skip: continue
            if q['kind'] == 'pic1' and q['w'] * ab[k][2] <= 8 and q['h'] * ab[k][3] >= 0.95 * H:   # a split-screen divider: at the same fraction of the width
                if abs(ab[k][0]) >= 1: lines[k] = ab[k][0] * (k_w - 1)
            elif move_ok and abs(ab[k][0]) >= thr: cand[k] = dx if ab[k][0] > 0 else -dx
            elif q['kind'] == 'pan1': walk(k)
    walk([i for i, p in enumerate(ps) if p['parent'] < 0][0])
    if sub: mk8_blocks(ps, ab, cand, skip, sub, blocks, hold)
    grp = {}
    for i, p in enumerate(ps): grp.setdefault((p['parent'], re.sub(r'_?\d+$', '', p['name'])), []).append(i)
    for key, mem in grp.items():
        if len(mem) > 1 and any(m in cand for m in mem) and not all(m in cand for m in mem):
            for m in mem: cand.pop(m, None)
            dropped.append(key[1] + '*')
    moves, grows, scales = {}, {}, {}

    def fmap(i):   # a TX key of a moved pane, through the same screen rule
        pa, psx = ab[ps[i]['parent']][0], ab[ps[i]['parent']][2]

        def g(v):
            x = pa + psx * v
            return (x + (dx if x > 0 else -dx) - pa) / psx if abs(x) >= thr else v
        return g
    for i, dv in cand.items():
        moves[i] = dv / ab[ps[i]['parent']][2]; txmap[ps[i]['name']] = fmap(i)
        for k, q in enumerate(ps):
            if q['parent'] == i and abs(ab[k][0]) < 1: moves[k] = -dv / ab[i][2]
    for i, dv in lines.items(): moves[i] = dv / ab[ps[i]['parent']][2]
    for i, p in enumerate(ps):
        if p['parent'] < 0 or i in skip: continue
        w_, h_ = p['w'] * ab[i][2], p['h'] * ab[i][3]
        full = (w_ >= 0.95 * W and h_ >= 0.95 * H) or (p['kind'] == 'pic1' and h_ <= 8 and w_ >= 0.95 * W)
        if full and abs(ab[i][0]) < 1:
            if p['kind'] in ('pic1', 'wnd1'): grows[i] = p['w'] * k_w
            elif p['kind'] == 'prt1' and pmap.get(p['name']) not in in_sarc: scales[i] = p['sx'] * k_w
    return moves, grows, scales


def mk8_blocks(ps, ab, cand, skip, sub, blocks, hold=()):
    """fold13: one decision for each block of siblings the rule cut (side_groups), as botw_blocks: the members of a parent with a moved child are its visible
    children with no moved pane below them"""
    kids = {}
    for i, p in enumerate(ps): kids.setdefault(p['parent'], []).append(i)
    below = set()
    for i in cand:
        k = ps[i]['parent']
        while k >= 0: below.add(k); k = ps[k]['parent']
    for par in {ps[i]['parent'] for i in cand}:
        mem = [k for k in kids.get(par, []) if k not in skip and ps[k]['vis'] and (k in cand or k not in below)]
        boxes = {k: content_box(ps, kids, k, ab[par][0], ab[par][1], sub) for k in mem}
        for block, what in side_groups(mem, boxes.get, cand, lambda i: anchored(ps[i], hold)):
            d = next(cand[i] for i in block if i in cand)
            if blocks is not None: blocks.append(f"{what}: " + ' '.join(ps[i]['name'] + ('*' if i in cand else '') for i in block))
            for i in block:
                if what == 'stay': cand.pop(i, None)
                else: cand[i] = d


TARGET = ['TX', 'TY', 'TZ', 'RX', 'RY', 'RZ', 'SX', 'SY', 'W', 'H']
MK8_AXES = {'y': (40, 72, 64, 1, 9, 7, 'ty', 'h', 'sy'), 'x': (36, 68, 60, 0, 8, 6, 'tx', 'w', 'sx')}   # translation, size, scale: offsets, targets, keys


def mk8_minimap(raw, size, log, what, r=None):
    """PEANUTS(personal build fold13): Common/Mush/UI.bin, the mini-map's place. Its MMIU table (course x 11 screen modes, 20 bytes: scale, x, y, icon scale,
    alpha) is what the race pages copy to rc_TvMap_00's RootPane each race (0x533368 -> 0x532c54 / 0x532c74 setScale / setTranslate, also 0x53646c and
    0x54cb44); L_TVMap, its part in rc_RaceView_Cmn_00, stays at (0,0). A map at the right side (x >= 0.19 x 1280: 1P (455,-40) / (455,-190), battle 1P
    (458,-60..)) goes to the corner, as rc_RaceView_Cmn_00's corner panes do: x + (W - 1280) / 2 on a wider layer, y - (H - 720) / 2 on a taller one (every
    such map sits below the centre). The split-screen maps at x = 0 stay, and so does the hidden entry off the screen (640,640). (new bytes, entries changed)"""
    if raw[:4] != b'IUIU' or len(raw) < 0x24: raise Error(f'{what}: not a UI.bin (IUIU)')
    W_, H_ = hud_fill.size_of(size)
    dx, dy = (W_ - 1280) / 2.0, (H_ - 720) / 2.0
    n, hsz = struct.unpack_from('<HH', raw, 8)
    out = bytearray(raw); changed = 0
    for s in range(n):
        seen = changed   # fold13u (review): each section's own count in its log line
        so = hsz + struct.unpack_from('<I', raw, 0x10 + 4 * s)[0]
        if raw[so:so + 4] != b'MMIU': continue
        cols, rows = struct.unpack_from('<HH', raw, so + 4); base = so + 0x10
        if cols != 11 or base + 20 * cols * rows > len(raw): raise Error(f'{what}: MMIU {cols}x{rows}: not the 11 screen modes of 4.0.1')
        for k in range(cols * rows):
            o = base + 20 * k
            x, y = struct.unpack_from('<ff', raw, o + 4)
            if x < ((r.at[1] / 1280) if r and r.at else MK8_THR) * 1280 or abs(y) > 360: continue
            struct.pack_into('<ff', out, o + 4, x + dx, y - dy if y < 0 else y + dy); changed += 1
        log.append(f'  {what}: mini-map MMIU {rows} courses x {cols} modes: {changed - seen} side maps by ({dx:+.0f}, {-dy:+.0f})')
    return bytes(out), changed




def mk8(raw, size, log, what, ru=None):
    """A SARC of Yaz0 layout archives (Mario Kart 8 Deluxe's UI/cmn/race.sarc) for the layer size (a height, or (W, H)) and the profile's rules
    (hud_fill.Rules): (new bytes, number of panes changed); fold13: Common/Mush/UI.bin, mk8_minimap"""
    ru = ru or hud_fill.Rules()
    fy_, fx_ = ((ru.at[0] / 720), (ru.at[1] / 1280)) if ru.at else (MK8_THR, MK8_THR)
    if raw[:4] == b'IUIU': return mk8_minimap(raw, size, log, what, ru)
    if raw[:4] != b'SARC' or raw[6:8] != b'\xff\xfe': raise Error(f'{what}: not a little-endian SARC')
    W_, H_ = hud_fill.size_of(size)
    k_h, k_w = H_ / 720.0, W_ / 1280.0
    hl = struct.unpack_from('<H', raw, 4)[0]; doff = struct.unpack_from('<I', raw, 12)[0]; cnt = struct.unpack_from('<H', raw, hl + 6)[0]
    nodes = [list(struct.unpack_from('<IIII', raw, hl + 12 + 16 * i)) for i in range(cnt)]
    members = sarc_list(raw)
    dec, info = {}, {}
    for n, a, z in members:   # every member is a Yaz0 layout archive; its FLYT is found by its signature
        if raw[a:a + 4] != b'Yaz0': continue
        d = bytearray(yaz0_decode(raw[a:z])); dec[n] = d
        fls = [(x, y) for _m, x, y in sarc_list(d) if d[x:x + 4] == b'FLYT'] if d[:4] == b'SARC' else []
        if fls:
            fl = bytes(d[fls[-1][0]:fls[-1][1]]); ps, wh, _e = lyt_panes(fl, 0)
            info[n[:-4]] = (fl, ps, wh)
    scr = mk8_screen_layouts(info)
    in_sarc = set(info); parts = {}

    def sub(p):   # the layout of a part of this archive (its panes and children), for content_box
        ln = p.get('layout')
        if ln not in info: return None
        if ln not in parts:
            sk = {}
            for k, q in enumerate(info[ln][1]): sk.setdefault(q['parent'], []).append(k)
            parts[ln] = (info[ln][1], sk)
        return parts[ln]
    for _fl, _ps, _wh in info.values():   # every part pane knows the layout it shows
        pm = dict(mk8_parts(_fl))
        for q in _ps:
            if q['kind'] == 'prt1': q['layout'] = pm.get(q['name'])
    log.append(f'  screen-space layouts ({len(scr)}): ' + ' '.join(sorted(scr)))
    datas = []; changed = 0
    for i, (n, a, z) in enumerate(members):
        r = raw[a:z]; lay = n[:-4]
        if lay not in scr: datas.append(r); continue
        d = dec[n]; fs = [(x, y, bytes(d[x:x + 4])) for _m, x, y in sarc_list(d)]
        fx, fy = [(x, y) for x, y, m in fs if m == b'FLYT'][0]
        fl = bytes(d[fx:fy]); ps = info[lay][1]   # fold13: the panes read above (each part knows its layout)
        move_ok = ru.is_edge(lay); plans = []
        if H_ != 720:
            dropped = []; tmap = {}
            blocks = []; plans.append(('y', tmap) + mk8_plan(fl, ps, info[lay][2], in_sarc, move_ok, dropped, tmap, k_h, sub, blocks, fy_, ru.hold))
            for t in blocks: log.append(f'  {lay}: block along y, {t}')
            if dropped: log.append(f'  {lay}: lists left in place: ' + ' '.join(dropped))
        if W_ != 1280:   # fold13: the sides of a wider layer
            dropped = []; tmap = {}
            blocks = []; plans.append(('x', tmap) + mk8_plan_x(fl, ps, info[lay][2], in_sarc, move_ok, dropped, tmap, k_w, sub, blocks, fx_, ru.hold))
            for t in blocks: log.append(f'  {lay}: block along x, {t}')
            if dropped: log.append(f'  {lay}: lists left in place along x: ' + ' '.join(dropped))
        if not any(mv or gr or sc for _ax, _t, mv, gr, sc in plans): datas.append(r); continue
        for ax, tmap, moves, grows, scales in plans:
            t_off, s_off, c_off, t_tgt, s_tgt, c_tgt, t_key, s_key, c_key = MK8_AXES[ax]
            dname, hname, sname = {}, {}, {}
            for k, dv in moves.items():
                p = ps[k]; struct.pack_into('<f', d, fx + p['d'] + t_off, p[t_key] + dv); dname[p['name']] = dv
                log.append(f"  {lay}: {p['kind']} {p['name']} {ax} {p[t_key]:.0f} -> {p[t_key] + dv:.0f}")
            for k, nh in grows.items():
                p = ps[k]; struct.pack_into('<f', d, fx + p['d'] + s_off, nh); hname[p['name']] = nh / p[s_key]
                log.append(f"  {lay}: {p['kind']} {p['name']} {s_key} {p[s_key]:.0f} -> {nh:.0f}")
            for k, ns in scales.items():
                p = ps[k]; struct.pack_into('<f', d, fx + p['d'] + c_off, ns); sname[p['name']] = ns / p[c_key]
                log.append(f"  {lay}: {p['kind']} {p['name']} scale {ax} {p[c_key]:.2f} -> {ns:.2f}")
            changed += len(moves) + len(grows) + len(scales)

            def fn_of(name, tgt, t_tgt=t_tgt, s_tgt=s_tgt, c_tgt=c_tgt, tmap=tmap, dname=dname, hname=hname, sname=sname):
                if tgt == t_tgt and name in tmap: return tmap[name]
                if tgt == t_tgt and name in dname: return lambda v, x=dname[name]: v + x
                if tgt == s_tgt and name in hname: return lambda v, x=hname[name]: v * x
                if tgt == c_tgt and name in sname: return lambda v, x=sname[name]: v * x
                return None
            for x, y, m in fs:
                if m != b'FLAN': continue
                for name, tgt, old, new in scale_keys(d, x, y, '<', fn_of, (t_tgt, c_tgt, s_tgt)):
                    log.append(f'    anim {name} {TARGET[tgt]} {[round(v, 2) for v in old]} -> {[round(v, 2) for v in new]}')
        enc = reencode(r, d, f'{what}:{n}')
        datas.append(enc)
        log.append(f'  {lay}: {len(r)} -> {len(enc)} bytes')
    out = bytearray(raw[:doff]); pos = 0; blob = bytearray()   # the outer SARC rebuilt: the same header, SFAT order and names, data at 0x80
    for i, dd in enumerate(datas):
        pos = (pos + 0x7f) & ~0x7f
        blob += b'\0' * (pos - len(blob)); blob += dd
        nodes[i][2], nodes[i][3] = pos, pos + len(dd); pos += len(dd)
    for i, nd in enumerate(nodes): struct.pack_into('<IIII', out, hl + 12 + 16 * i, *nd)
    out += blob
    struct.pack_into('<I', out, 8, len(out))
    log.append(f'  {what}: {len(raw)} -> {len(out)} bytes')
    return bytes(out), changed


ENGINES = {'botw': botw, 'mk8': mk8}


# ---- fold14: Mario Kart 8 Deluxe's hud_pane rows (the HUD placed live, dm/host/hud_anchor.h) ----

# The layouts 4.0.1's main names in a getter `adrp x0 / add x0 / ret` (a page or control class's layout: loaded by itself, or a part it looks up by name;
# rows under both names cost nothing but room): read with capstone in main 4.0.1. The race views (rc_RaceView_*P*, chosen by name at
# 0x5479ac..0x548d50) and every layout no other one uses are calculated by themselves too.
MK8_OWN = ('am_GetWin_00', 'am_Window_00', 'bt_TitleLoading_00', 'cm_L_Scroll_List_BG', 'cm_LoadPlayerList_00', 'cm_Page_Cursor', 'cm_Page_Dialog',
           'cm_Page_Dummy', 'cm_Page_Fader', 'cm_Page_FaderPause', 'cm_Page_PartsCursor', 'cm_ScrollList_Slct_00', 'cm_UnderBase_00', 'mn_Background_00',
           'mn_BattleCourseSlct_00', 'mn_CompeData', 'mn_CompeInfo_00', 'mn_FriendInfo_00', 'mn_GhostSlct_00', 'mn_GrprClassSlct_00', 'mn_GrprCupSlct_00',
           'mn_ItemSwitch_00', 'mn_LABOToyCon_00', 'mn_L_BlurBG_00', 'mn_L_CharaWin_00', 'mn_L_WiFiLobbyListWin_00', 'mn_MiiSlct_00', 'mn_ModeSlct_00',
           'mn_Page_Credit', 'mn_Page_Dialog_Catalog', 'mn_Page_Dialog_Movie', 'mn_Page_Dialog_Shop', 'mn_Page_WiFi_Matching', 'mn_Page_WiFi_MiiComment',
           'mn_RaceStart_00', 'mn_ScrollList_CompeIcon_00', 'mn_ScrollList_Ghost_00', 'mn_ScrollList_List_00', 'mn_ScrollList_PlayerData_00',
           'mn_TeamSlctNX_00', 'mn_TitleScene_00', 'mn_TopMenuNX_00', 'mn_WifiCourseRoulette_00', 'mn_WifiCourseSlct_00', 'mn_WifiModeSlct_00',
           'mn_WifiTop_00', 'rc_Intro_00', 'rc_Page_RaceReplay_Award', 'rc_Page_RaceTAResult', 'rc_Page_RaceTelop', 'rc_Page_TitleRace',
           'rc_Page_WatchRace', 'rc_Pause_Cmn_00', 'rc_RaceView_Cmn_00', 'tv_Page_TheaterMenu', 'tv_Page_TheaterNext', 'tv_Page_TheaterRace')


# The layout archives of 4.0.1 (UI/cmn/tv_result.sarc repeats eight of race.sarc's layouts byte for byte; filter.sarc holds no layout)
MK8_ARCHIVES = tuple(f'UI/cmn/{n}.sarc' for n in ('race', 'common', 'menu', 'tv', 'ending', 'am', 'bgm_player'))


def mk8_explode(b, tag=''):
    """({path: FLYT or FLAN bytes}, {layout: FLYT bytes}) of an archive of Yaz0 layout archives; a layout's animations are the FLANs of its own .szs"""
    out, info = {}, {}
    for n, a, z in sarc_list(b):
        if b[a:a + 4] != b'Yaz0': continue
        d = yaz0_decode(b[a:z]); lay = n[:-4]
        if d[:4] != b'SARC': continue
        k = 0
        for _m, x, y in sarc_list(d):
            if d[x:x + 4] == b'FLYT': out[f'{tag}{n}/blyt/{lay}'] = bytes(d[x:y]); info[lay] = bytes(d[x:y])
            elif d[x:x + 4] == b'FLAN': out[f'{tag}{n}/anim/{lay}_{k}'] = bytes(d[x:y]); k += 1
    return out, info


# the TV / replay copies of the race HUD (UI/cmn/tv.sarc), edge layouts for the live rows only: the overlay pack never had tv.sarc, so the profile's
# hud_edge rows (the overlay's rules, test_profiles_hold_what_the_code_had) stay as they were
MK8_TV_EDGE = ('tv_Highlight_00*', 'tv_Control_00*', 'tv_Intro_00*')
# layouts left without rows, for the plan's size (a column of NX_PROFILES, build.gradle: one Java string of at most 65,535 bytes for every profile): the
# hidden sound test and the staff roll's movie page, full-screen pictures only
MK8_UNKEYED = ('bgm_SoundTest_01', 'mn_Page_Credit')


def mk8_live(raws, ru=None, own=MK8_OWN, log=None):
    """{(layout, 'parent/pane'): set(actions)}: what the mk8 engine does to the layout archives (one raw, or a list: UI/cmn/race.sarc, menu.sarc...) on a
    1280x1152 and a 2240x720 layer, as the stub's keys. dm/tools/hud_anchor_rows.py's comparison, run on each .szs with its own animations (the inner
    files have no names: by folder, every animation of an archive would go to every layout with a pane of that name), then each row moved up to the
    layouts the game calculates: a part's panes are worked out under the name of the layout holding it, its root's children under the part pane's name
    (hud_inventory.py's rule), a move only through a part placed over the whole frame (at (0, 0), scale 1, the same size: what the engine takes for
    screen space), a stretch through any part. A part pane is never stretched whole (fold15: its pictures are; a fade's loading icons, a content part). Left out: a translation along an axis whose frame is not 1280 x 720
    (the split-screen views 640 x 720, 640 x 360, 424 x 360: the stub adds half the layer's growth of a 1280 x 720 frame, twice what such a frame grows
    by), and a split-screen divider's move along x (the engine puts it at its fraction of the width, not at an edge)"""
    import hud_anchor_rows as R
    ru = ru or hud_fill.Rules(); log = log if log is not None else []
    if isinstance(raws, (bytes, bytearray)): raws = [raws]
    orig, info, tall, wide = {}, {}, {}, {}
    for i, raw in enumerate(raws):
        o, inf = mk8_explode(raw, f'{i}:')
        for lay in inf:
            if lay in info: raise Error(f'{lay}: in two archives')
        orig.update(o); info.update(inf)
        tall.update(mk8_explode(mk8(raw, R.TALL, [], f'archive {i}', ru)[0], f'{i}:')[0])
        wide.update(mk8_explode(mk8(raw, R.WIDE, [], f'archive {i}', ru)[0], f'{i}:')[0])
    acts = R.actions(orig, tall, wide, log)
    drop_x, drop_y, lines, size = set(), set(), set(), {}
    for lay, fl in info.items():
        ps, wh, _e = lyt_panes(fl, 0); size[lay] = wh
        if abs(wh[0] - 1280) > 0.5: drop_x.add(lay)
        if abs(wh[1] - 720) > 0.5: drop_y.add(lay)
        par = {i: (ps[p['parent']]['name'] if p['parent'] >= 0 else '') for i, p in enumerate(ps)}
        lines |= {(lay, par[i] + '/' + p['name']) for i, p in enumerate(ps) if p['kind'] == 'pic1' and p['w'] <= 8 and p['h'] >= 0.95 * wh[1] and abs(p['tx']) >= 1}
    users, placed = {}, set()
    for host, fl in info.items():
        ps, _wh, _e = lyt_panes(fl, 0); pm = dict(mk8_parts(fl)); ab = mk8_absolute(ps)
        for i, p in enumerate(ps):
            ln = pm.get(p['name']) if p['kind'] == 'prt1' else None
            if ln not in info: continue
            users.setdefault(ln, []).append((host, p['name']))
            if abs(ab[i][0]) < 1 and abs(ab[i][1]) < 1 and abs(ab[i][2] - 1) < 1e-3 and abs(ab[i][3] - 1) < 1e-3 and size[ln] == size[host]: placed.add((host, p['name']))
    out = {}

    def add(lay, key, a):
        if (lay, key) in out and out[(lay, key)] != a:
            log.append(f'[warn] {lay} {key}: {sorted(out[(lay, key)])} and {sorted(a)} from two parts: left out'); out[(lay, key)] = None; return
        if (lay, key) not in out: out[(lay, key)] = a

    def put(lay, key, a, seen):
        if lay in seen: return
        if lay in own or lay not in users: add(lay, key, a)
        pa, _s, pn = key.partition('/')
        for host, part in users.get(lay, ()):
            b = a if (host, part) in placed else a & STRETCH   # fold15: a stretch is the picture's own, wherever its part is; a move only through a part over the frame
            if b: put(host, (part if pa == 'RootPane' else pa) + '/' + pn, b, seen | {lay})
    STRETCH = frozenset({'stretch_x', 'stretch_y'})
    parts = {(lay, p['name']) for lay, fl in info.items() for p in lyt_panes(fl, 0)[0] if p['kind'] == 'prt1'}
    for (lay, key), a in sorted(acts.items()):
        a = set(a)
        if (lay, key.partition('/')[2]) in parts and a & STRETCH:   # fold15: a part is not stretched whole (its corner elements, its children, a content part
            log.append(f'{lay} {key}: a part, not stretched whole (its pictures are)'); a -= STRETCH   # such as ed_TotalResult_Team): its own pictures are
        if lay in drop_x or (lay, key) in lines: a -= {'left', 'right', 'auto_x'}
        if lay in drop_y: a -= {'up', 'down', 'auto_y'}
        if a: put(lay, key, frozenset(a), frozenset())
    return mk8_merge({k: set(v) for k, v in out.items() if v}, info, own)


def mk8_tree(info, own=MK8_OWN):
    """[(key, kind, parent index or -1)] of every pane the game calculates: the layouts it loads as their own (own, or held by no other), each part opened
    under the holder's name, its root's children under the part pane's name (mk8_live's keys)"""
    users = {ln for fl in info.values() for _p, ln in mk8_parts(fl)}; out = []

    def walk(lay, host, part, at, depth):
        fl = info[lay]; ps, _wh, _e = lyt_panes(fl, 0); pm = dict(mk8_parts(fl)); mine = {}
        for i, p in enumerate(ps):
            if p['parent'] < 0 and part is not None: mine[i] = at; continue
            par = ps[p['parent']] if p['parent'] >= 0 else None
            pn = '' if par is None else part if (par['parent'] < 0 and part is not None) else par['name']
            out.append(((host, pn + '/' + p['name']), p['kind'], -1 if par is None else mine[p['parent']])); mine[i] = len(out) - 1
            if p['kind'] == 'prt1' and pm.get(p['name']) in info and depth < 6: walk(pm[p['name']], host, p['name'], mine[i], depth + 1)
    for lay in info:
        if lay in own or lay not in users: walk(lay, lay, None, -1, 0)
    return out


def mk8_merge(rows, info, own=MK8_OWN):
    """rows with the children of a null or part pane folded into one row on that pane, where every one of its children (in every pane of its key) has
    the same plain move (up down left right, no auto, no stretch) and no pane of a child's key sits elsewhere (a layout's root is left: its children
    keep their rows): the stub adds the move to the parent's
    matrix and its children's matrices follow (theirs is the parent's times their own), the same result in fewer rows (the plan is a string of
    NX_PROFILES, build.gradle: at most 65,535 bytes for every profile's columns)"""
    tree = mk8_tree(info, own); kids, at = {}, {}
    for i, (k, _kind, par) in enumerate(tree):
        at.setdefault(k, []).append(i)
        if par >= 0: kids.setdefault(par, []).append(i)
    r = dict(rows); plain = lambda a: bool(a) and a <= {'up', 'down', 'left', 'right'}
    again = True
    while again:
        again = False
        for k, inst in at.items():
            if k in r or any(tree[i][1] not in ('pan1', 'prt1') or tree[i][2] < 0 or not kids.get(i) for i in inst): continue   # not a layout's root
            ck = {tree[c][0] for i in inst for c in kids[i]}; acts = {frozenset(r.get(c, ())) for c in ck}
            if len(ck) < 2 or len(acts) != 1 or not plain(set(next(iter(acts)))): continue   # one row for several, never a row for one
            if any(tree[m][2] not in inst for c in ck for m in at[c]): continue
            for c in ck: del r[c]
            r[k] = set(next(iter(acts))); again = True
    return r


if __name__ == '__main__':   # fold14: hud_fill_games.py mk8-rows <romfs> --build <main build> [--game ID]: the hud_pane rows of mk8_live
    import argparse, sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'games'))
    ap = argparse.ArgumentParser(description="Mario Kart 8 Deluxe's hud_pane rows (the HUD placed live) from UI/cmn/race.sarc and the profile's rules")
    ap.add_argument('cmd', choices=['mk8-rows']); ap.add_argument('romfs'); ap.add_argument('--build', required=True)
    ap.add_argument('--game', default='0100152000022000')
    ap.add_argument('--archive', action='append', help='a layout archive under the RomFS (repeatable; default MK8_ARCHIVES, those present)')
    a = ap.parse_args()
    import game
    g = game.load(a.game); lg = []
    paths = a.archive or [p for p in MK8_ARCHIVES if (Path(a.romfs) / p).is_file()]
    lg += [f'missing in this RomFS: {p}' for p in MK8_ARCHIVES if not a.archive and p not in paths]
    ru = hud_fill.rules(g)
    if ru.edge is not None: ru.edge = list(ru.edge) + [e for e in MK8_TV_EDGE if e not in ru.edge]
    rows = mk8_live([(Path(a.romfs) / p).read_bytes() for p in paths], ru, log=lg)
    for line in lg: print('# ' + line)
    for (lay, key), s in sorted(rows.items()):
        if lay not in MK8_UNKEYED: print(f'hud_pane\t{a.build}\t{lay}\t{key}\t{",".join(sorted(s))}')
