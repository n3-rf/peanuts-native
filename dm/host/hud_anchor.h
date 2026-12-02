// PEANUTS(personal build fold14): the HUD placed live (DM_HUD_PLAN, game.tsv hud_anchor / hud_word / hud_pane / hud_edge_at rows), with no RomFS overlay
// and so no Prepare. nn::ui2d (the 2D layouts of Nintendo's own engines) works out each pane's world matrix in Pane::Calculate, the parent first, the
// children from its matrix. An hud_anchor row makes the instruction just after that matrix is stored (the pane still in a register, the DrawInfo in
// another) a B to a stub which, for a pane the profile names (hud_pane rows: the layout's own name, the pane's, what it does), adds the layer's extra half
// height (half width) to the matrix's translation, or scales a full-screen picture's row. The numbers come from a page the host rewrites when Fill, a fold
// or a turn changes the screen's shape (nxhost_aspect_set): the HUD follows at once, and at 16:9 (Fit) the stub does nothing. Nothing is written in the
// game's objects but the matrix the game itself recomputes each frame (a hud_word row makes Layout::Calculate recompute every pane every frame, so a pane
// that does not move still follows a fold), so nothing builds up from frame to frame. The children follow their parent; animation keys need no change
// (the stub adds after them); a touch test that reads the world matrix follows too.
//
// Spec (DM_HUD_PLAN): rows between ';', fields between ',', each starting with the main build (32 hex); a row of another build is checked and left out:
//   <build>,anchor,m0x<off>,<expected>,x<pane>,x<drawinfo>[,gate=w<n>][,axes=y|x|xy]
//            the site (a word that is neither PC-relative nor a branch, run first in the stub, which must not load the pane's or the DrawInfo's register
//            nor write back to it); x<pane> the pane being calculated, x<drawinfo> the DrawInfo (Layout::Calculate keeps the Layout at DrawInfo + 0xc0
//            meanwhile, the Layout its lyt1 name's address at + 0x30); gate=w<n>: the stub does nothing when w<n> is 0 (Mario Kart 8 Deluxe's two
//            sites are reached by panes whose matrix is not new); axes: which of the layer's growths the game's 2D rows draw (y by default). Up to 4 rows.
//   <build>,word,m0x<off>,<expected>,<new>          a word as it is (Layout::Calculate's AND W3,W20,#1 made MOV W3,#1: every pane recomputed)
//   <build>,pane,<layout>,<parent>/<pane>,<action>[+<action>...]   up down left right auto_y auto_x stretch_y stretch_x (dm/tools/hud_anchor_rows.py)
//   <build>,stretch_min,<y>,<x>                     stretch_y / stretch_x act only while the pane's own size is at least <y> tall / <x> wide (size keys move
//            it): a full-screen picture an animation shrinks into a small window (Breath of the Wild's mini-map, 360 640) keeps its shape there.
//            No row: 0 0, every size stretches (Super Mario Odyssey's wipe bars grow from 0 to 360 tall, Mario Kart 8 Deluxe's 6P views are 424 wide)
//   <build>,edge_at,<y>,<x>                         auto_y / auto_x: from which |y| / |x| of the pane's place a pane is at an edge (default 140, 360)
// The ui2d fields read (the same in Breath of the Wild 1.9.0, Super Mario Odyssey 1.4.1 and Mario Kart 8 Deluxe 4.0.1): the pane's flags at + 0x58
// (bit 6: the game set the world matrix itself, left alone), its parent at + 0x18 (its name in the key: Parts sub-layouts repeat pane names),
// its name at + 0xb8 (24 characters), its world matrix (3 rows of 4 floats, the translation
// last in each) at + 0x70, its size (width, height) at + 0x50 (read in Breath of the Wild 1.9.0; the two others assumed alike).
#ifndef DM_HUD_ANCHOR_H
#define DM_HUD_ANCHOR_H
#include "fpslocker_plan.h"
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define HUD_ANCHORS 4
#define HUD_WORDS 8
#define HUD_PANES 1000
#define HUD_TABLE 2048   // entries, a power of two (at most half full)
#define HUD_STUB_WORDS 192
#define HUD_PAGE_BYTES 0x20000   // the header and the table (64 + 8 x HUD_TABLE bytes), the trace's seen set (0x8000) and ring (0x18000)
// the page: floats dx, dy (extra half width / height of the layer), qx, qy (width / 1280, height / 720), thresholds x, y, then u32 on, mask, the trace's
// slots, the stretch floors y, x (44, 48), the table
#define HUD_SLOT_DX 0
#define HUD_SLOT_DY 4
#define HUD_SLOT_QX 8
#define HUD_SLOT_QY 12
#define HUD_SLOT_TX 16
#define HUD_SLOT_TY 20
#define HUD_SLOT_ON 24
#define HUD_SLOT_MASK 28
#define HUD_SLOT_TRACE 32   // DM_HUD_TRACE=1: every layout/parent/pane the stub sees, once each, into the ring for the host to log (hud_trace lines)
#define HUD_SLOT_TIDX 36    // the ring's next entry (the stub's count, taken with LDAXR / STLXR)
#define HUD_SLOT_TREAD 40   // the host's: entries read; the stub sends nothing while the ring is full (the key is not marked seen: it comes again)
#define HUD_SLOT_FY 44   // stretch_y only while the pane's size is at least this tall, stretch_x this wide (stretch_min row; 0: always)
#define HUD_SLOT_FX 48
#define HUD_TRACE_SEEN 0x8000   // HUD_TRACE_SEEN_N u32 keys already sent
#define HUD_TRACE_SEEN_N 16384
#define HUD_TRACE_RING 0x18000   // 512 entries of 32 bytes: key, sequence (index + 1, written last), the layout's name pointer, the pane, its parent
#define HUD_TRACE_N 512
#define HUD_SLOT_TABLE 64
_Static_assert(HUD_SLOT_TABLE + 8 * HUD_TABLE <= HUD_TRACE_SEEN && HUD_TRACE_SEEN + 4 * HUD_TRACE_SEEN_N <= HUD_TRACE_RING && HUD_TRACE_RING + 32 * HUD_TRACE_N <= HUD_PAGE_BYTES, "the HUD page overlaps");
_Static_assert(2 * HUD_PANES <= HUD_TABLE, "the HUD table at most half full");
#define HUD_DI_LAYOUT 0xc0
#define HUD_LAYOUT_NAME 0x30
#define HUD_PANE_FLAGS 0x58
#define HUD_PANE_NAME 0xb8
#define HUD_PANE_PARENT 0x18
#define HUD_PANE_MTX 0x70
#define HUD_PANE_SIZE 0x50   // width, height (floats; an animation's size keys write them)
// actions (bits of a table entry)
#define HUD_UP 1u
#define HUD_DOWN 2u
#define HUD_RIGHT 4u
#define HUD_LEFT 8u
#define HUD_STRETCH_Y 16u
#define HUD_STRETCH_X 32u
#define HUD_AUTO_Y 64u
#define HUD_AUTO_X 128u
struct hud_anchor { uint64_t off; uint32_t expected; uint8_t pane, di, gate, axes; };   // gate 0xff: none; axes bit 0 y, bit 1 x
struct hud_word { uint64_t off; uint32_t expected, word; };
struct hud_plan {
  struct hud_anchor a[HUD_ANCHORS]; unsigned na;
  struct hud_word w[HUD_WORDS]; unsigned nw;
  uint32_t key[HUD_PANES], act[HUD_PANES]; unsigned np;
  float edge_y, edge_x;
  float min_y, min_x;   // stretch_min (0 0: no floor)
  uint8_t axes;   // the union of the anchors' axes
};
// FNV-1a over the layout's name, '/', the parent pane's name ('' for the root), '/', the pane's name (at most 24 characters): the stub's own sum; 0 is the empty slot's, so 1 stands for it
static inline uint32_t hud_fnv(uint32_t h, const char *s, unsigned max) {
  for (unsigned i = 0; i < max && s[i]; i++) h = (h ^ (uint8_t)s[i]) * 0x01000193u;
  return h;
}
static inline uint32_t hud_key(const char *layout, const char *parent, const char *pane) {
  uint32_t h = hud_fnv(0x811c9dc5u, layout, 64);
  h = (h ^ '/') * 0x01000193u;
  h = hud_fnv(h, parent, 24);
  h = (h ^ '/') * 0x01000193u;
  h = hud_fnv(h, pane, 24);
  return h ? h : 1;
}
static inline int hud_actions(const char *s, uint32_t *out) {
  static const char *names[8] = {"up", "down", "right", "left", "stretch_y", "stretch_x", "auto_y", "auto_x"};
  char buf[128];
  if (strlen(s) >= sizeof buf || !*s) return 0;
  strcpy(buf, s);
  uint32_t a = 0;
  char *save = NULL;
  for (char *t = strtok_r(buf, "+", &save); t; t = strtok_r(NULL, "+", &save)) {
    unsigned k = 0;
    while (k < 8 && strcmp(t, names[k])) k++;
    if (k == 8) return 0;
    a |= 1u << k;
  }
  if ((a & HUD_UP && a & HUD_DOWN) || (a & HUD_LEFT && a & HUD_RIGHT)) return 0;
  *out = a;
  return 1;
}
static inline int hud_xreg(const char *f, uint8_t *r) {   // "x<n>", not the stub's own x9-x13, x16, x17, nor SP / XZR
  char *end;
  if (f[0] != 'x' || f[1] < '0' || f[1] > '9' || (f[1] == '0' && f[2])) return 0;
  unsigned long n = strtoul(f + 1, &end, 10);
  if (*end || n > 30 || (n >= 9 && n <= 13) || n == 16 || n == 17) return 0;
  *r = (uint8_t)n;
  return 1;
}
// Whether the site's word can run in the stub before it saves anything: a load or store that is not PC-relative and neither loads into nor writes back to
// the pane's or the DrawInfo's register, or a MOV-type immediate (MOVZ, MOVN, ORR from WZR: MOV W22,#1) whose destination is neither
static inline int hud_site_ok(uint32_t e, const struct hud_anchor *a) {
  unsigned t = e & 31, n = (e >> 5) & 31;
  if ((e & 0x1f000000u) == 0x12000000u) {   // logical (immediate) or move wide (immediate)
    if ((e & 0x1f800000u) == 0x12000000u && n != 31) return 0;   // logical: only from the zero register
    return t != a->pane && t != a->di && t != 31;
  }
  if ((e & 0x3b000000u) == 0x18000000u || (e & 0x0a000000u) != 0x08000000u) return 0;   // literal loads; anything not a load or store
  if ((e & 0x3f000000u) == 0x08000000u || (e & 0x3f200c00u) == 0x38200000u || (e & 0xbe000000u) == 0x0c000000u) return 0;   // exclusives and atomics (a STXR the stub's accesses would fail), SIMD structure loads / stores (their write-back)
  int pair = (e & 0x3a000000u) == 0x28000000u, vec = (e >> 26) & 1;
  int load = pair ? (int)((e >> 22) & 1) : (int)((e >> 22) & 3) != 0;
  int wb = pair ? (((e >> 23) & 3) == 1 || ((e >> 23) & 3) == 3) : ((e & 0x3b000000u) == 0x38000000u && !((e >> 21) & 1) && ((e >> 10) & 1));
  unsigned t2 = (e >> 10) & 31;
  if (load && !vec && (t == a->pane || t == a->di || (pair && (t2 == a->pane || t2 == a->di)))) return 0;
  if (wb && (n == a->pane || n == a->di)) return 0;
  return 1;
}
// The rows of `build` (1 when any), 0 without, -1 when malformed
static inline int hud_plan_parse(const char *spec, const char *build, struct hud_plan *out) {
  memset(out, 0, sizeof *out);
  out->edge_y = 140.0f; out->edge_x = 360.0f;
  if (!spec || !*spec) return 0;
  size_t len = strlen(spec);
  char *buf = malloc(len + 1);
  if (!buf) return -1;
  memcpy(buf, spec, len + 1);
  int bad = 0, any = 0, edge = 0, smin = 0;
  char *save = NULL;
  for (char *line = strtok_r(buf, ";", &save); line && !bad; line = strtok_r(NULL, ";", &save)) {
    char *f[8] = {0}, *p = line;
    unsigned nf = 0;
    for (;;) {
      if (nf == 8) { bad = 1; break; }
      f[nf++] = p;
      char *c = strchr(p, ',');
      if (!c) break;
      *c = 0; p = c + 1;
    }
    if (bad || nf < 4 || strlen(f[0]) != 32 || strspn(f[0], "0123456789abcdef") != 32) { bad = 1; break; }
    int mine = !strcmp(f[0], build);
    if (!strcmp(f[1], "anchor")) {
      struct hud_anchor a = {0};
      a.gate = 0xff; a.axes = 1;
      if (nf < 6 || f[2][0] != 'm' || !fpw_plan_hex(f[2] + 1, &a.off) || (a.off & 3) || !fpw_plan_word(f[3], &a.expected) || !hud_xreg(f[4], &a.pane) || !hud_xreg(f[5], &a.di) || a.pane == a.di) { bad = 1; break; }
      for (unsigned i = 6; i < nf && !bad; i++) {
        if (!strncmp(f[i], "gate=w", 6)) {
          char *end; unsigned long g = strtoul(f[i] + 6, &end, 10);
          if (*end || !f[i][6] || g > 30) bad = 1; else a.gate = (uint8_t)g;
        } else if (!strcmp(f[i], "axes=y")) a.axes = 1;
        else if (!strcmp(f[i], "axes=x")) a.axes = 2;
        else if (!strcmp(f[i], "axes=xy")) a.axes = 3;
        else bad = 1;
      }
      if (bad || !hud_site_ok(a.expected, &a)) { bad = 1; break; }
      if (mine) { if (out->na == HUD_ANCHORS) { bad = 1; break; } out->a[out->na++] = a; out->axes |= a.axes; any = 1; }
    } else if (!strcmp(f[1], "word")) {
      struct hud_word w = {0};
      if (nf != 5 || f[2][0] != 'm' || !fpw_plan_hex(f[2] + 1, &w.off) || (w.off & 3) || !fpw_plan_word(f[3], &w.expected) || !fpw_plan_word(f[4], &w.word)) { bad = 1; break; }
      if (mine) { if (out->nw == HUD_WORDS) { bad = 1; break; } out->w[out->nw++] = w; }
    } else if (!strcmp(f[1], "pane")) {
      uint32_t act;
      char *sl = nf == 5 ? strchr(f[3], '/') : NULL;   // <parent>/<pane>, the parent empty for the root
      if (nf != 5 || !*f[2] || strlen(f[2]) > 63 || !sl || strchr(sl + 1, '/') || sl - f[3] > 24 || !sl[1] || strlen(sl + 1) > 24 || !hud_actions(f[4], &act)) { bad = 1; break; }
      if (mine) {
        char par[25];
        memcpy(par, f[3], (size_t)(sl - f[3])); par[sl - f[3]] = 0;
        uint32_t k = hud_key(f[2], par, sl + 1);
        unsigned i = 0;
        while (i < out->np && out->key[i] != k) i++;
        if (i < out->np) { bad = out->act[i] != act; if (bad) break; continue; }   // the same pane twice, or two names with one sum: refused unless the same
        if (out->np == HUD_PANES) { bad = 1; break; }
        out->key[out->np] = k; out->act[out->np++] = act;
      }
    } else if (!strcmp(f[1], "edge_at")) {
      char *e1, *e2;
      float y = strtof(f[2], &e1), x = nf == 4 ? strtof(f[3], &e2) : 0;
      if (nf != 4 || *e1 || *e2 || !(y > 0 && y < 360) || !(x > 0 && x < 640)) { bad = 1; break; }
      if (mine) { if (edge++) { bad = 1; break; } out->edge_y = y; out->edge_x = x; }
    } else if (!strcmp(f[1], "stretch_min")) {
      char *e1, *e2;
      float y = strtof(f[2], &e1), x = nf == 4 ? strtof(f[3], &e2) : 0;
      if (nf != 4 || *e1 || *e2 || !(y >= 0 && y <= 720) || !(x >= 0 && x <= 1280)) { bad = 1; break; }
      if (mine) { if (smin++) { bad = 1; break; } out->min_y = y; out->min_x = x; }
    } else bad = 1;
  }
  free(buf);
  if (bad) return -1;
  if (any && !out->np) return -1;   // an anchor with no pane to move
  if (!any && (out->np || out->nw)) return -1;   // panes or words with no anchor
  return any;
}
// The 2D layer Fill draws on a screen of shape s (w / h; 0 or within 0.02 of 16:9: 1280 x 720): taller 1280 x 720 (16/9) / s, wider 1280 s / (16/9) x 720
static inline void hud_layer(double s, double *w, double *h) {
  const double r = 16.0 / 9.0;
  *w = 1280; *h = 720;
  if (s > 0 && s < r - 0.02) *h = 720 * r / s;
  else if (s > r + 0.02) *w = 1280 * s / r;
}
// The page's numbers for shape s (the axes the game's rows draw; an axis it does not grows nothing)
static inline void hud_page_values(double s, uint8_t axes, float v[6], uint32_t *on) {
  double w, h;
  hud_layer(s, &w, &h);
  if (!(axes & 2)) w = 1280;
  if (!(axes & 1)) h = 720;
  v[0] = (float)((w - 1280) / 2); v[1] = (float)((h - 720) / 2); v[2] = (float)(w / 1280); v[3] = (float)(h / 720);
  *on = w != 1280 || h != 720;
}
// The table (open addressing, HUD_TABLE entries of key, actions) and the thresholds into the page
static inline void hud_page_fill(const struct hud_plan *p, uint32_t *page, double s) {
  float v[6]; uint32_t on;
  hud_page_values(s, p->axes, v, &on);
  memset(page, 0, HUD_PAGE_BYTES);
  memcpy(page, v, 16);
  memcpy(&page[HUD_SLOT_TX / 4], &p->edge_x, 4); memcpy(&page[HUD_SLOT_TY / 4], &p->edge_y, 4);
  page[HUD_SLOT_ON / 4] = on; page[HUD_SLOT_MASK / 4] = HUD_TABLE - 1;
  memcpy(&page[HUD_SLOT_FY / 4], &p->min_y, 4); memcpy(&page[HUD_SLOT_FX / 4], &p->min_x, 4);
  uint32_t *t = page + HUD_SLOT_TABLE / 4;
  for (unsigned i = 0; i < p->np; i++) {
    uint32_t j = p->key[i] & (HUD_TABLE - 1);
    while (t[2 * j]) j = (j + 1) & (HUD_TABLE - 1);
    t[2 * j] = p->key[i]; t[2 * j + 1] = p->act[i];
  }
}
// ---- the stub ----
static inline uint32_t hud_adrp(unsigned rd, uint64_t at, uint64_t page) {   // 0 when out of reach
  int64_t d = (int64_t)(page >> 12) - (int64_t)(at >> 12);
  if (d < -(1 << 20) || d >= (1 << 20)) return 0;
  uint32_t imm = (uint32_t)d & 0x1fffff;
  return 0x90000000u | ((imm & 3) << 29) | ((imm >> 2) << 5) | rd;
}
static inline uint32_t hud_ldr_s(unsigned t, unsigned n, unsigned off) { return 0xbd400000u | ((off / 4) << 10) | (n << 5) | t; }
static inline uint32_t hud_str_s(unsigned t, unsigned n, unsigned off) { return 0xbd000000u | ((off / 4) << 10) | (n << 5) | t; }
static inline uint32_t hud_ldr_q(unsigned t, unsigned n, unsigned off) { return 0x3dc00000u | ((off / 16) << 10) | (n << 5) | t; }
static inline uint32_t hud_str_q(unsigned t, unsigned n, unsigned off) { return 0x3d800000u | ((off / 16) << 10) | (n << 5) | t; }
static inline uint32_t hud_tbz(unsigned bit, unsigned rt, int nz) { return (nz ? 0x37000000u : 0x36000000u) | ((bit & 31) << 19) | rt; }   // offset patched
static inline void hud_fix19(uint32_t *w, unsigned at, unsigned to) { w[at] |= ((uint32_t)(to - at) & 0x7ffff) << 5; }   // B.cond, CBZ
static inline void hud_fix14(uint32_t *w, unsigned at, unsigned to) { w[at] |= ((uint32_t)(to - at) & 0x3fff) << 5; }   // TBZ
static inline void hud_fix26(uint32_t *w, unsigned at, unsigned to) { w[at] |= (uint32_t)(to - at) & 0x3ffffff; }   // B
// One axis: the translation at the world matrix's column 3 of row `row` (0 x, 1 y), bits plus / minus / auto, the page's delta in s31 (y) or s30 (x)
static inline unsigned hud_axis(uint32_t *w, unsigned i, unsigned P, unsigned row, unsigned bplus, unsigned bminus, unsigned bauto, unsigned sd, unsigned thr_slot) {
  unsigned off = HUD_PANE_MTX + 16 * row + 12, j1, j2, j3, j4;
  w[i++] = hud_ldr_s(29, P, off);   // ldr s29, [P, #t]
  j1 = i, w[i++] = hud_tbz(bplus, 13, 0);   // tbz w13, #plus, 1f
  w[i++] = 0x1e202800u | (sd << 16) | (29u << 5) | 29;   // fadd s29, s29, sd
  hud_fix14(w, j1, i);
  j2 = i, w[i++] = hud_tbz(bminus, 13, 0);   // 1: tbz w13, #minus, 2f
  w[i++] = 0x1e203800u | (sd << 16) | (29u << 5) | 29;   // fsub s29, s29, sd
  hud_fix14(w, j2, i);
  j3 = i, w[i++] = hud_tbz(bauto, 13, 0);   // 2: tbz w13, #auto, 3f
  w[i++] = 0x1e20c000u | (29u << 5) | 28;   // fabs s28, s29
  w[i++] = hud_ldr_s(27, 16, thr_slot);   // ldr s27, [x16, #threshold]
  w[i++] = 0x1e202000u | (27u << 16) | (28u << 5);   // fcmp s28, s27
  j4 = i, w[i++] = 0x5400000bu;   // b.lt 3f
  w[i++] = 0x1e214000u | (sd << 5) | 26;   // fneg s26, sd
  w[i++] = 0x1e202008u | (29u << 5);   // fcmp s29, #0.0
  w[i++] = 0x1e200c00u | (26u << 16) | (0xau << 12) | (sd << 5) | 26;   // fcsel s26, sd, s26, ge
  w[i++] = 0x1e202800u | (26u << 16) | (29u << 5) | 29;   // fadd s29, s29, s26
  hud_fix14(w, j3, i);
  hud_fix19(w, j4, i);
  w[i++] = hud_str_s(29, P, off);   // 3: str s29, [P, #t]
  return i;
}
// A stretch's guard: from `i`, the branch (patched) that skips the stretch when the pane's own size along that axis (+ 0x50 width, + 0x54 height, which
// an animation's size keys write) is under the page's floor. A full-screen picture an animation resizes into a window (Breath of the Wild's map capture,
// 1500 x 720, made 192 x 192 in the mini-map) keeps its shape: the layer has the screen's own shape, and only a picture covering it needs the layer's
// growth. The size alone, not times the matrix's scale: a zoom done with scale keys stays smooth (no jump where it crosses the floor), and a rotated
// pane keeps its stretch. A NaN skips. Returns the index of the B.LT to patch, and the next word in *next.
static inline unsigned hud_stretch_guard(uint32_t *w, unsigned i, unsigned P, unsigned row, unsigned *next) {
  w[i++] = hud_ldr_s(29, P, HUD_PANE_SIZE + 4 * row);   // ldr s29, [P, #size (w or h)]
  w[i++] = 0x1e20c000u | (29u << 5) | 29;   // fabs s29, s29
  w[i++] = hud_ldr_s(28, 16, row ? HUD_SLOT_FY : HUD_SLOT_FX);   // ldr s28, [x16, #floor]
  w[i++] = 0x1e202000u | (28u << 16) | (29u << 5);   // fcmp s29, s28
  unsigned j = i;
  w[i++] = 0x5400000bu;   // b.lt skip (unordered: lt too)
  *next = i;
  return j;
}
// The stub of anchor a at `at` for its site at `site`, the page at `page`: 0 when the ADRP or the B back cannot reach
static inline int hud_stub(uint32_t *out, uint64_t at, const struct hud_anchor *a, uint64_t site, uint64_t page) {
  uint32_t w[HUD_STUB_WORDS] = {0};
  unsigned i = 0, P = a->pane, D = a->di, gate = HUD_STUB_WORDS, outs[12], nout = 0, l1, l1e, l2, l2e, l3, lp0, lp, lpe, f1, s1, s2, g1, g2;
  unsigned pl = (unsigned)(page & 0xfff);
  w[i++] = a->expected;   // the site's own word
  if (a->gate != 0xff) gate = i, w[i++] = 0x34000000u | a->gate;   // cbz w<gate>, tail
  w[i++] = 0xd102c3ffu;   // sub sp, sp, #176
  w[i++] = 0xa9002be9u;   // stp x9, x10, [sp]
  w[i++] = 0xa90133ebu;   // stp x11, x12, [sp, #16]
  w[i++] = 0xa90243edu;   // stp x13, x16, [sp, #32]
  w[i++] = 0xf9001bf1u;   // str x17, [sp, #48]
  w[i++] = 0xd53b4209u;   // mrs x9, nzcv
  w[i++] = 0xf9001fe9u;   // str x9, [sp, #56]
  w[i++] = 0xd53b4429u;   // mrs x9, fpsr (the stub's float operations may raise its sticky bits)
  w[i++] = 0xf90053e9u;   // str x9, [sp, #160]
  w[i++] = 0xad026ffau;   // stp q26, q27, [sp, #64]
  w[i++] = 0xad0377fcu;   // stp q28, q29, [sp, #96]
  w[i++] = 0xad047ffeu;   // stp q30, q31, [sp, #128]
  if (!(w[i] = hud_adrp(16, at + 4 * i, page))) return 0;
  i++;
  if (pl) w[i++] = 0x91000210u | (pl << 10);   // add x16, x16, #lo12
  w[i++] = 0xb9400209u | ((HUD_SLOT_ON / 4) << 10);   // ldr w9, [x16, #on]
  w[i++] = 0xb940220cu;   // ldr w12, [x16, #trace]
  w[i++] = 0x2a0c0129u;   // orr w9, w9, w12
  outs[nout++] = i, w[i++] = 0x34000009u;   // cbz w9, out (neither placing nor tracing)
  w[i++] = 0x39400009u | ((uint32_t)HUD_PANE_FLAGS << 10) | (P << 5);   // ldrb w9, [P, #flags]
  outs[nout++] = i, w[i++] = hud_tbz(6, 9, 1);   // tbnz w9, #6, out (the game's own world matrix)
  w[i++] = 0xf9400011u | ((HUD_DI_LAYOUT / 8) << 10) | (D << 5);   // ldr x17, [D, #layout]
  outs[nout++] = i, w[i++] = 0xb4000011u;   // cbz x17, out
  w[i++] = 0xf9400231u | ((HUD_LAYOUT_NAME / 8) << 10);   // ldr x17, [x17, #name]
  outs[nout++] = i, w[i++] = 0xb4000011u;   // cbz x17, out
  w[i++] = 0x5293b8a9u;   // movz w9, #0x9dc5
  w[i++] = 0x72b02389u;   // movk w9, #0x811c, lsl #16
  w[i++] = 0x5280326au;   // movz w10, #0x0193
  w[i++] = 0x72a0200au;   // movk w10, #0x0100, lsl #16
  w[i++] = 0x5280080cu;   // mov w12, #64
  l1 = i;
  w[i++] = 0x3840162bu;   // ldrb w11, [x17], #1
  l1e = i, w[i++] = 0x3400000bu;   // cbz w11, 1f
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  w[i++] = 0x7100058cu;   // subs w12, w12, #1
  w[i] = 0x54000001u | ((uint32_t)(l1 - i) & 0x7ffff) << 5; i++;   // b.ne l1
  hud_fix19(w, l1e, i);
  w[i++] = 0x528005ebu;   // 1: mov w11, #'/'
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  w[i++] = 0xf9400011u | ((HUD_PANE_PARENT / 8) << 10) | (P << 5);   // ldr x17, [P, #parent] (the parent's name: the same pane names come back in each Parts sub-layout)
  lp0 = i, w[i++] = 0xb4000011u;   // cbz x17, 3f (the root: an empty name)
  w[i++] = 0x91000231u | ((uint32_t)HUD_PANE_NAME << 10);   // add x17, x17, #name
  w[i++] = 0x5280030cu;   // mov w12, #24
  lp = i;
  w[i++] = 0x3840162bu;   // ldrb w11, [x17], #1
  lpe = i, w[i++] = 0x3400000bu;   // cbz w11, 3f
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  w[i++] = 0x7100058cu;   // subs w12, w12, #1
  w[i] = 0x54000001u | ((uint32_t)(lp - i) & 0x7ffff) << 5; i++;   // b.ne lp
  hud_fix19(w, lp0, i); hud_fix19(w, lpe, i);
  w[i++] = 0x528005ebu;   // 3: mov w11, #'/'
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  w[i++] = 0x91000011u | ((uint32_t)HUD_PANE_NAME << 10) | (P << 5);   // add x17, P, #name
  w[i++] = 0x5280030cu;   // mov w12, #24
  l2 = i;
  w[i++] = 0x3840162bu;   // ldrb w11, [x17], #1
  l2e = i, w[i++] = 0x3400000bu;   // cbz w11, 2f
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  w[i++] = 0x7100058cu;   // subs w12, w12, #1
  w[i] = 0x54000001u | ((uint32_t)(l2 - i) & 0x7ffff) << 5; i++;   // b.ne l2
  hud_fix19(w, l2e, i);
  w[i++] = 0x7100013fu;   // 2: cmp w9, #0
  w[i++] = 0x1a9f1529u;   // csinc w9, w9, wzr, ne (0 -> 1)
  {   // the trace: a key not yet in the seen set goes in it and into the ring (key, the layout's name pointer, the pane), the host logs it with names
    unsigned t0, tf, tl, t1, t2, t3, tn, tx;
    w[i++] = 0xb940220cu;   // ldr w12, [x16, #trace]
    t0 = i, w[i++] = 0x3400000cu;   // cbz w12, 9f
    w[i++] = 0xb940260au;   // ldr w10, [x16, #tidx]
    w[i++] = 0xb9402a0bu;   // ldr w11, [x16, #tread]
    w[i++] = 0x4b0b014au;   // sub w10, w10, w11
    w[i++] = 0x7108015fu;   // cmp w10, #512
    tf = i, w[i++] = 0x54000002u;   // b.hs 9f (the ring full: this key comes again at a later frame)
    w[i++] = 0x91402211u;   // add x17, x16, #seen (0x8000)
    w[i++] = 0x5288000cu;   // mov w12, #16384 (probes at most: a full set ends the search)
    w[i++] = 0x1200352au;   // and w10, w9, #0x3fff
    tl = i;
    w[i++] = 0xb86a5a2bu;   // ldr w11, [x17, w10, uxtw #2]
    w[i++] = 0x6b09017fu;   // cmp w11, w9
    t1 = i, w[i++] = 0x54000000u;   // b.eq 9f (sent already)
    t2 = i, w[i++] = 0x3400000bu;   // cbz w11, 8f
    w[i++] = 0x1100054au;   // add w10, w10, #1
    w[i++] = 0x1200354au;   // and w10, w10, #0x3fff
    w[i++] = 0x7100058cu;   // subs w12, w12, #1
    w[i] = 0x54000001u | ((uint32_t)(tl - i) & 0x7ffff) << 5; i++;   // b.ne tl
    t3 = i, w[i++] = 0x14000000u;   // b 9f
    tn = i;
    w[i++] = 0xb82a5a29u;   // 8: str w9, [x17, w10, uxtw #2]
    w[i++] = 0x9100920du;   // add x13, x16, #tidx
    tx = i;
    w[i++] = 0x885ffdaau;   // ldaxr w10, [x13] (UI calculated on several threads: each entry taken once)
    w[i++] = 0x1100054bu;   // add w11, w10, #1
    w[i++] = 0x880cfdabu;   // stlxr w12, w11, [x13]
    w[i] = 0x3500000cu | ((uint32_t)(tx - i) & 0x7ffff) << 5; i++;   // cbnz w12, tx
    w[i++] = 0x1200214au;   // and w10, w10, #0x1ff
    w[i++] = 0x91406211u;   // add x17, x16, #ring (0x18000)
    w[i++] = 0x8b0a1631u;   // add x17, x17, x10, lsl #5
    w[i++] = 0xb9000229u;   // str w9, [x17]
    w[i++] = 0xf940000du | ((HUD_DI_LAYOUT / 8) << 10) | (D << 5);   // ldr x13, [D, #layout]
    w[i++] = 0xf940000du | ((HUD_LAYOUT_NAME / 8) << 10) | (13 << 5);   // ldr x13, [x13, #name]
    w[i++] = 0xf900062du;   // str x13, [x17, #8]
    w[i++] = 0xf9000a20u | P;   // str P, [x17, #16]
    w[i++] = 0xf940000du | ((HUD_PANE_PARENT / 8) << 10) | (P << 5);   // ldr x13, [P, #parent]
    w[i++] = 0xf9000e2du;   // str x13, [x17, #24] (the host reads no pointer out of a pane that may be gone)
    w[i++] = 0xd5033abfu;   // dmb ishst
    w[i++] = 0xb900062bu;   // str w11, [x17, #4] (the sequence, last)
    hud_fix19(w, t0, i); hud_fix19(w, tf, i); hud_fix19(w, t1, i); hud_fix19(w, t2, tn); hud_fix26(w, t3, i);
    w[i++] = 0xb9400200u | ((HUD_SLOT_ON / 4) << 10) | 12;   // 9: ldr w12, [x16, #on]
    outs[nout++] = i, w[i++] = 0x3400000cu;   // cbz w12, out (tracing only)
  }
  w[i++] = 0xb940020cu | ((HUD_SLOT_MASK / 4) << 10);   // ldr w12, [x16, #mask]
  w[i++] = 0x0a0c012au;   // and w10, w9, w12
  w[i++] = 0x91000211u | ((uint32_t)HUD_SLOT_TABLE << 10);   // add x17, x16, #table
  l3 = i;
  w[i++] = 0x8b2a4e2bu;   // add x11, x17, w10, uxtw #3
  w[i++] = 0x2940356bu;   // ldp w11, w13, [x11]
  outs[nout++] = i, w[i++] = 0x3400000bu;   // cbz w11, out (not in the table)
  w[i++] = 0x6b09017fu;   // cmp w11, w9
  f1 = i, w[i++] = 0x54000000u;   // b.eq found
  w[i++] = 0x1100054au;   // add w10, w10, #1
  w[i++] = 0x0a0c014au;   // and w10, w10, w12
  w[i] = 0x14000000u | ((uint32_t)(l3 - i) & 0x3ffffffu); i++;   // b l3
  hud_fix19(w, f1, i);
  w[i++] = 0x2d407e1eu;   // found: ldp s30, s31, [x16] (dx, dy)
  s1 = i, w[i++] = hud_tbz(4, 13, 0);   // tbz w13, #stretch_y, 1f
  g1 = hud_stretch_guard(w, i, P, 1, &i);   // b.lt 1f (sized under half the layer's height: not a full-screen picture now)
  w[i++] = hud_ldr_q(29, P, HUD_PANE_MTX + 16);
  w[i++] = 0x4ebd1fbbu;   // mov v27.16b, v29.16b
  w[i++] = hud_ldr_s(28, 16, HUD_SLOT_QY);
  w[i++] = 0x4f9c93bdu;   // fmul v29.4s, v29.4s, v28.s[0]
  w[i++] = 0x6e1c677du;   // mov v29.s[3], v27.s[3] (the translation stays: a picture under a moved parent keeps its place)
  w[i++] = hud_str_q(29, P, HUD_PANE_MTX + 16);
  hud_fix14(w, s1, i); hud_fix19(w, g1, i);
  s2 = i, w[i++] = hud_tbz(5, 13, 0);   // 1: tbz w13, #stretch_x, 2f
  g2 = hud_stretch_guard(w, i, P, 0, &i);   // b.lt 2f (sized under half the layer's width)
  w[i++] = hud_ldr_q(29, P, HUD_PANE_MTX);
  w[i++] = 0x4ebd1fbbu;   // mov v27.16b, v29.16b
  w[i++] = hud_ldr_s(28, 16, HUD_SLOT_QX);
  w[i++] = 0x4f9c93bdu;   // fmul v29.4s, v29.4s, v28.s[0]
  w[i++] = 0x6e1c677du;   // mov v29.s[3], v27.s[3] (the translation stays: a picture under a moved parent keeps its place)
  w[i++] = hud_str_q(29, P, HUD_PANE_MTX);
  hud_fix14(w, s2, i); hud_fix19(w, g2, i);
  i = hud_axis(w, i, P, 1, 0, 1, 6, 31, HUD_SLOT_TY);   // 2: y (s31: dy)
  i = hud_axis(w, i, P, 0, 2, 3, 7, 30, HUD_SLOT_TX);   // x (s30: dx)
  for (unsigned k = 0; k < nout; k++) {   // out:
    if ((w[outs[k]] & 0x7e000000u) == 0x36000000u) hud_fix14(w, outs[k], i); else hud_fix19(w, outs[k], i);
  }
  w[i++] = 0xad447ffeu;   // ldp q30, q31, [sp, #128]
  w[i++] = 0xad4377fcu;   // ldp q28, q29, [sp, #96]
  w[i++] = 0xad426ffau;   // ldp q26, q27, [sp, #64]
  w[i++] = 0xf94053e9u;   // ldr x9, [sp, #160]
  w[i++] = 0xd51b4429u;   // msr fpsr, x9
  w[i++] = 0xf9401fe9u;   // ldr x9, [sp, #56]
  w[i++] = 0xd51b4209u;   // msr nzcv, x9
  w[i++] = 0xf9401bf1u;   // ldr x17, [sp, #48]
  w[i++] = 0xa94243edu;   // ldp x13, x16, [sp, #32]
  w[i++] = 0xa94133ebu;   // ldp x11, x12, [sp, #16]
  w[i++] = 0xa9402be9u;   // ldp x9, x10, [sp]
  w[i++] = 0x9102c3ffu;   // add sp, sp, #176
  if (gate < HUD_STUB_WORDS) hud_fix19(w, gate, i);   // tail:
  int64_t bd = ((int64_t)(site + 4) - (int64_t)(at + 4 * i)) / 4;
  if (bd < -(1 << 25) || bd >= (1 << 25)) return 0;
  w[i++] = 0x14000000u | ((uint32_t)bd & 0x3ffffffu);   // b back
  if (i > HUD_STUB_WORDS) return 0;
  memcpy(out, w, sizeof w);
  return 1;
}
// Writes the plan into the image at `base` (size bytes of code): the anchors' B to their stubs at `code` (HUD_STUB_WORDS words each) and the word rows.
// The count of words written, -1 (a site outside), -2 (a word that is not the expected one), -3 (the page or a stub out of reach). All or nothing.
static inline int hud_plan_apply(const struct hud_plan *p, uint8_t *image, uint64_t size, uint64_t base, uint64_t page, uint64_t code, uint32_t *stubs) {
  uint32_t aw[HUD_ANCHORS], tmp[HUD_STUB_WORDS];
  for (unsigned i = 0; i < p->na; i++) {
    const struct hud_anchor *a = &p->a[i];
    uint32_t old;
    if (a->off > size || size - a->off < 4) return -1;
    memcpy(&old, image + a->off, 4);
    if (old != a->expected) return -2;
    uint64_t at = code + 4 * HUD_STUB_WORDS * i;
    int64_t d = ((int64_t)at - (int64_t)(base + a->off)) / 4;
    if (d < -(1 << 25) || d >= (1 << 25) || !hud_stub(tmp, at, a, base + a->off, page)) return -3;
    aw[i] = 0x14000000u | ((uint32_t)d & 0x3ffffffu);
  }
  for (unsigned i = 0; i < p->nw; i++) {
    uint32_t old;
    if (p->w[i].off > size || size - p->w[i].off < 4) return -1;
    memcpy(&old, image + p->w[i].off, 4);
    if (old != p->w[i].expected) return -2;
  }
  for (unsigned i = 0; i < p->na; i++) {
    if (stubs) hud_stub(stubs + HUD_STUB_WORDS * i, code + 4 * HUD_STUB_WORDS * i, &p->a[i], base + p->a[i].off, page);
    memcpy(image + p->a[i].off, &aw[i], 4);
  }
  for (unsigned i = 0; i < p->nw; i++) memcpy(image + p->w[i].off, &p->w[i].word, 4);
  return (int)(p->na + p->nw);
}
#endif
