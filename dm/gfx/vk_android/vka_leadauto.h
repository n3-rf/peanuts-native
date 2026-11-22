// PEANUTS: DM_VK_FG_LEAD_AUTO / DM_VK_PRESENT_LEAD_AUTO: the margin a grid time keeps beyond the compositor's queue deadline, set from what the display reports
// instead of a figure taken on one phone. The grids of vka_present.c (frame generation's, DM_VK_FG_GRID, and the game's own frames', DM_VK_PRESENT_GRID) give an
// image the next point of the panel's grid at least the deadline (Display.getPresentationDeadlineNanos) plus a margin from now: the time the image still needs on
// the GPU after it is queued. Frame generation's was DM_VK_FG_LEAD_US=3000, a Galaxy S26 Ultra's figure (a generated image done 3.1 ms after its submission); a
// slower GPU needs more, and on that phone 1000 already left 17 images a minute dropped (6 at 3000) and 0 some 60, with no lower latency (2026-11-22, 30 fps x4).
//
// VK_GOOGLE_display_timing reports, a few images later, when each image was shown and when it was asked for. An image shown a refresh or more after its desired
// time (the compositor did not have it ready for that refresh), or dropped (reported with no time, or with the time of the one after it), raises the margin at once
// by VKLA_UP_NS; images queued before that raise was in force are not counted again (their margin was the old one: the reports come 2-3 images late). After
// VKLA_WIN images in a row shown on time the margin falls by VKLA_DOWN_NS; each raise doubles the number of such windows the next fall waits for (up to
// VKLA_BACKOFF_MAX), and VKLA_CALM images without a raise bring it back to one, so a margin that keeps finding the same edge probes it rarely. Bounded
// VKLA_LO_NS-VKLA_HI_NS. No figure here is a phone's: the step sizes and windows are small against a refresh, and the bounds are a refresh's worth.
// Judged only in a steady stream (vklead_steady), and a raise only for an image a refresh late or dropped: two refreshes or more is no margin's doing.
// The grid's chain only moves later (vka_panel.h vkgrid_next_deadline): the margin counts when an image would take the first point it can have (a chain that starts
// or jumps), and a lower one makes the chain jump less often. It also falls while the chain has room to spare, so it is tried again at the next jump: the backoff
// keeps that to a try every 16-30 s once it has found the edge. Frame generation's margin never falls under its measured GPU time (vklead_floor, DM_VK_FG_LEAD_FLOOR):
// on a Galaxy S26 Ultra (2026-11-23, opti11, 30 fps x4) the margin without it fell to 0 within 50 s of steady play, where nothing tried it, and a margin of 0 had
// dropped ~60 images a minute at the chain's jumps. The fall is a quarter of a millisecond, so after a raise the margin is back near the floor in 30-60 s
// The parts here are free of Android and Vulkan so a unit test on Linux can check them (dm/host/tests/t_android_leadauto.c)
#ifndef VKA_LEADAUTO_H
#define VKA_LEADAUTO_H
#include <stdint.h>

enum {
    VKLA_UP_NS = 1000000,         // the raise at a late or dropped image
    VKLA_DOWN_NS = 250000,        // the fall after a window of images on time
    VKLA_WIN = 240,               // images on time in a row a fall waits for (2 s at 120 images a second)
    VKLA_BACKOFF_MAX = 8,         // the most windows a fall waits for after raises (16 s at 120 images a second)
    VKLA_CALM = 3600,             // images on time after which the wait is one window again (30 s at 120 images a second)
    VKLA_HOLD_MAX = 4,            // a stream is judged only at a hold of 4 refreshes or less (30 images a second at 120 Hz) ...
    VKLA_SETTLE = 120,            // ... after this many images in a row each queued within two holds and two refreshes of the last
};
#define VKLA_LO_NS 0ull
#define VKLA_HI_NS 8000000ull     // (a refresh at 120 Hz: a margin above it only moves the grid a refresh later)

typedef struct {
    uint64_t lead;                // the margin the reports set (ns); the one in force is vklead_margin: never under the floor
    uint32_t queued, bump_id;     // the last present ID queued under this margin; the last one queued when it was raised
    int bumped;                   // bump_id is set
    uint32_t ok, wait, calm;      // images on time since the last change; windows the next fall waits for; images on time since the last raise
    // the pending report (a dropped image is only known by the next report's time)
    int pend; uint32_t p_id; uint64_t p_desired, p_actual;
    // totals, for the log: far, shown two refreshes or more late (no margin's doing: not a raise); unsteady, images queued outside a steady stream (not judged)
    uint32_t ups, downs, late, dropped, shown, far, unsteady;
    uint64_t floor;                  // the margin in force is never under it (vklead_floor: frame generation's measured GPU time)
    uint64_t last_q; uint32_t run;   // vklead_steady
} vklead;

