// PEANUTS: exact-build aspect rows (game.tsv aspect_plan). A game that builds its screen shape from one 16:9 number (a ratio, or a
// width beside a fixed height) follows the picture's shape (DM_VK_PICTURE_ASPECT=<w>:<h>, vka_present.c) with a profile row and no
// code of its own: the loader checks the word the row expects and writes the value for the chosen shape, before code is sealed.
// Spec (DM_ASPECT_PLAN): "<main build, 32 hex>,<kind>,m0x<offset in main>,<expected word, 8 hex as in the file>" rows, ';' between.
// Kinds: ratio_f32 (a float 16/9 becomes the shape), width_movz (a MOVZ's imm16 width for 16:9 becomes the width for the shape),
// width_u32 (the same for a 32-bit width in data), area_width_u32 and area_height_u32 (a 16:9 width and height that change together,
// the pixel count about kept), nop (a BL the shape makes needless), ratio_fmov (an FDIV or LDR that leaves the ratio in a float
// register becomes FMOV #imm8: the nearest value that instruction holds, within 3.2 % of the shape), ratio_movz and ratio_movk (the two
// halves of the float 16/9 built in a register become the shape's), layout_height_bl (PEANUTS personal build: a BL that returns the 2D
// layer's 720 height becomes MOVZ W0,#h, h the height that keeps a 1280 wide layer at a shape taller than 16:9; a wider shape keeps the
// call). All rows are checked before any is written.
// PEANUTS(personal build fold12): kinds for a game whose camera and 2D code need more than one number changed, with a fifth field, the new word:
// word (written for any shape), tall_word (written only for a shape taller than 16:9), and the page kinds, which make code read a float of a
// page the loader puts after the modules (dm_module_arena_tail) and fills for the shape: page_adrp (an ADRP: its register kept, its page that
// one), page_ldr_scale (an LDR St,[Xn]: shape / (16/9), the multiplier that turns a 16:9 ratio into the shape's), page_ldr_tall (the same:
// (16/9) / shape for a taller shape, 1 otherwise, the height a 1280 wide layer grows by), page_ldp_half (an LDP St1,St2,[Xn]: 0.5, then
// 0.5 * tall), page_ldp_h360 (an LDP: 0.5, then 360 * tall: half a 720 layer, taller) and page_ldr_h360 (an LDR: 360 * tall). And tall_f32_movz (4 fields): a MOVZ Wd,#hi,LSL #16 holding the top half of a float becomes that float times tall, its top half
// rounded (8 significant bits: 576 stays 576); its MOVK of the low half, if any, a tall_word NOP beside it. For a shape taller than 16:9 or
// at it, tall is 1 and the 2D kinds are neutral; scale follows any shape.
#ifndef DM_ASPECT_PLAN_H
#define DM_ASPECT_PLAN_H
#include "fpslocker_plan.h"
#include <ctype.h>
#include <math.h>
#include <stdio.h>
// PEANUTS(personal build fold13): live kinds. The page is the loader's, rewritten while the game runs (nxhost_aspect_set: Fill turned on or off,
// the screen folded or turned), so a row that reads it follows at once. Kinds that call a stub the loader writes in a code page after it:
// call_ratio (an FDIV or LDR S that leaves the 16:9 ratio in Sd becomes a BL to a stub that runs it, then Sd = Sd * keep + ratio from the page:
// Sd itself in Fit, the shape in Fill; the function must have saved x30), tail_ratio (the same with a B, for the instruction before a RET of a
// leaf function), call_layer_h and call_layer_w (a BL to a function returning the 2D layer's 720 height or 1280 width becomes a BL to a stub
// returning the page's layer height or width). page_ldr_w640 (an LDR St,[Xn]: 640 * wide, half a 1280 layer, wider), wide_f32_movz (as
// tall_f32_movz, times wide = shape / (16/9) on a screen wider than 16:9). Without a shape at the start (Fit) the loader still writes the live
// kinds, neutral, and keeps every other row's expected word.
// PEANUTS(personal build fold13y): screen_reg, for the screen mode (DM_SCREEN_RENDER=1: the game renders at asp_render_size, the screen's shape):
// "<build>,screen_reg,m0x<off>,<expected>,<w|h>:<w|x|s|d><n>". The expected word runs, then register n gets the render width or height (Wn / Xn an
// integer, Sn / Dn a float): the site becomes a B to a stub that runs the word, sets the number and branches back (x30 kept; the word must not be
// PC-relative, a branch or a system instruction). A MOVZ Wn,#1280 or #720 into that register (32 or 64 bit, no shift) gets the number as its immediate
// instead. Mode off: the game's own word stays. Not live: the start's size stays.
// Personal build fold16: W and H (capitals) give the register the width or height of the largest 16:9 image within the render instead (asp_screen_169:
// 1008x912 -> 1008x567), with the mode on only: for a computation tuned for a 16:9 image (Unreal's UMG DPI scale, its curve on the shortest side), so
// the HUD keeps the size and the 1920-unit layout width it has in a 16:9 picture as wide as the render, still anchored to the render's edges.
#define ASP_ROWS 256   // fold20: 64 -> 256 (Xenoblade: 206 rows; the 0x4000 code page holds exactly 256 stubs of 64 bytes)
#define ASP_TEXT 32768   // 16384 -> 32768: a profile with a second build as large as Xenoblade's would not fit (the game would not start); was: fold20: 8192 -> 16384 (Xenoblade's 206 rows take about 13.4 KB)
#define ASP_K169 (16.0 / 9.0)
struct asp_row {
  char kind;   // 'r' ratio_f32, 'w' width_movz, 'u' width_u32, 'a' area_width_u32, 'h' area_height_u32, 'n' nop, 'f' ratio_fmov, 'l' ratio_movz, 'k' ratio_movk, 'H' layout_height_bl
               // PEANUTS(fold12): 'W' word, 'T' tall_word, 'P' page_adrp, 'S' page_ldr_scale, 'L' page_ldr_tall, 'D' page_ldp_half, 'E' page_ldp_h360, 'R' page_ldr_h360, 'M' tall_f32_movz
               // PEANUTS(fold13): 'C' call_ratio, 'Z' tail_ratio, 'J' call_layer_h, 'K' call_layer_w, 'X' page_ldr_w640, 'V' wide_f32_movz
               // PEANUTS(fold13y): 'G' screen_reg
               // fold29: 'Q' page_ldp_half_hw (an LDP St1,St2,[Xn]: 0.5 * tall, then 0.5 * wide: half a layout's height and width, grown both ways)
               // fold30: 'Y' page_ldr_wide (an LDR St,[Xn]: wide = shape / (16/9) on a wider screen, 1 otherwise: multiply a 1280 width by it)
  uint64_t off;
  uint32_t expected, word;   // word: the fifth field (W T P S L D E R X); 'G': own << 9 | dim << 8 | class << 5 | n (dim 0 w, 1 h; class 0 w, 1 x, 2 s, 3 d; own: W / H, the largest 16:9 within the render)
};
// PEANUTS(fold12): the page's floats: [0] scale, [1] tall, [2] 0.5, [3] 0.5 * tall, [4] 0.5, [5] 360 * tall
#define ASP_PAGE_SCALE 0
#define ASP_PAGE_TALL 4
#define ASP_PAGE_HALF 8
#define ASP_PAGE_H360 16
#define ASP_PAGE_FLOATS 6
#define ASP_PAGE_KEEP 24   // fold13: keep (1 in Fit, 0 in Fill), then ratio (0, the shape)
#define ASP_PAGE_W640 32
#define ASP_PAGE_LAYER_H 36   // fold13: 32-bit integers
#define ASP_PAGE_LAYER_W 40
#define ASP_PAGE_WIDE 44   // fold30: wide (page_ldr_wide), the float asp_page_words already writes there
#define ASP_PAGE_HALF_HW 48   // fold29: 0.5 * tall, 0.5 * wide (page_ldp_half_hw)
#define ASP_PAGE_WORDS 14
static inline double asp_tall(double shape) { return shape > 0 && shape < ASP_K169 - 0.02 ? ASP_K169 / shape : 1.0; }
static inline double asp_wide(double shape) { return shape > ASP_K169 + 0.02 ? shape / ASP_K169 : 1.0; }
// fold13: the page's words for a shape, 0 for Fit (every number neutral): see the ASP_PAGE_ offsets
static inline void asp_page_words(double shape, uint32_t w[ASP_PAGE_WORDS]) {
  float f[ASP_PAGE_WORDS] = {shape > 0 ? (float)(shape / ASP_K169) : 1.0f, (float)asp_tall(shape), 0.5f, (float)(0.5 * asp_tall(shape)), 0.5f,
                             (float)(360.0 * asp_tall(shape)), shape > 0 ? 0.0f : 1.0f, shape > 0 ? (float)shape : 0.0f, (float)(640.0 * asp_wide(shape)), 0, 0,
                             (float)asp_wide(shape), (float)(0.5 * asp_tall(shape)), (float)(0.5 * asp_wide(shape))};
  memcpy(w, f, sizeof f);
  w[9] = (uint32_t)(lround(720.0 * asp_tall(shape) / 2.0) * 2);
  w[10] = (uint32_t)(lround(1280.0 * asp_wide(shape) / 2.0) * 2);
}
static inline void asp_page_values(double shape, float v[ASP_PAGE_FLOATS]) {
  v[0] = (float)(shape / ASP_K169); v[1] = (float)asp_tall(shape); v[2] = 0.5f; v[3] = (float)(0.5 * asp_tall(shape));
  v[4] = 0.5f; v[5] = (float)(360.0 * asp_tall(shape));
}
struct asp_plan {
  struct asp_row row[ASP_ROWS];
  unsigned n;
  int screen_w, screen_h;   // PEANUTS(fold13y): the screen mode's render size for screen_reg rows (loader.c g_screen_render_w/h); 0: mode off, the word stays the game's
};
// PEANUTS(personal build fold13y): the screen mode's render size: the game draws straight into an image of the screen's shape, at most `budget` pixels.
// Widths are multiples of `align`, h = round(w / shape / align) * align; of the pairs within the budget, the largest, then the one nearest the shape.
// 16:9 gives 1280x720 for 921600. 0 for no shape or a budget below one align x align block.
#define ASP_RENDER_ALIGN 8
#define ASP_RENDER_BUDGET (1280L * 720L)
static inline int asp_render_size(double shape, long budget, int align, int *w, int *h) {
  int64_t bw = 0, bh = 0;   // 64-bit everywhere: x * y overflowed a 32-bit long (Windows) for narrow shapes and passed the budget check
  if (!(shape > 0) || align <= 0 || budget < (int64_t)align * align)
    return 0;
  for (int64_t x = align; x * align <= budget; x += align) {
    int64_t y = (int64_t)llround(x / shape / align) * align;
    if (y < align || x * y > budget)
      continue;
    if (x * y > bw * bh || (x * y == bw * bh && fabs((double)x / y - shape) < fabs((double)bw / bh - shape))) {
      bw = x;
      bh = y;
    }
  }
  if (!bw)
    return 0;
  *w = (int)bw;
  *h = (int)bh;
  return 1;
}
// PEANUTS(fold13y): the mode's decision from the start's lines: DM_SCREEN_RENDER=1, a picture shape (DM_VK_PICTURE_ASPECT=<w>:<h>, 16:9 too, within
// 0.4..4) and no HUD overlay already laid out for a size (DM_ROMFS_OVERLAY with hud_fill/): 1 and the render size, else 0 (mode off)
static inline int asp_screen_render(const char *sw, const char *aspect, const char *overlay, int *w, int *h) {
  int aw = 0, ah = 0;
  char tail;
  if (!sw || strcmp(sw, "1") || !aspect || sscanf(aspect, "%d:%d%c", &aw, &ah, &tail) != 2 || aw <= 0 || ah <= 0)
    return 0;
  if (overlay && strstr(overlay, "hud_fill/"))
    return 0;
  double shape = (double)aw / ah;
  if (!(shape > 0.4 && shape < 4.0))
    return 0;
  return asp_render_size(shape, ASP_RENDER_BUDGET, ASP_RENDER_ALIGN, w, h);
}
// PEANUTS(fold13y): a word a stub may run elsewhere: nothing PC-relative and no branch, exception or system instruction (fov_plan.h fov_movable's
// rule, any data-processing word as well as loads and stores)
static inline int asp_movable(uint32_t w) {
  if ((w & 0x1f000000u) == 0x10000000u) return 0;   // ADR, ADRP
  if ((w & 0x3b000000u) == 0x18000000u) return 0;   // LDR (literal), LDRSW (literal), PRFM (literal)
  if ((w & 0x1c000000u) == 0x14000000u) return 0;   // branches, exception generating and system instructions (B, BL, B.cond, CBZ, TBZ, BR, RET, SVC, MSR, hints)
  if ((w & 0x18000000u) == 0) return 0;   // the reserved, SME and SVE groups (UDF among them)
  if ((w & 0x3f800000u) == 0x08000000u) return 0;   // (review) the exclusives (LDXR, STXR, LDAXR, STLXR, their pairs; CASP): a branch between them may lose the monitor
  return 1;
}
// PEANUTS(fold13y): a screen_reg row's number (mode off: 1280 or 720), and whether its word is the MOVZ whose immediate takes it
// fold16: the largest 16:9 image within w x h: w' = min(w, round(h * 16 / 9)), h' = round(w' * 9 / 16) (1464x624 -> 1109x624, 856x1072 -> 856x482)
static inline void asp_screen_169(int w, int h, int *w169, int *h169) {
  long x = lround(h * 16.0 / 9.0);
  *w169 = (int)(w < x ? w : x);
  *h169 = (int)lround(*w169 * 9.0 / 16.0);
}
static inline uint32_t asp_screen_value(const struct asp_plan *plan, const struct asp_row *r) {
  int hdim = (r->word >> 8) & 1;
  if (plan->screen_w <= 0 || plan->screen_h <= 0)
    return hdim ? 720u : 1280u;
  if ((r->word >> 9) & 1) {   // fold16: W / H
    int w169, h169;
    asp_screen_169(plan->screen_w, plan->screen_h, &w169, &h169);
    return (uint32_t)(hdim ? h169 : w169);
  }
  return (uint32_t)(hdim ? plan->screen_h : plan->screen_w);
}
static inline int asp_screen_movz(const struct asp_row *r) {
  unsigned cls = (r->word >> 5) & 3, n = r->word & 31, imm = (r->expected >> 5) & 0xffff, hdim = (r->word >> 8) & 1;
  return cls < 2 && (r->expected & 0x7fe00000u) == 0x52800000u && (r->expected & 31) == n && imm == (hdim ? 720u : 1280u);   // (review) the width's 1280, the height's 720
}
// DM_VK_PICTURE_ASPECT=<w>:<h> -> w / h, or 0 (unset, invalid, outside 0.4..4, or within 0.02 of 16:9): wide_shape.h's rule
static inline double asp_shape(const char *e) {
  int w = 0, h = 0;
  char tail;
  if (!e || sscanf(e, "%d:%d%c", &w, &h, &tail) != 2 || w <= 0 || h <= 0)
    return 0;
  double a = (double)w / h;
  return a > 0.4 && a < 4.0 && fabs(a - ASP_K169) >= 0.02 ? a : 0;
}
// A 16:9 width for the shape: even, as render sizes are
static inline uint32_t asp_width(uint32_t w169, double shape) {
  return (uint32_t)(lround(w169 * shape / ASP_K169 / 2.0) * 2);
}
// The 2D layer's height for a 1280x720 layer at a shape taller than 16:9 (the width kept), even; 720 for 16:9 or wider (PEANUTS: layout_height_bl)
static inline uint32_t asp_layout_height(double shape) {
  return shape < ASP_K169 - 0.02 ? (uint32_t)(lround(720.0 * ASP_K169 / shape / 2.0) * 2) : 720;
}
// FMOV's 8-bit immediate nearest a shape, and its value: (16 + m) / 16 * 2^e, m 0..15, e -3..4. Between 0.4 and 4 a shape is within 3.2 % of one.
static inline double asp_fmov_value(unsigned imm8) {
  int r = ((imm8 & 0x40) ? 0 : 4) | ((imm8 >> 4) & 3);   // NOT(b):c:d
  return ldexp((16 + (imm8 & 15)) / 16.0, r - 3);
}
static inline unsigned asp_fmov_imm8(double shape) {
  unsigned best = 0x70;   // 1.0
  for (unsigned r = 0; r < 8; r++)
    for (unsigned m = 0; m < 16; m++) {
      unsigned imm8 = ((r & 4) ? 0 : 0x40) | ((r & 3) << 4) | m;
      if (fabs(asp_fmov_value(imm8) - shape) < fabs(asp_fmov_value(best) - shape))
        best = imm8;
    }
  return best;
}
// The word a row writes for the shape, from the word it expects; 0 when the expected word is not what the kind takes
static inline int asp_word(const struct asp_row *r, double shape, uint32_t *out) {
  if (r->kind == 'r') {
    float f;
    memcpy(&f, &r->expected, 4);
    if (!(fabs((double)f - ASP_K169) < 0.01))
      return 0;
    f = (float)shape;
    memcpy(out, &f, 4);
    return 1;
  }
  if (r->kind == 'w') {   // MOVZ, 32 or 64 bit, any shift: sf 10 100101 hw imm16 Rd
    if ((r->expected & 0x7f800000u) != 0x52800000u)
      return 0;
    uint32_t imm = (r->expected >> 5) & 0xffff, w = asp_width(imm, shape);
    if (imm < 64 || w < 64 || w > 0xffff)
      return 0;
    *out = (r->expected & ~(0xffffu << 5)) | (w << 5);
    return 1;
  }
  if (r->kind == 'u') {
    uint32_t w = asp_width(r->expected, shape);
    if (r->expected < 64 || r->expected > 16384 || w < 64 || w > 65535)
      return 0;
    *out = w;
    return 1;
  }
  if (r->kind == 'a' || r->kind == 'h') {   // a width and a height kept beside each other: the shape with about the 16:9 size's pixel count
    double q = sqrt(shape / ASP_K169);
    uint32_t v = (uint32_t)(lround(r->expected * (r->kind == 'a' ? q : 1.0 / q) / 2.0) * 2);
    if (r->expected < 64 || r->expected > 16384 || v < 64 || v > 65535)
      return 0;
    *out = v;
    return 1;
  }
  if (r->kind == 'f') {   // an instruction that leaves the 16:9 ratio in a float register (FDIV Sd,Sn,Sm or LDR St,[Xn,#imm]) becomes FMOV Sd,#imm8
    if ((r->expected & 0xffe0fc00u) != 0x1e201800u && (r->expected & 0xffc00000u) != 0xbd400000u)
      return 0;
    if ((r->expected & 31) >= 30)   // the stub's own s30 / s31: its restore would throw the result away
      return 0;
    *out = 0x1e201000u | ((uint32_t)asp_fmov_imm8(shape) << 13) | (r->expected & 0x1f);
    return 1;
  }
  if (r->kind == 'l' || r->kind == 'k') {   // the float 16/9 built in a register: MOVZ Wn,#0x8e39 then MOVK Wn,#0x3fe3,LSL #16. Each half becomes the shape's
    float f = (float)shape;
    uint32_t bits;
    memcpy(&bits, &f, 4);
    if (r->kind == 'l' ? (r->expected & 0x7fffffe0u) != (0x52800000u | (0x8e39u << 5)) : (r->expected & 0x7fffffe0u) != (0x72a00000u | (0x3fe3u << 5)))
      return 0;
    *out = (r->expected & ~(0xffffu << 5)) | ((r->kind == 'l' ? bits & 0xffff : bits >> 16) << 5);
    return 1;
  }
  if (r->kind == 'H') {   // PEANUTS: a BL returning the layer's height: MOVZ W0,#h for a taller shape, the call kept for a wider one
    if ((r->expected >> 26) != 0x25)
      return 0;
    uint32_t h = asp_layout_height(shape);
    *out = h == 720 ? r->expected : 0x52800000u | (h << 5);
    return 1;
  }
  if (r->kind == 'W') {   // PEANUTS(fold12): the new word as it is
    *out = r->word;
    return 1;
  }
  if (r->kind == 'T') {   // PEANUTS(fold12): the new word for a taller shape, the expected one kept otherwise
    *out = asp_tall(shape) > 1.0 ? r->word : r->expected;
    return 1;
  }
  if (r->kind == 'C' || r->kind == 'Z') {   // PEANUTS(fold13): an FDIV Sd,Sn,Sm or LDR St,[Xn,#imm]; asp_code_word sets the branch
    if ((r->expected & 0xffe0fc00u) != 0x1e201800u && (r->expected & 0xffc00000u) != 0xbd400000u)
      return 0;
    if ((r->expected & 31) >= 30)   // the stub's own s30 / s31: its restore would throw the result away
      return 0;
    *out = r->expected;
    return 1;
  }
  if (r->kind == 'G') {   // PEANUTS(fold13y): the MOVZ that takes the number, or a word the stub runs; asp_plan_apply_full writes either
    if (!asp_screen_movz(r) && !asp_movable(r->expected))
      return 0;
    if (((r->word >> 5) & 3) < 2 && (r->word & 31) == 31)   // WZR / XZR: no register to set
      return 0;
    *out = r->expected;
    return 1;
  }
  if (r->kind == 'J' || r->kind == 'K') {   // PEANUTS(fold13): a BL
    if ((r->expected >> 26) != 0x25)
      return 0;
    *out = r->expected;
    return 1;
  }
  if (r->kind == 'V') {   // PEANUTS(fold13): as tall_f32_movz, times wide
    if ((r->expected & 0xffe00000u) != 0x52a00000u)
      return 0;
    uint32_t bits = ((r->expected >> 5) & 0xffff) << 16;
    float f;
    memcpy(&f, &bits, 4);
    if (!(fabsf(f) >= 1.0f && fabsf(f) <= 65536.0f))
      return 0;
    f = (float)(f * asp_wide(shape));
    memcpy(&bits, &f, 4);
    *out = (r->expected & ~(0xffffu << 5)) | (((bits + 0x8000u) >> 16) << 5);
    return 1;
  }
  if (strchr("PSLDERXQY", r->kind)) {   // PEANUTS(fold12): the template; asp_page_word sets its page or slot
    *out = r->word;
    return 1;
  }
  if (r->kind == 'M') {   // PEANUTS(fold12): MOVZ Wd,#hi,LSL #16 (a float's top half) -> the float times tall, its top half rounded
    if ((r->expected & 0xffe00000u) != 0x52a00000u)
      return 0;
    uint32_t bits = ((r->expected >> 5) & 0xffff) << 16;
    float f;
    memcpy(&f, &bits, 4);
    if (!(fabsf(f) >= 1.0f && fabsf(f) <= 65536.0f))
      return 0;
    f = (float)(f * asp_tall(shape));
    memcpy(&bits, &f, 4);
    uint32_t hi = (bits + 0x8000u) >> 16;
    *out = (r->expected & ~(0xffffu << 5)) | (hi << 5);
    return 1;
  }
  if (r->kind == 'n') {   // a call the shape makes needless (a BL), made a NOP
    if ((r->expected >> 26) != 0x25)
      return 0;
    *out = 0xd503201fu;
    return 1;
  }
  return 0;
}
// The rows of `build` (their count), or -1 on a malformed spec. A row of another build is checked for form and left out.
static inline int asp_plan_parse(const char *spec, const char *build, struct asp_plan *out) {
  struct asp_plan plan = {0};
  char buf[ASP_TEXT];
  if (!spec || !*spec) {
    *out = plan;
    return 0;
  }
  if (strlen(spec) >= sizeof buf)
    return -1;
  strcpy(buf, spec);
  char *save = NULL;
  for (char *line = strtok_r(buf, ";", &save); line; line = strtok_r(NULL, ";", &save)) {
    char *f[5] = {0}, *p = line;
    unsigned nf = 0;
    for (;;) {   // PEANUTS(fold12): four fields, or five for the kinds with a new word
      f[nf++] = p;
      char *comma = strchr(p, ',');
      if (!comma)
        break;
      if (nf == 5)
        return -1;
      *comma = 0;
      p = comma + 1;
    }
    if (nf < 4)
      return -1;
    if (strlen(f[0]) != 32)
      return -1;
    for (unsigned i = 0; i < 32; i++)
      if (!strchr("0123456789abcdef", f[0][i]))
        return -1;
    struct asp_row r = {0};
    r.kind = !strcmp(f[1], "ratio_f32") ? 'r' : !strcmp(f[1], "width_movz") ? 'w' : !strcmp(f[1], "width_u32") ? 'u'
             : !strcmp(f[1], "area_width_u32") ? 'a' : !strcmp(f[1], "area_height_u32") ? 'h' : !strcmp(f[1], "nop") ? 'n' : !strcmp(f[1], "ratio_fmov") ? 'f'
             : !strcmp(f[1], "ratio_movz") ? 'l' : !strcmp(f[1], "ratio_movk") ? 'k' : !strcmp(f[1], "layout_height_bl") ? 'H'
             : !strcmp(f[1], "word") ? 'W' : !strcmp(f[1], "tall_word") ? 'T' : !strcmp(f[1], "page_adrp") ? 'P' : !strcmp(f[1], "page_ldr_scale") ? 'S'
             : !strcmp(f[1], "page_ldr_tall") ? 'L' : !strcmp(f[1], "page_ldp_half") ? 'D' : !strcmp(f[1], "page_ldp_h360") ? 'E' : !strcmp(f[1], "page_ldr_h360") ? 'R'
             : !strcmp(f[1], "tall_f32_movz") ? 'M' : !strcmp(f[1], "call_ratio") ? 'C' : !strcmp(f[1], "tail_ratio") ? 'Z' : !strcmp(f[1], "call_layer_h") ? 'J'
             : !strcmp(f[1], "call_layer_w") ? 'K' : !strcmp(f[1], "page_ldr_w640") ? 'X' : !strcmp(f[1], "wide_f32_movz") ? 'V'
             : !strcmp(f[1], "screen_reg") ? 'G' : !strcmp(f[1], "page_ldp_half_hw") ? 'Q' : !strcmp(f[1], "page_ldr_wide") ? 'Y' : 0;   // PEANUTS(fold12, fold13, fold13y)
    if (!r.kind || f[2][0] != 'm' || !fpw_plan_hex(f[2] + 1, &r.off) || !fpw_plan_word(f[3], &r.expected))
      return -1;
    int five = strchr("WTPSLDERXGQY", r.kind) != NULL;   // PEANUTS(fold12): these kinds, and only they, have the new word (fold13y: screen_reg its register)
    if ((nf == 5) != five || (five && r.kind != 'G' && !fpw_plan_word(f[4], &r.word)))
      return -1;
    if (r.kind == 'G') {   // PEANUTS(fold13y): <w|h>:<w|x|s|d><n>, n 0..31 without a leading zero (fold16: W|H, the largest 16:9 within the render)
      const char *g = f[4], *cls = strlen(g) >= 4 && g[1] == ':' ? strchr("wxsd", g[2]) : NULL;
      char *end = NULL;
      if (!g[0] || !strchr("whWH", g[0]) || !cls || !g[2] || !isdigit((unsigned char)g[3]) || (g[3] == '0' && g[4]))
        return -1;
      unsigned long n = strtoul(g + 3, &end, 10);
      if (*end || n > 31)
        return -1;
      r.word = (g[0] == 'W' || g[0] == 'H' ? 1u << 9 : 0) | (g[0] == 'h' || g[0] == 'H' ? 1u << 8 : 0) | ((uint32_t)(cls - "wxsd") << 5) | (uint32_t)n;
    }
    if ((r.kind == 'P' && (r.word & 0x9f000000u) != 0x90000000u) || ((r.kind == 'S' || r.kind == 'L' || r.kind == 'R' || r.kind == 'X' || r.kind == 'Y') && (r.word & 0xffc00000u) != 0xbd400000u)
        || ((r.kind == 'D' || r.kind == 'E' || r.kind == 'Q') && (r.word & 0xffc00000u) != 0x2d400000u))   // ADRP, LDR St,[Xn,#imm], LDP St1,St2,[Xn,#imm] (signed offset)
      return -1;
    if (strchr("wnflkHWTPSLDERMCZJKXVGQY", r.kind) && (r.off & 3))
      return -1;
    uint32_t probe;
    if (!asp_word(&r, 21.0 / 9.0, &probe))   // the expected word must be one the kind takes, whatever the build
      return -1;
    if (!strcmp(f[0], build)) {
      if (plan.n == ASP_ROWS)
        return -1;
      plan.row[plan.n++] = r;
    }
  }
  *out = plan;
  return (int)plan.n;
}
// PEANUTS(fold12): whether the plan has page rows (the loader then gives it a page)
static inline int asp_plan_needs_page(const struct asp_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (strchr("PSLDERXCZJKQY", plan->row[i].kind))
      return 1;
  return 0;
}
// PEANUTS(fold13): whether the plan has stub rows (the loader then gives it a code page too), and whether a kind follows the page while the game runs
static inline int asp_plan_needs_code(const struct asp_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (strchr("CZJK", plan->row[i].kind)
        || (plan->row[i].kind == 'G' && plan->screen_w > 0 && plan->screen_h > 0 && !asp_screen_movz(&plan->row[i])))   // fold13y: a screen_reg stub (no page), mode on only
      return 1;
  return 0;
}
// PEANUTS(personal build fold13y, review): the screen_reg rows of the plan, and whether `spec` has one for `build` (a malformed plan has none): the
// screen mode is on only for a main build whose profile hands the render size to the game
static inline int asp_plan_screen_rows(const struct asp_plan *plan) {
  int k = 0;
  for (unsigned i = 0; i < plan->n; i++)
    k += plan->row[i].kind == 'G';
  return k;
}
static inline int asp_spec_has_screen(const char *spec, const char *build) {
  struct asp_plan p;
  return build && *build && asp_plan_parse(spec, build, &p) > 0 && asp_plan_screen_rows(&p) > 0;
}
static inline int asp_live_kind(char k) { return strchr("WPSLDERXCZJKQY", k) != NULL; }
#define ASP_STUB_WORDS 16
static inline uint32_t asp_adrp(unsigned rd, uint64_t at, uint64_t page) {   // 0 when out of reach
  int64_t d = (int64_t)(page >> 12) - (int64_t)(at >> 12);
  if (d < -(1 << 20) || d >= (1 << 20))
    return 0;
  uint32_t imm = (uint32_t)d & 0x1fffff;
  return 0x90000000u | ((imm & 3) << 29) | ((imm >> 2) << 5) | rd;
}
// PEANUTS(fold13): row i's stub at `stub` (its address `at`, ASP_STUB_WORDS words) and the site's branch to it: 0 when out of reach
static inline int asp_code_word(const struct asp_row *r, uint64_t base, uint64_t at, uint64_t page, uint32_t *stub, uint32_t *site) {
  int64_t d = ((int64_t)at - (int64_t)(base + r->off)) / 4;
  if (d < -(1 << 25) || d >= (1 << 25))
    return 0;
  *site = (r->kind == 'Z' ? 0x14000000u : 0x94000000u) | ((uint32_t)d & 0x3ffffffu);
  uint32_t w[ASP_STUB_WORDS] = {0};
  if (r->kind == 'C' || r->kind == 'Z') {
    unsigned sd = r->expected & 31, lo = (unsigned)(page & 0xfff) + ASP_PAGE_KEEP;
    uint32_t adrp = asp_adrp(16, at + 12, page);
    if (!adrp || lo / 4 > 63)
      return 0;
    w[0] = r->expected;                                          // the instruction itself (FDIV, or LDR S unsigned offset: no PC-relative form)
    w[1] = 0xadbefffeu;                                          // stp q30, q31, [sp, #-48]! (all 128 bits: the site is mid-function)
    w[2] = 0xf90013f0u;                                          // str x16, [sp, #32]
    w[3] = adrp;                                                 // adrp x16, page
    w[4] = 0x2d400000u | ((lo / 4) << 15) | (31u << 10) | (16u << 5) | 30u;   // ldp s30, s31, [x16, #keep]
    w[5] = 0x1f000000u | (30u << 16) | (31u << 10) | (sd << 5) | sd;           // fmadd sd, sd, s30, s31
    w[6] = 0xf94013f0u;                                          // ldr x16, [sp, #32]
    w[7] = 0xacc1fffeu;                                          // ldp q30, q31, [sp], #48
    w[8] = 0xd65f03c0u;                                          // ret
  } else {
    uint32_t adrp = asp_adrp(0, at, page);
    if (!adrp)
      return 0;
    unsigned off = (unsigned)(page & 0xfff) + (r->kind == 'J' ? ASP_PAGE_LAYER_H : ASP_PAGE_LAYER_W);
    w[0] = adrp;                                                 // adrp x0, page
    w[1] = 0xb9400000u | ((off / 4) << 10);                      // ldr w0, [x0, #layer]
    w[2] = 0xd65f03c0u;                                          // ret
  }
  memcpy(stub, w, sizeof w);
  return 1;
}
// PEANUTS(fold13y): a screen_reg row's stub at `stub` (its address `at`) and the site's B to it, for the number `v`: 0 when out of reach. The word ;
// MOVZ Wn,#v (Wn, Xn: the top half cleared) or LDR Sn / Dn of the literal 12 bytes on ; B to the word after the site ; UDF ; the literal (8-aligned)
static inline int asp_screen_stub(const struct asp_row *r, uint64_t base, uint64_t at, uint32_t v, uint32_t *stub, uint32_t *site) {
  int64_t d = ((int64_t)at - (int64_t)(base + r->off)) / 4, back = ((int64_t)(base + r->off + 4) - (int64_t)(at + 8)) / 4;
  if (d < -(1 << 25) || d >= (1 << 25) || back < -(1 << 25) || back >= (1 << 25) || v > 0xffff || (at & 7))
    return 0;
  unsigned cls = (r->word >> 5) & 3, n = r->word & 31;
  uint32_t w[ASP_STUB_WORDS] = {0};
  w[0] = r->expected;
  if (cls < 2)
    w[1] = 0x52800000u | (v << 5) | n;
  else {
    w[1] = (cls == 2 ? 0x1c000000u : 0x5c000000u) | (3u << 5) | n;
    float f = (float)v;
    double g = (double)v;
    if (cls == 2)
      memcpy(&w[4], &f, 4);
    else
      memcpy(&w[4], &g, 8);
  }
  w[2] = 0x14000000u | ((uint32_t)back & 0x3ffffffu);
  memcpy(stub, w, sizeof w);
  *site = 0x14000000u | ((uint32_t)d & 0x3ffffffu);
  return 1;
}
// PEANUTS(fold12): a page row's word for an image at `base` and the page at `page`: 0 when an ADRP cannot reach it
static inline int asp_page_word(const struct asp_row *r, uint64_t base, uint64_t page, uint32_t *out) {
  if (r->kind == 'P') {
    int64_t d = (int64_t)(page >> 12) - (int64_t)((base + r->off) >> 12);
    if (d < -(1 << 20) || d >= (1 << 20))
      return 0;
    uint32_t imm = (uint32_t)d & 0x1fffff;
    *out = (r->word & 0x9f00001fu) | ((imm & 3) << 29) | ((imm >> 2) << 5);
    return 1;
  }
  unsigned slot = (unsigned)(page & 0xfff) + (r->kind == 'S' ? ASP_PAGE_SCALE : r->kind == 'L' ? ASP_PAGE_TALL : r->kind == 'D' ? ASP_PAGE_HALF
                                              : r->kind == 'E' ? ASP_PAGE_H360 : r->kind == 'X' ? ASP_PAGE_W640 : r->kind == 'Q' ? ASP_PAGE_HALF_HW : r->kind == 'Y' ? ASP_PAGE_WIDE : ASP_PAGE_H360 + 4);
  if (r->kind == 'D' || r->kind == 'E' || r->kind == 'Q') {
    if (slot / 4 > 63)
      return 0;
    *out = (r->word & ~(0x7fu << 15)) | ((slot / 4) << 15);   // LDP: a signed imm7 of words
  } else
    *out = (r->word & ~(0xfffu << 10)) | ((slot / 4) << 10);
  return 1;
}
// Writes every row's word for the shape: the count, -1 (a site outside the image), -2 (a word that is not the expected one),
// -3 (a width the shape cannot take) or -4 (a page row without a page, or out of an ADRP's reach). Nothing is written unless every row passes.
// PEANUTS(fold12): base is the image's address and page the loader's page (0, 0 without page rows)
// PEANUTS(fold13): code is the stub page's address and stubs its words (ASP_STUB_WORDS a row, row i at code + 64 * i); shape 0 is Fit at the start:
// the live kinds are written (neutral), every other row keeps its expected word
static inline int asp_plan_apply_full(const struct asp_plan *plan, uint8_t *image, uint64_t size, double shape, uint64_t base, uint64_t page,
                                      uint64_t code, uint32_t *stubs) {
  uint32_t words[ASP_ROWS];
  for (unsigned i = 0; i < plan->n; i++) {
    const struct asp_row *r = &plan->row[i];
    if (r->off > size || size - r->off < 4)
      return -1;
    uint32_t old;
    memcpy(&old, image + r->off, 4);
    if (old != r->expected)
      return -2;
    if (r->kind == 'Z') {   // tail_ratio: the stub returns for the site, so the site's next word must be the RET
      uint32_t next = 0;
      if (size - r->off < 8)
        return -1;
      memcpy(&next, image + r->off + 4, 4);
      if (next != 0xd65f03c0u)
        return -2;
    }
    if (!asp_word(r, shape > 0 ? shape : ASP_K169, &words[i]))
      return -3;
    if (shape <= 0 && !asp_live_kind(r->kind) && r->kind != 'G')
      words[i] = r->expected;
    if (r->kind == 'G' && (plan->screen_w <= 0 || plan->screen_h <= 0))   // PEANUTS(fold13y): screen mode off: the game's own word, as shipped (a docked 1920x1080 stays)
      words[i] = r->expected;
    else if (r->kind == 'G') {   // PEANUTS(fold13y): screen_reg, the start's size (written in Fit too: it does not follow the shape)
      uint32_t v = asp_screen_value(plan, r), tmp[ASP_STUB_WORDS];
      if (asp_screen_movz(r))
        words[i] = (r->expected & ~(0xffffu << 5)) | (v << 5);
      else if (!code || !asp_screen_stub(r, base, code + 4 * ASP_STUB_WORDS * i, v, stubs ? stubs + ASP_STUB_WORDS * i : tmp, &words[i]))
        return -4;
    }
    if (strchr("PSLDERXQY", r->kind) && (!page || !asp_page_word(r, base, page, &words[i])))
      return -4;
    if (strchr("CZJK", r->kind)) {
      uint32_t tmp[ASP_STUB_WORDS];
      if (!page || !code || !asp_code_word(r, base, code + 4 * ASP_STUB_WORDS * i, page, stubs ? stubs + ASP_STUB_WORDS * i : tmp, &words[i]))
        return -4;
    }
  }
  for (unsigned i = 0; i < plan->n; i++)
    memcpy(image + plan->row[i].off, &words[i], 4);
  return (int)plan->n;
}
static inline int asp_plan_apply_page(const struct asp_plan *plan, uint8_t *image, uint64_t size, double shape, uint64_t base, uint64_t page) {
  return asp_plan_apply_full(plan, image, size, shape, base, page, 0, NULL);
}
static inline int asp_plan_apply(const struct asp_plan *plan, uint8_t *image, uint64_t size, double shape) {
  return asp_plan_apply_page(plan, image, size, shape, 0, 0);
}
#endif
