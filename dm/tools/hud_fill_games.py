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
Validated on a Galaxy Z Fold (layer height 1152); the rules are the height's, the lists of layouts are the games' own."""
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
        p['tx'] = struct.unpack_from(e + 'f', b, p['d'] + 36)[0]; p['vis'] = b[p['d']] & 1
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


def reencode(raw, dec, what):
    new = yaz0_encode(bytes(dec), raw[8:12])
    if yaz0_decode(new) != bytes(dec): raise Error(f'{what}: the Yaz0 frame does not read back')
    return new


# ---- Zelda: Breath of the Wild ----

BOTW_THRESH = 140.0
BOTW_MEMBER = 'Layout/Common.sblarc'
BOTW_HUD = ('MainScreen_00', 'MainScreenMS_00', 'MainScreenHeartIchigekiDLC_00', 'MainShortCut_00', 'DoCommand_00', 'Rupee_00', 'KologNum_00',
            'AkashiNum_00', 'MamoNum_00', 'Time_00', 'SousaGuide_00', 'EnergyMeterDLC_00', 'MainHardMode_00', 'WolfLinkHeartGauge_00',
            'MessageTipsRunTime_00', 'MainHorse_00')   # MainScreen3D_00 (placed by code), messages and menus left on purpose


def botw_plan(ps, hud, dy, q):
    """({pane: dy}, {pane: new h}, [skipped]) of one layout"""
    kids = {}
    for i, p in enumerate(ps): kids.setdefault(p['parent'], []).append(i)
    shift, resize, skipped = {}, {}, []

    def visit(i, base):
        p = ps[i]; ay = base + p['ty']; ch = kids.get(i, [])
        if p['kind'] in ('pic1', 'wnd1') and 700 <= p['h'] <= 1300 and p['w'] >= 400 and abs(ay) < 1:
            if 'Capture' in p['name']: skipped.append(f"{p['name']} {p['w']:.0f}x{p['h']:.0f} (capture, not resized)")
            else: resize[i] = p['h'] * q
            return
        if not hud:
            for k in ch: visit(k, ay)
            return
        if p['kind'] == 'pan1' and abs(p['tx']) < 20 and abs(p['ty']) < 20 and ch:   # a null pane at about its parent's centre: look inside
            for k in ch: visit(k, ay)
            return
        if abs(ay) >= BOTW_THRESH:
            if not p['vis']: skipped.append(f"{p['name']} y {ay:.0f} (hidden, left)"); return
            shift[i] = dy if ay > 0 else -dy
        # a pane near the centre: it and its children stay together
    visit(kids[-1][0], 0.0)
    for i in list(shift):   # a column: a visible sibling at the same x on the same side follows (the champion icons under the hearts)
        for k in kids.get(ps[i]['parent'], []):
            if k not in shift and k not in resize and abs(ps[k]['tx'] - ps[i]['tx']) < 1 and ps[k]['vis'] and ps[k]['ty'] * shift[i] > 0: shift[k] = shift[i]
    return shift, resize, skipped


def botw_blarc(b, height, log):
    """The decompressed Common SARC (a bytearray) edited in place for the layer height: number of panes changed"""
    dy = (height - 720) / 2.0; q = height / 720.0
    ents = sarc_list(b); changed = 0
    for n, a, _z in ents:
        if not (n.startswith('blyt/') and n.endswith('.bflyt')): continue
        lay = n[5:-6]
        if lay.startswith('Pa'): continue   # parts: placed by the layouts that use them
        ps, wh, e = lyt_panes(b, a)
        if wh != (1280.0, 720.0): log.append(f'  {lay}: lyt1 {wh}, left'); continue
        # fold12: the layout's frame is the taller layer's (lyt1 1280 x height), as the Fold's working pack had it: the code draws the 2D layers
        # 360 * tall high (aspect_plan page_ldp_h360 / page_ldr_h360), and the frame follows
        l1 = b.index(b'lyt1', a); struct.pack_into(e + 'f', b, l1 + 16, float(height)); changed += 1
        shift, resize, skipped = botw_plan(ps, lay in BOTW_HUD, dy, q)
        if not (shift or resize or skipped): continue
        dy_by, sh_by = {}, {}
        for i, d in sorted(shift.items()):
            p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + 40, p['ty'] + d); dy_by[p['name']] = d
            log.append(f"  {lay}: {p['kind']} {p['name']} y {p['ty']:.0f} -> {p['ty'] + d:.0f}")
        for i, nh in sorted(resize.items()):
            p = ps[i]; struct.pack_into(e + 'f', b, p['d'] + 72, nh); sh_by[p['name']] = nh / p['h']
            log.append(f"  {lay}: {p['kind']} {p['name']} h {p['h']:.0f} -> {nh:.0f}")
        for t in skipped: log.append(f'  {lay}: skipped {t}')
        changed += len(shift) + len(resize)

        def fn_of(name, tgt):
            if tgt == 1 and name in dy_by: return lambda v, d=dy_by[name]: v + d
            if tgt == 9 and name in sh_by: return lambda v, k=sh_by[name]: v * k
            return None
        for n2, a2, z2 in ents:
            if not (n2.startswith('anim/' + lay + '_') and n2.endswith('.bflan')): continue
            for name, tgt, old, new in scale_keys(b, a2, z2, e, fn_of, (1, 9)):
                log.append(f"    anim {n2[5:]} {name} {'TY' if tgt == 1 else 'H'} {[round(v) for v in old]} -> {[round(v) for v in new]}")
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


def botw(raw, height, log, what):
    """Pack/Bootup.pack (or Common.sblarc itself, a Yaz0 file) for the layer height: (new bytes, number of panes changed)"""
    if raw[:4] == b'Yaz0':
        b = bytearray(yaz0_decode(raw)); n = botw_blarc(b, height, log)
        return reencode(raw, b, what), n
    ents = {nm: (a, z) for nm, a, z in sarc_list(raw)}
    if BOTW_MEMBER not in ents: raise Error(f'{what}: no {BOTW_MEMBER} in it')
    a, z = ents[BOTW_MEMBER]; inner = raw[a:z]
    b = bytearray(yaz0_decode(inner)); n = botw_blarc(b, height, log)
    new = reencode(inner, b, what + ':' + BOTW_MEMBER)
    out = repack(raw, BOTW_MEMBER, new)
    log.append(f'  {BOTW_MEMBER}: {len(inner)} -> {len(new)} bytes, {what} {len(raw)} -> {len(out)} bytes')
    return out, n


# ---- Mario Kart 8 Deluxe ----

MK8_THR = 0.19
MK8_MOVE = ('rc_RaceView_', 'rc_L_Timer_00', 'rc_Highlight_00', 'rc_Control_00', 'rc_L_WatchGameLiveText_00', 'rc_Intro_00',
            'rc_L_RaceInfo_00', 'rc_TitleSceneWait_00', 'rc_L_RTGO_00', 'rc_L_RTFinish_00')   # the race HUD; pause menus and results get their backgrounds only


def mk8_parts(fl):
    """(part pane, layout it shows) of every prt1 of a BFLYT (the last xx_Name string after the pane's data)"""
    nsec = struct.unpack_from('<H', fl, 16)[0]; o = struct.unpack_from('<H', fl, 6)[0]; res = []
    for _ in range(nsec):
        m = fl[o:o + 4]; sz = struct.unpack_from('<I', fl, o + 4)[0]
        if m == b'prt1':
            pname = fl[o + 12:o + 36].split(b'\0')[0].decode('latin1')
            s = re.findall(rb'[a-z]{2}_[A-Za-z0-9_]+', fl[o + 8 + 76:o + sz])
            res.append((pname, s[-1].decode() if s else '?'))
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


def mk8_plan(fl, ps, wh, in_sarc, move_ok, dropped, tymap, k_h):
    """({pane: TY delta}, {pane: new h}, {pane: new scale y}) of one screen-space layout; tymap gets the TY key rule of each moved pane"""
    W, H = wh
    thr, dy = MK8_THR * H, (k_h - 1) / 2 * H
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


TARGET = ['TX', 'TY', 'TZ', 'RX', 'RY', 'RZ', 'SX', 'SY', 'W', 'H']


def mk8(raw, height, log, what):
    """UI/cmn/race.sarc for the layer height: (new bytes, number of panes changed)"""
    if raw[:4] != b'SARC' or raw[6:8] != b'\xff\xfe': raise Error(f'{what}: not a little-endian SARC')
    k_h = height / 720.0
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
    in_sarc = set(info)
    log.append(f'  screen-space layouts ({len(scr)}): ' + ' '.join(sorted(scr)))
    datas = []; changed = 0
    for i, (n, a, z) in enumerate(members):
        r = raw[a:z]; lay = n[:-4]
        if lay not in scr: datas.append(r); continue
        d = dec[n]; fs = [(x, y, bytes(d[x:x + 4])) for _m, x, y in sarc_list(d)]
        fx, fy = [(x, y) for x, y, m in fs if m == b'FLYT'][0]
        fl = bytes(d[fx:fy]); ps, wh, _e = lyt_panes(fl, 0)
        dropped = []; tymap = {}
        moves, grows, scales = mk8_plan(fl, ps, info[lay][2], in_sarc, any(lay.startswith(m) for m in MK8_MOVE), dropped, tymap, k_h)
        if dropped: log.append(f'  {lay}: lists left in place: ' + ' '.join(dropped))
        if not (moves or grows or scales): datas.append(r); continue
        dname, hname, sname = {}, {}, {}
        for k, dv in moves.items():
            p = ps[k]; struct.pack_into('<f', d, fx + p['d'] + 40, p['ty'] + dv); dname[p['name']] = dv
            log.append(f"  {lay}: {p['kind']} {p['name']} y {p['ty']:.0f} -> {p['ty'] + dv:.0f}")
        for k, nh in grows.items():
            p = ps[k]; struct.pack_into('<f', d, fx + p['d'] + 72, nh); hname[p['name']] = nh / p['h']
            log.append(f"  {lay}: {p['kind']} {p['name']} h {p['h']:.0f} -> {nh:.0f}")
        for k, ns in scales.items():
            p = ps[k]; struct.pack_into('<f', d, fx + p['d'] + 64, ns); sname[p['name']] = ns / p['sy']
            log.append(f"  {lay}: {p['kind']} {p['name']} scale y {p['sy']:.2f} -> {ns:.2f}")
        changed += len(moves) + len(grows) + len(scales)

        def fn_of(name, tgt):
            if tgt == 1 and name in tymap: return tymap[name]
            if tgt == 1 and name in dname: return lambda v, x=dname[name]: v + x
            if tgt == 9 and name in hname: return lambda v, x=hname[name]: v * x
            if tgt == 7 and name in sname: return lambda v, x=sname[name]: v * x
            return None
        for x, y, m in fs:
            if m != b'FLAN': continue
            for name, tgt, old, new in scale_keys(d, x, y, '<', fn_of, (1, 7, 9)):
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
