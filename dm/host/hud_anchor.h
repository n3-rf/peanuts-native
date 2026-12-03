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
//   <build>,anchor,m0x<off>,<expected>,x<obj>,<field>[,<field>...]
//            the site (a word that is neither PC-relative nor a branch, run first in the stub, which must not load the object's, the layout key's, the scale=
//            register's or the translation's nor write back to it); x<obj> the object (pane) being worked out. Up to 8 rows. The fields say where the UI
//            library keeps what the stub reads: nothing of any library is built in, the profile declares it (offsets hex 0x.. lower-case, or decimal, no leading 0):
//     pos=[x<r>:|sp:]<off>[:<stride>]   the translation the stub moves: x at <off>, y at <off> + <stride> (default 4: a vec2), from the object, from
//                                   register x<r> (a matrix the game builds elsewhere) or from the game's stack (sp:, its frame as the site sees it). nn::ui2d's world matrix (3 rows of 4 floats at + 0x70, the
//                                   translation last in each): pos=0x7c:16. Required
//     name=<form>                   the object's name in the key. Required, but with default=centre and no parent. <form>: <off>:<max> a string kept in the object (at most <max>
//                                   characters, 1..63), *<off>:<max> a pointer to a string, id:<off> a 32-bit id or hash (a row names it #<8 hex>),
//                                   @<op>[.<op>...]:<max> a string found by a path of up to 8 ops from the object (p, the place, and b, a base, both start there):
//                                     *<off>   p = the pointer at p + off (null: no name)       +<off>   p = p + off
//                                     r<off>   p = p + the u32 at p + off                       b        b = p
//                                     br<off>  p = b + the u32 at p + off                       i<off>*<stride><<n>|<b<off2>   p = p + stride x the u32
//                                     at the object's + off, while it is under n (or under the u32 at b + off2; at most one i). A u32 offset of 2^24 or more, a
//                                     null pointer or an index out of bounds: no name (as a null *<off>:<max>). Xenoblade's layer groups (a name only in the
//                                     resource): @*0xc0.r0x3c.b.r0x0.i0x358*0x1c<b0x4.br0x18:63
//     parent=<off>                  a pointer to the parent object, whose name (the same <form>) is the key's middle part (none: '' for every object)
//     layout=x<r>[/*<off>...]/<form>  the layout's (group's) name: from register x<r>, through up to 3 pointers (*<off>: the pointer at + <off>;
//                                   a null one leaves the object alone), then <form> as above (<max> up to 64). None: '' for every object
//     skip=<off>:<bit>|eq<v>|ne<v>  the object is left alone while bit <bit> (0..7) of its byte at + <off> is set (nn::ui2d: the game's own matrix), or
//                                   while that byte is (eq) or is not (ne) <v> (0..255). Up to 4 skip fields, any of them leaves the object alone
//     rows=<off>:<stride>           stretch_x / stretch_y scale the row of 4 floats at <off> / <off> + <stride> (from the translation's register),
//                                   the translation's own lanes kept. None: the stretch actions do nothing at this site
//     mat=<x>[.<x>...]/<y>[.<y>...][/corner]   stretch_x / stretch_y on a matrix whose terms are not two 16-byte rows (a 2x3 float matrix, say): the floats
//                                   at pos's x + <x> (1..4 of them, 4-aligned, 4..4092) are scaled by the layer's growth along x, those at + <y> along y, and
//                                   the translation with them, after the moves: the object scaled about the screen's centre (t' = q t), so a 16:9 cover
//                                   becomes the whole layer. /corner: a layer whose origin is its corner and whose 16:9 frame the growth half moves to the
//                                   middle (default=centre here, or the parent's at a child site): t' = q (t - growth half). Not with rows=
//     size=<off>                    the object's width and height (floats, + 0 and + 4) the stretch floor compares (none: no floor)
//     gate=w<n>                     the stub does nothing when w<n> is 0 (Mario Kart 8 Deluxe's two sites are reached by panes whose matrix is not new)
//     axes=y|x|xy                   which of the layer's growths the game's 2D rows draw (y by default)
//     default=centre                every object starts moved by the growth half (+x, +y: a layer whose origin is its top-left corner keeps the
//                                   16:9 frame in the middle); a pane row's actions come on top. No name: every object is moved so
//     ydown=1                       up is -y (a layer whose y grows downwards): the up / down actions swap their sign, the centre does not
//     scale=m0x<off>|x<r>[/*<off>...]/<off>[:<stride>]   the translation's unit: dx, dy (layout units) times the floats at <off> / <off> + <stride>
//                                   (default 4), from the module's word at + <off> or register x<r>, through up to 4 pointers (a null one: left
//                                   alone). None: layout units. Every anchor with scale=: the layer's own size is not needed (no aspect_plan rows)
//   <build>,word,m0x<off>,<expected>,<new>          a word as it is (Layout::Calculate's AND W3,W20,#1 made MOV W3,#1: every pane recomputed)
//   <build>,pane,<layout>,<parent>/<pane>,<action>[+<action>...]   up down left right auto_y auto_x stretch_y stretch_x (dm/tools/hud_anchor_rows.py)
//            the layout up to 64 characters, '-' for an anchor without layout=; the names up to 63, the pane's empty for an anchor without name= (the
//            object itself: a root matched by its layout alone), the parent's empty for the root; #<8 hex> an id for an anchor that reads ids (id:).
//            Keyed as each anchor that can give those names sums them (hud_row_fits: each part there exactly when that anchor has it, no longer than
//            it reads); a row no anchor can give is refused
//   <build>,stretch_min,<y>,<x>                     stretch_y / stretch_x act only while the pane's own size is at least <y> tall / <x> wide (size keys move
//            it): a full-screen picture an animation shrinks into a small window (Breath of the Wild's mini-map, 360 640) keeps its shape there.
//            No row: 0 0, every size stretches (Super Mario Odyssey's wipe bars grow from 0 to 360 tall, Mario Kart 8 Deluxe's 6P views are 424 wide)
//   <build>,edge_at,<y>,<x>                         auto_y / auto_x: from which |y| / |x| of the pane's place a pane is at an edge (default 140, 360)
// nn::ui2d (Breath of the Wild 1.9.0, Super Mario Odyssey 1.4.1, Mario Kart 8 Deluxe 4.0.1) is declared in each game's own hud_anchor row: the flags at
// + 0x58 (bit 6), the parent at + 0x18, the name at + 0xb8 (24 characters), the world matrix at + 0x70, the size at + 0x50, the layout through the
// DrawInfo (+ 0xc0, then its lyt1 name's pointer at + 0x30).
#ifndef DM_HUD_ANCHOR_H
#define DM_HUD_ANCHOR_H
#include "fpslocker_plan.h"
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define HUD_ANCHORS 8
#define HUD_WORDS 8
#define HUD_PANES 1000
#define HUD_TABLE 2048   // entries, a power of two (at most half full)
#define HUD_STUB_WORDS 384   // the longest stub any row the parser takes can make fits (test_hud_anchor: the longest row); 8 of them in HUD_CODE_BYTES
#define HUD_CODE_BYTES 0x4000   // the stubs' code area (loader.c)
#define HUD_ROW_FIELDS 20   // a row's fields at most (build, kind, site, word, object and every key once, skip 4 times; build.gradle: the same)
_Static_assert(HUD_ANCHORS * HUD_STUB_WORDS * 4 <= HUD_CODE_BYTES, "the stubs overflow their code area");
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
// actions (bits of a table entry)
#define HUD_UP 1u
#define HUD_DOWN 2u
#define HUD_RIGHT 4u
#define HUD_LEFT 8u
#define HUD_STRETCH_Y 16u
#define HUD_STRETCH_X 32u
#define HUD_AUTO_Y 64u
#define HUD_AUTO_X 128u
#define HUD_CENTRE 256u   // default=centre: the stub's own bit (no row names it), moved by the layer's growth half on both axes
// Where the stub reads a name: none, a string in the object (inline), a pointer to one, or a 32-bit id (hashed as its 4 bytes, a row names it #<8 hex>)
#define HUD_NAME_NONE 0
#define HUD_NAME_INLINE 1
#define HUD_NAME_PTR 2
#define HUD_NAME_ID 3
#define HUD_NAME_PATH 4   // @<op>...:<max>: a string found by a path (struct hud_name's op[])
#define HUD_LSTEPS 3   // pointers from the layout key's register to its name
#define HUD_NAME_OPS 8   // a path's ops at most
#define HUD_REL_LIMIT 0x1000000u   // a path's u32 offsets (r, br) under 16 MiB, else no name
// A path's ops: p (the place, the stub's x17) and b (the base, x13) start at the object (its register copied in x11 for i)
#define HUD_OP_DEREF 1   // *<off>: p = [p + off] (u64), null: no name
#define HUD_OP_ADD 2     // +<off>: p += off
#define HUD_OP_REL 3     // r<off>: p += u32[p + off]
#define HUD_OP_MARK 4    // b: b = p
#define HUD_OP_BREL 5    // br<off>: p = b + u32[p + off]
#define HUD_OP_INDEX 6   // i<off>*<stride><<n> | <b<off2>: i = u32[object + off], under n (const) or under u32[b + off2]; p += stride x i
struct hud_name {
  uint8_t form, max; uint16_t off;
  uint8_t nop, ibase; uint16_t ilim;   // the path (HUD_NAME_PATH): its ops; i's bound: ibase 0 the constant ilim, 1 the u32 at b + ilim
  uint8_t op[HUD_NAME_OPS]; uint16_t arg[HUD_NAME_OPS], arg2[HUD_NAME_OPS];
};
// Reading a name on the host (the trace): rd reads guest memory and answers 0 when it could (the host's plat_mem_read: a pointer from a pane the
// game freed meanwhile gives no name, not a fault); NULL reads in place (tests)
typedef int (*hud_read_fn)(uint64_t addr, void *buf, size_t len);
static inline int hud_rd(hud_read_fn rd, uint64_t a, void *b, size_t n) {
  if (a < 0x1000) return -1;
  if (rd) return rd(a, b, n);
  memcpy(b, (const void *)(uintptr_t)a, n);
  return 0;
}
// Where a name of form n is for the object at obj (the string's address; the id's for id:), as the stub finds it: 0 when there is none
static inline uint64_t hud_name_at(const struct hud_name *n, uint64_t obj, hud_read_fn rd) {
  uint64_t p = obj, b = obj, q;
  uint32_t u, lim;
  if (obj < 0x1000) return 0;
  if (n->form == HUD_NAME_INLINE || n->form == HUD_NAME_ID) return obj + n->off;
  if (n->form == HUD_NAME_PTR) return hud_rd(rd, obj + n->off, &q, 8) ? 0 : q;
  if (n->form != HUD_NAME_PATH) return 0;
  for (unsigned k = 0; k < n->nop; k++) {
    switch (n->op[k]) {
    case HUD_OP_DEREF: if (hud_rd(rd, p + n->arg[k], &p, 8) || !p) return 0; break;
    case HUD_OP_ADD: p += n->arg[k]; break;
    case HUD_OP_REL: case HUD_OP_BREL:
      if (hud_rd(rd, p + n->arg[k], &u, 4) || u >= HUD_REL_LIMIT) return 0;
      p = (n->op[k] == HUD_OP_REL ? p : b) + u; break;
    case HUD_OP_MARK: b = p; break;
    case HUD_OP_INDEX:
      lim = n->ilim;
      if (hud_rd(rd, obj + n->arg[k], &u, 4) || (n->ibase && hud_rd(rd, b + n->ilim, &lim, 4)) || u >= lim) return 0;
      p += (uint64_t)n->arg2[k] * u; break;
    default: return 0;
    }
  }
  return p;
}
// Where the game keeps the translation's unit (scale=): from a register or a module offset (an ADRP to it: a GOT entry, say), through pointers,
// to two floats (x, then y at + stride) the layer's growth (layout units) is multiplied by
#define HUD_SKIPS 4   // skip= fields of an anchor at most
#define HUD_SKIP_BIT 0
#define HUD_SKIP_EQ 1
#define HUD_SKIP_NE 2
#define HUD_PATH_NONE 0
#define HUD_PATH_REG 1
#define HUD_PATH_MOD 2
struct hud_path { uint8_t kind, reg, n; uint16_t step[HUD_LSTEPS + 1], off, stride; uint32_t moff; };
struct hud_anchor {
  uint64_t off; uint32_t expected; uint8_t pane, gate, axes;   // the object's register; gate 0xff: none; axes bit 0 y, bit 1 x
  uint8_t preg; uint16_t tx, ty;   // the translation: x at preg + tx, y at preg + ty
  int32_t rowx, rowy, size, parent;   // -1: none (rows from preg; size, parent from the object)
  uint8_t nskip, lreg, nl, tdesc;   // tdesc: the first anchor of the plan whose names are read alike (the trace's entries say which)
  struct hud_skip { uint16_t off; uint8_t kind, val; } skip[HUD_SKIPS];   // kind HUD_SKIP_BIT (val: the bit), HUD_SKIP_EQ, HUD_SKIP_NE (val: the byte)
  uint16_t lstep[HUD_LSTEPS];
  struct hud_name name, lname;   // lname.form HUD_NAME_NONE: no layout key
  uint8_t centre, ydown;   // default=centre: every object starts moved by the growth half (+x, +y), and one no row names is moved so; ydown: up is -y
  struct hud_path scale;
  uint8_t nmat[2], corner;   // mat=: how many terms along x ([0]) and y ([1]); corner: the translation less the growth half before it is scaled
  uint16_t mat[2][4];   // the terms, from pos's x offset
};
struct hud_word { uint64_t off; uint32_t expected, word; };
struct hud_plan {
  struct hud_anchor a[HUD_ANCHORS]; unsigned na;
  struct hud_word w[HUD_WORDS]; unsigned nw;
  uint32_t key[HUD_PANES], act[HUD_PANES]; unsigned np;
  float edge_y, edge_x;
  float min_y, min_x;   // stretch_min (0 0: no floor)
  uint8_t axes;   // the union of the anchors' axes
  uint8_t own_scale;   // every anchor reads its unit from the game (scale=): the library sizes itself to its target, no aspect row needs to grow it
};
// FNV-1a over the layout's name, '/', the parent pane's name ('' for the root), '/', the pane's name: the stub's own sum; 0 is the empty slot's, so 1 stands
// for it. A name "#<8 hex>" is an id (name=id:<off>): its 4 bytes, low first
static inline uint32_t hud_fnv(uint32_t h, const char *s, unsigned max) {
  for (unsigned i = 0; i < max && s[i]; i++) h = (h ^ (uint8_t)s[i]) * 0x01000193u;
  return h;
}
static inline int hud_id_text(const char *s, uint32_t *v) {
  if (s[0] != '#' || strlen(s) != 9 || strspn(s + 1, "0123456789abcdefABCDEF") != 8) return 0;
  *v = (uint32_t)strtoul(s + 1, NULL, 16);
  return 1;
}
static inline uint32_t hud_el(uint32_t h, const char *s, unsigned max, int id) {   // id: the anchor reads this part as a 32-bit id (id:<off>)
  uint32_t v;
  if (!id || !hud_id_text(s, &v)) return hud_fnv(h, s, max);
  for (unsigned k = 0; k < 4; k++) h = (h ^ ((v >> (8 * k)) & 0xff)) * 0x01000193u;
  return h;
}
// The key of a row's names as an anchor whose layout (lid) / object names (nid) are ids sums them: "#<8 hex>" is an id only there
static inline uint32_t hud_key_as(const char *layout, const char *parent, const char *pane, int lid, int nid) {
  uint32_t h = hud_el(0x811c9dc5u, layout, 64, lid);
  h = (h ^ '/') * 0x01000193u;
  h = hud_el(h, parent, 63, nid);
  h = (h ^ '/') * 0x01000193u;
  h = hud_el(h, pane, 63, nid);
  return h ? h : 1;
}
static inline uint32_t hud_key(const char *layout, const char *parent, const char *pane) { return hud_key_as(layout, parent, pane, 1, 1); }
// Whether anchor a can ever give the key of a row naming layout / parent / pane ('' : none): the layout part present exactly when the anchor has a
// layout=, the pane's name exactly when it has a name=, the parent's only with parent=; each no longer than the anchor reads, an id part "#<8 hex>"
static inline int hud_row_fits(const struct hud_anchor *a, const char *layout, const char *parent, const char *pane) {
  uint32_t v;
  const struct hud_name *n = &a->name, *l = &a->lname;
  if ((l->form == HUD_NAME_NONE) != !*layout || (n->form == HUD_NAME_NONE) != !*pane || (*parent && a->parent < 0)) return 0;
  if (*layout && (l->form == HUD_NAME_ID ? !hud_id_text(layout, &v) : strlen(layout) > l->max)) return 0;
  for (const char *e = parent; e; e = e == parent ? pane : NULL)
    if (*e && (n->form == HUD_NAME_ID ? !hud_id_text(e, &v) : strlen(e) > n->max)) return 0;
  return 1;
}
// A name as the trace logs it (and hud_key reads it back): the string at s (at most max characters), or #<8 hex> for an id
static inline void hud_name_text(char *out, size_t cap, int id, uint32_t v, const char *s, unsigned max) {
  unsigned i = 0;
  if (id) { snprintf(out, cap, "#%08x", v); return; }
  if (s) for (; i < max && i + 1 < cap && s[i]; i++) out[i] = s[i] >= 0x20 && s[i] < 0x7f ? s[i] : '?';
  out[i] = 0;
}
// The name of form n for the object at obj as the trace logs it: the string (read whole, or byte by byte where the whole cannot be read), #<8 hex>
// for an id, '' for none
static inline void hud_name_read(char *out, size_t cap, const struct hud_name *n, uint64_t obj, hud_read_fn rd) {
  char s[65] = {0};
  uint32_t id = 0;
  uint64_t a = hud_name_at(n, obj, rd);
  unsigned max = n->max < 64 ? n->max : 64;
  if (n->form == HUD_NAME_ID) { if (a && !hud_rd(rd, a, &id, 4)) hud_name_text(out, cap, 1, id, NULL, 0); else out[0] = 0; return; }
  if (a && hud_rd(rd, a, s, max)) for (unsigned i = 0; i < max && !hud_rd(rd, a + i, s + i, 1) && s[i]; i++) {}
  s[64] = 0;
  hud_name_text(out, cap, 0, 0, a ? s : NULL, max);
}
static inline int hud_actions(const char *s, uint32_t *out) {
  static const char *names[8] = {"up", "down", "right", "left", "stretch_y", "stretch_x", "auto_y", "auto_x"};
  char buf[128];
  if (strlen(s) >= sizeof buf || !*s) return 0;
  strcpy(buf, s);
  uint32_t a = 0;
  char *save = NULL;
  if (buf[0] == '+' || buf[strlen(buf) - 1] == '+' || strstr(buf, "++")) return 0;   // an empty action (build.gradle: the same)
  for (char *t = strtok_r(buf, "+", &save); t; t = strtok_r(NULL, "+", &save)) {
    unsigned k = 0;
    while (k < 8 && strcmp(t, names[k])) k++;
    if (k == 8 || a >> k & 1) return 0;   // unknown, or twice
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
// The registers the stub reads from: the object's, the translation's and the layout key's
static inline int hud_reg_used(const struct hud_anchor *a, unsigned r) {   // 31: SP when the translation is on the game's stack (pos=sp:)
  return r == a->pane || r == a->preg || (a->lname.form != HUD_NAME_NONE && r == a->lreg) || (a->scale.kind == HUD_PATH_REG && r == a->scale.reg);
}
// Whether the site's word can run in the stub before it saves anything: a load or store that is not PC-relative and neither loads into nor writes back to
// a register the stub reads from, or a MOV-type immediate (MOVZ, MOVN, ORR from WZR: MOV W22,#1) whose destination is none of them
static inline int hud_site_ok(uint32_t e, const struct hud_anchor *a) {
  unsigned t = e & 31, n = (e >> 5) & 31;
  // Register 31 is SP or the zero register by the instruction's class: only SP is a register the stub may read (pos=sp:); a write to the zero
  // register changes nothing (hz: t is the zero register here)
#define HUD_DEST_OK(hz) ((hz) && t == 31 ? 1 : t != 31 && !hud_reg_used(a, t))
  if ((e & 0x1f000000u) == 0x11000000u) return (e >> 29) & 1 ? HUD_DEST_OK(1) : HUD_DEST_OK(0);   // ADD / SUB (immediate): ADDS / SUBS to the zero register (CMP / CMN); never into SP
  if ((e & 0x7fe0ffe0u) == 0x2a0003e0u) return HUD_DEST_OK(1);   // MOV (register): ORR from the zero register
  if ((e & 0x1f000000u) == 0x12000000u) {   // logical (immediate) or move wide (immediate)
    if ((e & 0x1f800000u) == 0x12000000u && n != 31) return 0;   // logical: only from the zero register
    return HUD_DEST_OK((e & 0x1f800000u) == 0x12800000u || ((e >> 29) & 3) == 3);   // move wide and ANDS: to the zero register; AND / ORR / EOR: SP
  }
  if ((e & 0x3b000000u) == 0x18000000u || (e & 0x0a000000u) != 0x08000000u) return 0;   // literal loads; anything not a load or store
  if ((e & 0x3f000000u) == 0x08000000u || (e & 0x3f200c00u) == 0x38200000u || (e & 0xbe000000u) == 0x0c000000u) return 0;   // exclusives and atomics (a STXR the stub's accesses would fail), SIMD structure loads / stores (their write-back)
  int pair = (e & 0x3a000000u) == 0x28000000u, vec = (e >> 26) & 1;
  int load = pair ? (int)((e >> 22) & 1) : (int)((e >> 22) & 3) != 0;
  int wb = pair ? (((e >> 23) & 3) == 1 || ((e >> 23) & 3) == 3) : ((e & 0x3b000000u) == 0x38000000u && !((e >> 21) & 1) && ((e >> 10) & 1));
  unsigned t2 = (e >> 10) & 31;
  if (load && !vec && ((t != 31 && hud_reg_used(a, t)) || (pair && t2 != 31 && hud_reg_used(a, t2)))) return 0;   // a load into the zero register: nothing
  if (wb && hud_reg_used(a, n)) return 0;   // the base: 31 is SP
  return 1;
}
#undef HUD_DEST_OK
// A module offset m0x<hex> (lower-case, at most 8 digits) and a word (8 lower-case hex digits, its bytes in memory order), as build.gradle takes them
static inline int hud_moff(const char *s, uint64_t *v) { return !strncmp(s, "m0x", 3) && strlen(s + 3) <= 8 && strspn(s + 3, "0123456789abcdef") == strlen(s + 3) && fpw_plan_hex(s + 1, v); }
static inline int hud_word8(const char *s, uint32_t *w) { return strspn(s, "0123456789abcdef") == 8 && fpw_plan_word(s, w); }
// A threshold: digits, optionally a point and digits (build.gradle: the same)
static inline int hud_float(const char *s, float *v) {
  size_t n = strspn(s, "0123456789");
  if (!n || (s[n] && (s[n] != '.' || !s[n + 1] || strspn(s + n + 1, "0123456789") != strlen(s + n + 1)))) return 0;
  *v = strtof(s, NULL);
  return 1;
}
// An offset field: hex (0x and lower-case digits) or decimal (no leading 0: never octal), at most lim, a multiple of al (build.gradle: the same rule)
static inline int hud_num(const char *s, unsigned lim, unsigned al, uint32_t *v) {
  char *end;
  int hex = s[0] == '0' && s[1] == 'x';
  const char *d = hex ? s + 2 : s;
  if (!*d || strspn(d, hex ? "0123456789abcdef" : "0123456789") != strlen(d) || strlen(d) > 10 || (!hex && d[0] == '0' && d[1])) return 0;
  unsigned long n = strtoul(d, &end, hex ? 16 : 10);
  if (*end || n > lim || n % al) return 0;
  *v = (uint32_t)n;
  return 1;
}
// "<a>:<b>" into two numbers (b optional when bdef >= 0)
static inline int hud_pair(const char *s, unsigned alim, unsigned aal, unsigned blim, long bdef, uint32_t *x, uint32_t *y) {
  char t[32];
  const char *c = strchr(s, ':');
  if (strlen(s) >= sizeof t) return 0;
  if (!c) { if (bdef < 0) return 0; *y = (uint32_t)bdef; return hud_num(s, alim, aal, x); }
  memcpy(t, s, (size_t)(c - s)); t[c - s] = 0;
  return hud_num(t, alim, aal, x) && hud_num(c + 1, blim, 1, y);
}
// One op of a path (hud_name_at's) into n
static inline int hud_path_op(const char *t, struct hud_name *n) {
  uint32_t x, y;
  unsigned k = n->nop;
  if (k == HUD_NAME_OPS) return 0;
  if (!strcmp(t, "b")) { n->op[k] = HUD_OP_MARK; n->nop++; return 1; }
  if (t[0] == '*') { if (!hud_num(t + 1, 32760, 8, &x)) return 0; n->op[k] = HUD_OP_DEREF; }
  else if (t[0] == '+') { if (!hud_num(t + 1, 4095, 1, &x) || !x) return 0; n->op[k] = HUD_OP_ADD; }
  else if (t[0] == 'r') { if (!hud_num(t + 1, 16380, 4, &x)) return 0; n->op[k] = HUD_OP_REL; }
  else if (t[0] == 'b' && t[1] == 'r') { if (!hud_num(t + 2, 16380, 4, &x)) return 0; n->op[k] = HUD_OP_BREL; }
  else if (t[0] == 'i') {   // i<off>*<stride><<n>|<b<off2>
    char a[24];
    const char *st = strchr(t, '*'), *lt = st ? strchr(st, '<') : NULL;
    for (unsigned j = 0; j < k; j++) if (n->op[j] == HUD_OP_INDEX) return 0;   // one index (it reads the object through x11, which its bound overwrites)
    if (!st || !lt || (size_t)(st - t - 1) >= sizeof a || (size_t)(lt - st - 1) >= sizeof a) return 0;
    memcpy(a, t + 1, (size_t)(st - t - 1)); a[st - t - 1] = 0;
    if (!hud_num(a, 16380, 4, &x)) return 0;
    memcpy(a, st + 1, (size_t)(lt - st - 1)); a[lt - st - 1] = 0;
    if (!hud_num(a, 65535, 1, &y) || !y) return 0;
    n->arg2[k] = (uint16_t)y;
    if (lt[1] == 'b') { if (!hud_num(lt + 2, 16380, 4, &y)) return 0; n->ibase = 1; }
    else if (!hud_num(lt + 1, 65535, 1, &y) || !y) return 0;
    n->ilim = (uint16_t)y; n->op[k] = HUD_OP_INDEX;
  } else return 0;
  n->arg[k] = (uint16_t)x; n->nop++;
  return 1;
}
// A name form: <off>:<max>, *<off>:<max>, id:<off>, @<op>[.<op>...]:<max>
static inline int hud_name_form(const char *s, unsigned maxlim, struct hud_name *n) {
  uint32_t o, m;
  if (*s == '@') {   // a path: the ops between '.', then :<max>
    char t[128], *save = NULL;
    const char *c = strrchr(s, ':');
    if (!c || (size_t)(c - s) >= sizeof t || !hud_num(c + 1, maxlim, 1, &m) || !m) return 0;
    memcpy(t, s + 1, (size_t)(c - s - 1)); t[c - s - 1] = 0;
    if (!*t || t[0] == '.' || t[strlen(t) - 1] == '.' || strstr(t, "..")) return 0;
    for (char *q = strtok_r(t, ".", &save); q; q = strtok_r(NULL, ".", &save)) if (!hud_path_op(q, n)) return 0;
    n->form = HUD_NAME_PATH; n->max = (uint8_t)m;
    return 1;
  }
  if (!strncmp(s, "id:", 3)) { if (!hud_num(s + 3, 16380, 4, &o)) return 0; n->form = HUD_NAME_ID; n->off = (uint16_t)o; n->max = 4; return 1; }
  int ptr = *s == '*';
  if (!hud_pair(s + ptr, ptr ? 32760 : 4095, ptr ? 8 : 1, maxlim, -1, &o, &m) || !m) return 0;
  n->form = ptr ? HUD_NAME_PTR : HUD_NAME_INLINE; n->off = (uint16_t)o; n->max = (uint8_t)m;
  return 1;
}
// One axis of mat=: 1..4 offsets between '.', each 4..4092 and 4-aligned (len characters at s; build.gradle: the same)
static inline int hud_mat_terms(const char *s, size_t len, uint16_t *out, uint8_t *n) {
  size_t i = 0;
  *n = 0;
  for (;;) {
    size_t j = i;
    uint32_t x;
    char t[16];
    while (j < len && s[j] != '.') j++;
    if (j == i || j - i >= sizeof t || *n == 4) return 0;
    memcpy(t, s + i, j - i); t[j - i] = 0;
    if (!hud_num(t, 4092, 4, &x) || !x) return 0;
    out[(*n)++] = (uint16_t)x;
    if (j == len) return 1;
    i = j + 1;
  }
}
static inline int hud_stub(uint32_t *out, uint64_t at, const struct hud_anchor *a, uint64_t site, uint64_t page);
// One anchor field (key=value) into a
static inline int hud_anchor_field(const char *f, struct hud_anchor *a, unsigned *seen) {
  const char *v = strchr(f, '=');
  if (!v) return 0;
  size_t k = (size_t)(v - f);
  v++;
#define HUD_KEY(s, bit) (k == strlen(s) && !strncmp(f, s, k) && !(*seen & (bit)) && (*seen |= (bit)))
  uint32_t x = 0, y = 0;
  if (HUD_KEY("gate", 1)) {
    char *end; unsigned long g = v[0] == 'w' ? strtoul(v + 1, &end, 10) : 99;
    if (g > 30 || v[1] < '0' || v[1] > '9' || (v[1] == '0' && v[2]) || *end) return 0;
    a->gate = (uint8_t)g; return 1;
  }
  if (HUD_KEY("axes", 2)) {
    if (!strcmp(v, "y")) a->axes = 1; else if (!strcmp(v, "x")) a->axes = 2; else if (!strcmp(v, "xy")) a->axes = 3; else return 0;
    return 1;
  }
  if (HUD_KEY("pos", 4)) {
    char t[32];
    const char *c = v[0] == 'x' ? strchr(v, ':') : NULL;
    if (!strncmp(v, "sp:", 3)) { a->preg = 31; v += 3; }   // a matrix on the game's stack (the stub's own frame is added)
    else if (v[0] == 'x') {
      if (!c || (size_t)(c - v) >= sizeof t) return 0;
      memcpy(t, v, (size_t)(c - v)); t[c - v] = 0;
      if (!hud_xreg(t, &a->preg)) return 0;
      v = c + 1;
    }
    if (!hud_pair(v, 16380, 4, 16380, 4, &x, &y) || x + y > 16380 || y % 4 || !y) return 0;
    a->tx = (uint16_t)x; a->ty = (uint16_t)(x + y);
    return 1;
  }
  if (HUD_KEY("name", 8)) return hud_name_form(v, 63, &a->name);
  if (HUD_KEY("parent", 16)) { if (!hud_num(v, 32760, 8, &x)) return 0; a->parent = (int32_t)x; return 1; }
  if (k == 4 && !strncmp(f, "skip", 4)) {   // up to HUD_SKIPS: <off>:<bit>, <off>:eq<v>, <off>:ne<v>
    const char *c = strchr(v, ':');
    char t[16];
    uint8_t kind = HUD_SKIP_BIT;
    if (a->nskip == HUD_SKIPS || !c || (size_t)(c - v) >= sizeof t) return 0;
    memcpy(t, v, (size_t)(c - v)); t[c - v] = 0;
    if (!hud_num(t, 4095, 1, &x)) return 0;
    c++;
    if (!strncmp(c, "eq", 2)) { kind = HUD_SKIP_EQ; c += 2; } else if (!strncmp(c, "ne", 2)) { kind = HUD_SKIP_NE; c += 2; }
    if (!hud_num(c, kind == HUD_SKIP_BIT ? 7 : 255, 1, &y)) return 0;
    a->skip[a->nskip].off = (uint16_t)x; a->skip[a->nskip].kind = kind; a->skip[a->nskip].val = (uint8_t)y; a->nskip++;
    return 1;
  }
  if (HUD_KEY("rows", 64)) {
    if (!hud_pair(v, 65520, 16, 65520, -1, &x, &y) || !y || y % 16 || x + y > 65520) return 0;
    a->rowx = (int32_t)x; a->rowy = (int32_t)(x + y);
    return 1;
  }
  if (HUD_KEY("mat", 4096)) {   // <x>[.<x>...]/<y>[.<y>...][/corner]
    const char *s1 = strchr(v, '/'), *s2 = s1 ? strchr(s1 + 1, '/') : NULL;
    if (strlen(v) >= 64 || !s1 || (s2 && strcmp(s2 + 1, "corner"))) return 0;
    a->corner = s2 != NULL;
    return hud_mat_terms(v, (size_t)(s1 - v), a->mat[0], &a->nmat[0]) && hud_mat_terms(s1 + 1, s2 ? (size_t)(s2 - s1 - 1) : strlen(s1 + 1), a->mat[1], &a->nmat[1]);
  }
  if (HUD_KEY("default", 512)) { if (strcmp(v, "centre")) return 0; a->centre = 1; return 1; }
  if (HUD_KEY("ydown", 1024)) { if (strcmp(v, "1")) return 0; a->ydown = 1; return 1; }
  if (HUD_KEY("scale", 2048)) {   // m0x<off>|x<r>[/*<off>...]/<off>[:<stride>]
    char t[96], *save = NULL, *parts[HUD_LSTEPS + 3];
    unsigned np = 0;
    uint64_t mo;
    if (strlen(v) >= sizeof t) return 0;
    strcpy(t, v);
    for (char *q = strtok_r(t, "/", &save); q; q = strtok_r(NULL, "/", &save)) { if (np == HUD_LSTEPS + 3) return 0; parts[np++] = q; }
    if (np < 2) return 0;
    if (parts[0][0] == 'm') {
      if (!hud_moff(parts[0], &mo)) return 0;
      a->scale.kind = HUD_PATH_MOD; a->scale.moff = (uint32_t)mo;
    } else if (hud_xreg(parts[0], &a->scale.reg)) a->scale.kind = HUD_PATH_REG;
    else return 0;
    for (unsigned i = 1; i + 1 < np; i++) { if (parts[i][0] != '*' || !hud_num(parts[i] + 1, 32760, 8, &x)) return 0; a->scale.step[a->scale.n++] = (uint16_t)x; }
    if (!hud_pair(parts[np - 1], 16380, 4, 16380, 4, &x, &y) || x + y > 16380 || y % 4) return 0;
    a->scale.off = (uint16_t)x; a->scale.stride = (uint16_t)y;
    return 1;
  }
  if (HUD_KEY("size", 128)) { if (!hud_num(v, 16376, 4, &x)) return 0; a->size = (int32_t)x; return 1; }
  if (HUD_KEY("layout", 256)) {   // x<r>[/*<off>...]/<form>
    char t[160], *save = NULL, *parts[HUD_LSTEPS + 2];
    unsigned np = 0;
    if (strlen(v) >= sizeof t) return 0;
    strcpy(t, v);
    for (char *q = strtok_r(t, "/", &save); q; q = strtok_r(NULL, "/", &save)) { if (np == HUD_LSTEPS + 2) return 0; parts[np++] = q; }
    if (np < 2 || !hud_xreg(parts[0], &a->lreg)) return 0;
    for (unsigned i = 1; i + 1 < np; i++) { if (parts[i][0] != '*' || !hud_num(parts[i] + 1, 32760, 8, &x)) return 0; a->lstep[a->nl++] = (uint16_t)x; }
    return hud_name_form(parts[np - 1], 64, &a->lname);
  }
#undef HUD_KEY
  return 0;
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
  unsigned centre = 0, nrow = 0;
  struct hud_row { const char *l, *p, *n; uint32_t act; } *row = malloc(HUD_PANES * sizeof *row);   // the pane rows, keyed once every anchor is read
  if (!row) { free(buf); return -1; }
  char *save = NULL;
  for (char *line = strtok_r(buf, ";", &save); line && !bad; line = strtok_r(NULL, ";", &save)) {
    char *f[HUD_ROW_FIELDS] = {0}, *p = line;
    unsigned nf = 0;
    for (;;) {
      if (nf == HUD_ROW_FIELDS) { bad = 1; break; }
      f[nf++] = p;
      char *c = strchr(p, ',');
      if (!c) break;
      *c = 0; p = c + 1;
    }
    for (unsigned k = 0; k < nf && !bad; k++) for (const char *q = f[k]; *q; q++) if (*q < 0x21 || *q > 0x7e || *q == '"' || *q == '\\') { bad = 1; break; }   // build.gradle's characters
    if (bad || nf < 4 || strlen(f[0]) != 32 || strspn(f[0], "0123456789abcdef") != 32) { bad = 1; break; }
    int mine = !strcmp(f[0], build);
    if (!strcmp(f[1], "anchor")) {
      struct hud_anchor a;
      memset(&a, 0, sizeof a);
      a.gate = 0xff; a.axes = 1; a.rowx = a.rowy = a.size = a.parent = -1;
      unsigned seen = 0;
      if (nf < 7 || !hud_moff(f[2], &a.off) || (a.off & 3) || !hud_word8(f[3], &a.expected) || !hud_xreg(f[4], &a.pane)) { bad = 1; break; }
      a.preg = a.pane;
      for (unsigned i = 5; i < nf && !bad; i++) if (!hud_anchor_field(f[i], &a, &seen)) bad = 1;
      if (bad || !(seen & 4) || (!(seen & 8) && (a.parent >= 0 || !a.centre)) || !hud_site_ok(a.expected, &a)) { bad = 1; break; }   // no name: only for default=centre
      if (a.preg == 31) {   // on the game's stack: past the stub's own 176 bytes
        if (a.ty + 176u > 16380u || (a.rowy >= 0 && a.rowy + 176 > 65520)) { bad = 1; break; }
        a.tx = (uint16_t)(a.tx + 176); a.ty = (uint16_t)(a.ty + 176);
        if (a.rowx >= 0) { a.rowx += 176; a.rowy += 176; if (a.rowx % 16) { bad = 1; break; } }
      }
      if (a.nmat[0]) {   // mat=: not with rows=; every term its own float, neither of the translation's, within an LDR's reach
        unsigned nt = 0;
        uint16_t all[8];
        if (a.rowx >= 0) { bad = 1; break; }
        for (unsigned r = 0; r < 2; r++) for (unsigned k = 0; k < a.nmat[r]; k++) all[nt++] = a.mat[r][k];
        for (unsigned k = 0; k < nt && !bad; k++) {
          if (all[k] == a.ty - a.tx || a.tx + all[k] > 16380u) bad = 1;
          for (unsigned j = 0; j < k; j++) if (all[j] == all[k]) bad = 1;
        }
        if (bad) break;
      }
      {   // the stub fits its words, whatever the fields (and the trace's ORR of a later anchor)
        uint32_t tmp[HUD_STUB_WORDS];
        a.tdesc = 3;
        if (!hud_stub(tmp, 0x10000000u, &a, 0x10100000u, 0x10010000u)) { bad = 1; break; }
        a.tdesc = 0;
      }
      if (mine) {
        if (out->na == HUD_ANCHORS) { bad = 1; break; }
        a.tdesc = (uint8_t)out->na;
        for (unsigned i = 0; i < out->na; i++) {
          const struct hud_anchor *o = &out->a[i];
          if (!memcmp(&o->name, &a.name, sizeof a.name) && !memcmp(&o->lname, &a.lname, sizeof a.lname) && o->parent == a.parent && o->lreg == a.lreg && o->nl == a.nl &&
              !memcmp(o->lstep, a.lstep, sizeof a.lstep)) { a.tdesc = (uint8_t)i; break; }
        }
        out->own_scale = (uint8_t)((out->na ? out->own_scale : 1) && a.scale.kind != HUD_PATH_NONE);
        if (a.centre) centre = 1;
        out->a[out->na++] = a; out->axes |= a.axes; any = 1;
      }
    } else if (!strcmp(f[1], "word")) {
      struct hud_word w = {0};
      if (nf != 5 || !hud_moff(f[2], &w.off) || (w.off & 3) || !hud_word8(f[3], &w.expected) || !hud_word8(f[4], &w.word)) { bad = 1; break; }
      if (mine) { if (out->nw == HUD_WORDS) { bad = 1; break; } out->w[out->nw++] = w; }
    } else if (!strcmp(f[1], "pane")) {
      uint32_t act;
      char *sl = nf == 5 ? strchr(f[3], '/') : NULL;   // <parent>/<pane>, the parent empty for the root
      // <layout> ('-': none, for anchors without layout=, up to 64 characters), <parent>/<pane> (either may be empty: '/' for an anchor without name=)
      if (nf != 5 || !*f[2] || strlen(f[2]) > 64 || !sl || strchr(sl + 1, '/') || sl - f[3] > 63 || strlen(sl + 1) > 63 || !hud_actions(f[4], &act)) { bad = 1; break; }
      if (mine) {
        if (nrow == HUD_PANES) { bad = 1; break; }
        *sl = 0;
        row[nrow].l = strcmp(f[2], "-") ? f[2] : ""; row[nrow].p = f[3]; row[nrow].n = sl + 1; row[nrow++].act = act;
      }
    } else if (!strcmp(f[1], "edge_at")) {
      float y, x;
      if (nf != 4 || !hud_float(f[2], &y) || !hud_float(f[3], &x) || !(y > 0 && y < 360) || !(x > 0 && x < 640)) { bad = 1; break; }
      if (mine) { if (edge++) { bad = 1; break; } out->edge_y = y; out->edge_x = x; }
    } else if (!strcmp(f[1], "stretch_min")) {
      float y, x;
      if (nf != 4 || !hud_float(f[2], &y) || !hud_float(f[3], &x) || !(y >= 0 && y <= 720) || !(x >= 0 && x <= 1280)) { bad = 1; break; }
      if (mine) { if (smin++) { bad = 1; break; } out->min_y = y; out->min_x = x; }
    } else bad = 1;
  }
  for (unsigned r = 0; r < nrow && !bad; r++) {   // a row's key as each anchor that can give it sums it (an id part only where that anchor reads ids)
    unsigned fits = 0;
    for (unsigned j = 0; j < out->na && !bad; j++) {
      const struct hud_anchor *a = &out->a[j];
      if (!hud_row_fits(a, row[r].l, row[r].p, row[r].n)) continue;
      fits = 1;
      uint32_t k = hud_key_as(row[r].l, row[r].p, row[r].n, a->lname.form == HUD_NAME_ID, a->name.form == HUD_NAME_ID);
      unsigned i = 0;
      while (i < out->np && out->key[i] != k) i++;
      if (i < out->np) { bad = out->act[i] != row[r].act; continue; }   // the same pane twice, or two names with one sum: refused unless the same
      if (out->np == HUD_PANES) { bad = 1; break; }
      out->key[out->np] = k; out->act[out->np++] = row[r].act;
    }
    if (!fits) bad = 1;   // no anchor can ever give its key (a name longer than any reads, a part no anchor has)
  }
  free(row);
  free(buf);
  if (bad) return -1;
  if (any && !out->np && !centre) return -1;   // an anchor with no pane to move (default=centre moves every one)
  if (!any && (out->np || out->nw)) return -1;   // panes or words with no anchor
  {   // review: scale= on some anchors only would place those by the picture's growth while the game renders 1280 x 720 (own_scale is for all or none)
    unsigned sc = 0;
    for (unsigned i = 0; i < out->na; i++) sc += out->a[i].scale.kind != HUD_PATH_NONE;
    if (sc && sc != out->na) return -1;
  }
  for (unsigned i = 0; i < out->na + out->nw; i++)   // review: two rows over one word: the later write would undo the other's (an anchor's B to its stub)
    for (unsigned j = i + 1; j < out->na + out->nw; j++)
      if ((i < out->na ? out->a[i].off : out->w[i - out->na].off) == (j < out->na ? out->a[j].off : out->w[j - out->na].off)) return -1;
  return any;
}
// The 2D layer Fill draws on a screen of shape s (w / h; 0 or within 0.02 of 16:9: 1280 x 720): taller 1280 x 720 (16/9) / s, wider 1280 s / (16/9) x 720
static inline void hud_layer(double s, double *w, double *h) {
  const double r = 16.0 / 9.0;
  *w = 1280; *h = 720;
  if (s > 0 && s < r - 0.02) *h = 720 * r / s;
  else if (s > r + 0.02) *w = 1280 * s / r;
}
// Whether the host places the HUD, and for which shape (*shape; 0: 16:9 / Fit): 1 place, 0 nothing to place, -1 no aspect row makes the 2D layers
// grow (a plan that needs one). picture: the launcher's picture shape; screen: screen render's image shape (0: off); live: Fill may change later
// (DM_FILL_LIVE); asp_live: the aspect rows follow such a change; asp_layers: they make the layers grow. A plan whose every anchor reads its unit
// from the game (own_scale, scale=) has a layer of its render target's size: it grows only with screen render (the game then renders at the
// image's shape, fixed for the run); without it the game renders 1280 x 720 whatever the picture, and its layer does not grow at all
static inline int hud_place_decide(int own_scale, double picture, double screen, int live, int asp_live, int asp_layers, double *shape) {
  double s = picture;
  if (screen > 0) s = screen > 0.4 && screen < 4.0 && fabs(screen - 16.0 / 9.0) >= 0.02 ? screen : 0;
  else if (own_scale) s = 0;
  *shape = s;
  if (own_scale) return s > 0;
  if (!s && (!live || !asp_live)) return 0;   // 16:9 and nothing that could follow later, or Fit and layers that cannot follow
  return asp_layers ? 1 : -1;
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
// One axis: the translation at [B, #off], bits plus / minus / auto, the page's delta in s31 (y) or s30 (x)
static inline unsigned hud_axis(uint32_t *w, unsigned i, unsigned B, unsigned off, unsigned bplus, unsigned bminus, unsigned bauto, unsigned sd, unsigned thr_slot, int centre) {
  unsigned j0, j1, j2, j3, j4;
  w[i++] = hud_ldr_s(29, B, off);   // ldr s29, [B, #t]
  if (centre) {
    j0 = i, w[i++] = hud_tbz(8, 13, 0);   // tbz w13, #centre, 0f
    w[i++] = 0x1e202800u | (sd << 16) | (29u << 5) | 29;   // fadd s29, s29, sd
    hud_fix14(w, j0, i);
  }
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
  w[i++] = hud_str_s(29, B, off);   // 3: str s29, [B, #t]
  return i;
}
// A stretch's guard: from `i`, the branch (patched) that skips the stretch when the pane's own size along that axis (size + 0 width, + 4 height, which
// an animation's size keys write) is under the page's floor. A full-screen picture an animation resizes into a window (Breath of the Wild's map capture,
// 1500 x 720, made 192 x 192 in the mini-map) keeps its shape: the layer has the screen's own shape, and only a picture covering it needs the layer's
// growth. The size alone, not times the matrix's scale: a zoom done with scale keys stays smooth (no jump where it crosses the floor), and a rotated
// pane keeps its stretch. A NaN skips. Returns the index of the B.LT to patch, and the next word in *next.
static inline unsigned hud_stretch_guard(uint32_t *w, unsigned i, unsigned P, unsigned size, unsigned row, unsigned *next) {
  w[i++] = hud_ldr_s(29, P, size + 4 * row);   // ldr s29, [P, #size (w or h)]
  w[i++] = 0x1e20c000u | (29u << 5) | 29;   // fabs s29, s29
  w[i++] = hud_ldr_s(28, 16, row ? HUD_SLOT_FY : HUD_SLOT_FX);   // ldr s28, [x16, #floor]
  w[i++] = 0x1e202000u | (28u << 16) | (29u << 5);   // fcmp s29, s28
  unsigned j = i;
  w[i++] = 0x5400000bu;   // b.lt skip (unordered: lt too)
  *next = i;
  return j;
}
// The address of a name of form n at [base, #off] into x<rd> (inline: add; pointer: ldr, then CBZ to a skip the caller patches; id: ldr w<rd>; a path:
// its ops, each that can fail a branch to that skip). The branches to patch (B.cond / CBZ) go in z[] (*nz of them, at most 1 + HUD_NAME_OPS).
// From `i`, returns the next word. A path uses x17 (rd), x13 (b), x12 and x11 (the object, for i): none holds anything then
static inline unsigned hud_name_addr(uint32_t *w, unsigned i, const struct hud_name *n, unsigned base, unsigned rd, unsigned *z, unsigned *nz) {
  *nz = 0;
  if (n->form == HUD_NAME_INLINE) w[i++] = 0x91000000u | ((uint32_t)n->off << 10) | (base << 5) | rd;   // add x<rd>, base, #off
  else if (n->form == HUD_NAME_PTR) { w[i++] = 0xf9400000u | ((uint32_t)(n->off / 8) << 10) | (base << 5) | rd; z[(*nz)++] = i; w[i++] = 0xb4000000u | rd; }   // ldr x<rd>, [base, #off] ; cbz x<rd>, skip
  else if (n->form == HUD_NAME_ID) w[i++] = 0xb9400000u | ((uint32_t)(n->off / 4) << 10) | (base << 5) | rd;   // ldr w<rd>, [base, #off]
  else if (n->form == HUD_NAME_PATH) {
    int idx = 0, useb = 0;
    for (unsigned k = 0; k < n->nop; k++) { if (n->op[k] == HUD_OP_INDEX) { idx = 1; useb |= n->ibase; } if (n->op[k] == HUD_OP_BREL) useb = 1; }
    if (idx) w[i++] = 0xaa0003ebu | (base << 16);   // mov x11, base (the object, for i)
    if (useb) w[i++] = 0xaa0003edu | (base << 16);   // mov x13, base (b starts at the object)
    if (base != 17) w[i++] = 0xaa0003f1u | (base << 16);   // mov x17, base
    for (unsigned k = 0; k < n->nop; k++) {
      uint32_t a = n->arg[k];
      switch (n->op[k]) {
      case HUD_OP_DEREF:
        w[i++] = 0xf9400231u | ((a / 8) << 10);   // ldr x17, [x17, #a]
        z[(*nz)++] = i; w[i++] = 0xb4000011u;   // cbz x17, skip
        break;
      case HUD_OP_ADD: w[i++] = 0x91000231u | (a << 10); break;   // add x17, x17, #a
      case HUD_OP_MARK: w[i++] = 0xaa1103edu; break;   // mov x13, x17
      case HUD_OP_REL: case HUD_OP_BREL:
        w[i++] = 0xb940022cu | ((a / 4) << 10);   // ldr w12, [x17, #a]
        w[i++] = 0x72081d9fu;   // tst w12, #0xff000000 (HUD_REL_LIMIT)
        z[(*nz)++] = i; w[i++] = 0x54000001u;   // b.ne skip
        w[i++] = n->op[k] == HUD_OP_REL ? 0x8b2c4231u : 0x8b2c41b1u;   // add x17, x17 (or x13), w12, uxtw
        break;
      case HUD_OP_INDEX:
        w[i++] = 0xb940016cu | ((a / 4) << 10);   // ldr w12, [x11, #a]
        if (n->ibase) w[i++] = 0xb94001abu | ((uint32_t)(n->ilim / 4) << 10);   // ldr w11, [x13, #lim]
        else w[i++] = 0x5280000bu | ((uint32_t)n->ilim << 5);   // mov w11, #lim
        w[i++] = 0x6b0b019fu;   // cmp w12, w11
        z[(*nz)++] = i; w[i++] = 0x54000002u;   // b.hs skip (unsigned: a negative index too)
        w[i++] = 0x5280000bu | ((uint32_t)n->arg2[k] << 5);   // mov w11, #stride
        w[i++] = 0x9bab4591u;   // umaddl x17, w12, w11, x17
        break;
      }
    }
  }
  return i;
}
// The sum (w9, its prime in w10) over the name x17 holds (hud_name_addr): a string's characters up to its <max> or a NUL, or an id's 4 bytes. Its exits
// (to patch to the word after it) go in ex[]; returns the next word
static inline unsigned hud_name_hash(uint32_t *w, unsigned i, const struct hud_name *n, unsigned *ex, unsigned *nex) {
  unsigned l;
  if (n->form == HUD_NAME_NONE) return i;
  if (n->form == HUD_NAME_ID) {
    w[i++] = 0x52800080u | 12;   // mov w12, #4
    l = i;
    w[i++] = 0x12001e2bu;   // and w11, w17, #0xff
    w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
    w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
    w[i++] = 0x53087e31u;   // lsr w17, w17, #8
    w[i++] = 0x7100058cu;   // subs w12, w12, #1
    w[i] = 0x54000001u | ((uint32_t)(l - i) & 0x7ffff) << 5; i++;   // b.ne l
    return i;
  }
  w[i++] = 0x52800000u | ((uint32_t)n->max << 5) | 12;   // mov w12, #max
  l = i;
  w[i++] = 0x3840162bu;   // ldrb w11, [x17], #1
  ex[(*nex)++] = i, w[i++] = 0x3400000bu;   // cbz w11, end
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  w[i++] = 0x7100058cu;   // subs w12, w12, #1
  w[i] = 0x54000001u | ((uint32_t)(l - i) & 0x7ffff) << 5; i++;   // b.ne l
  return i;
}
// The stub of anchor a at `at` for its site at `site`, the page at `page`: 0 when the ADRP or the B back cannot reach, or the stub is longer than
// HUD_STUB_WORDS
static inline int hud_stub(uint32_t *out, uint64_t at, const struct hud_anchor *a, uint64_t site, uint64_t page) {
  uint32_t w[HUD_STUB_WORDS + 64] = {0};   // room for the longest fields (three 8-op paths) before the length is checked
  unsigned i = 0, P = a->pane, B = a->preg, D = a->lreg, gate = 0, has_gate = a->gate != 0xff, outs[40], nout = 0, l3, f1, s1, miss = 0, g1 = 0, g2 = 0, z[1 + HUD_NAME_OPS], nz, ex[4], nex;
  unsigned pl = (unsigned)(page & 0xfff);
  w[i++] = a->expected;   // the site's own word
  if (has_gate) gate = i, w[i++] = 0x34000000u | a->gate;   // cbz w<gate>, tail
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
  for (unsigned k = 0; k < a->nskip; k++) {
    const struct hud_skip *sk = &a->skip[k];
    w[i++] = 0x39400009u | ((uint32_t)sk->off << 10) | (P << 5);   // ldrb w9, [P, #skip]
    if (sk->kind == HUD_SKIP_BIT) outs[nout++] = i, w[i++] = hud_tbz(sk->val, 9, 1);   // tbnz w9, #bit, out (the game's own matrix, say)
    else {
      w[i++] = 0x7100013fu | ((uint32_t)sk->val << 10);   // cmp w9, #v
      outs[nout++] = i, w[i++] = sk->kind == HUD_SKIP_EQ ? 0x54000000u : 0x54000001u;   // b.eq / b.ne out
    }
  }
  if (a->lname.form != HUD_NAME_NONE) {   // the layout key's name into x17 (a null pointer on the way: out)
    unsigned base = D;
    for (unsigned k = 0; k < a->nl; k++) {
      w[i++] = 0xf9400011u | ((uint32_t)(a->lstep[k] / 8) << 10) | (base << 5);   // ldr x17, [base, #step]
      outs[nout++] = i, w[i++] = 0xb4000011u;   // cbz x17, out
      base = 17;
    }
    i = hud_name_addr(w, i, &a->lname, base, 17, z, &nz);
    for (unsigned k = 0; k < nz; k++) outs[nout++] = z[k];
  }
  w[i++] = 0x5293b8a9u;   // movz w9, #0x9dc5
  w[i++] = 0x72b02389u;   // movk w9, #0x811c, lsl #16
  w[i++] = 0x5280326au;   // movz w10, #0x0193
  w[i++] = 0x72a0200au;   // movk w10, #0x0100, lsl #16
  if (a->lname.form != HUD_NAME_NONE) {
    nex = 0; i = hud_name_hash(w, i, &a->lname, ex, &nex);
    for (unsigned k = 0; k < nex; k++) hud_fix19(w, ex[k], i);
  }
  w[i++] = 0x528005ebu;   // 1: mov w11, #'/'
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  if (a->parent >= 0) {   // the parent's name (the same pane names come back in each Parts sub-layout); none (the root): an empty name
    unsigned lp0;
    w[i++] = 0xf9400011u | ((uint32_t)(a->parent / 8) << 10) | (P << 5);   // ldr x17, [P, #parent]
    lp0 = i, w[i++] = 0xb4000011u;   // cbz x17, 3f
    i = hud_name_addr(w, i, &a->name, 17, 17, z, &nz);
    nex = 0; i = hud_name_hash(w, i, &a->name, ex, &nex);
    hud_fix19(w, lp0, i);
    for (unsigned k = 0; k < nz; k++) hud_fix19(w, z[k], i);
    for (unsigned k = 0; k < nex; k++) hud_fix19(w, ex[k], i);
  }
  w[i++] = 0x528005ebu;   // 3: mov w11, #'/'
  w[i++] = 0x4a0b0129u;   // eor w9, w9, w11
  w[i++] = 0x1b0a7d29u;   // mul w9, w9, w10
  i = hud_name_addr(w, i, &a->name, P, 17, z, &nz);   // the pane's own name
  nex = 0; i = hud_name_hash(w, i, &a->name, ex, &nex);
  for (unsigned k = 0; k < nz; k++) hud_fix19(w, z[k], i);
  for (unsigned k = 0; k < nex; k++) hud_fix19(w, ex[k], i);
  w[i++] = 0x7100013fu;   // 2: cmp w9, #0
  w[i++] = 0x1a9f1529u;   // csinc w9, w9, wzr, ne (0 -> 1)
  {   // the trace: a key not yet in the seen set goes in it and into the ring (key, the layout's name (pointer or id), the pane), the host logs it with names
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
    if (a->lname.form == HUD_NAME_NONE) w[i++] = 0xd280000du;   // mov x13, #0
    else {   // the layout's name again into x13 (the way was checked above)
      unsigned base = D;
      for (unsigned k = 0; k < a->nl; k++) { w[i++] = 0xf940000du | ((uint32_t)(a->lstep[k] / 8) << 10) | (base << 5); base = 13; }   // ldr x13, [base, #step]
      if (a->lname.form == HUD_NAME_PATH) { if (base != 13) w[i++] = 0xaa0003edu | (base << 16); }   // mov x13, base (a path: its start, the host walks it)
      else if (a->lname.form == HUD_NAME_INLINE) w[i++] = 0x9100000du | ((uint32_t)a->lname.off << 10) | (base << 5);   // add x13, base, #off
      else if (a->lname.form == HUD_NAME_PTR) w[i++] = 0xf940000du | ((uint32_t)(a->lname.off / 8) << 10) | (base << 5);   // ldr x13, [base, #off]
      else w[i++] = 0xb940000du | ((uint32_t)(a->lname.off / 4) << 10) | (base << 5);   // ldr w13, [base, #off] (the id)
    }
    w[i++] = 0xf900062du;   // str x13, [x17, #8]
    w[i++] = 0xf9000a20u | P;   // str P, [x17, #16]
    if (a->parent >= 0) {
      w[i++] = 0xf940000du | ((uint32_t)(a->parent / 8) << 10) | (P << 5);   // ldr x13, [P, #parent]
      w[i++] = 0xf9000e2du;   // str x13, [x17, #24] (the host reads no pointer out of a pane that may be gone)
    } else w[i++] = 0xf9000e3fu;   // str xzr, [x17, #24]
    w[i++] = 0xd5033abfu;   // dmb ishst
    if (a->tdesc) {   // which anchor's names, in the sequence's top 3 bits
      w[i++] = 0x52a0000cu | ((uint32_t)a->tdesc << 13 << 5);   // movz w12, #(tdesc << 13), lsl #16
      w[i++] = 0x2a0c016bu;   // orr w11, w11, w12
    }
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
  if (a->centre) miss = i; else outs[nout++] = i;
  w[i++] = 0x3400000bu;   // cbz w11, out (not in the table; default=centre: miss)
  w[i++] = 0x6b09017fu;   // cmp w11, w9
  f1 = i, w[i++] = 0x54000000u;   // b.eq found
  w[i++] = 0x1100054au;   // add w10, w10, #1
  w[i++] = 0x0a0c014au;   // and w10, w10, w12
  w[i] = 0x14000000u | ((uint32_t)(l3 - i) & 0x3ffffffu); i++;   // b l3
  if (a->centre) {
    hud_fix19(w, miss, i);
    w[i++] = 0x5280000du;   // miss: mov w13, #0 (no row's actions)
  }
  hud_fix19(w, f1, i);
  if (a->centre) w[i++] = 0x321801adu;   // found: orr w13, w13, #0x100 (every object starts centred)
  w[i++] = 0x2d407e1eu;   // ldp s30, s31, [x16] (dx, dy)
  if (a->scale.kind != HUD_PATH_NONE) {   // the growth in the translation's own unit: times the two floats the game keeps (a null pointer on the way: out)
    unsigned k = 0;
    if (a->scale.kind == HUD_PATH_MOD) {
      uint64_t t = site - a->off + a->scale.moff;
      if (!(w[i] = hud_adrp(17, at + 4 * i, t))) return 0;
      i++;
      if (t & 0xfff) w[i++] = 0x91000231u | ((uint32_t)(t & 0xfff) << 10);   // add x17, x17, #lo12
    } else w[i++] = 0xaa0003f1u | ((uint32_t)a->scale.reg << 16);   // mov x17, x<r>
    for (; k < a->scale.n; k++) {
      w[i++] = 0xf9400231u | ((uint32_t)(a->scale.step[k] / 8) << 10);   // ldr x17, [x17, #step]
      outs[nout++] = i, w[i++] = 0xb4000011u;   // cbz x17, out
    }
    w[i++] = hud_ldr_s(26, 17, a->scale.off);   // ldr s26, [x17, #x]
    w[i++] = hud_ldr_s(27, 17, (unsigned)a->scale.off + a->scale.stride);   // ldr s27, [x17, #y]
    w[i++] = 0x1e3a0bdeu;   // fmul s30, s30, s26
    w[i++] = 0x1e3b0bffu;   // fmul s31, s31, s27
  }
  for (unsigned r = 2; r-- > 0;) {   // stretch_y (row y), then stretch_x (row x): the row scaled by the layer's growth, the translation's lanes kept
    int row = r ? a->rowy : a->rowx;
    if (row < 0 || a->nmat[0]) continue;
    s1 = i, w[i++] = hud_tbz(r ? 4 : 5, 13, 0);   // tbz w13, #stretch, 1f
    if (a->size >= 0) { unsigned g = hud_stretch_guard(w, i, P, (unsigned)a->size, r, &i); if (r) g1 = g; else g2 = g; }   // b.lt 1f (sized under the floor: not a full-screen picture now)
    w[i++] = hud_ldr_q(29, B, (unsigned)row);
    w[i++] = 0x4ebd1fbbu;   // mov v27.16b, v29.16b
    w[i++] = hud_ldr_s(28, 16, r ? HUD_SLOT_QY : HUD_SLOT_QX);
    w[i++] = 0x4f9c93bdu;   // fmul v29.4s, v29.4s, v28.s[0]
    for (unsigned k = 0; k < 4; k++) {
      unsigned at4 = (unsigned)row + 4 * k;
      if (at4 == a->tx || at4 == a->ty) w[i++] = 0x6e000400u | (((k << 3) | 4) << 16) | ((k << 2) << 11) | (27u << 5) | 29;   // mov v29.s[k], v27.s[k] (a picture under a moved parent keeps its place)
    }
    w[i++] = hud_str_q(29, B, (unsigned)row);
    hud_fix14(w, s1, i);
    if (a->size >= 0) hud_fix19(w, r ? g1 : g2, i);
  }
  i = hud_axis(w, i, B, a->ty, a->ydown ? 1 : 0, a->ydown ? 0 : 1, 6, 31, HUD_SLOT_TY, a->centre);   // 2: y (s31: dy; ydown: up is -y)
  i = hud_axis(w, i, B, a->tx, 2, 3, 7, 30, HUD_SLOT_TX, a->centre);   // x (s30: dx)
  for (unsigned r = 2; a->nmat[0] && r-- > 0;) {   // mat=: stretch_y, then stretch_x, after the moves: the terms and the translation times q (corner: t - the growth half first)
    unsigned t = r ? a->ty : a->tx, sd = r ? 31 : 30, g = 0;
    s1 = i, w[i++] = hud_tbz(r ? 4 : 5, 13, 0);   // tbz w13, #stretch, 1f
    if (a->size >= 0) g = hud_stretch_guard(w, i, P, (unsigned)a->size, r, &i);   // b.lt 1f
    w[i++] = hud_ldr_s(28, 16, r ? HUD_SLOT_QY : HUD_SLOT_QX);   // ldr s28, [x16, #q]
    for (unsigned k = 0; k < a->nmat[r]; k++) {
      unsigned o = a->tx + a->mat[r][k];
      w[i++] = hud_ldr_s(29, B, o);   // ldr s29, [B, #term]
      w[i++] = 0x1e3c0bbdu;   // fmul s29, s29, s28
      w[i++] = hud_str_s(29, B, o);   // str s29, [B, #term]
    }
    w[i++] = hud_ldr_s(29, B, t);   // ldr s29, [B, #t]
    if (a->corner) w[i++] = 0x1e203800u | (sd << 16) | (29u << 5) | 29;   // fsub s29, s29, sd (the frame back at the corner)
    w[i++] = 0x1e3c0bbdu;   // fmul s29, s29, s28
    w[i++] = hud_str_s(29, B, t);   // str s29, [B, #t]
    hud_fix14(w, s1, i);
    if (a->size >= 0) hud_fix19(w, g, i);
  }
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
  if (has_gate) hud_fix19(w, gate, i);   // tail:
  int64_t bd = ((int64_t)(site + 4) - (int64_t)(at + 4 * i)) / 4;
  if (bd < -(1 << 25) || bd >= (1 << 25)) return 0;
  w[i++] = 0x14000000u | ((uint32_t)bd & 0x3ffffffu);   // b back
  if (i > HUD_STUB_WORDS) return 0;
  memcpy(out, w, 4 * HUD_STUB_WORDS);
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
    if (a->scale.kind == HUD_PATH_MOD && (a->scale.moff > size || size - a->scale.moff < 8)) return -1;   // scale='s module word within the module (review)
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
