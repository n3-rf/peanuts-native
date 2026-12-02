#!/usr/bin/env python3
# PEANUTS(personal build fold14) prototype (heuristic: edge / full-screen panes from the files, then dm/tools/hud_trace_report.py confirms in game)
"""Prototype: inventory of every nn::ui2d layout of a RomFS and what the game profile's HUD rules cover.

  hud_inventory.py <romfs> --game <ID> [--main <decompressed main>] [--ty Y --tx X] [--tsv out.tsv] [--top N]

Walks every file of the RomFS (Yaz0 / SARC nested, hud_anchor_rows.explode), lists each BFLYT (lyt1 name and size, panes, panes at an edge
(absolute |y| >= TY or |x| >= TX, from the pane chain, or reached by an animation key), full-screen pictures/windows), its BFLANs and the part
layouts it places (prt1), then compares with the profile: hud_edge (layouts the engine moves), hud_pane rows (what the live stub moves), and with
the main NSO's strings (layouts the code names). Prints the layouts with edge / full-screen panes the rules leave alone, most likely seen first.
"""
import argparse, os, re, struct, sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if not (TOOLS / 'hud_fill.py').exists(): TOOLS = Path(os.environ.get('DM_TOOLS', '.'))   # a copy run outside dm/tools
sys.path.insert(0, str(TOOLS)); sys.path.insert(0, str(TOOLS.parent / 'games'))
sys.modules.setdefault('hud_fill', __import__('hud_fill'))
import hud_fill  # noqa
from hud_anchor_rows import explode, lyt1_name, keys  # noqa

PANES = {b'pan1', b'pic1', b'txt1', b'wnd1', b'bnd1', b'prt1', b'ali1', b'scr1'}

