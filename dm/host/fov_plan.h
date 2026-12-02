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
//   shift_op  (fold13j) View height for an engine without a projection offset of its own: shift_add's stub without its HUD test, the moved word any load or
//            store, the new word FADD or FSUB Sd,Sn,S31 (Sn may be S31: twice the share). The Witcher 3 keeps the share in its camera's TAA offset
//   hor_plus  (fold13i) Fill on a screen taller than 16:9 keeps the 16:9 picture's width and shows more above and below (Hor+), for a game whose camera takes
//            a vertical field of view in degrees (REDengine, Monolith): the site becomes a BL to a stub that turns s0 (that angle, after the factor) into
//            2 atan(f tan(s0 / 2)), at most 170 degrees, f the page's FOV_SLOT_KEEP (fovy_keep's: (16/9) / s on a screen of shape s taller than 16:9 with keep
//            width on, else 1: then s0 is only held under 170 degrees, never through tanf / atanf). The widening follows the screen's shape, never the camera's
//            own (fix: it took s1, the aspect the game passed, so a menu's or a portrait camera's own shape widened it at Fit too); s1 is no longer read. It
//            keeps x1-x3 and s1-s4. The new word is 94000000 (a BL, made by the loader). It calls the game's own tanf and atanf, named by an fn_tanf and an
//            fn_atanf row (their address in main, the expected word their first: nothing is written there)
//   fovy_keep (fold13x) Fill keep width at the source: the site is the BL (or tail B) that hands the camera's vertical field of view in radians to
//            its projection (sead's setFovy), held in S<n> (the row's last field, s0..s7). It becomes a BL / B to a stub that turns S<n> into
//            2 atan(f tan(S<n> / 2)) (at most 170 degrees), f the page's FOV_SLOT_KEEP (16/9 over the screen's shape on a taller screen with keep width
//            on, else 1: then S<n> is left bit for bit), keeping x0-x8 and q0-q7, then branches to the call's own target. The camera itself then has the
//            wider angle, so whatever the game derives from its fovy, tan or matrix (deferred lighting, shadow cascades, culling) agrees, as with the Field
//            of view rows, which it follows (one angle: theirs first). It calls the game's tanf and atanf (an fn_tanf and an fn_atanf row)
//   shift_set  View height on one projection only (fold13c): the expected word is a load or store that is not PC-relative, run first in the stub
//            as for shift_add; the new word an STR S31,[Xn,#imm] (32-bit float, unsigned offset, n not 16 nor SP), which writes the slider's share
//            in place of the FADD. Put it in the game camera's own update, after the game wrote its projection's offset y (+0xb8 in sead), with
//            Xn that projection: the HUD's projections keep their centre (shift_add in the shared doUpdateMatrix moved them too). The value is
//            written as it is (the game's own offset y on that projection is taken to be 0); the expected word must not change Xn.
//   cam_matrix  Fill, field of view and View height on the camera's 4x4 float projection matrix, whatever the engine (sead, Unity, Unreal,
//            REDengine...). Its own fields in place of the new word: "<A|B>,x<n>,<imm>[,ysign=-][,skip=<off>:<float>]..." (fov_cam_stub). The
//            site, a word just after the matrix's last store while Xn still holds the address (a load or store that is not PC-relative, as for
//            shift_add, or the function's RET), becomes a B to a stub that runs the site's word, saves x16, x17, q29-q31 and NZCV, and edits the
//            matrix at Xn+imm: left alone when orthographic (P33 != 0) or when |P11 / P00| is not 16:9 within 1 % (cubemaps, shadows, a matrix already
//            changed), else P00 *= ax / z, P11 *= ay / z (Fill: ax = min(1, (16/9) / s), ay = min(1, s / (16/9)); z the factor k, on tan of half the
//            angle) and T -= 2 p W (View height p, ysign=- the other way). Layout A (sead: rows, column vector) has T at +24 and W at +56, layout B
//            (Unity column-major, D3D and Unreal row vectors) T at +36 and W at +44. Each skip= field leaves the matrix alone when the float at
//            Xn+off equals that value (all of them must match: sead's perspective HUD by its near and far). Then a B back (or the RET).
//            The field hfov (fold22): the engine itself keeps the horizontal field of view at any shape (Unreal's default, MaintainXFOV), so in screen
//            render (the game's matrices already of the screen's shape) keep width does not scale them again; without it (a vertical field of view
//            engine: sead, Unity, most in-house ones) keep width gives back the 16:9 width on a taller screen (fov_cam_screen)
// Rows: at most FOV_ROWS of a main build (fold22: 128, was 32); each row has its own stub slot (FOV_STUB_WORDS words), so the code page after the factor
// page is FOV_CODE_BYTES(n) bytes: one 16 KiB page up to 64 rows, as before, two up to 128.
// The page's slots: FOV_SLOT_K, FOV_SLOT_RAD, FOV_SLOT_SHIFT; for cam_matrix FOV_SLOT_CAM_AX, _AY (Fill, nxhost_aspect_set) and _LO, _HI (the 16:9 band). At 100 % and 0 they hold 1.0f, the float pi / 180 (0x3c8efa35) and 0.0f: every row
// is then neutral.
// All rows are checked before any is written (expected word, word alignment, the new word's form, the page within an ADRP's reach).
#ifndef DM_FOV_PLAN_H
#define DM_FOV_PLAN_H
#include "fpslocker_plan.h"
#include <math.h>
#include <stdio.h>
#define FOV_ROWS 128   // fold22: 32 was nearly full (Xenoblade Chronicles: Definitive Edition 30); the code after the page grows with the rows (FOV_CODE_BYTES)
#define FOV_TEXT 32768   // fold22: the rows of every build of a game (FOV_ROWS counts one build)
#define FOV_SLOT_K 0
#define FOV_SLOT_RAD 4
#define FOV_SLOT_SHIFT 8
#define FOV_PCT_MIN 100   // fold13: below the game's own did not show (Theo, 30/11), and x3 is enough
#define FOV_PCT_MAX 300
#define FOV_SHIFT_MIN -50   // View height: % of the view height the projection's centre moves (positive: the picture goes down)
#define FOV_SHIFT_MAX 50
#define FOV_MAX_RAD 2.96705972839036f   // 170 degrees
#define FOV_STUB_WORDS 64   // a stub slot (cam_matrix's stub takes up to 58 words)
#define FOV_CODE_BYTES(n) ((((size_t)(n) * FOV_STUB_WORDS * 4) + 0x3fffu) & ~(size_t)0x3fffu)   // fold22: the stubs of n rows, in whole 16 KiB pages
#define FOV_SLOT_CAM_AX 12
#define FOV_SLOT_CAM_AY 16
#define FOV_SLOT_CAM_LO 20   // read with one LDP: LO, then HI
#define FOV_SLOT_CAM_HI 24
#define FOV_CAM_SKIPS 2
#define FOV_SLOT_KEEP 28   // fold13x: fovy_keep's factor f on tan of half the vertical angle (1: off)
#define FOV_RET 0xd65f03c0u
struct fov_row {
  char kind;   // 'w' word, 'p' adrp, 'k' ldr_k, 'r' ldr_rad, 'c' clamp_fmul, 's' shift_add, 'S' shift_set, 'O' shift_op, 'H' hor_plus, 'T' fn_tanf, 'A' fn_atanf, 'm' cam_matrix, 'V' fovy_keep
  uint64_t off;
  uint32_t expected, word;
  char layout;   // cam_matrix: 'A' or 'B'
  uint8_t reg, ysign, nskip, native;   // Xn; ysign 1 for ysign=-; the skip= fields; native 1 for native (fold13l)
  uint8_t fill;   // fold13v: "fill": Fill keep width only (fov_cam_keep), the field of view and View height left to the plan's other rows
  uint8_t hfov;   // fold22: "hfov": the engine keeps the 16:9 width itself at any shape (Unreal's MaintainXFOV): screen render's keep width leaves its matrices alone
  uint16_t imm, skip_off[FOV_CAM_SKIPS];
  uint32_t skip_val[FOV_CAM_SKIPS];   // the float's bits
};
struct fov_plan {
  struct fov_row row[FOV_ROWS];
  unsigned n;
};
static inline int fov_is_adrp(uint32_t w) { return (w & 0x9f000000u) == 0x90000000u; }
static inline int fov_is_ldr_s(uint32_t w) { return (w & 0xffc00000u) == 0xbd400000u; }
static inline int fov_is_fmul_s(uint32_t w) { return (w & 0xffe0fc00u) == 0x1e200800u; }
// STR S31,[Xn,#imm] (unsigned offset) with n not 16 (the stub's page register) nor 31 (SP moves in the stub): shift_set's new word
static inline int fov_is_str_shift(uint32_t w) { unsigned n = (w >> 5) & 31; return (w & 0xffc0001fu) == 0xbd00001fu && n != 16 && n != 17 && n != 31; }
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
static inline int fov_shift_near(uint32_t e, uint32_t fadd);
static inline int fov_shift_add_ok(uint32_t e, uint32_t fadd) {
  unsigned d = fadd & 31, n = (e >> 5) & 31;
  if (n == 16 || n == 17 || n == 31 || fov_ls_writeback(e) || fov_shift_near(e, fadd) < 0)   // the stub reads near and far through Xn (fold13e)
    return 0;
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
static inline int fov_kind_shift(char k) { return k == 's' || k == 'S' || k == 'O'; }
// fold13j: shift_op's new word: FADD or FSUB Sd,Sn,S31 (n may be 31: FADD Sd,S31,S31 makes twice the share), d not 31
static inline int fov_is_shift_op(uint32_t w) { return (w & 0xffffec00u) == 0x1e3f2800u && (w & 31) != 31; }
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
// shift_add's projection: near's offset in it, from the moved load of offset y (sead: near, far, fovy, sin, cos, tan, aspect, offset x, offset y):
// LDR S,[Xn,#near+0x20], or LDP S,S,[Xn,#near+0x1c] with the FADD on the second (on the first: [Xn,#near+0x20]). -1 for another form
static inline int fov_shift_near(uint32_t e, uint32_t fadd) {
  int off;
  if ((e & 0xffc00000u) == 0xbd400000u) off = (int)((e >> 10) & 0xfff) * 4 - 0x20;   // LDR S unsigned offset
  else if ((e & 0xffc00000u) == 0x2d400000u) {   // LDP S signed offset
    int imm = (int)((e >> 15) & 0x7f);
    imm = (imm & 64 ? imm - 128 : imm) * 4;
    off = imm - (((e >> 10) & 31) == (fadd & 31) ? 0x1c : 0x20);
  } else return -1;
  return off >= 0 && off + 4 <= 0x3ffc ? off : -1;
}
// The View height stub at `at` (its address), for a site at `site` and the page at `page`: 0 when the ADRP or the B back cannot reach.
//   the moved word ; SUB SP,#32 ; STP X16,X17,[SP] ; STR Q31,[SP,#16] ;
//   (shift_add) LDR W16,[Xn,#near] ; LDR W17,[Xn,#near+4] ; EOR W16,#1.0f ; CBNZ W16,apply ; MOVZ/MOVK W16,10000.0f ; EOR W17,W17,W16 ; CBZ W17,skip ;
//   apply: ADRP X16,page ; LDR S31,[X16,#shift] ; the FADD or STR ; skip: LDR Q31 ; LDP X16,X17 ; ADD SP ; B back
// fold13e: a projection with near 1.0 and far 10000.0 exactly is a HUD's or a 2D layer's (sead's defaults: BOTW, MK8 and SMO build theirs so, their
// cameras never are): shift_add leaves it alone, so View height moves the game's picture and not its HUD, in any sead game. shift_set (one projection
// already) has no test: NOPs there. NZCV is not touched
static inline int fov_shift_stub(uint32_t *out, uint64_t at, uint32_t load, uint32_t word, uint64_t site, uint64_t page, int nofilter) {
  int64_t pd = (int64_t)(page >> 12) - (int64_t)((at + 48) >> 12), bd = ((int64_t)(site + 4) - (int64_t)(at + 72)) / 4;
  if (pd < -(1 << 20) || pd >= (1 << 20) || bd < -(1 << 25) || bd >= (1 << 25))
    return 0;
  uint32_t imm = (uint32_t)pd & 0x1fffff;
  int filter = fov_is_fadd_shift(word) && !nofilter, near = filter ? fov_shift_near(load, word) : 0;
  if (near < 0)
    return 0;
  uint32_t n = (load >> 5) & 31;
  out[0] = load;
  out[1] = 0xd10083ffu;   // SUB SP,SP,#32
  out[2] = 0xa90047f0u;   // STP X16,X17,[SP]
  out[3] = 0x3d8007ffu;   // STR Q31,[SP,#16] (all 128 bits: the site is mid-function)
  out[4] = 0xb9400010u | ((uint32_t)(near / 4) << 10) | (n << 5);         // LDR W16,[Xn,#near]
  out[5] = 0xb9400011u | ((uint32_t)(near / 4 + 1) << 10) | (n << 5);     // LDR W17,[Xn,#far]
  out[6] = 0x52091a10u;   // EOR W16,W16,#0x3f800000 (1.0f)
  out[7] = 0x35000000u | (5u << 5) | 16;   // CBNZ W16,apply
  out[8] = 0x52a8c390u;   // MOVZ W16,#0x461c,LSL #16
  out[9] = 0x72880010u;   // MOVK W16,#0x4000 (10000.0f)
  out[10] = 0x4a100231u;  // EOR W17,W17,W16
  out[11] = 0x34000000u | (4u << 5) | 17;  // CBZ W17,skip
  if (!filter)
    for (unsigned i = 4; i <= 11; i++)
      out[i] = 0xd503201fu;   // NOP
  out[12] = 0x90000010u | ((imm & 3) << 29) | ((imm >> 2) << 5);   // ADRP X16,page
  out[13] = 0xbd40021fu | ((uint32_t)(((page & 0xfff) + FOV_SLOT_SHIFT) / 4) << 10);   // LDR S31,[X16,#shift]
  out[14] = word;
  out[15] = 0x3dc007ffu;  // LDR Q31,[SP,#16]
  out[16] = 0xa94047f0u;  // LDP X16,X17,[SP]
  out[17] = 0x910083ffu;  // ADD SP,SP,#32
  out[18] = 0x14000000u | ((uint32_t)bd & 0x3ffffffu);   // B back
  for (unsigned i = 19; i < FOV_STUB_WORDS; i++)
    out[i] = 0;
  return 1;
}
// PEANUTS(personal build fold13l): cam_matrix's page values when the game itself renders at shape s (a cam_matrix row's "native" field and a HUD overlay
// that sets its renderer to the layer's size: The Witcher 3's rendering.ini): the band is that shape's (the matrix comes built for it), and a taller
// shape keeps the 16:9 width and shows more above and below (P00 and P11 x s / (16/9): Vert+); a wider one is already Hor+ (x 1). The field of view
// and View height act as at 16:9
static inline void fov_cam_native(double shape, float v[4]) {
  const double n = 16.0 / 9.0;
  v[0] = v[1] = shape > 0 && shape < n ? (float)(shape / n) : 1.0f;
  v[2] = (float)(shape * 0.99);
  v[3] = (float)(shape * 1.01);
}
// cam_matrix's page values for a picture shape s = w / h (0: Fit, 16:9): ax, ay, then the 16:9 band. A wider screen keeps the vertical field of
// view (Hor+), a taller one the 16:9 horizontal one and gains height (Vert+): the picture never zooms in
// fold13v: Fill keep width (a cam_matrix row's "fill" field). The game's aspect_plan rows already give its camera the screen's shape s (it keeps the
// vertical field of view: on a screen taller than 16:9 the sides are cut, Hor-); with keep width on, the stub takes matrices of shape s and scales
// P00 and P11 by s / (16/9): the 16:9 width is back and more shows above and below (Vert+). A wider screen is already Hor+ (x 1). Off, or at Fit
// (s 0: the camera at 16:9), the band is empty and the stub leaves every matrix as the game made it
static inline void fov_cam_keep(double shape, int on, float v[4]) {
  if (on && shape > 0)
    fov_cam_native(shape, v);
  else
    v[0] = v[1] = 1.0f, v[2] = v[3] = 0.0f;
}
// PEANUTS(personal build fold13y): screen render (DM_SCREEN_RENDER=1, aspect_plan.h asp_render_size): the game renders into an image of the screen's shape s
// itself, so its cameras build matrices of shape s, already right for the picture: the band is s (+-1 %) and ax = ay = 1 (no second aspect correction),
// the field of view and View height act as at 16:9. Keep width on and a shape taller than 16:9: P00 and P11 x s / (16/9), the 16:9 width kept and more
// shown above and below (Vert+), as fov_cam_native. No shape (s 0): the band is empty and every matrix is left as the game made it
static inline void fov_cam_screen(double shape, int keepw, float v[4]) {
  const double n = 16.0 / 9.0;
  if (!(shape > 0)) {
    v[0] = v[1] = 1.0f, v[2] = v[3] = 0.0f;
    return;
  }
  v[0] = v[1] = keepw && shape < n ? (float)(shape / n) : 1.0f;
  v[2] = (float)(shape * 0.99);
  v[3] = (float)(shape * 1.01);
}
static inline void fov_cam_values(double shape, float v[4]) {
  const double n = 16.0 / 9.0;
  v[0] = shape > n ? (float)(n / shape) : 1.0f;
  v[1] = shape > 0 && shape < n ? (float)(shape / n) : 1.0f;
  v[2] = (float)(n * 0.99);
  v[3] = (float)(n * 1.01);
}
static inline uint32_t fov_adrp(unsigned rd, uint64_t at, uint64_t page) {   // 0 when out of reach
  int64_t d = (int64_t)(page >> 12) - (int64_t)(at >> 12);
  if (d < -(1 << 20) || d >= (1 << 20))
    return 0;
  uint32_t imm = (uint32_t)d & 0x1fffff;
  return 0x90000000u | ((imm & 3) << 29) | ((imm >> 2) << 5) | rd;
}
static inline uint32_t fov_ldr_s(unsigned t, unsigned n, unsigned off) { return 0xbd400000u | ((off / 4) << 10) | (n << 5) | t; }
static inline uint32_t fov_str_s(unsigned t, unsigned n, unsigned off) { return 0xbd000000u | ((off / 4) << 10) | (n << 5) | t; }
static inline uint32_t fov_fp(uint32_t op, unsigned d, unsigned n, unsigned m) { return op | (m << 16) | (n << 5) | d; }
#define FOV_FMUL 0x1e200800u
#define FOV_FDIV 0x1e201800u
#define FOV_FCMP(n, m) (0x1e202000u | ((m) << 16) | ((n) << 5))
#define FOV_FCMP0(n) (0x1e202008u | ((n) << 5))
// The cam_matrix stub of row r at `at` (FOV_STUB_WORDS words) for its site at `site` and the page at `page`: 0 when the ADRP, the B back or a
// page slot is out of reach. x16 holds the page, x17 the matrix; s29-s31 the numbers; NZCV saved as the FCMPs change it mid-function
static inline int fov_cam_stub(uint32_t *out, uint64_t at, const struct fov_row *r, uint64_t site, uint64_t page) {
  uint32_t w[FOV_STUB_WORDS] = {0};
  unsigned i = 0, nout = 0, outs[8], nnext = 0, nexts[FOV_CAM_SKIPS], lits[FOV_CAM_SKIPS], tail = r->expected == FOV_RET;
  unsigned T = r->layout == 'A' ? 24 : 36, W = r->layout == 'A' ? 56 : 44, pl = (unsigned)(page & 0xfff), n = r->reg;
  if ((pl + FOV_SLOT_CAM_LO) / 4 > 63 || r->imm > 4095 || n >= 31 || n == 16 || n == 17)
    return 0;
  if (!tail)
    w[i++] = r->expected;   // the site's own word (not PC-relative: fov_movable), before SP moves
  w[i++] = 0xd10143ffu;   // sub sp, sp, #80
  w[i++] = 0xa90047f0u;   // stp x16, x17, [sp]
  w[i++] = 0xd53b4210u;   // mrs x16, nzcv
  w[i++] = 0xf9000bf0u;   // str x16, [sp, #16]
  w[i++] = 0xad017ffeu;   // stp q30, q31, [sp, #32] (all 128 bits: the site is mid-function)
  w[i++] = 0x3d8013fdu;   // str q29, [sp, #64]
  w[i++] = 0x91000000u | ((uint32_t)r->imm << 10) | (n << 5) | 17;   // add x17, xn, #imm: the matrix
  if (!(w[i] = fov_adrp(16, at + 4 * i, page)))   // adrp x16, page
    return 0;
  i++;
  w[i++] = fov_ldr_s(31, 17, 60);   // ldr s31, [x17, #60]: P33
  w[i++] = FOV_FCMP0(31);
  outs[nout++] = i, w[i++] = 0x54000001u;   // b.ne out: orthographic (or NaN)
  w[i++] = fov_ldr_s(30, 17, 0);   // P00
  w[i++] = fov_ldr_s(29, 17, 20);   // P11
  w[i++] = fov_fp(FOV_FDIV, 29, 29, 30);
  w[i++] = 0x1e20c000u | (29u << 5) | 29;   // fabs s29, s29 (a y flipped in the matrix)
  w[i++] = 0x2d400000u | (((pl + FOV_SLOT_CAM_LO) / 4) << 15) | (31u << 10) | (16u << 5) | 30;   // ldp s30, s31, [x16, #lo]
  w[i++] = FOV_FCMP(29u, 30u);
  outs[nout++] = i, w[i++] = 0x5400000bu;   // b.lt out (NaN too)
  w[i++] = FOV_FCMP(29u, 31u);
  outs[nout++] = i, w[i++] = 0x5400000cu;   // b.gt out
  for (unsigned k = 0; k < r->nskip; k++) {   // skip=: the matrix left alone when every field holds its value
    w[i++] = fov_ldr_s(29, n, r->skip_off[k]);
    lits[k] = i, w[i++] = 0x1c00001eu;   // ldr s30, =value (set below)
    w[i++] = FOV_FCMP(29u, 30u);
    if (k + 1 < r->nskip)
      nexts[nnext++] = i, w[i++] = 0x54000001u;   // b.ne past the skips
    else
      outs[nout++] = i, w[i++] = 0x54000000u;   // b.eq out
  }
  for (unsigned k = 0; k < nnext; k++)
    w[nexts[k]] |= ((uint32_t)(i - nexts[k]) & 0x7ffff) << 5;
  if (!r->fill)
    w[i++] = fov_ldr_s(29, 16, pl + FOV_SLOT_K);   // z
  for (unsigned k = 0; k < 2; k++) {   // P00 *= ax / z, P11 *= ay / z (a fill row: ax, ay alone)
    w[i++] = fov_ldr_s(31, 16, pl + (k ? FOV_SLOT_CAM_AY : FOV_SLOT_CAM_AX));
    if (!r->fill)
      w[i++] = fov_fp(FOV_FDIV, 31, 31, 29);
    w[i++] = fov_ldr_s(30, 17, k ? 20 : 0);
    w[i++] = fov_fp(FOV_FMUL, 30, 30, 31);
    w[i++] = fov_str_s(30, 17, k ? 20 : 0);
  }
  if (!r->fill) {   // a fill row leaves View height to the plan's shift rows
    w[i++] = fov_ldr_s(31, 16, pl + FOV_SLOT_SHIFT);   // p
    w[i++] = FOV_FCMP0(31);
    outs[nout++] = i, w[i++] = 0x54000000u;   // b.eq out: 0 leaves T as it is, bit for bit
    w[i++] = fov_fp(0x1e202800u, 31, 31, 31);   // fadd s31, s31, s31: 2p, the NDC being 2 high
    w[i++] = fov_ldr_s(30, 17, W);
    w[i++] = fov_ldr_s(29, 17, T);
    w[i++] = (r->ysign ? 0x1f000000u : 0x1f008000u) | (30u << 16) | (29u << 10) | (31u << 5) | 29;   // fmsub (ysign=-: fmadd) s29, s31, s30, s29: T -/+ 2p W
    w[i++] = fov_str_s(29, 17, T);
  }
  for (unsigned k = 0; k < nout; k++)   // out:
    w[outs[k]] |= ((uint32_t)(i - outs[k]) & 0x7ffff) << 5;
  w[i++] = 0x3dc013fdu;   // ldr q29, [sp, #64]
  w[i++] = 0xad417ffeu;   // ldp q30, q31, [sp, #32]
  w[i++] = 0xf9400bf0u;   // ldr x16, [sp, #16]
  w[i++] = 0xd51b4210u;   // msr nzcv, x16
  w[i++] = 0xa94047f0u;   // ldp x16, x17, [sp]
  w[i++] = 0x910143ffu;   // add sp, sp, #80
  if (tail)
    w[i++] = FOV_RET;
  else {
    int64_t bd = ((int64_t)(site + 4) - (int64_t)(at + 4 * i)) / 4;
    if (bd < -(1 << 25) || bd >= (1 << 25))
      return 0;
    w[i++] = 0x14000000u | ((uint32_t)bd & 0x3ffffffu);   // b back
  }
  for (unsigned k = 0; k < r->nskip; k++) {
    w[lits[k]] |= ((uint32_t)(i - lits[k]) & 0x7ffff) << 5;
    w[i++] = r->skip_val[k];
  }
  memcpy(out, w, sizeof w);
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
// cam_matrix's fields after the expected word: "A|B", "x<n>" (not x16, x17, sp or xzr: the stub's own), the matrix's offset from Xn (0x hex
// or decimal, a multiple of 4 up to 4092), then "ysign=-" and up to two "skip=<off>:<float>" (off a multiple of 4 up to 16380). 0 when malformed;
// the site's word must be fov_movable or a RET
static inline int fov_cam_fields(char **f, unsigned nf, struct fov_row *r) {
  char *end;
  if (strcmp(f[0], "A") && strcmp(f[0], "B"))
    return 0;
  r->layout = f[0][0];
  if (f[1][0] != 'x' || !f[1][1] || (f[1][1] == '0' && f[1][2]))
    return 0;
  unsigned long reg = strtoul(f[1] + 1, &end, 10);
  if (*end || f[1][1] < '0' || f[1][1] > '9' || reg > 30 || reg == 16 || reg == 17)
    return 0;
  r->reg = (uint8_t)reg;
  if (f[2][0] < '0' || f[2][0] > '9')
    return 0;
  unsigned long long imm = strtoull(f[2], &end, 0);
  if (*end || imm > 4092 || (imm & 3))
    return 0;
  r->imm = (uint16_t)imm;
  for (unsigned i = 3; i < nf; i++) {
    if (!strcmp(f[i], "ysign=-") && !r->ysign) {
      r->ysign = 1;
      continue;
    }
    if (!strcmp(f[i], "native") && !r->native) {   // fold13l: the game's HUD overlay makes it render at the screen's shape (fov_cam_native)
      r->native = 1;
      continue;
    }
    if (!strcmp(f[i], "fill") && !r->fill) {   // fold13v: Fill keep width (fov_cam_keep)
      r->fill = 1;
      continue;
    }
    if (!strcmp(f[i], "hfov") && !r->hfov) {   // fold22: a horizontal field of view engine (fov_cam_screen with keep width off)
      r->hfov = 1;
      continue;
    }
    if (strncmp(f[i], "skip=", 5) || r->nskip == FOV_CAM_SKIPS || f[i][5] < '0' || f[i][5] > '9')
      return 0;
    unsigned long long off = strtoull(f[i] + 5, &end, 0);
    if (*end != ':' || off > 16380 || (off & 3))
      return 0;
    char *v = end + 1;
    float val = strtof(v, &end);
    if (end == v || *end || !isfinite(val))
      return 0;
    r->skip_off[r->nskip] = (uint16_t)off;
    memcpy(&r->skip_val[r->nskip++], &val, 4);
  }
  // fold13u (review): the moved word runs before the stub reads Xn: it must neither load into Xn nor write back to it (an epilogue's LDP x19,x20 would
  // send the stub's matrix reads and writes elsewhere)
  uint32_t e = r->expected;
  if (e != FOV_RET && ((fov_ls_writeback(e) && ((e >> 5) & 31) == r->reg) ||
                       (fov_ls_may_load(e) && !fov_ls_vector(e) && ((e & 31) == r->reg || (fov_ls_pair(e) && ((e >> 10) & 31) == r->reg)))))
    return 0;
  return e == FOV_RET || fov_movable(e);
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
    char *f[10] = {0}, *p = line;
    unsigned nf = 0;
    for (;;) {   // five fields; cam_matrix seven to ten
      f[nf++] = p;
      char *comma = strchr(p, ',');
      if (!comma)
        break;
      if (nf == 10)
        return -1;
      *comma = 0;
      p = comma + 1;
    }
    if (nf < 5 || strlen(f[0]) != 32)
      return -1;
    for (unsigned i = 0; i < 32; i++)
      if (!strchr("0123456789abcdef", f[0][i]))
        return -1;
    struct fov_row r = {0};
    r.kind = !strcmp(f[1], "word") ? 'w' : !strcmp(f[1], "adrp") ? 'p' : !strcmp(f[1], "ldr_k") ? 'k' : !strcmp(f[1], "ldr_rad") ? 'r' : !strcmp(f[1], "clamp_fmul") ? 'c' : !strcmp(f[1], "shift_add") ? 's' : !strcmp(f[1], "shift_set") ? 'S' : !strcmp(f[1], "shift_op") ? 'O' : !strcmp(f[1], "hor_plus") ? 'H' : !strcmp(f[1], "fn_tanf") ? 'T' : !strcmp(f[1], "fn_atanf") ? 'A' : !strcmp(f[1], "cam_matrix") ? 'm' : !strcmp(f[1], "fovy_keep") ? 'V' : 0;
    if (!r.kind || f[2][0] != 'm' || !fpw_plan_hex(f[2] + 1, &r.off) || (r.off & 3) || !fpw_plan_word(f[3], &r.expected))
      return -1;
    if (r.kind == 'm') {
      if (nf < 7 || !fov_cam_fields(f + 4, nf - 4, &r))
        return -1;
    } else if (r.kind == 'V') {   // fold13x: "s<n>", the register that holds the angle; the site a BL or a B
      if (nf != 5 || f[4][0] != 's' || f[4][1] < '0' || f[4][1] > '7' || f[4][2] || (r.expected & 0x7c000000u) != 0x14000000u)
        return -1;
      r.reg = (uint8_t)(f[4][1] - '0');
    } else if (nf != 5 || !fpw_plan_word(f[4], &r.word))
      return -1;
    if ((r.kind == 'p' && !fov_is_adrp(r.word)) || (strchr("kr", r.kind) && !fov_is_ldr_s(r.word)) || (r.kind == 'c' && (!fov_is_fmul_s(r.word) || (r.word & 31) == 31)) ||
        (r.kind == 's' && (!fov_is_fadd_shift(r.word) || !fov_movable(r.expected) || !fov_shift_add_ok(r.expected, r.word))) ||
        (r.kind == 'S' && (!fov_is_str_shift(r.word) || !fov_movable(r.expected) || !fov_shift_set_ok(r.expected, r.word))) ||
        (r.kind == 'O' && (!fov_is_shift_op(r.word) || !fov_movable(r.expected) || !fov_moved_ok(r.expected))) || (r.kind == 'H' && r.word != 0x94000000u) || (strchr("TA", r.kind) && r.word != r.expected))
      return -1;
    if (!strcmp(f[0], build)) {
      if (plan.n == FOV_ROWS)
        return -1;
      plan.row[plan.n++] = r;
    }
  }
  int h = 0, t = 0, a = 0;
  for (unsigned i = 0; i < plan.n; i++) { h += plan.row[i].kind == 'H' || plan.row[i].kind == 'V'; t += plan.row[i].kind == 'T'; a += plan.row[i].kind == 'A'; }
  if (h && (t != 1 || a != 1))   // fold13i: a hor_plus row calls the game's tanf and atanf: one row each
    return -1;
  *out = plan;
  return (int)plan.n;
}
// Whether the plan has clamp_fmul, shift_add or shift_set rows (the loader then writes their stubs in a code page)
static inline int fov_plan_needs_code(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (plan->row[i].kind == 'c' || plan->row[i].kind == 'H' || plan->row[i].kind == 'm' || plan->row[i].kind == 'V' || fov_kind_shift(plan->row[i].kind))
      return 1;
  return 0;
}
// fold13x: whether the plan has Fill keep width rows (fovy_keep, hor_plus (fold22), or cam_matrix rows with the fill field)
static inline int fov_plan_has_keep(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (plan->row[i].kind == 'V' || plan->row[i].kind == 'H' || (plan->row[i].kind == 'm' && plan->row[i].fill))   // fold22: hor_plus reads FOV_SLOT_KEEP too
      return 1;
  return 0;
}
// fold13x: fovy_keep's factor for a picture shape s (0: Fit) with keep width on or off
static inline float fov_keep_factor(double shape, int on) { return on && shape > 0 && shape < 16.0 / 9.0 ? (float)(16.0 / 9.0 / shape) : 1.0f; }
// Whether the plan has cam_matrix rows (Fill then follows nxhost_aspect_set through the page)
static inline int fov_plan_has_cam(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (plan->row[i].kind == 'm')
      return 1;
  return 0;
}
// Whether the plan has shift_add or shift_set rows (the in-game panel then shows View height)
static inline int fov_plan_has_shift(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (fov_kind_shift(plan->row[i].kind) || (plan->row[i].kind == 'm' && !plan->row[i].fill))
      return 1;
  return 0;
}
// Whether the plan changes the field of view (adrp/ldr/clamp/cam_matrix rows; word rows alone do not)
static inline int fov_plan_has_fov(const struct fov_plan *plan) {
  for (unsigned i = 0; i < plan->n; i++)
    if (strchr("krcHm", plan->row[i].kind) && !(plan->row[i].kind == 'm' && plan->row[i].fill))
      return 1;
  return 0;
}
// fold13i: the address in main of the row of kind k (fn_tanf, fn_atanf), 0 without one
static inline uint64_t fov_fn(const struct fov_plan *plan, char k, uint64_t base) {
  for (unsigned i = 0; i < plan->n; i++)
    if (plan->row[i].kind == k)
      return base + plan->row[i].off;
  return 0;
}
// fold13i: hor_plus's stub at `at`: 0 when the ADRP to the page or a BL to tanf / atanf cannot reach. s0 = vertical fov (degrees) -> s0 = the Hor+ fov,
// at most 170. fold22: the factor is the page's FOV_SLOT_KEEP (the screen's shape, as fovy_keep's), not (16/9) / s1 (the camera's own shape); at 1 the
// angle is only held under 170 degrees, bit for bit below. x1-x3 and s1-s4 are kept; x16 and what tanf / atanf may change are not (a BL's callee's)
static inline int fov_hor_stub(uint32_t *out, uint64_t at, uint64_t page, uint64_t tanf, uint64_t atanf) {
  uint32_t w[FOV_STUB_WORDS] = {0};
  unsigned i = 0, skip, l_half, l_deg, l_max;
  if (!tanf || !atanf)
    return 0;
  w[i++] = 0xa9bb7bfdu;   // stp x29, x30, [sp, #-80]!
  w[i++] = 0xa9010be1u;   // stp x1, x2, [sp, #16]
  w[i++] = 0xf90013e3u;   // str x3, [sp, #32]
  w[i++] = 0x2d050be1u;   // stp s1, s2, [sp, #40]
  w[i++] = 0x2d0613e3u;   // stp s3, s4, [sp, #48]
  if (!(w[i] = fov_adrp(16, at + 4 * i, page)))   // adrp x16, page
    return 0;
  i++;
  w[i++] = fov_ldr_s(5, 16, (unsigned)(page & 0xfff) + FOV_SLOT_KEEP);   // ldr s5, [x16, #keep]: f
  w[i++] = 0xbd003be5u;   // str s5, [sp, #56]
  w[i++] = 0x1e2e1006u;   // fmov s6, #1.0
  w[i++] = FOV_FCMP(5u, 6u);
  skip = i, w[i++] = 0x54000000u;   // b.eq out: f 1, the angle as it is
  l_half = i, w[i++] = 0x1c000006u;   // ldr s6, =pi/360
  w[i++] = 0x1e260800u;   // fmul s0, s0, s6
  int64_t d = ((int64_t)tanf - (int64_t)(at + 4 * i)) / 4;
  if (d < -(1 << 25) || d >= (1 << 25))
    return 0;
  w[i++] = 0x94000000u | ((uint32_t)d & 0x3ffffffu);   // bl tanf
  w[i++] = 0xbd403be5u;   // ldr s5, [sp, #56]
  w[i++] = 0x1e250800u;   // fmul s0, s0, s5
  d = ((int64_t)atanf - (int64_t)(at + 4 * i)) / 4;
  if (d < -(1 << 25) || d >= (1 << 25))
    return 0;
  w[i++] = 0x94000000u | ((uint32_t)d & 0x3ffffffu);   // bl atanf
  l_deg = i, w[i++] = 0x1c000006u;   // ldr s6, =360/pi
  w[i++] = 0x1e260800u;   // fmul s0, s0, s6
  w[skip] |= ((uint32_t)(i - skip) & 0x7ffff) << 5;   // out:
  l_max = i, w[i++] = 0x1c000006u;   // ldr s6, =170
  w[i++] = 0x1e265800u;   // fmin s0, s0, s6
  w[i++] = 0x2d4613e3u;   // ldp s3, s4, [sp, #48]
  w[i++] = 0x2d450be1u;   // ldp s1, s2, [sp, #40]
  w[i++] = 0xf94013e3u;   // ldr x3, [sp, #32]
  w[i++] = 0xa9410be1u;   // ldp x1, x2, [sp, #16]
  w[i++] = 0xa8c57bfdu;   // ldp x29, x30, [sp], #80
  w[i++] = FOV_RET;
  const uint32_t lit[3] = {0x3c0efa35u, 0x42e52ee1u, 0x432a0000u};   // pi/360, 360/pi, 170.0f
  const unsigned at_l[3] = {l_half, l_deg, l_max};
  for (unsigned k = 0; k < 3; k++) {
    w[at_l[k]] |= ((uint32_t)(i - at_l[k]) & 0x7ffff) << 5;
    w[i++] = lit[k];
  }
  memcpy(out, w, sizeof w);
  return 1;
}
// fold13x: fovy_keep's stub at `at` for row r at `site` (its call's target from the expected word): 0 when a BL to tanf / atanf, the ADRP or the B
// to the target cannot reach
static inline int fov_keep_stub(uint32_t *out, uint64_t at, const struct fov_row *r, uint64_t site, uint64_t page, uint64_t tanf, uint64_t atanf) {
  uint32_t w[FOV_STUB_WORDS] = {0};
  unsigned i = 0, out1, lit, n = r->reg, pl = (unsigned)(page & 0xfff);
  int64_t imm = (int64_t)(r->expected & 0x3ffffffu);
  if (imm & (1 << 25))
    imm -= 1 << 26;
  uint64_t target = site + (uint64_t)(imm * 4);
  if (!tanf || !atanf || n > 7)
    return 0;
  w[i++] = 0xa9800000u | (100u << 15) | (30u << 10) | (31u << 5) | 29;   // stp x29, x30, [sp, #-224]!
  w[i++] = 0x910003fdu;   // mov x29, sp
  for (unsigned k = 0; k < 4; k++)   // stp x0..x7 at sp+16..
    w[i++] = 0xa9000000u | ((2u + 2 * k) << 15) | ((2 * k + 1) << 10) | (31u << 5) | (2 * k);
  w[i++] = 0xf9000000u | (10u << 10) | (31u << 5) | 8;   // str x8, [sp, #80]
  for (unsigned k = 0; k < 4; k++)   // stp q0..q7 at sp+96..
    w[i++] = 0xad000000u | ((6u + 2 * k) << 15) | ((2 * k + 1) << 10) | (31u << 5) | (2 * k);
  if (!(w[i] = fov_adrp(16, at + 4 * i, page)))   // adrp x16, page
    return 0;
  i++;
  w[i++] = fov_ldr_s(1, 16, pl + FOV_SLOT_KEEP);   // f
  w[i++] = fov_str_s(1, 31, 88);
  w[i++] = 0x1e2e1002u;   // fmov s2, #1.0
  w[i++] = FOV_FCMP(1u, 2u);
  out1 = i, w[i++] = 0x54000000u;   // b.eq out: f 1 leaves the angle as it is
  w[i++] = fov_ldr_s(0, 31, 96 + 16 * n);   // s0 = the saved S<n> (s1, s2 are scratch above)
  w[i++] = 0x1e2c1002u;   // fmov s2, #0.5
  w[i++] = fov_fp(FOV_FMUL, 0, 0, 2);
  int64_t d = ((int64_t)tanf - (int64_t)(at + 4 * i)) / 4;
  if (d < -(1 << 25) || d >= (1 << 25))
    return 0;
  w[i++] = 0x94000000u | ((uint32_t)d & 0x3ffffffu);   // bl tanf
  w[i++] = fov_ldr_s(1, 31, 88);
  w[i++] = fov_fp(FOV_FMUL, 0, 0, 1);
  d = ((int64_t)atanf - (int64_t)(at + 4 * i)) / 4;
  if (d < -(1 << 25) || d >= (1 << 25))
    return 0;
  w[i++] = 0x94000000u | ((uint32_t)d & 0x3ffffffu);   // bl atanf
  w[i++] = fov_fp(0x1e202800u, 0, 0, 0);   // fadd s0, s0, s0
  lit = i, w[i++] = 0x1c000001u;   // ldr s1, =170 degrees
  w[i++] = 0x1e205800u | (1u << 16);   // fmin s0, s0, s1
  w[i++] = fov_str_s(0, 31, 96 + 16 * n);   // into the saved q<n>
  w[out1] |= ((uint32_t)(i - out1) & 0x7ffff) << 5;   // out:
  for (unsigned k = 0; k < 4; k++)
    w[i++] = 0xad400000u | ((6u + 2 * k) << 15) | ((2 * k + 1) << 10) | (31u << 5) | (2 * k);
  w[i++] = 0xf9400000u | (10u << 10) | (31u << 5) | 8;   // ldr x8, [sp, #80]
  for (unsigned k = 0; k < 4; k++)
    w[i++] = 0xa9400000u | ((2u + 2 * k) << 15) | ((2 * k + 1) << 10) | (31u << 5) | (2 * k);
  w[i++] = 0xa8c00000u | (28u << 15) | (30u << 10) | (31u << 5) | 29;   // ldp x29, x30, [sp], #224
  d = ((int64_t)target - (int64_t)(at + 4 * i)) / 4;
  if (d < -(1 << 25) || d >= (1 << 25))
    return 0;
  w[i++] = 0x14000000u | ((uint32_t)d & 0x3ffffffu);   // b the call's target (x30 is the caller's)
  w[lit] |= ((uint32_t)(i - lit) & 0x7ffff) << 5;
  float mx = FOV_MAX_RAD;
  memcpy(&w[i++], &mx, 4);
  memcpy(out, w, sizeof w);
  return 1;
}
// The word a row writes, for an image at address `base`, the factor page at `page` (4 KiB aligned at least) and the stubs at `code` (row i's at
// code + 4 * FOV_STUB_WORDS * i; 0 without stub rows): 0 when an ADRP or a BL cannot reach its target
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
  if (r->kind == 'T' || r->kind == 'A') {   // fold13i: a function a stub calls: nothing written
    *out = r->expected;
    return 1;
  }
  if (r->kind == 'c' || r->kind == 'H' || r->kind == 'm' || r->kind == 'V' || fov_kind_shift(r->kind)) {
    if (!code)
      return 0;
    int64_t d = ((int64_t)(code + 4 * FOV_STUB_WORDS * i) - (int64_t)(base + r->off)) / 4;
    if (d < -(1 << 25) || d >= (1 << 25))
      return 0;
    *out = (r->kind == 'c' || r->kind == 'H' ? 0x94000000u : r->kind == 'V' ? (r->expected & 0xfc000000u) : 0x14000000u) | ((uint32_t)d & 0x3ffffffu);   // fovy_keep: a BL stays a BL, a B a B   // clamp_fmul, hor_plus: BL (the stub returns); shift_*, cam_matrix: B (the stub branches back or returns)
    if (r->kind == 'm') {
      uint32_t tmp[FOV_STUB_WORDS];
      if (!fov_cam_stub(tmp, code + 4 * FOV_STUB_WORDS * i, r, base + r->off, page))
        return 0;
    }
    if (fov_kind_shift(r->kind)) {
      uint32_t tmp[FOV_STUB_WORDS];
      if (!fov_shift_stub(tmp, code + 4 * FOV_STUB_WORDS * i, r->expected, r->word, base + r->off, page, r->kind == 'O'))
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
    uint32_t tmp[FOV_STUB_WORDS];   // fold13i: hor_plus's calls to the game's tanf / atanf reach
    if (r->kind == 'H' && !fov_hor_stub(tmp, code + 4 * FOV_STUB_WORDS * i, page, fov_fn(plan, 'T', base), fov_fn(plan, 'A', base)))
      return -3;
    if (r->kind == 'V' && !fov_keep_stub(tmp, code + 4 * FOV_STUB_WORDS * i, r, base + r->off, page, fov_fn(plan, 'T', base), fov_fn(plan, 'A', base)))
      return -3;
  }
  for (unsigned i = 0; i < plan->n; i++) {
    if (plan->row[i].kind != 'T' && plan->row[i].kind != 'A')   // fold20: an fn_tanf / fn_atanf row only names a function: a word row at the same address (Xenoblade's atanf over a dead function) is kept, whatever the order
      memcpy(image + plan->row[i].off, &words[i], 4);
    if (plan->row[i].kind == 'c' && stubs)
      fov_stub(stubs + FOV_STUB_WORDS * i, plan->row[i].word);
    if (plan->row[i].kind == 'H' && stubs)
      fov_hor_stub(stubs + FOV_STUB_WORDS * i, code + 4 * FOV_STUB_WORDS * i, page, fov_fn(plan, 'T', base), fov_fn(plan, 'A', base));
    if (plan->row[i].kind == 'V' && stubs)
      fov_keep_stub(stubs + FOV_STUB_WORDS * i, code + 4 * FOV_STUB_WORDS * i, &plan->row[i], base + plan->row[i].off, page, fov_fn(plan, 'T', base), fov_fn(plan, 'A', base));
    if (fov_kind_shift(plan->row[i].kind) && stubs)
      fov_shift_stub(stubs + FOV_STUB_WORDS * i, code + 4 * FOV_STUB_WORDS * i, plan->row[i].expected, plan->row[i].word, base + plan->row[i].off, page, plan->row[i].kind == 'O');
    if (plan->row[i].kind == 'm' && stubs)
      fov_cam_stub(stubs + FOV_STUB_WORDS * i, code + 4 * FOV_STUB_WORDS * i, &plan->row[i], base + plan->row[i].off, page);
  }
  return (int)plan->n;
}
#endif
