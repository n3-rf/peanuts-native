// PEANUTS(personal build fold12): exact-build field of view rows (game.tsv fov_plan), changed live. The camera code of a game is made to read
// its field of view factor from a small page of the host's (the arena's tail, after the modules) instead of a constant: the host writes the
// factor there whenever the in-game panel's slider moves (nxhost_fov_set), and the game reads it at its next camera update. No restart.
// Spec (DM_FOV_PLAN): "<main build, 32 hex>,<kind>,m0x<offset in main>,<expected word>,<new word>" rows, ';' between, words 8 hex as in the file.
// Kinds:
//   word     the new word as it is (the instructions around the site, moved to make room)
//   adrp     the new word must be an ADRP: its register is kept and its page becomes the factor page's
//   ldr_k    the new word must be an LDR St,[Xn,#imm] (32-bit float, unsigned offset): it reads the factor k (1.0 at 100 %)
//   ldr_rad  the same, reading k * pi / 180 (the degrees-to-radians constant a game multiplies its field of view by, times k)
// The page's slots: FOV_SLOT_K, FOV_SLOT_RAD. At 100 % they hold 1.0f and the float pi / 180 (0x3c8efa35): every row is then neutral.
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
#define FOV_PCT_MIN 50
#define FOV_PCT_MAX 200
struct fov_row {
  char kind;   // 'w' word, 'p' adrp, 'k' ldr_k, 'r' ldr_rad
  uint64_t off;
  uint32_t expected, word;
};
struct fov_plan {
  struct fov_row row[FOV_ROWS];
  unsigned n;
};
static inline int fov_is_adrp(uint32_t w) { return (w & 0x9f000000u) == 0x90000000u; }
static inline int fov_is_ldr_s(uint32_t w) { return (w & 0xffc00000u) == 0xbd400000u; }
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
    r.kind = !strcmp(f[1], "word") ? 'w' : !strcmp(f[1], "adrp") ? 'p' : !strcmp(f[1], "ldr_k") ? 'k' : !strcmp(f[1], "ldr_rad") ? 'r' : 0;
    if (!r.kind || f[2][0] != 'm' || !fpw_plan_hex(f[2] + 1, &r.off) || (r.off & 3) || !fpw_plan_word(f[3], &r.expected) || !fpw_plan_word(f[4], &r.word))
      return -1;
    if ((r.kind == 'p' && !fov_is_adrp(r.word)) || (strchr("kr", r.kind) && !fov_is_ldr_s(r.word)))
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
// The word a row writes, for an image at address `base` and the factor page at `page` (4 KiB aligned at least); 0 when an ADRP cannot reach it
static inline int fov_word(const struct fov_row *r, uint64_t base, uint64_t page, uint32_t *out) {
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
  unsigned slot = r->kind == 'k' ? FOV_SLOT_K : FOV_SLOT_RAD;
  *out = (r->word & ~(0xfffu << 10)) | ((uint32_t)(((page & 0xfff) + slot) / 4) << 10);
  return 1;
}
// Writes every row: the count, -1 (a site outside the image), -2 (a word that is not the expected one) or -3 (the page out of an ADRP's reach).
// Nothing is written unless every row passes.
static inline int fov_plan_apply(const struct fov_plan *plan, uint8_t *image, uint64_t size, uint64_t base, uint64_t page) {
  uint32_t words[FOV_ROWS];
  for (unsigned i = 0; i < plan->n; i++) {
    const struct fov_row *r = &plan->row[i];
    if (r->off > size || size - r->off < 4)
      return -1;
    uint32_t old;
    memcpy(&old, image + r->off, 4);
    if (old != r->expected)
      return -2;
    if (!fov_word(r, base, page, &words[i]))
      return -3;
  }
  for (unsigned i = 0; i < plan->n; i++)
    memcpy(image + plan->row[i].off, &words[i], 4);
  return (int)plan->n;
}
#endif