static inline void vklead_init(vklead *l, uint64_t start) {
    *l = (vklead){0}; l->lead = start > VKLA_HI_NS ? VKLA_HI_NS : start; l->wait = 1;
}
// The floor: the time the stream's images are known to need on the GPU once queued (0: not known). It follows that time both ways at once (a loading screen's slow
// submissions lift it only while they last); the reports' margin is kept apart, so a raise is from the margin in force and the fall goes on under the floor unseen
// (Rounded up to a quarter of a millisecond: DM_VK_FG_PHASE starts over at each change of the lead)
static inline void vklead_floor(vklead *l, uint64_t ns) { ns = (ns + VKLA_DOWN_NS - 1) / VKLA_DOWN_NS * VKLA_DOWN_NS; l->floor = ns > VKLA_HI_NS ? VKLA_HI_NS : ns; }
static inline uint64_t vklead_margin(const vklead *l) { return l->lead > l->floor ? l->lead : l->floor; }
// The caller queued an image with this present ID under the margin in force
static inline void vklead_queued(vklead *l, uint32_t id) { l->queued = id; }
// Whether an image the grid timed at this hold, queued now, is to teach the margin: only in a steady stream, VKLA_SETTLE images in a row at a hold of VKLA_HOLD_MAX
// refreshes or less, each queued within two holds and two refreshes of the last. A game loading (frames seconds apart, frame generation's hold as long), a pause, a
// panel the system lets idle at a low rate: none of it is the GPU's time, and on a Galaxy S26 Ultra (2026-11-23, opti11) the loading screen alone took frame
// generation's margin to the bound, every one of its 858 images shown late and none dropped
static inline int vklead_steady(vklead *l, uint64_t now, uint32_t hold, uint64_t r) {
    int ok = hold && hold <= VKLA_HOLD_MAX && r && l->last_q && now > l->last_q && now - l->last_q <= (uint64_t)(2 * hold + 2) * r;
    l->last_q = now; l->run = ok ? l->run + 1 : 0;
    if (l->run < VKLA_SETTLE) { l->unsteady++; return 0; }
    return 1;
}

static inline void vklead_event(vklead *l, uint32_t id) {
    l->ok = 0; l->calm = 0;
    if (l->bumped && (int32_t)(id - l->bump_id) <= 0) return;   // queued before the last raise was in force
    uint64_t m = vklead_margin(l);
    l->lead = m + VKLA_UP_NS > VKLA_HI_NS ? VKLA_HI_NS : m + VKLA_UP_NS;
    l->bump_id = l->queued; l->bumped = 1; l->ups++;
    l->wait = l->wait * 2 > VKLA_BACKOFF_MAX ? VKLA_BACKOFF_MAX : l->wait * 2;
}
static inline void vklead_judge(vklead *l, uint32_t id, uint64_t desired, uint64_t actual, int dropped, uint64_t r) {
    if (dropped) { l->dropped++; vklead_event(l, id); return; }
    l->shown++;
    // (desired is the grid point less half a refresh: on time, shown half a refresh after it; one refresh late, a refresh and a half after it). Two or more refreshes
    // late is no GPU's few milliseconds: a panel the system slowed down, a stall. It ends the run on time and raises nothing
    if (desired && r && actual > desired + 2 * r) { l->far++; l->ok = 0; l->calm = 0; return; }
    if (desired && r && actual > desired + r) { l->late++; vklead_event(l, id); return; }
    if (++l->calm >= VKLA_CALM) { l->calm = 0; l->wait = 1; }
    if (++l->ok >= VKLA_WIN * l->wait) {
        l->ok = 0;
        if (l->lead > VKLA_LO_NS) { if (l->lead > l->floor) l->downs++; l->lead = l->lead > VKLA_LO_NS + VKLA_DOWN_NS ? l->lead - VKLA_DOWN_NS : VKLA_LO_NS; }
    }
}
// One report of VK_GOOGLE_display_timing, in the order they come (the order the images were queued). An image is judged when the next report comes: a dropped one
// is reported with the time of the one shown in its place. own: whether this ID is this margin's (the caller's stream); a report of another stream still settles the
// pending one. Returns nothing: the margin is read with vklead_margin
static inline void vklead_report(vklead *l, int own, uint32_t id, uint64_t desired, uint64_t actual, uint64_t r) {
    if (l->pend) { l->pend = 0; vklead_judge(l, l->p_id, l->p_desired, l->p_actual, !l->p_actual || (actual && actual == l->p_actual), r); }
    if (!own) return;
    l->pend = 1; l->p_id = id; l->p_desired = desired; l->p_actual = actual;
}
#endif