# category: (regex on the layout name, weight, label). The weight is how likely the player sees it in normal play.
CATS = [
    (r'^Pa(?=[A-Z_])', 1, 'part'),
    (r'Parts$', 1, 'part'),   # inv-smo: SMO's part layouts (FooterParts, CursorParts...)
    # inv-smo: Super Mario Odyssey's names (LayoutData/<name>.szs, the layout names al::initLayoutActor takes)
    (r'^(Counter|PlayGuide|MapMini|Gauge|Aiming|TargetMarker|KidsMode|ShineTowerTotalCount|PopUp|BalloonIcon|BalloonFrame)', 9, 'HUD'),
    (r'^(StartWorld|StartScenario|CinemaCaption|ImportantMessage)', 8, 'nom de lieu/titre'),
    (r'^(TalkMessage|SaveMessage|WindowInfo)', 8, 'dialogue'),
    (r'^(Wipe|Fade|Filter)', 7, 'transition/filtre'),
    (r'^(Menu|HintPhoto|ControllerGuide|Shop|Closet|CollectList|ShineList|HackList|WorldSelect|Result|StageMap|SnapShot|StaffRoll|ModeSelect|BootLoading|ContinueLoading)', 5, 'menu/ecran'),
    (r'^(MainScreen|MainShortCut|MainHorse|MainHardMode|MainDungeon|DoCommand|Rupee|KologNum|AkashiNum|MamoNum|KeyNum|Time_|SousaGuide|EnergyMeter|WolfLink|PlayerStatus|BossGauge|EnemyGauge|MiniGame|DLCSinJu)', 9, 'HUD'),
    (r'(Location|PlaceName|AreaName|FieldName|DemoName)', 8, 'nom de lieu/titre'),
    (r'^(AppMap|Map|MiniMap)', 8, 'carte'),
    (r'(Pouch|Weapon|Inventory|PauseMenu|ShortCut|Equip)', 8, 'inventaire/armes'),
    (r'^(Message|Talk|Dialog|Balloon|Subtitle|Telop|KeyBorad)', 8, 'dialogue'),
    (r'^(App|Pause|Option|System|Save|Load|Shop|Title|GameOver|Fade|Loading|Demo|StaffRoll|Thanks|Seek|ControllerWindow|AmiiboWindow|DLC|ReadyGo|LastComplete|HardMode|ChangeController|HomeMenu|ErrorViewer)', 5, 'menu/ecran'),
    # MK8 (xx_ prefix: rc_ race.sarc, cm_ common.sarc, mn_ menu.sarc, tv_ tv.sarc, ed_ ending.sarc)
    (r'^rc_(RaceView_|L_(Timer|Lap|Rank|ItemBox|Coin|RT|Bt|Shine|RaceInfo|RivalName|BackAlarm|BestRace|RaceNumber|WatchGame)|Control_|Intro_|L_Map)', 9, 'HUD course'),
    (r'^rc_(TvMap|L_DRC_Map|L_MapIcon)', 8, 'carte'),
    (r'^rc_(Page_RacePause|Pause_)', 6, 'pause'),
    (r'^(rc_(Page_Race(Result|TAResult)|Result|L_Result)|ed_)', 6, 'resultats'),
    (r'^(rc_(Highlight|Page_RaceReplay|Page_WatchRace|Viewer|Page_TitleRace|TitleSceneWait|Page_RaceTelop|BG_)|tv_)', 5, 'replay/TV/titre'),
    (r'^(mn_|cm_)', 5, 'menu/ecran'),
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
    t = TOOLS.parent / 'games' / gid / 'game.tsv'
    edge, rows, keys_, capture, members = set(), {}, set(), set(), []
    extra = dict(engine='smo', hold=(), at=None)
    for ln in t.read_text().splitlines():
        f = ln.split('\t')
        if f[0] == 'hud_edge': edge |= set(' '.join(f[1:]).split())
        elif f[0] == 'hud_pane' and len(f) >= 5: rows.setdefault(f[2], {})[f[3]] = f[4]
        elif f[0] == 'hud_keys': keys_.add(f[1].split()[0])
        elif f[0] == 'hud_capture': capture |= set(' '.join(f[1:]).split())
        elif f[0] == 'hud_fill_layout': members += ' '.join(f[1:]).split()
        elif f[0] == 'hud_fill_engine': extra['engine'] = f[1].strip()
        elif f[0] == 'hud_hold': extra['hold'] += tuple(' '.join(f[1:]).split())
        elif f[0] == 'hud_edge_at': extra['at'] = tuple(float(v) for v in ' '.join(f[1:]).split()[:2])
    return edge, rows, keys_, capture, members, extra


def glob_in(name, pats):
    """hud_fill.Rules.is_edge: a name, or a prefix with a trailing *"""
    return any(name.startswith(e[:-1]) if e.endswith('*') else name == e for e in pats)


def engine_rows(gid, romfs_root):
    """inv-smo: a profile with no hud_pane row (SMO): the rows its hud_fill rules would give (hud_anchor_rows.actions on the engine's output for the
    hud_fill_layout archives found in this RomFS), {layout: {parent/pane: actions}}, plus the members missing from the RomFS"""
    import game, hud_anchor_rows as har
    g = game.load(gid)
    en = hud_fill.engine(g); ls = hud_fill.layouts(g); fo = hud_fill.forces(g)
    if en == 'smo': edit = lambda raw, size, p: hud_fill.rewrite(raw, size, fo.get(p, {}), [], p)
    else:
        import hud_fill_games
        ru = hud_fill.rules(g)
        edit = lambda raw, size, p: hud_fill_games.ENGINES[en](raw, size, [], p, ru)
    orig, tall, wide, missing = {}, {}, {}, []
    for p in ls:
        f = Path(romfs_root) / p
        if not f.exists(): missing.append(p); continue
        raw = f.read_bytes()
        explode(raw, p, orig); explode(edit(raw, har.TALL, p)[0], p, tall); explode(edit(raw, har.WIDE, p)[0], p, wide)
    rows = {}
    for (lay, pane), acts in har.actions(orig, tall, wide).items():
        if acts: rows.setdefault(lay, {})[pane] = ','.join(sorted(acts))
    return rows, en, missing


def code_loads(img, known):
    """inv-smo: the layout names the main's code passes to its layout init functions. Every adrp+add of a C string followed (24 insns) by a bl is a
    call site (target, register, string); an init function is a (target, register) that takes at least 2 names of this RomFS's layouts, and at
    least 20 % of its strings are. Returns ({name: [targets]}, [(target, reg, n known, n strings)]). No symbols needed: an uncompressed main (NSO
    text at offset 0, as nso.py writes it)"""
    n = len(img) // 4; W = struct.unpack('<%dI' % n, img[:n * 4]); pages = {}; by = {}
    def cstr(o):
        if o <= 0 or o >= len(img) or img[o - 1] != 0: return None
        e = img.find(b'\0', o, o + 80)
        if e <= o or not re.fullmatch(rb'[A-Za-z0-9_]+', img[o:e]): return None
        return img[o:e].decode()
    for i in range(n):
        w = W[i]
        if (w & 0x9F000000) == 0x90000000:
            imm = ((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2)
            if imm & (1 << 20): imm -= 1 << 21
            pages[w & 31] = (((i * 4) & ~0xFFF) + (imm << 12), i)
        elif (w & 0xFFC00000) == 0x91000000:
            rn = (w >> 5) & 31
            if rn in pages and i - pages[rn][1] < 16:
                st = cstr(pages[rn][0] + ((w >> 10) & 0xFFF))
                if st:
                    for j in range(i + 1, min(n, i + 24)):
                        if (W[j] & 0xFC000000) == 0x94000000:
                            off = W[j] & 0x3FFFFFF
                            if off & (1 << 25): off -= 1 << 26
                            by.setdefault((j * 4 + off * 4, w & 31), set()).add(st); break
    fns = [(t, r, len(v & known), len(v)) for (t, r), v in by.items() if len(v & known) >= 2 and len(v & known) >= 0.2 * len(v)]
    names = {}
    for t, r, _k, _n in fns:
        for st in by[(t, r)]: names.setdefault(st, []).append(t)
    return names, sorted(fns, key=lambda f: -f[2])


def category(name):
    for rx, w, lab in CATS:
        if re.search(rx, name): return w, lab
    return 3, 'autre'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('romfs'); ap.add_argument('--game', required=True); ap.add_argument('--main')
    ap.add_argument('--ty', type=float); ap.add_argument('--tx', type=float)   # default: the profile's hud_edge_at, else 140 250
    ap.add_argument('--tsv'); ap.add_argument('--top', type=int, default=40)
    ap.add_argument('--no-engine-rows', action='store_true', help='inv-smo: do not derive rows from hud_fill rules when the profile has no hud_pane row')
    ap.add_argument('--keep-capture', action='store_true', help='inv-smo: count Capture* subtrees (capture sources, which every engine leaves) as uncovered')
    a = ap.parse_args()
    edge, rows, hkeys, capture, members, extra = profile(a.game)
    at = extra['at'] or (140.0, 250.0)
    if a.ty is None: a.ty = at[0]
    if a.tx is None: a.tx = at[1]
    mk8 = extra['engine'] == 'mk8'   # thresholds a fraction of each layout's lyt1 size (hud_fill_games.mk8_plan), screen-space layouts only
    eng_note = ''
    if not rows and members and not mk8 and not a.no_engine_rows:   # no hud_pane row: compare with what the hud_fill rules move (smo, botw engines)
        rows, en, miss_m = engine_rows(a.game, a.romfs)
        eng_note = f' (no hud_pane row: {sum(map(len, rows.values()))} rows derived from hud_fill engine {en} on {len(members) - len(miss_m)} hud_fill_layout archives' + \
                   (f'; missing from this RomFS: {" ".join(miss_m)}' if miss_m else '') + ')'

    files = {}
    root = Path(a.romfs)
    for m in members:   # the files the profile's engine rewrites: one missing is said, not skipped silently
        if not (root / m).exists(): print(f'# MISSING in this RomFS: {m} (hud_fill_layout member; what it holds is not inventoried)')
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
    loads, init_fns = {}, []
    if main_s and main_s[:4] != b'NSO0':   # inv-smo: the code's layout loads (SMO: al::initLayoutActor(..., "<name>", ...), LayoutData/%s.szs)
        known = {p.rsplit('/', 1)[-1].rsplit('.', 1)[0] for p in flyt} | {lyt1_name(b) for b in flyt.values()}
        loads, init_fns = code_loads(main_s, known - {''})
    elif main_s: print('# [warn] --main is a compressed NSO0: decompress it (dm/tools/nso.py) for the code scan')

    # every layout parsed once; parts are expanded into their hosts (the runtime tree: a part's panes are the prt1 pane's children)
    L = {}
    for path, b in flyt.items():
        base = path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        name = lyt1_name(b) or base
        ps, wh = parse(b)
        arc = path.rsplit('/', 2)[0]
        anims = sorted(p for p in flan if p.startswith(arc + '/') and p.rsplit('/', 1)[-1].startswith(base + '_'))
        here = path.rsplit('/', 1)[0]   # MK8: one BFLYT per .szs, its BFLANs beside it, unnamed (a hash): every BFLAN of that archive
        if not anims and sum(1 for q in flyt if q.rsplit('/', 1)[0] == here) == 1:
            anims = sorted(p for p in flan if p.rsplit('/', 1)[0] == here)
        ak = {}
        for an in anims:
            for (pn, t), v in keys(flan[an]).items():
                if t in (0, 1) and v: ak.setdefault((pn, t), []).extend(v)
        L[name] = dict(path=path, base=base, ps=ps, wh=wh, anims=anims, ak=ak)
        if base != name: L.setdefault(base, L[name])
    LANG = re.compile(r'_(JPja|KR|CN|TW|TH|USen|EUen|EUfr|EUde|EUit|EUes|EUru|EUnl|USfr|USes)$')
    canon = {n for n, d in L.items() if n == (lyt1_name(flyt[d['path']]) or d['base'])}   # L also holds each layout under its file name (MK8: a hash)
    unresolved = {}   # part layout → hosts, a prt1 whose layout is in no BFLYT of this RomFS
    for n, d in L.items():
        if n not in canon: continue
        for p in d['ps']:
            if p['part'] and p['part'] not in L: unresolved.setdefault(p['part'], set()).add(n)

    # MK8 (hud_fill_games.mk8_screen_layouts): screen-space layouts are those no layout uses, and parts placed at (0,0), scale 1, with the host's size;
    # the engine rewrites each of them on its own (is_edge of its own name) and never goes inside a part placed elsewhere
    scr = set()
    if mk8:
        used_by = {}
        for n, d in L.items():
            if n not in canon: continue
            for p in d['ps']:
                if p['part']: used_by.setdefault(p['part'], set()).add(n)
        scr = {n for n in canon if n not in used_by}
        grew = True
        while grew:
            grew = False
            for n in list(scr):
                d = L[n]
                for p in d['ps']:
                    if p['kind'] == 'prt1' and p['part'] in L and p['part'] not in scr and abs(p['ax']) < 1 and abs(p['ay']) < 1 and \
                            abs(p['gx'] - 1) < 1e-3 and abs(p['gy'] - 1) < 1e-3 and L[p['part']]['wh'] == d['wh']:
                        scr.add(p['part']); grew = True

    def thr(lay):   # (tx, ty) for a pane of layout lay
        if mk8 and L.get(lay, {}).get('wh'):
            w, h = L[lay]['wh']; return a.tx / 1280 * w, a.ty / 720 * h
        return a.tx, a.ty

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
            TX, TY = thr(lay)
            at = abs(ay) >= TY or abs(ax) >= TX
            aed = False
            for t in (0, 1):
                for kv in d['ak'].get((p['name'], t), []):
                    if abs((qx if t == 0 else qy) + (qgx if t == 0 else qgy) * kv) >= (TX if t == 0 else TY): aed = True
            cap = 'Capture' in p['name'] or bool(qent and qent.get('cap'))
            ent = dict(key=key, name=p['name'], kind=p['kind'], ax=ax, ay=ay, w=abs(p['w'] * gx), h=abs(p['h'] * gy), vis=v,
                       at=at, aed=aed and not at, anc=qanc, pat=(qent['at'] or qent['aed'] or qent['pat']) if qent else False, lay=lay,
                       cap=cap, part=p['part'], grp=(p['parent'], re.sub(r'_?\d+$', '', p['name'])), gx=gx, gy=gy)
            out.append(ent)
            ab[i] = ((ax, ay, gx, gy), v, None, ent, qanc + [key])
            if mk8 and p['kind'] == 'prt1' and p['part'] in scr: continue   # a screen-space part: inventoried on its own line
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
        def capsrc(e):   # a Capture* pane or its subtree (a texture capture source; hud_fill.plan skips it); mk8 says why instead
            return not mk8 and not a.keep_capture and any(k.split('/')[-1].startswith('Capture') for k in [e['key']] + e['anc'])
        edge_p = [e for e in ents if e['vis'] and (e['at'] or e['aed']) and not e['pat'] and not capsrc(e)]
        W_, H_ = d['wh'] if (mk8 and d['wh']) else (1280.0, 720.0)
        fw, fh = (0.95 * W_, 0.95 * H_) if mk8 else (1100, 600)
        full_p = [e for e in ents if e['vis'] and (e['kind'] in ('pic1', 'wnd1') or (mk8 and e['kind'] == 'prt1' and e['part'] not in L))
                  and e['w'] >= fw and e['h'] >= fh]
        why = {}   # MK8: why the mk8 engine (hud_edge rules, no hud_pane rows) leaves an edge / full-screen pane where it is
        if mk8:
            grp = {}
            for e in ents:
                if not e['pat']: grp.setdefault((e['lay'], tuple(e['anc']), e['grp'][1]), []).append(e)
            for e in edge_p:
                g = grp.get((e['lay'], tuple(e['anc']), e['grp'][1]), [e])
                if any(h in k.split('/')[-1] for h in extra['hold'] for k in [e['key']] + e['anc']): why[e['key']] = 'hud_hold (place par le code, UI.bin)'
                elif e['cap']: why[e['key']] = 'sous Capture (voulu: le moteur les laisse)'
                elif e['lay'] not in scr: why[e['key']] = 'dans la part ' + e['lay'] + ' (non ecran, le moteur n y entre pas)'
                elif not glob_in(e['lay'], edge): why[e['key']] = 'hors hud_edge (' + e['lay'] + ')'
                elif e['aed'] and not e['at']: why[e['key']] = 'au bord par animation seulement'
                elif len(g) > 1 and not all(x['at'] for x in g): why[e['key']] = 'liste coupee (' + e['grp'][1] + '*)'
                else: why[e['key']] = ''
            for e in full_p:
                if e['lay'] not in scr: why['F:' + e['key']] = 'plein ecran dans une part non ecran'
                elif abs(e['ay']) >= 1: why['F:' + e['key']] = 'plein ecran pas centre en y'
                elif e['kind'] == 'prt1' or e['kind'] in ('pic1', 'wnd1'): why['F:' + e['key']] = ''
        miss_e = [e for e in edge_p if not cov(e) and why.get(e['key'], 'x')]
        miss_f = [e for e in full_p if not ('stretch' in lrows.get(e['key'], '')) and why.get('F:' + e['key'], 'x')]
        info[name] = dict(path=d['path'], base=d['base'], wh=d['wh'], n=len(ents), edge=edge_p, anim_edge=[e for e in edge_p if e['aed']],
                          full=full_p, anims=len(d['anims']), parts=sorted({p['part'] for p in d['ps'] if p['part']}),
                          rows=len(lrows), in_edge=glob_in(name, edge), miss_e=[e['key'] + ('~' if cov_name_only(e) else '') for e in miss_e],
                          why=[why.get(e['key'], '') for e in miss_e] + [why.get('F:' + e['key'], '') for e in miss_f], scr=name in scr,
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

    hdr = 'score\tcat\tlayout\tin_main\tlyt1_wh\tpanes\tanims\thud_edge\thud_pane_rows\tedge\tanim_edge\tfull\tmiss_edge\tmiss_full\thosts\tpath\tscreen\twhy'
    lines = [hdr]
    for s, n in out:
        i = info[n]
        lines.append('\t'.join(map(str, [s, i['cat'], n, i['in_main'], '%gx%g' % tuple(i['wh']) if i['wh'] else '-', i['n'], i['anims'],
                                         int(i['in_edge']), i['rows'], len(i['edge']), len(i['anim_edge']), len(i['full']),
                                         ','.join(i['miss_e']), ','.join(i['miss_f']),
                                         ','.join(i['hosts'][:4]), i['path'], int(i['scr']), '|'.join(sorted(set(w for w in i['why'] if w)))])))
    if a.tsv: Path(a.tsv).write_text('\n'.join(lines) + '\n')
    print(f'# {len(flyt)} BFLYT, {len(flan)} BFLAN; profile: {len(edge)} hud_edge layouts, {len(rows)} layouts with hud_pane rows' + eng_note)
    if main_s:
        ref = [n for n in info if info[n]['in_main']]
        print(f'# main: {len(ref)} layouts named in the main; Layout archives named there: ' +
              ', '.join(sorted(set(m.decode() for m in re.findall(rb'(?:Layout/[A-Za-z0-9_]+\.s?[a-z]*arc|UI/[A-Za-z0-9_/]+\.sarc|/?Common/Mush/[A-Za-z0-9_]+\.bin)', main_s)))))
        miss = sorted(set(m.decode()[10:] for m in re.findall(rb'LayoutMsg/[A-Za-z0-9_]+', main_s)) - set(info))
        if miss: print('# LayoutMsg names in the main with no BFLYT in this RomFS: ' + ', '.join(miss))
        if mk8:   # MK8 names its layouts bare, xx_Name (rc_ race.sarc, cm_ common.sarc, mn_ menu.sarc, tv_ tv.sarc, ed_ ending.sarc, am_ am.sarc)
            miss = sorted(n for n in main_names if re.match(r'^(rc|cm|mn|tv|ed|am|bt)_(Page_|L_|[A-Z][A-Za-z]+_(\d\d|Sg|Ml|Cmn|Team|Multi|Single|WiFi)\b)', n) and n not in info)
            print(f'# xx_ layout names in the main with no BFLYT in this RomFS ({len(miss)}): ' + ', '.join(miss))
        if init_fns:   # inv-smo
            print('# layout init calls in the code (target, name register, names of this RomFS, strings): ' +
                  ' '.join(f'{t:#x}/x{r}:{k}/{m}' for t, r, k, m in init_fns))
            have = set(info) | {i['base'] for i in info.values()}
            print(f'# the code loads {len(loads)} layouts; with no BFLYT in this RomFS ({len(set(loads) - have)}): ' + ' '.join(sorted(set(loads) - have)))
            print('# layouts of this RomFS never at an init call (parts, or loaded another way): ' + ' '.join(sorted(n for n in info if n not in loads)))
    if unresolved:
        print('# parts placed by a layout with no BFLYT in this RomFS (not expanded): ' +
              ', '.join(f"{pt} (in {','.join(sorted(h)[:3])}{'...' if len(h) > 3 else ''})" for pt, h in sorted(unresolved.items())))
    if mk8: print(f'# mk8: {len(scr)} screen-space layouts; edge at y {a.ty:g} / x {a.tx:g} of 1280x720, scaled to each lyt1')
    parts_missing = sorted({pt for i in info.values() for pt in i['parts']} - set(info))
    print('# part layouts placed (prt1) with no BFLYT in this RomFS: ' + ' '.join(f"{pt}(in {','.join(sorted(n for n in info if pt in info[n]['parts']))})" for pt in parts_missing))
    print('# uncovered (edge or full-screen panes with no hud_pane row), most likely seen first:')
    k = 0
    for s, n in out:
        i = info[n]
        if not (i['miss_e'] or i['miss_f']): continue
        if i['is_part'] and not i['scr'] and (mk8 or not i['in_main']): continue   # a part: reported through its hosts (expanded there); MK8: a screen-space part has its own line
        k += 1
        if i['dead_rows']: print('     dead hud_pane rows (no such parent/pane):', ' '.join(i['dead_rows']))
        print(f"{k:3d} {s:3d} {i['cat']:16s} {n:34s} main={i['in_main']!s:5s} rows={i['rows']:2d} edge={len(i['miss_e']):2d} full={len(i['miss_f'])} "
              f"[{','.join(i['miss_e'][:5])}{'...' if len(i['miss_e']) > 5 else ''}] [{','.join(i['miss_f'][:3])}]")
        if any(i['why']): print('       why: ' + ' | '.join(sorted(set(w for w in i['why'] if w))))
        if k >= a.top: break


if __name__ == '__main__':
    main()
