// PEANUTS: DM_VK_FG_PHASE: the room the frame limiter's phase keeps (vka_fgphase.h), chosen at run time. Simulated only (the model of
// engine/host/tests/t_android_fgphase_auto.c), not measured on a phone.
//
// What is steered is the cushion of a burst: the least, over its images, of grid point minus (queue time + compositor's deadline). The chain starts over
// late when the cushion would fall under the grid's margin M (vka_present.c fg_margin, or DM_VK_FG_LEAD_AUTO's), so PHASE aims the cushion at M + A: A is the room
// left for an image that comes later than the last few. Each reading's excess x = (least of the last VKFGP_WIN readings) - (this reading, or for a late burst
// the cushion it would have had on the old chain): a burst starts over late exactly when x > A. A histogram of x over the last VKFGA_W readings gives,
// for each A, the share of bursts that would start over late. A is the one that minimises  slope * A + weight * (late bursts a minute).
// The weight is a choice, not a measure: how many ms of latency one late start a minute is worth. It is one refresh of the panel (8.3 ms at 120 Hz, 16.7 at 60),
// the time a late start shows one image longer, so the trade is in the panel's own units at any rate; it is not taken from any phone. An unsteady game (wide x)
// gets a larger A; hitches too large for any A (seconds-long GPU episodes) raise every A's rate alike and so do not move it. While the margin is fixed, a GPU whose
// images are dropped (VK_GOOGLE_display_timing, vka_leadauto.h) adds VKFGA_G_UP_NS to A, once a reading however many images the burst lost (one hitch that drops
// eight images is one step, not eight), so the cushion grows back towards what the ratchet kept; it falls VKFGA_G_DOWN_NS every VKFGA_G_CALM readings without one
// (a step in 40 s at 30 fps, the bound of 8 ms in about 5 min of steady drops gone); with the
// margin learnt from the same reports (DM_VK_FG_LEAD_AUTO) it is the margin that grows, and the drop is not counted here again. A at its bound is "off": PHASE then
// keeps more than the ratchet would. A rises at once and falls VKFGA_DOWN_NS at most an update. vkfgphase_sample's growth after late frames (VKFGP_BUMP_NS, up to
// VKFGP_BUMP_MAX_NS) still comes on top: the histogram sees a run of late starts only once it fills the window, the growth at once (in the model, x4 jitter: 68 late
// starts in 20 min without it, 43 with it, for 2.5 ms more latency; x1 10 and 8, the same latency). Free of Android and Vulkan for a Linux test
#ifndef VKA_FGPHASE_AUTO_H
#define VKA_FGPHASE_AUTO_H
#include <stdint.h>

enum {
    VKFGA_BIN_NS = 250000,        // histogram step
    VKFGA_NB = 200,               // bins: 0 .. 49.75 ms (the last takes everything above; the bound is 36/25 of a refresh: 48 ms at 30 Hz)
    VKFGA_W = 7200,               // readings in the window (4 min at 30 fps, 1 min at 120)
    VKFGA_MIN = 600,              // readings before the first choice (20 s at 30 fps); until then A = VKFGA_A0_NS
    VKFGA_EVERY = 30,             // a choice every this many readings
    VKFGA_DOWN_NS = 250000,       // the most A falls at one choice
    VKFGA_G_UP_NS = 1000000,      // added at a dropped or late-shown image of the grid's stream, once a reading at most
    VKFGA_G_MAX_NS = 8000000,
    VKFGA_G_CALM = 300,           // readings without one after which the drop term falls by VKFGA_G_DOWN_NS (10 s at 30 fps)
    VKFGA_G_DOWN_NS = 250000,
};
#define VKFGA_LO_NS 500000ull     // A is never under it
#define VKFGA_HI_NS 12000000ull   // nor over it (the drop term comes on top): with no refresh known (vkfgauto_units)
#define VKFGA_A0_NS 6000000ull    // before VKFGA_MIN readings, the same
#define VKFGA_SLOPE 1.0           // ms of latency per ms of A: by definition, each ms of room is a ms every image waits before its grid point

typedef struct {
    uint8_t ring[VKFGA_W]; uint32_t at, n;   // the window's bins, its write index, readings held (<= VKFGA_W)
    uint32_t above[VKFGA_NB];                // above[i]: readings in the window whose bin is i or more (x >= i * 0.25 ms): those a room of i * 0.25 ms would not hold
    uint32_t seen;                           // readings in all (for VKFGA_EVERY)
    uint64_t a;                              // the room chosen (ns)
    uint64_t g; uint32_t gcalm, gup;         // the drop term (ns), readings since the last drop, a drop counted since the last reading
    uint32_t drops, choices;                 // totals, for the log
    uint64_t hi, a0, gmax;                   // the bounds in force (vkfgauto_units): a share of the refresh, or VKFGA_HI_NS, VKFGA_A0_NS, VKFGA_G_MAX_NS with none
} vkfgauto;

