// PEANUTS(personal build fold12): exact-build field of view rows (game.tsv fov_plan), changed live. The camera code of a game is made to read
// its field of view factor from a small page of the host's (the arena's tail, after the modules) instead of a constant: the host writes the
// factor there whenever the in-game panel's slider moves (nxhost_fov_set), and the game reads it at its next camera update. No restart.
// Spec (DM_FOV_PLAN): "<main build, 32 hex>,<kind>,m0x<offset in main>,<expected word>,<new word>" rows, ';' between, words 8 hex as in the file.
// Kinds:
//   word     the new word as it is (the instructions around the site, moved to make room)
//   adrp     the new word must be an ADRP: its register is kept and its page becomes the factor page's
//   ldr_k    the new word must be an LDR St,[Xn,#imm] (32-bit float, unsigned offset): it reads the factor k (1.0 at 100 %)
//   ldr_rad  the same, reading k * pi / 180 (the degrees-to-radians constant a game multiplies its field of view by, times k)
//   clamp_fmul  the new word must be an FMUL Sd,Sn,Sm (single), the one that makes the field of view in radians: it becomes a BL to a stub the
//            loader writes in a code page after the factor page (FMUL, then FMIN Sd with FOV_MAX_RAD, 170 degrees; q31 saved on the stack around
//            it, no other register touched), so a large k never gives an angle of 180 degrees or more (tan of half of it would turn negative)
//   shift_add  View height (fold13): the expected word is a load that is not PC-relative (sead::PerspectiveProjection's offset y, in
//            doUpdateMatrix and the screen-to-world helpers), the new word an FADD Sd,Sd,S31 (single, d and n the same, not 31). The site
//            becomes a B to a stub (the load ; SUB SP ; STR X16 ; STR Q31 ; ADRP X16,page ; LDR S31,[X16,shift] ; the FADD ; LDR Q31 ;
//            LDR X16 ; ADD SP ; B back), so the projection's centre moves by the slider's share of the view height: the 16:9 framing (the
//            character low on the screen) on a taller Fill screen. It works in leaf functions (a B, no link register). Rows that NOP the
//            projection's dirty checks (word rows) make every frame recompute the matrix, so a slider move shows at once.
//   shift_set  View height on one projection only (fold13c): the expected word is a load or store that is not PC-relative, run first in the stub
//            as for shift_add; the new word an STR S31,[Xn,#imm] (32-bit float, unsigned offset, n not 16 nor SP), which writes the slider's share
//            in place of the FADD. Put it in the game camera's own update, after the game wrote its projection's offset y (+0xb8 in sead), with
//            Xn that projection: the HUD's projections keep their centre (shift_add in the shared doUpdateMatrix moved them too). The value is
//            written as it is (the game's own offset y on that projection is taken to be 0); the expected word must not change Xn.
// The page's slots: FOV_SLOT_K, FOV_SLOT_RAD, FOV_SLOT_SHIFT. At 100 % and 0 they hold 1.0f, the float pi / 180 (0x3c8efa35) and 0.0f: every row
// is then neutral.
// All rows are checked before any is written (expected word, word alignment, the new word's form, the page within an ADRP's reach).
#ifndef DM_FOV_PLAN_H
#define DM_FOV_PLAN_H
#include "fpslocker_plan.h"
#include <math.h>
#include <stdio.h>
#define FOV_ROWS 32
#define FOV_TEXT 8192
#define FOV_SLOT_K 0
#define FOV_SLOT_RAD 4
#define FOV_SLOT_SHIFT 8
#define FOV_PCT_MIN 100   // fold13: below the game's own did not show (Theo, 30/11), and x3 is enough
#define FOV_PCT_MAX 300
#define FOV_SHIFT_MIN -50   // View height: % of the view height the projection's centre moves (positive: the picture goes down)
#define FOV_SHIFT_MAX 50
#define FOV_MAX_RAD 2.96705972839036f   // 170 degrees
#define FOV_STUB_WORDS 16
struct fov_row {
  char kind;   // 'w' word, 'p' adrp, 'k' ldr_k, 'r' ldr_rad, 'c' clamp_fmul, 's' shift_add, 'S' shift_set
  uint64_t off;
  uint32_t expected, word;
};
struct fov_plan {
  struct fov_row row[FOV_ROWS];
  unsigned n;
};
static inline int fov_is_adrp(uint32_t w) { return (w & 0x9f000000u) == 0x90000000u; }
static inline int fov_is_ldr_s(uint32_t w) { return (w & 0xffc00000u) == 0xbd400000u; }
static inline int fov_is_fmul_s(uint32_t w) { return (w & 0xffe0fc00u) == 0x1e200800u; }
// STR S31,[Xn,#imm] (unsigned offset) with n not 16 (the stub's page register) nor 31 (SP moves in the stub): shift_set's new word
static inline int fov_is_str_shift(uint32_t w) { unsigned n = (w >> 5) & 31; return (w & 0xffc0001fu) == 0xbd00001fu && n != 16 && n != 31; }
// The moved word's registers (fov_movable words: a load or store). A pair (LDP/STP) has a second register; may_load is also set for LDRS*/LDR Q,
// to be safe; write-back is the pre/post-indexed forms. The stub must find its X16, Q31 and the store's base as it left them.
static inline int fov_ls_pair(uint32_t e) { return (e & 0x3a000000u) == 0x28000000u; }
static inline int fov_ls_vector(uint32_t e) { return (e >> 26) & 1; }
static inline int fov_ls_may_load(uint32_t e) { return fov_ls_pair(e) ? (int)((e >> 22) & 1) : (int)((e >> 22) & 3) != 0; }
static inline int fov_ls_writeback(uint32_t e) {
  if (fov_ls_pair(e)) { unsigned m = (e >> 23) & 3; return m == 1 || m == 3; }
  return (e & 0x3b000000u) == 0x38000000u && !((e >> 21) & 1) && ((e >> 10) & 1);
}
// Whether the moved word leaves the stub alone: it loads neither X16 nor V31 and does not write back to X16 (it runs before the stub moves SP)
static inline int fov_moved_ok(uint32_t e) {
  unsigned t = e & 31, t2 = (e >> 10) & 31, n = (e >> 5) & 31;
  if (fov_ls_may_load(e)) {
    unsigned bad = fov_ls_vector(e) ? 31 : 16;
    if (t == bad || (fov_ls_pair(e) && t2 == bad))
      return 0;
  }
  return !(fov_ls_writeback(e) && n == 16);
}
// shift_add: the moved word loads the FADD's register (S d, or the second of a pair)
static inline int fov_shift_add_ok(uint32_t e, uint32_t fadd) {
  unsigned d = fadd & 31;
  return fov_ls_vector(e) && fov_ls_may_load(e) && fov_moved_ok(e) && ((e & 31) == d || (fov_ls_pair(e) && ((e >> 10) & 31) == d));
}
// shift_set: the moved word changes neither the store's base Xn (a load into it, a write-back to it) nor the stub's registers
static inline int fov_shift_set_ok(uint32_t e, uint32_t str) {
  unsigned n = (str >> 5) & 31;
  if (!fov_moved_ok(e) || (fov_ls_writeback(e) && ((e >> 5) & 31) == n))
    return 0;
  if (fov_ls_may_load(e) && !fov_ls_vector(e) && ((e & 31) == n || (fov_ls_pair(e) && ((e >> 10) & 31) == n)))
    return 0;
  return 1;
}
// shift_add or shift_set
static inline int fov_kind_shift(char k) { return k == 's' || k == 'S'; }
// FADD Sd,Sd,S31 with d not 31 (shift_add's new word)
static inline int fov_is_fadd_shift(uint32_t w) { return (w & 0xfffffc00u) == 0x1e3f2800u && (w & 31) == ((w >> 5) & 31) && (w & 31) != 31; }
// A word a stub may run elsewhere: nothing PC-relative (ADR/ADRP, literal loads, branches, BR/BLR/RET). It runs first in the stub, before SP moves
static inline int fov_movable(uint32_t w) {
  if ((w & 0x1f000000u) == 0x10000000u) return 0;   // ADR, ADRP
  if ((w & 0x3b000000u) == 0x18000000u) return 0;   // LDR (literal), LDRSW (literal), PRFM (literal)
  if ((w & 0x7c000000u) == 0x14000000u) return 0;   // B, BL
  if ((w & 0x7c000000u) == 0x34000000u) return 0;   // CBZ, CBNZ, TBZ, TBNZ
  if ((w & 0x0a000000u) != 0x08000000u) return 0;   // and a load or store only (the row is the load of the offset)
  if ((w & 0xff000010u) == 0x54000000u) return 0;   // B.cond
  if ((w & 0xfe000000u) == 0xd6000000u) return 0;   // BR, BLR, RET
  return 1;
}
// The clamp stub of an FMUL Sd,Sn,Sm: FMUL ; STR Q31,[SP,#-16]! ; LDR S31,=max ; FMIN Sd,Sd,S31 ; LDR Q31,[SP],#16 ; RET ; max ; 0
static inline void fov_stub(uint32_t *out, uint32_t fmul) {
  float max = FOV_MAX_RAD;
  uint32_t d = fmul & 31, maxw;
  memcpy(&maxw, &max, 4);
  out[0] = fmul;
  out[1] = 0x3c9f0fffu;   // STR Q31,[SP,#-16]! (all 128 bits: the site is mid-function)
  out[2] = 0x1c00009fu;   // LDR S31, the word 16 bytes on
  out[3] = 0x1e205800u | (31u << 16) | (d << 5) | d;
  out[4] = 0x3cc107ffu;   // LDR Q31,[SP],#16
  out[5] = 0xd65f03c0u;
  out[6] = maxw;
  for (unsigned i = 7; i < FOV_STUB_WORDS; i++)
    out[i] = 0;
}
// The View height stub at `at` (its address), for a site at `site` and the page at `page`: 0 when the ADRP or the B back cannot reach
static inline int fov_shift_stub(uint32_t *out, uint64_t at, uint32_t load, uint32_t fadd, uint64_t site, uint64_t page) {
  int64_t pd = (int64_t)(page >> 12) - (int64_t)((at + 16) >> 12), bd = ((int64_t)(site + 4) - (int64_t)(at + 40)) / 4;
  if (pd < -(1 << 20) || pd >= (1 << 20) || bd < -(1 << 25) || bd >= (1 << 25))
    return 0;
  uint32_t imm = (uint32_t)pd & 0x1fffff;
  out[0] = load;
  out[1] = 0xd10083ffu;   // SUB SP,SP,#32
  out[2] = 0xf90003f0u;   // STR X16,[SP]
  out[3] = 0x3d8007ffu;   // STR Q31,[SP,#16] (all 128 bits: the site is mid-function)
  out[4] = 0x90000010u | ((imm & 3) << 29) | ((imm >> 2) << 5);   // ADRP X16,page
  out[5] = 0xbd40021fu | ((uint32_t)(((page & 0xfff) + FOV_SLOT_SHIFT) / 4) << 10);   // LDR S31,[X16,#shift]
  out[6] = fadd;
  out[7] = 0x3dc007ffu;   // LDR Q31,[SP,#16]
  out[8] = 0xf94003f0u;   // LDR X16,[SP]
  out[9] = 0x910083ffu;   // ADD SP,SP,#32
  out[10] = 0x14000000u | ((uint32_t)bd & 0x3ffffffu);   // B back
  for (unsigned i = 11; i < FOV_STUB_WORDS; i++)
    out[i] = 0;
  return 1;
}
// A View height within FOV_SHIFT_MIN..FOV_SHIFT_MAX (0 for anything else), and the page's float for it (a share of the view height)
static inline int fov_shift(int pct) { return pct >= FOV_SHIFT_MIN && pct <= FOV_SHIFT_MAX ? pct : 0; }
static inline float fov_shift_value(int pct) { return (float)fov_shift(pct) / 100.0f; }
// A percentage within FOV_PCT_MIN..FOV_PCT_MAX (100 for anything else)
static inline int fov_pct(int pct) { return pct >= FOV_PCT_MIN && pct <= FOV_PCT_MAX ? pct : 100; }
// The page's two floats for a percentage
static inline void fov_values(int pct, float *k, float *rad) {
  pct = fov_pct(pct);
  *k = (float)pct / 100.0f;
  *rad = pct == 100 ? (float)(M_PI / 180.0) : (float)((double)pct / 100.0 * M_PI / 180.0);
}
// The rows of `build` (their count), or -1 on a malformed spec. A row of another build is checked for form and left out.
static inline int fov_plan_parse(const char *spec, const char *build, struct fov_plan *out) {
  struct fov_plan plan = {0};
  char buf[FOV_TEXT];
  if (!spec || !*spec) {
    *out = plan;
    return 0;
  }
  if (strlen(spec) >= sizeof buf)
    return -1;
  strcpy(buf, spec);
  char *save = NULL;
  for (char *line = strtok_r(buf, ";", &save); line; line = strtok_r(NULL, ";", &save)) {
    char *f[5], *p = line;
    for (unsigned i = 0; i < 5; i++) {
      f[i] = p;
      char *comma = strchr(p, ',');
      if (i < 4) {
        if (!comma)
          return -1;
        *comma = 0;
        p = comma + 1;
      } else if (comma)
        return -1;
    }
    if (strlen(f[0]) != 32)
      return -1;
    for (unsigned i = 0; i < 32; i++)
      if (!strchr("0123456789abcdef", f[0][i]))
        return -1;
    struct fov_row r = {0};
    r.kind = !strcmp(f[1], "word") ? 'w' : !strcmp(f[1], "adrp") ? 'p' : !strcmp(f[1], "ldr_k") ? 'k' : !strcmp(f[1], "ldr_rad") ? 'r' : !strcmp(f[1], "clamp_fmul") ? 'c' : !strcmp(f[1], "shift_add") ? 's' : !strcmp(f[1], "shift_set") ? 'S' : 0;
    if (!r.kind || f[2][0] != 'm' || !fpw_plan_hex(f[2] + 1, &r.off) || (r.off & 3) || !fpw_plan_word(f[3], &r.expected) || !fpw_plan_word(f[4], &r.word))
      return -1;
    if ((r.kind == 'p' && !fov_is_adrp(r.word)) || (strchr("kr", r.kind) && !fov_is_ldr_s(r.word)) || (r.kind == 'c' && (!fov_is_fmul_s(r.word) || (r.word & 31) == 31)) ||
        (r.kind == 's' && (!fov_is_fadd_shift(r.word) || !fov_movable(r.expected) || !fov_shift_add_ok(r.expected, r.word))) ||
        (r.kind == 'S' && (!fov_is_str_shift(r.word) || !fov_movable(r.expected) || !fov_shift_set_ok(r.expected, r.word))))
      return -1;
    if (!strcmp(f[0], build)) {
      if (plan.n == FOV_ROWS)
        return -1;
      plan.row[plan.n++] = r;
    }
  }
  *out = plan;
  return (int)plan.n;
}
// Whether the plan has clamp_fmul, shift_add or shift_set rows (the loader then writes their stubs in a code page)
static inline int fov_plan_needs_code(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (plan->row[i].kind == 'c' || fov_kind_shift(plan->row[i].kind))
      return 1;
  return 0;
}
// Whether the plan has shift_add or shift_set rows (the in-game panel then shows View height)
static inline int fov_plan_has_shift(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (fov_kind_shift(plan->row[i].kind))
      return 1;
  return 0;
}
// Whether the plan changes the field of view (adrp/ldr/clamp rows; word rows alone do not)
static inline int fov_plan_has_fov(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (strchr("krc", plan->row[i].kind))
      return 1;
  return 0;
}
// The word a row writes, for an image at address `base`, the factor page at `page` (4 KiB aligned at least) and the stubs at `code` (row i's at
// code + 32 * i; 0 without clamp_fmul rows): 0 when an ADRP or a BL cannot reach its target
static inline int fov_word(const struct fov_row *r, unsigned i, uint64_t base, uint64_t page, uint64_t code, uint32_t *out) {
  if (r->kind == 'w') {
    *out = r->word;
    return 1;
  }
  if (r->kind == 'p') {
    int64_t d = (int64_t)(page >> 12) - (int64_t)((base + r->off) >> 12);
    if (d < -(1 << 20) || d >= (1 << 20))
      return 0;
    uint32_t imm = (uint32_t)d & 0x1fffff;
    *out = (r->word & 0x9f00001fu) | ((imm & 3) << 29) | ((imm >> 2) << 5);
    return 1;
  }
  if (r->kind == 'c' || fov_kind_shift(r->kind)) {
    if (!code)
      return 0;
    int64_t d = ((int64_t)(code + 4 * FOV_STUB_WORDS * i) - (int64_t)(base + r->off)) / 4;
    if (d < -(1 << 25) || d >= (1 << 25))
      return 0;
    *out = (r->kind == 'c' ? 0x94000000u : 0x14000000u) | ((uint32_t)d & 0x3ffffffu);   // clamp_fmul: BL (the stub returns); shift_add: B (the stub branches back)
    if (fov_kind_shift(r->kind)) {
      uint32_t tmp[FOV_STUB_WORDS];
      if (!fov_shift_stub(tmp, code + 4 * FOV_STUB_WORDS * i, r->expected, r->word, base + r->off, page))
        return 0;
    }
    return 1;
  }
  unsigned slot = r->kind == 'k' ? FOV_SLOT_K : FOV_SLOT_RAD;
  *out = (r->word & ~(0xfffu << 10)) | ((uint32_t)(((page & 0xfff) + slot) / 4) << 10);
  return 1;
}
// Writes every row (and, at `stubs`, the code to place at `code`: FOV_STUB_WORDS words a row, its clamp_fmul rows' stubs): the count, -1 (a site
// outside the image), -2 (a word that is not the expected one) or -3 (the page or a stub out of reach). Nothing is written unless every row passes.
static inline int fov_plan_apply(const struct fov_plan *plan, uint8_t *image, uint64_t size, uint64_t base, uint64_t page, uint64_t code, uint32_t *stubs) {
  uint32_t words[FOV_ROWS];
  for (unsigned i = 0; i < plan->n; i++) {
    const struct fov_row *r = &plan->row[i];
    if (r->off > size || size - r->off < 4)
      return -1;
    uint32_t old;
    memcpy(&old, image + r->off, 4);
    if (old != r->expected)
      return -2;
    if (!fov_word(r, i, base, page, code, &words[i]))
      return -3;
  }
  for (unsigned i = 0; i < plan->n; i++) {
    memcpy(image + plan->row[i].off, &words[i], 4);
    if (plan->row[i].kind == 'c' && stubs)
      fov_stub(stubs + FOV_STUB_WORDS * i, plan->row[i].word);
    if (fov_kind_shift(plan->row[i].kind) && stubs)
      fov_shift_stub(stubs + FOV_STUB_WORDS * i, code + 4 * FOV_STUB_WORDS * i, plan->row[i].expected, plan->row[i].word, base + plan->row[i].off, page);
  }
  return (int)plan->n;
}
#endif
