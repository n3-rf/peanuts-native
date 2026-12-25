#!/usr/bin/env python3
"""PEANUTS(personal build fold14): what a game's nn::ui2d HUD shows, from a DM_HUD_TRACE=1 log (engine/host/loader.c hud_trace lines), against the profile's rows.

With DM_HUD_TRACE=1 (and the profile's hud_anchor row for the build) the stub at the pane matrix site sends every layout/parent/pane the game works out,
once each, and the host logs it: hud_trace <layout> <parent>/<pane> <actions or -> [stale]. Play a few minutes through every screen (HUD, map, inventory,
weapons, messages, names of places, shops, cut-scenes, pause), pull the log (adb logcat or the session log), and run:

  hud_trace_report.py <log> [--romfs <romfs> --game ID]

It prints, by layout: the panes seen, how many the rows move, and the layouts seen with no row at all, the ones a profile most likely misses.
With --romfs it also names, for each such layout, its panes near an edge (|y| >= 140 or |x| >= 250 on the 1280x720 frame) or full screen, from the files.
"""
import argparse, re, sys
from pathlib import Path


def read(path):
    seen = {}
    for line in open(path, encoding='utf-8', errors='replace'):
        m = re.search(r'hud_trace\t([^\t]*)\t([^\t]*)\t([^\t\r\n]*)(\tstale)?', line)
        if not m: continue
        lay, pane, act, stale = m.group(1), m.group(2), m.group(3), bool(m.group(4))
        if stale:   # names read after the pane was gone: not to be trusted, nor to replace a good line
            seen.setdefault('', {})[f'{lay}/{pane}'] = (act, True); continue
        seen.setdefault(lay, {})[pane] = (act, False)
    return seen


def edges(romfs, game):
    """{layout: [(pane, why)]} from the RomFS: panes at an edge or full screen (world place from the pane tree's translations, scale 1)"""
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here)); sys.path.insert(0, str(here.parent / 'games'))
    import hud_fill, romfs as rf
    from hud_anchor_rows import explode, lyt1_name
    out, files = {}, {}
    root = Path(romfs)
    for p in root.rglob('*'):
        if not p.is_file() or p.suffix.lower() not in ('.sblarc', '.blarc', '.szs', '.arc', '.sarc', '.bflyt', '.lyarc', '.pack', '.bin'): continue
        try:
            with rf.open(str(p), 'rb') as f: explode(f.read(), str(p.relative_to(root)), files)
        except Exception: continue
    for path, b in files.items():
        if b[:4] != b'FLYT': continue
        name = lyt1_name(b) or path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        try: ps, _e = hud_fill.panes(b, 0)
        except Exception: continue
        wx, wy = [], []
        for i, p in enumerate(ps):
            x, y = p['tx'], p['ty']
            if p['parent'] >= 0: x += wx[p['parent']]; y += wy[p['parent']]
            wx.append(x); wy.append(y)
            why = []
            if abs(y) >= 140: why.append('top' if y > 0 else 'bottom')
            if abs(x) >= 250: why.append('right' if x > 0 else 'left')
            if p['w'] >= 1200 and p['h'] >= 680: why.append('full screen')
            if why and p['parent'] >= 0: out.setdefault(name, []).append((p['name'], '+'.join(why)))
    return out


def main():
    ap = argparse.ArgumentParser(description='a DM_HUD_TRACE=1 log against the profile\'s hud_pane rows')
    ap.add_argument('log'); ap.add_argument('--romfs'); ap.add_argument('--game')
    a = ap.parse_args()
    seen = read(a.log)
    if not seen: sys.exit('[RED] no hud_trace line in the log (DM_HUD_TRACE=1, and a hud_anchor row for the main build?)')
    ed = edges(a.romfs, a.game) if a.romfs else {}
    bare = []
    for lay in sorted(k for k in seen if k):
        ps = seen[lay]; moved = sum(1 for v in ps.values() if v[0] != '-')
        print(f'{lay}: {len(ps)} panes seen, {moved} placed by the rows')
        if not moved: bare.append(lay)
    print('\nLayouts shown with no row (check each: HUD, map, menus, messages, names of places):')
    for lay in bare:
        e = ed.get(lay, [])
        print(f'  {lay}' + (f'  ({len(e)} panes at an edge or full screen in the files)' if a.romfs else ''))
        for pn, why in e[:12]: print(f'      {pn}: {why}')
    st = sum(1 for ps in seen.values() for v in ps.values() if v[1])
    if st: print(f'\n{st} lines stale (a pane freed before it was logged): play that screen again')


if __name__ == '__main__':
    main()
