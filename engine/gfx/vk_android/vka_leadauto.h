// PEANUTS: DM_VK_FG_LEAD_AUTO: the margin frame generation's grid (DM_VK_FG_GRID) keeps beyond the compositor's queue deadline, set from what the display reports.
// The grid gives an image the next point of the panel's grid at least the deadline (Display.getPresentationDeadlineNanos) plus a margin from now: the time the image
// still needs on the GPU. The fixed margin is the measured GPU time of a generation (vka_framegen.c vka_fg_gpu_ns, its p90); it does not see the compositor itself.
//
// VK_GOOGLE_display_timing reports, a few images later, when each image was shown and when it was asked for. An image shown a refresh or more after its desired
// time (the compositor did not have it ready for that refresh), or dropped (reported with no time, with the time of the one after it, or missing from the reports:
// Android keeps no entry for an image that was not shown by the time a later one was), raises the margin by VKLA_UP_NS; images queued before that raise was
// in force are not counted again (their margin was the old one: Android reports an image five presents or more after it). After VKLA_WIN images in a row shown on
// time the margin falls by
// VKLA_DOWN_NS; each raise doubles the number of such windows the next fall waits for (up to VKLA_BACKOFF_MAX), and VKLA_CALM images without a raise bring it back
// to one, so a margin that keeps finding the same edge probes it rarely. The learnt part is bounded by 0 and 24/25 of a refresh (vklead_hi); the floor is not (up to
// VKLA_FLOOR_MAX_NS, as DM_VK_FG_GRID's own margin), so a slow GPU or a fast panel never gets less than the measured margin. Judged only in a steady stream
// (vklead_steady), and a raise only for an image a refresh late or dropped: two refreshes or more is no margin's doing.
// The grid's chain only moves later (vka_panel.h vkgrid_next_deadline): the margin counts when an image takes the first point it can have (a chain that starts or
// jumps), and a lower one makes the chain jump less often. It also falls while the chain has room to spare, so it is tried again at the next jump: the backoff keeps
// that to a try every 16-30 s once it has found the edge. The margin in force never goes under the measured GPU time (vklead_floor): without it, on a phone at
// 30 fps x4 the margin fell to 0 within 50 s of steady play, where nothing tried it, and a margin of 0 had dropped ~60 images a minute at the chain's jumps.
// Not handled: a late image the margin does not cause (a late composition, a hitch on the GPU that does not move the queue times, a notification) raises it all the
// same; when one comes back more often than about once a minute, the margin climbs to its bound and stays there, each image then waiting up to the bound less the
// floor longer than it must. The raise comes at once and the fall slowly, so that a margin that is too short is fixed fast; the reports alone cannot tell the two apart.
// The parts here are free of Android and Vulkan so a unit test on Linux can check them (engine/host/tests/t_android_leadauto.c)
#ifndef VKA_LEADAUTO_H
#define VKA_LEADAUTO_H
#include <stdint.h>

enum {
    VKLA_UP_NS = 1000000,         // the raise at a late or dropped image
    VKLA_DOWN_NS = 250000,        // the fall after a window of images on time
    VKLA_WIN = 240,               // images on time in a row a fall waits for (2 s at 120 images a second)
    VKLA_BACKOFF_MAX = 8,         // the most windows a fall waits for after raises (16 s at 120 images a second)
    VKLA_CALM = 3600,             // images on time after which the wait is one window again (30 s at 120 images a second)
    VKLA_SETTLE = 120,            // a stream is judged after this many images in a row each queued at its own cadence (vklead_steady)
    VKLA_GAP_MAX_NS = 125000000,  // ... and its images no further apart than this on average (8 a second): the game's own frames or the presented ones alike
};
#define VKLA_LO_NS 0ull
#define VKLA_HI_NS 8000000ull     // the learnt part's bound with no refresh known (24/25 of a refresh at 120 Hz)
#define VKLA_FLOOR_MAX_NS 20000000ull   // the floor's bound: DM_VK_FG_GRID's measured margin is bounded the same way

typedef struct {
    uint64_t lead;                // the margin the reports set (ns); the one in force is vklead_margin: never under the floor
    uint32_t queued, bump_id;     // the last present ID queued under this margin; the last one queued when it was raised
    int bumped;                   // bump_id is set
    uint32_t ok, wait, calm;      // images on time since the last change; windows the next fall waits for; images on time since the last raise
    // the pending report (a dropped image is only known by the next report's time)
    int pend; uint32_t p_id; uint64_t p_desired, p_actual;
    // totals, for the log: far, shown two refreshes or more late (no margin's doing: not a raise); unsteady, images queued outside a steady stream (not judged)
    uint32_t ups, downs, late, dropped, shown, far, unsteady;
    uint32_t phase;                  // shown half a refresh off (vklead_judge): the panel's phase moved, not judged
    uint32_t missing;                // missing from the reports (vklead_missing): dropped
    uint64_t floor;                  // the margin in force is never under it (vklead_floor: frame generation's measured GPU time)
    uint64_t last_q, gap; uint32_t run;   // vklead_steady: the last image's queue time, the stream's mean gap (ns)
    uint64_t hi;                     // the bound (vklead_set_refresh): 24/25 of the panel's refresh; 0 = VKLA_HI_NS
} vklead;
// The learnt part's bound: 8.0 ms at 120 Hz, 13.3 at 60, 6.7 at 144 (the same share of a refresh at any rate)
static inline uint64_t vklead_hi(const vklead *l) { return l->hi ? l->hi : VKLA_HI_NS; }
static inline void vklead_set_refresh(vklead *l, uint64_t r) { l->hi = r >= 2000000 && r <= 50000000 ? (r * 24 + 12) / 25 : 0; }

