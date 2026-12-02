#!/usr/bin/env python3
# PEANUTS(personal build fold14) prototype (heuristic: edge / full-screen panes from the files, then dm/tools/hud_trace_report.py confirms in game)
"""Prototype: inventory of every nn::ui2d layout of a RomFS and what the game profile's HUD rules cover.

  hud_inventory.py <romfs> --game <ID> [--main <decompressed main>] [--member <path in romfs>]... [--tsv out.tsv]

Walks every file of the RomFS (Yaz0 / SARC nested, hud_anchor_rows.explode), lists each BFLYT (lyt1 name and size, panes, panes at an edge
(absolute |y| >= TY or |x| >= TX, from the pane chain, or reached by an animation key), full-screen pictures/windows), its BFLANs and the part
layouts it places (prt1), then compares with the profile: hud_edge (layouts the engine moves), hud_pane rows (what the live stub moves), and with
the main NSO's strings (layouts the code names). Prints the layouts with edge / full-screen panes the rules leave alone, most likely seen first.
"""
import argparse, os, re, struct, sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS)); sys.path.insert(0, str(TOOLS.parent / 'games'))
sys.modules.setdefault('hud_fill', __import__('hud_fill'))
import hud_fill  # noqa
from hud_anchor_rows import explode, lyt1_name, keys  # noqa

PANES = {b'pan1', b'pic1', b'txt1', b'wnd1', b'bnd1', b'prt1', b'ali1', b'scr1'}

# category: (regex on the layout name, weight, label). The weight is how likely the player sees it in normal play.
CATS = [
    (r'^Pa(?=[A-Z_])', 1, 'part'),
    (r'^(MainScreen|MainShortCut|MainHorse|MainHardMode|MainDungeon|DoCommand|Rupee|KologNum|AkashiNum|MamoNum|KeyNum|Time_|SousaGuide|EnergyMeter|WolfLink|PlayerStatus|BossGauge|EnemyGauge|MiniGame|DLCSinJu)', 9, 'HUD'),
    (r'(Location|PlaceName|AreaName|FieldName|DemoName)', 8, 'nom de lieu/titre'),
    (r'^(AppMap|Map|MiniMap)', 8, 'carte'),
    (r'(Pouch|Weapon|Inventory|PauseMenu|ShortCut|Equip)', 8, 'inventaire/armes'),
    (r'^(Message|Talk|Dialog|Balloon|Subtitle|Telop|KeyBorad)', 8, 'dialogue'),
    (r'^(App|Pause|Option|System|Save|Load|Shop|Title|GameOver|Fade|Loading|Demo|StaffRoll|Thanks|Seek|ControllerWindow|AmiiboWindow|DLC|ReadyGo|LastComplete|HardMode|ChangeController|HomeMenu|ErrorViewer)', 5, 'menu/ecran'),
]


def secs(b):
    e = '>' if b[4:6] == b'\xfe\xff' else '<'
    n = struct.unpack_from(e + 'H', b, 16)[0]; o = struct.unpack_from(e + 'H', b, 6)[0]
    for _ in range(n):
        m = bytes(b[o:o + 4]); sz = struct.unpack_from(e + 'I', b, o + 4)[0]
        yield m, o, sz, e
        o += sz


def parse(b):
    """panes (name, kind, parent, tx, ty, sx, sy, w, h, vis, part), lyt1 (w, h)"""
    ps = []; stack = [-1]; last = -1; wh = None
    for m, o, sz, e in secs(b):
        if m == b'lyt1': wh = struct.unpack_from(e + '2f', b, o + 12)
        elif m in PANES:
            d = o + 8
            name = bytes(b[d + 4:d + 28]).split(b'\0')[0].decode('latin1')
            tx, ty = struct.unpack_from(e + '2f', b, d + 36); sx, sy = struct.unpack_from(e + '2f', b, d + 60); w, h = struct.unpack_from(e + '2f', b, d + 68)
            part = ''
            if m == b'prt1':
                cnt = struct.unpack_from(e + 'I', b, d + 0x4c)[0]
                po = d + 0x4c + 12 + 0x28 * cnt
                if po < o + sz:
                    part = bytes(b[po:o + sz]).split(b'\0')[0].decode('latin1', 'replace')
            ps.append(dict(name=name, kind=m.decode(), parent=stack[-1], tx=tx, ty=ty, sx=sx, sy=sy, w=w, h=h, vis=b[d] & 1, part=part))
            last = len(ps) - 1
        elif m == b'pas1': stack.append(last)
        elif m == b'pae1': stack.pop()
    # absolute place and scale (rotation ignored)
    for p in ps:
        q = ps[p['parent']] if p['parent'] >= 0 else None
        if q is None: p['ax'], p['ay'], p['gx'], p['gy'] = p['tx'], p['ty'], p['sx'], p['sy']
        else:
            p['ax'] = q['ax'] + q['gx'] * p['tx']; p['ay'] = q['ay'] + q['gy'] * p['ty']
            p['gx'] = q['gx'] * p['sx']; p['gy'] = q['gy'] * p['sy']
    return ps, wh