static inline void vkfgauto_init(vkfgauto *s) { *s = (vkfgauto){0}; s->hi = VKFGA_HI_NS; s->a0 = s->a = VKFGA_A0_NS; s->gmax = VKFGA_G_MAX_NS; }
// The bounds a share of the panel's refresh r (r = 0: a 120 Hz refresh's milliseconds): the room 36/25 of a refresh at most (12 ms at 120 Hz, 24 at 60, 10 at
// 144), 18/25 before the first choice (6 ms), the drop term 24/25 (8 ms). A start still at its first figure moves with it
static inline void vkfgauto_units(vkfgauto *s, uint64_t r) {
    uint64_t hi = r ? (r * 36 + 12) / 25 : VKFGA_HI_NS, a0 = r ? (r * 18 + 12) / 25 : VKFGA_A0_NS, gm = r ? (r * 24 + 12) / 25 : VKFGA_G_MAX_NS;   // (rounded: 12, 6 and 8 ms at 8,333,333 ns)
    if (hi > (uint64_t)(VKFGA_NB - 2) * VKFGA_BIN_NS) hi = (uint64_t)(VKFGA_NB - 2) * VKFGA_BIN_NS;
    if (hi < VKFGA_LO_NS) hi = VKFGA_LO_NS;
    if (!s->choices && s->a == s->a0) s->a = a0;
    if (s->a > hi) s->a = hi;
    if (s->g > gm) s->g = gm;
    s->hi = hi; s->a0 = a0; s->gmax = gm;
}
static inline uint32_t vkfgauto_bin(int64_t x_ns) { return x_ns <= 0 ? 0u : x_ns / VKFGA_BIN_NS >= VKFGA_NB - 1 ? (uint32_t)(VKFGA_NB - 1) : (uint32_t)(x_ns / VKFGA_BIN_NS); }

// One reading's excess (ns, any sign). per_min: readings a minute (60 s / the game's frame period). cost_ms: the weight of a late start a minute (one refresh)
static inline void vkfgauto_excess(vkfgauto *s, int64_t x_ns, double per_min, double cost_ms) {
    uint32_t b = vkfgauto_bin(x_ns);
    if (s->n == VKFGA_W) { uint32_t o = s->ring[s->at]; for (uint32_t i = 0; i <= o; i++) s->above[i]--; } else s->n++;
    s->ring[s->at] = (uint8_t)b; s->at = (s->at + 1) % VKFGA_W;
    for (uint32_t i = 0; i <= b; i++) s->above[i]++;
    s->seen++; s->gup = 0;
    if (++s->gcalm >= VKFGA_G_CALM && s->g) { s->gcalm = 0; s->g = s->g > VKFGA_G_DOWN_NS ? s->g - VKFGA_G_DOWN_NS : 0; }
    if (s->n < VKFGA_MIN || s->seen % VKFGA_EVERY) return;
    double best = 0; uint32_t bi = 0;
    for (uint32_t i = (uint32_t)(VKFGA_LO_NS / VKFGA_BIN_NS); i <= (uint32_t)(s->hi / VKFGA_BIN_NS) && i < VKFGA_NB; i++) {
        double j = VKFGA_SLOPE * (i * (VKFGA_BIN_NS / 1e6)) + cost_ms * ((double)s->above[i] / s->n) * per_min;
        if (i == (uint32_t)(VKFGA_LO_NS / VKFGA_BIN_NS) || j < best - 1e-9) { best = j; bi = i; }
    }
    uint64_t t = (uint64_t)bi * VKFGA_BIN_NS;
    s->a = t > s->a ? t : (s->a - t > VKFGA_DOWN_NS ? s->a - VKFGA_DOWN_NS : t);
    s->choices++;
}
// A grid-timed image of frame generation was dropped or shown a refresh late (vklead_judge's events), while the margin is fixed
static inline void vkfgauto_drop(vkfgauto *s) {
    s->drops++; s->gcalm = 0;
    if (s->gup) return;   // a burst that lost several images is one step: a lone hitch does not keep the cushion up for half an hour
    s->gup = 1; s->g = s->g + VKFGA_G_UP_NS > s->gmax ? s->gmax : s->g + VKFGA_G_UP_NS;
}
// The room to keep beyond the margin (ns): PHASE aims a burst's cushion at margin + this
static inline uint64_t vkfgauto_room(const vkfgauto *s) { return s->a + s->g; }
static inline int vkfgauto_off(const vkfgauto *s) { return s->a >= s->hi; }
#endif