static inline void vklead_init(vklead *l, uint64_t start) {
    *l = (vklead){0}; l->lead = start > VKLA_HI_NS ? VKLA_HI_NS : start; l->wait = 1;
}
// The floor: the time the stream's images are known to need on the GPU once queued (0: not known). It follows that time both ways at once (a loading screen's slow
// submissions lift it only while they last); the reports' margin is kept apart, so a raise is from the margin in force and the fall goes on under the floor unseen
// (Rounded up to a quarter of a millisecond, as DM_VK_FG_GRID's margin)
static inline void vklead_floor(vklead *l, uint64_t ns) { ns = (ns + VKLA_DOWN_NS - 1) / VKLA_DOWN_NS * VKLA_DOWN_NS; l->floor = ns > VKLA_FLOOR_MAX_NS ? VKLA_FLOOR_MAX_NS : ns; }
// The margin in force: the learnt part within its bound (a bound lowered, a faster panel, holds at once), never under the floor
static inline uint64_t vklead_margin(const vklead *l) { uint64_t m = l->lead > vklead_hi(l) ? vklead_hi(l) : l->lead; return m > l->floor ? m : l->floor; }
// The caller queued an image with this present ID under the margin in force
static inline void vklead_queued(vklead *l, uint32_t id) { l->queued = id; }
// Whether an image queued now (timed: the grid gave it a time) is to teach the margin: only in a steady stream, VKLA_SETTLE timed images in a row each queued within
// three times the stream's mean gap plus two refreshes of the last, that mean no more than VKLA_GAP_MAX_NS. All in time, not in refreshes, and relative to the stream's
// own cadence, whatever it is: 30 fps x4 (gaps of one refresh at 120 Hz), 20 fps x3 (one and two holds of two refreshes: the game frame shown between), 60 fps alone,
// a game wandering between 45 and 80 fps under a limit of 120. A game loading (frames seconds apart), a pause, a hitch of more than three gaps: none of it is the
// GPU's time, and on a phone the loading screen alone took the margin to the bound, every one of its 858 images shown late and none dropped. The mean takes a gap of at most four times itself, so one hitch leaves it
static inline int vklead_steady(vklead *l, uint64_t now, int timed, uint64_t r) {
    uint64_t g = l->last_q && now > l->last_q ? now - l->last_q : 0;
    int ok = timed && r && g && l->gap && l->gap <= VKLA_GAP_MAX_NS && g <= 3 * l->gap + 2 * r;
    if (g) l->gap = !l->gap ? g : l->gap + ((int64_t)(g < 4 * l->gap ? g : 4 * l->gap) - (int64_t)l->gap) / 8;
    l->last_q = now; l->run = ok ? l->run + 1 : 0;
    if (l->run < VKLA_SETTLE) { l->unsteady++; return 0; }
    return 1;
}

static inline void vklead_event(vklead *l, uint32_t id) {
    l->ok = 0; l->calm = 0;
    if (l->bumped && (int32_t)(id - l->bump_id) <= 0) return;   // queued before the last raise was in force
    uint64_t m = vklead_margin(l);
    l->lead = m + VKLA_UP_NS > vklead_hi(l) ? (m > vklead_hi(l) ? m : vklead_hi(l)) : m + VKLA_UP_NS;
    l->bump_id = l->queued; l->bumped = 1; l->ups++;
    l->wait = l->wait * 2 > VKLA_BACKOFF_MAX ? VKLA_BACKOFF_MAX : l->wait * 2;
}
static inline void vklead_judge(vklead *l, uint32_t id, uint64_t desired, uint64_t actual, int dropped, uint64_t r) {
    if (dropped) { l->dropped++; vklead_event(l, id); return; }
    l->shown++;
    // (desired is the grid point less half a refresh: on time, shown half a refresh after it; one refresh late, a refresh and a half after it). Two or more refreshes
    // late is no GPU's few milliseconds: a panel the system slowed down, a stall. It ends the run on time and raises nothing
    // Each threshold is a quarter of a refresh beyond its whole refresh. A panel whose vsync is twice its frame rate (vsync 240 under 120 Hz) can move its phase by
    // half a refresh: the images after it are shown a refresh after their desired time (not 0.5 or 1.5), exactly on a whole-refresh threshold, and a few ns of noise
    // made about half of them "a refresh late" (40 traces of 30 fps x4 with the grid: 816 of 1,597). Those are counted apart (phase) and raise nothing; they count as
    // on time for the fall, so a panel that stays half a refresh off does not hold the margin up
    uint64_t q = r / 4;
    if (desired && r && actual > desired + 2 * r + q) { l->far++; l->ok = 0; l->calm = 0; return; }
    if (desired && r && actual > desired + r + q) { l->late++; vklead_event(l, id); return; }
    if (desired && r && q && actual > desired + r - q) l->phase++;
    if (++l->calm >= VKLA_CALM) { l->calm = 0; l->wait = 1; }
    if (++l->ok >= VKLA_WIN * l->wait) {
        l->ok = 0;
        if (l->lead > VKLA_LO_NS) { if (l->lead > l->floor) l->downs++; l->lead = l->lead > VKLA_LO_NS + VKLA_DOWN_NS ? l->lead - VKLA_DOWN_NS : VKLA_LO_NS; }
    }
}
// n images of this stream, queued before id, are missing from the reports (the caller saw their IDs skipped): dropped, one raise for all of them
static inline void vklead_missing(vklead *l, uint32_t n, uint32_t id) {
    if (!n) return;
    l->missing += n; l->dropped += n; vklead_event(l, id - 1);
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