def profile(gid):
    t = Path('/home/user/peanuts-native/dm/games') / gid / 'game.tsv'
    edge, rows, keys_, capture, members = set(), {}, set(), set(), []
    for ln in t.read_text().splitlines():
        f = ln.split('\t')
        if f[0] == 'hud_edge': edge |= set(' '.join(f[1:]).split())
        elif f[0] == 'hud_pane' and len(f) >= 5: rows.setdefault(f[2], {})[f[3]] = f[4]
        elif f[0] == 'hud_keys': keys_.add(f[1].split()[0])
        elif f[0] == 'hud_capture': capture |= set(' '.join(f[1:]).split())
        elif f[0] == 'hud_fill_layout': members += ' '.join(f[1:]).split()
    return edge, rows, keys_, capture, members


def category(name):
    for rx, w, lab in CATS:
        if re.search(rx, name): return w, lab
    return 3, 'autre'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('romfs'); ap.add_argument('--game', required=True); ap.add_argument('--main')
    ap.add_argument('--ty', type=float, default=140); ap.add_argument('--tx', type=float, default=250)
    ap.add_argument('--tsv'); ap.add_argument('--top', type=int, default=40)
    a = ap.parse_args()
    edge, rows, hkeys, capture, members = profile(a.game)

    files = {}
    root = Path(a.romfs)
    for dp, _dn, fn in os.walk(root, followlinks=True):
        for f in fn:
            p = Path(dp) / f
            with open(p, 'rb') as fh: head = fh.read(4)
            if head in (b'Yaz0', b'SARC', b'FLYT', b'FLAN'):
                explode(p.read_bytes(), str(p.relative_to(root)), files)
    flyt = {p: b for p, b in files.items() if b[:4] == b'FLYT'}
    flan = {p: b for p, b in files.items() if b[:4] == b'FLAN'}

    main_s = b''
    if a.main: main_s = Path(a.main).read_bytes()
    main_names = set(m.decode() for m in re.findall(rb'[A-Za-z0-9_]{3,63}', main_s)) if main_s else set()

    # every layout parsed once; parts are expanded into their hosts (the runtime tree: a part's panes are the prt1 pane's children)
    L = {}
    for path, b in flyt.items():
        base = path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        name = lyt1_name(b) or base
        ps, wh = parse(b)
        arc = path.rsplit('/', 2)[0]
        anims = sorted(p for p in flan if p.startswith(arc + '/') and p.rsplit('/', 1)[-1].startswith(base + '_'))
        ak = {}
        for an in anims:
            for (pn, t), v in keys(flan[an]).items():
                if t in (0, 1) and v: ak.setdefault((pn, t), []).extend(v)
        L[name] = dict(path=path, base=base, ps=ps, wh=wh, anims=anims, ak=ak)
        if base != name: L.setdefault(base, L[name])
    LANG = re.compile(r'_(JPja|KR|CN|TW|TH|USen|EUen|EUfr|EUde|EUit|EUes|EUru|EUnl|USfr|USes)$')

    def expand(lay, par_name, T, vis, depth, out, used, host=None, hanc=()):
        """flatten lay's panes under a host: entries with key 'parent/pane', absolute place and size, visibility, ancestors' keys"""
        if lay not in L or depth > 8: return
        used.add(lay)
        d = L[lay]; ps = d['ps']; ab = {}
        for i, p in enumerate(ps):
            if p['parent'] < 0:
                ab[i] = (T, vis, par_name if depth else '', host, list(hanc)); continue   # RootPane: the prt1 pane itself in a part
            (qx, qy, qgx, qgy), qv, qname, qent, qanc = ab[p['parent']]
            if p['parent'] == 0 and depth: pn = par_name
            else: pn = ps[p['parent']]['name']
            if p['parent'] == 0 and not depth: pn = 'RootPane'
            ax, ay = qx + qgx * p['tx'], qy + qgy * p['ty']; gx, gy = qgx * p['sx'], qgy * p['sy']
            v = qv and bool(p['vis']) and not LANG.search(p['name'])
            key = pn + '/' + p['name']
            at = abs(ay) >= a.ty or abs(ax) >= a.tx
            aed = False
            for t in (0, 1):
                for kv in d['ak'].get((p['name'], t), []):
                    if abs((qx if t == 0 else qy) + (qgx if t == 0 else qgy) * kv) >= (a.tx if t == 0 else a.ty): aed = True
            ent = dict(key=key, name=p['name'], kind=p['kind'], ax=ax, ay=ay, w=abs(p['w'] * gx), h=abs(p['h'] * gy), vis=v,
                       at=at, aed=aed and not at, anc=qanc, pat=(qent['at'] or qent['aed'] or qent['pat']) if qent else False, lay=lay)
            out.append(ent)
            ab[i] = ((ax, ay, gx, gy), v, None, ent, qanc + [key])
            if p['kind'] == 'prt1' and p['part']:
                expand(p['part'], p['name'], (ax, ay, gx, gy), v, depth + 1, out, used, ent, qanc + [key])

    used_as_part = set()
    for n, d in L.items():
        for p in d['ps']:
            if p['part']: used_as_part.add(p['part'])
    info = {}
    for name, d in L.items():
        if name != lyt1_name(flyt[d['path']]) and lyt1_name(flyt[d['path']]): continue
        ents = []; expand(name, '', (0.0, 0.0, 1.0, 1.0), True, 0, ents, set())
        lrows = rows.get(name, {})
        rk = set(lrows); rn = {k.split('/')[-1] for k in lrows}
        def cov(e):
            return any(k in rk for k in [e['key']] + e['anc'])
        def cov_name_only(e):
            return not cov(e) and any(k.split('/')[-1] in rn for k in [e['key']] + e['anc'])
        edge_p = [e for e in ents if e['vis'] and (e['at'] or e['aed']) and not e['pat']]
        full_p = [e for e in ents if e['vis'] and e['kind'] in ('pic1', 'wnd1') and e['w'] >= 1100 and e['h'] >= 600]
        miss_e = [e for e in edge_p if not cov(e)]
        miss_f = [e for e in full_p if not ('stretch' in lrows.get(e['key'], ''))]
        info[name] = dict(path=d['path'], base=d['base'], wh=d['wh'], n=len(ents), edge=edge_p, anim_edge=[e for e in edge_p if e['aed']],
                          full=full_p, anims=len(d['anims']), parts=sorted({p['part'] for p in d['ps'] if p['part']}),
                          rows=len(lrows), in_edge=name in edge, miss_e=[e['key'] + ('~' if cov_name_only(e) else '') for e in miss_e],
                          miss_f=[e['key'] for e in miss_f], is_part=name in used_as_part or d['base'] in used_as_part,
                          dead_rows=sorted(k for k in lrows if k not in {e['key'] for e in ents}),
                          in_main=(('LayoutMsg/' + name).encode() in main_s or name in main_names) if main_s else None)

    # parts used by which hosts
    hosts = {}
    for n, i in info.items():
        for pt in i['parts']: hosts.setdefault(pt, []).append(n)

    def score(n, i):
        w, lab = category(n)
        s = w * 10
        if i['in_main']: s += 30
        if ('LayoutMsg/' + n).encode() in main_s: s += 10
        if i['anims']: s += 5
        s += min(len(i['miss_e']), 20) + 3 * len(i['miss_f'])
        return s, lab

    out = []
    for n, i in info.items():
        s, lab = score(n, i)
        i['score'], i['cat'] = s, lab
        i['hosts'] = hosts.get(n, []) or hosts.get(i['base'], [])
        out.append((s, n))
    out.sort(reverse=True)

    hdr = 'score\tcat\tlayout\tin_main\tlyt1_wh\tpanes\tanims\thud_edge\thud_pane_rows\tedge\tanim_edge\tfull\tmiss_edge\tmiss_full\thosts\tpath'
    lines = [hdr]
    for s, n in out:
        i = info[n]
        lines.append('\t'.join(map(str, [s, i['cat'], n, i['in_main'], '%gx%g' % tuple(i['wh']) if i['wh'] else '-', i['n'], i['anims'],
                                         int(i['in_edge']), i['rows'], len(i['edge']), len(i['anim_edge']), len(i['full']),
                                         ','.join(i['miss_e']), ','.join(i['miss_f']),
                                         ','.join(i['hosts'][:4]), i['path']])))
    if a.tsv: Path(a.tsv).write_text('\n'.join(lines) + '\n')
    print(f'# {len(flyt)} BFLYT, {len(flan)} BFLAN; profile: {len(edge)} hud_edge layouts, {len(rows)} layouts with hud_pane rows')
    if main_s:
        ref = [n for n in info if info[n]['in_main']]
        print(f'# main: {len(ref)} layouts named in the main; Layout archives named there: ' +
              ', '.join(sorted(set(m.decode() for m in re.findall(rb'Layout/[A-Za-z0-9_]+\.s?[a-z]*arc', main_s)))))
        miss = sorted(set(m.decode()[10:] for m in re.findall(rb'LayoutMsg/[A-Za-z0-9_]+', main_s)) - set(info))
        print('# LayoutMsg names in the main with no BFLYT in this RomFS: ' + ', '.join(miss))
    print('# uncovered (edge or full-screen panes with no hud_pane row), most likely seen first:')
    k = 0
    for s, n in out:
        i = info[n]
        if not (i['miss_e'] or i['miss_f']): continue
        if i['is_part'] and not i['in_main']: continue   # a part: reported through its hosts (expanded there)
        k += 1
        if i['dead_rows']: print('     dead hud_pane rows (no such parent/pane):', ' '.join(i['dead_rows']))
        print(f"{k:3d} {s:3d} {i['cat']:16s} {n:34s} main={i['in_main']!s:5s} rows={i['rows']:2d} edge={len(i['miss_e']):2d} full={len(i['miss_f'])} "
              f"[{','.join(i['miss_e'][:5])}{'...' if len(i['miss_e']) > 5 else ''}] [{','.join(i['miss_f'][:3])}]")
        if k >= a.top: break


if __name__ == '__main__':
    main()
