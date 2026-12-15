// PEANUTS: the panel's refresh grid as the display reports it (VK_GOOGLE_display_timing, vka_present.c timing_poll), for two uses:
//   - the host's pacing clocks tick in whole refreshes of the panel instead of a free-running 60.000 Hz (DM_VK_PACE_PANEL: the acquire pacer in hle_nvn.c, the frame
//     limiter in hle_fpslock.c, the vi vsync event in hle_sdk16.c). An AYN Thor's panel refreshes every 16.71-16.72 ms (59.83 Hz): a game on the 60.000 Hz clock ran
//     0.28 % faster than the panel, filled the present queue and waited about 24 ms in an acquire every few seconds
//   - each game frame gets a desired present time on that grid, a whole number of refreshes after the one before (DM_VK_PRESENT_GRID). Before, a frame had a time only
//     when its period was over 1.5 refreshes, and that time was the last one plus 33.333 ms, which drifts across a 33.43 ms pair of refreshes every few hundred frames
// The parts here are free of Android and Vulkan so a unit test on Linux can check them (dm/host/tests/t_android_panel.c)
#ifndef VKA_PANEL_H
#define VKA_PANEL_H
#include <stdint.h>

enum {
    VKPN_MIN_NS = 5000000, VKPN_MAX_NS = 25000000,   // a refresh period outside 5-25 ms (200-40 Hz) is not believed
    VKPN_FIRST = 32,    // refreshes of unbroken readings before the first estimate is given out
    VKPN_BLOCK = 256,   // refreshes a block spans: the estimate is the block's whole span over its refreshes, so one reading's jitter is divided by the block's length
    VKPN_BAD = 8,       // readings in a row off the grid: the panel changed, the estimate is dropped
    VKPN_GAP = 8,       // more refreshes than this between two readings is a pause, not an interval to measure
};
typedef struct {
    uint64_t seed;      // the driver's refresh period (vkGetRefreshCycleDurationGOOGLE): tells how many refreshes an interval is until there is an estimate
    uint64_t period;    // the estimate (ns; 0 = none: the callers fall back)
    uint64_t last;      // the newest present time on the grid (the grid's phase)
    uint64_t t0;        // the block's first present time
    uint32_t n, blocks; // refreshes since t0; whole blocks measured since the last reset
    uint32_t bad;       // readings in a row off the grid
    uint32_t resets;    // times the estimate was dropped (read by the test; no log line has it)
    // PEANUTS: DM_VK_FG_REPHASE (set by vka_present.c timing_poll, 0 = as before): the last reading off the grid, the times the grid's phase alone was moved, and
    // when it last was
    uint32_t rephase, rephased; uint64_t badlast, movedat;
} vkpanel;

static inline uint64_t vkpn_absdiff(uint64_t a, uint64_t b) { return a > b ? a - b : b - a; }
static inline void vkpanel_reset(vkpanel *p, uint64_t t) { p->period = 0; p->last = p->t0 = t; p->n = p->blocks = p->bad = 0; }
// PEANUTS: two readings of the driver's refresh period (vkGetRefreshCycleDurationGOOGLE) that belong to the same panel mode: within 3 % of the earlier one. On an AYN
// Thor at 120 Hz the driver's figure alternates between the mode's nominal 8.333 ms (120.00 Hz) and the panel's measured refresh, 1.35 % off on one unit (118.40 Hz) and
// 1.66-1.76 % on another (117.92-118.02 Hz); other panels measured here run 1.0-1.5 % from a nominal 120 Hz (118.52, 118.76, 121.80 Hz). The nearest distinct modes are
// 4 % or more apart (48 / 50 Hz; 60, 90, 120, 144 Hz). With the old 1 % each alternation was a mode change: a "display refresh" line, frame generation's chain of desired
// present times started again from now (vka_present.c refresh_poll) and the measured grid dropped for at least 32 refreshes (vkpanel_seed), every few seconds
static inline int vkpanel_same_mode(uint64_t was_ns, uint64_t now_ns) { return was_ns && vkpn_absdiff(was_ns, now_ns) * 100 < was_ns * 3; }
// PEANUTS: the driver's refresh against the display's own (Display.getRefreshRate): vkGetRefreshCycleDurationGOOGLE gives the display's vsync (SurfaceFlinger's
// schedule period), which some panels run at a multiple of the rate they show (a vsync of 240 Hz under a 120 Hz mode: 4.17 ms, under VKPN_MIN_NS, so "not known").
// Only then, a driver figure under VKPN_MIN_NS, is it folded: when the display's period is 2 to 16 times the driver's, within 1 %, the panel's grid is the display's
// period, or for a display rate too low for the grid (a 30 Hz vote: 33.3 ms, over VKPN_MAX_NS) the smallest whole part of it that is VKPN_MIN_NS or more (8.33 ms
// under a 240 Hz vsync). A driver figure of VKPN_MIN_NS or more is kept as it is, whatever the display says (a 120 Hz vsync under a 30 Hz vote keeps 8.33 ms,
// the grid it measured before); so is one with no display rate known or none that is a whole multiple of it (144 shown under 240)
static inline uint64_t vkpanel_fold(uint64_t driver_ns, uint64_t display_ns) {
    if (!driver_ns || driver_ns >= VKPN_MIN_NS || !display_ns || display_ns < driver_ns * 2 - driver_ns / 100) return driver_ns;
    uint64_t k = (display_ns + driver_ns / 2) / driver_ns;
    if (k < 2 || k > 16 || vkpn_absdiff(display_ns, k * driver_ns) * 100 >= display_ns) return driver_ns;
    if (display_ns <= VKPN_MAX_NS) return display_ns >= VKPN_MIN_NS ? display_ns : driver_ns;   // (a display under 5 ms: not believed either)
    for (uint64_t j = 2; j < k; j++) if (k % j == 0 && display_ns / (k / j) >= VKPN_MIN_NS && display_ns / (k / j) <= VKPN_MAX_NS) return display_ns / (k / j);
    return driver_ns;
}
// The driver's refresh period. One of the same panel mode as the last (vkpanel_same_mode; the driver's own figure also wanders by 0.01-0.02 Hz) keeps the estimate;
// another starts over
static inline void vkpanel_seed(vkpanel *p, uint64_t refresh_ns) {
    if (refresh_ns < VKPN_MIN_NS || refresh_ns > VKPN_MAX_NS) { if (p->seed) { p->seed = 0; vkpanel_reset(p, 0); } return; }
    // PEANUTS: same mode and no estimate yet: take the newer reading as the seed (its grid until measured). A first reading of the nominal 8.333 ms on a panel that
    // runs 117.95 Hz is 1.7 % off: kept, a frame held four refreshes (30 fps at 120 Hz) lands 0.58 ms off a seed grid that allows ref/16 (0.52 ms), every reading was
    // off the grid and the estimate never formed; the measured reading of the alternation is its rescue. With an estimate the estimate is kept
    if (vkpanel_same_mode(p->seed, refresh_ns)) { if (!p->period) p->seed = refresh_ns; return; }
    p->seed = refresh_ns; vkpanel_reset(p, 0);
}
// One actual present time, in the order the display reports them. Intervals between presents are whole numbers of refreshes (a game frame held for two, a refresh
// with no new image), so each interval is divided by the count the current period gives it, and the estimate is a block's span over its refreshes.
// Returns 1 when the estimate was dropped at this reading (the caller reads the driver's refresh period again)
static inline int vkpanel_sample(vkpanel *p, uint64_t t) {
    if (!t || !p->seed) return 0;
    if (!p->last) { p->last = p->t0 = t; p->n = 0; return 0; }
    if (t <= p->last) return 0;   // the same refresh again, or a report out of order
    uint64_t ref = p->period ? p->period : p->seed, d = t - p->last, k = (d + ref / 2) / ref;
    if (k > VKPN_GAP) { p->last = p->t0 = t; p->n = 0; p->bad = 0; return 0; }   // a pause (a load, the app in the background): the period stays, the block starts again
    if (k < 1 || vkpn_absdiff(d, k * ref) > ref / 16) {   // off the grid: one such reading is left out; several in a row are a new grid
        // PEANUTS: DM_VK_FG_REPHASE=1 (live, default 0): two readings off the grid that are a whole number of refreshes apart are the same panel on another phase,
        // not another period: the grid's phase moves to them and the measured period stays. A compositor that shows fewer images than the panel has refreshes can
        // move its phase (AOSP VSyncPredictor: a timeline started over, a render rate raised, shiftVsyncSequence); the base drops the estimate at the 8th reading
        // off the grid when the move is under half a refresh with an image every refresh (over half, or with holds of 2 and 4, the 8th reading is a pause and the
        // period stays), and so at moves of a third or two thirds of one too. Measured on one phone's traces: 8 moves in 1,072 s, each 0.43 s (13 game frames at
        // 30 fps x4) without frame generation's grid and about 26 of those 52 images dropped; VKPN_FIRST alone is 32 refreshes. At most one move a block
        // (VKPN_BLOCK refreshes): a panel whose true rate is a multiple of the measured one, or timestamps noisy past 1/16 of a refresh, would otherwise move it
        // at every other reading and never drop the estimate; past the first move such readings take the path below, as before
        if (p->rephase && p->period && p->badlast > p->last && t > p->badlast && (!p->movedat || t - p->movedat >= (uint64_t)VKPN_BLOCK * ref)) {
            uint64_t d2 = t - p->badlast, k2 = (d2 + ref / 2) / ref;
            if (k2 >= 1 && k2 <= VKPN_GAP && vkpn_absdiff(d2, k2 * ref) <= ref / 16) { p->last = p->t0 = p->movedat = t; p->n = 0; p->bad = 0; p->badlast = 0; p->rephased++; return 0; }
        }
        p->badlast = t;
        if (++p->bad < VKPN_BAD) return 0;
        int had = p->period != 0; vkpanel_reset(p, t); p->resets += (uint32_t)had; return 1;
    }
    p->bad = 0; p->last = t; p->n += (uint32_t)k;
    if (p->n < VKPN_FIRST) return 0;
    uint64_t est = (t - p->t0) / p->n;
    if (est < VKPN_MIN_NS || est > VKPN_MAX_NS) { vkpanel_reset(p, t); return 0; }
    if (!p->blocks) p->period = est;   // the first block: the running figure, better with every reading
    if (p->n < VKPN_BLOCK) return 0;
    if (p->blocks && vkpn_absdiff(est, p->period) * 200 > p->period) { vkpanel_reset(p, t); p->resets++; return 1; }   // a block 0.5 % off the estimate: the period jumped
    if (p->blocks) p->period = (p->period + est + 1) / 2;
    p->blocks++; p->t0 = t; p->n = 0;
    return 0;
}
// A pacing period as whole refreshes of the panel: the nearest whole number of them when that is within 2 % of the period asked for (16.667 ms on a 59.83 Hz panel is
// one refresh, 33.333 ms two, 16.667 ms on a 120 Hz panel two), else the period as it is (45 fps on a 60 Hz panel, 60 fps on a 90 Hz one). panel_ns 0 = not known
// PEANUTS: Thor's nominal 120 Hz mode measures 118.52 Hz, a 1.25 % period difference. The old 1 % fit rejected it while the present grid accepted four refreshes
// for 30 fps, so the limiter/acquire/VI clocks drifted against presentation. Keep these clocks on the same measured grid; incompatible rates still fall back.
static inline uint64_t vkpanel_fit(uint64_t period_ns, uint64_t panel_ns) {
    if (!panel_ns || !period_ns) return period_ns;
    uint64_t n = (period_ns + panel_ns / 2) / panel_ns;
    return n >= 1 && vkpn_absdiff(n * panel_ns, period_ns) * 100 <= period_ns * 2 ? n * panel_ns : period_ns;
}
// The period the host's pacing clocks tick on: whole refreshes of the panel (vkpanel_fit) when the switch is on and the panel is measured, else the period as given.
// In local play (a co-op node is up) always the period as given: Mario Kart 8 Deluxe's race keeps every player's frames in step, and two panels measured at
// 121.80 and 118.76 Hz put the two games at 60.9 and 59.4 fps; the slower one fell behind and left the race. The host's clock is the same on every device
static inline uint64_t vkpanel_tick(uint64_t period_ns, uint64_t panel_ns, int on, int local_play) {
    return panel_ns && on && !local_play ? vkpanel_fit(period_ns, panel_ns) : period_ns;
}
// The grid point nearest to t, and the first one at or after t (the grid: anchor + i * r, on both sides of the anchor)
static inline uint64_t vkpanel_near(uint64_t anchor, uint64_t r, uint64_t t) {
    if (t >= anchor) return anchor + (t - anchor + r / 2) / r * r;
    uint64_t back = (anchor - t + r / 2) / r * r; return anchor > back ? anchor - back : anchor;
}
static inline uint64_t vkpanel_up(uint64_t anchor, uint64_t r, uint64_t t) {
    if (t >= anchor) return anchor + (t - anchor + r - 1) / r * r;
    return anchor - (anchor - t) / r * r;
}
// The frame rate period to vote for a game held at an fps cap of lim (period: what the game asks, at least 1 / lim), on a panel refreshing every refresh_ns (0: not known).
// A cap that is not a whole number of refreshes (45 on a 240 Hz base, modes 240/n) gets no mode of its own: voting it, SurfaceFlinger ran the window at 60 Hz and frames
// alternated 16/16/33 ms. While the game runs at the cap, 120 Hz is voted instead: frames alternate 25/25/16.7 ms. A cap the panel can show (40, 48, 60, 30 at 240 Hz) is
// voted as it is, and so is any period while the game runs slower than the cap. The check settles once the mode changes (45 is not a whole number of 120 Hz refreshes either)
static inline double vkpanel_cap_vote(double period, int lim, uint64_t refresh_ns) {
    if (lim <= 0 || !refresh_ns || period * lim >= 1.05) return period;
    double r = 1e9 / lim / (double)refresh_ns, d = r - (double)(int64_t)(r + 0.5);   // the cap's period in refreshes, and how far from a whole number
    return d > 0.02 || d < -0.02 ? 1.0 / 120 : period;
}
// The refreshes a frame period holds an image for: the whole number within 0.15 refresh of it (the rule frame generation's hold has, vka_framegen.c), 0 when it is
// none (45 fps on a 60 Hz panel, a period under one refresh): such a frame is presented as before
static inline uint32_t vkpanel_hold(uint64_t period_ns, uint64_t r) {
    if (!r || !period_ns) return 0;
    uint64_t n = (period_ns + r / 2) / r;
    return n >= 1 && n <= 64 && vkpn_absdiff(n * r, period_ns) * 100 <= r * 15 ? (uint32_t)n : 0;
}
// The chain of desired present times: each game frame's target is the grid point one hold after the last target. A frame that comes too late for it (its target less
// than half a refresh away, so the time handed to the system would be in the past) takes the first grid point it can have, and the chain goes on from there: the
// lateness is paid once, not carried. The time to hand to vkQueuePresentKHR is the target minus half a refresh (the system shows a frame at the first refresh not
// before its desired time). Returns the target, 0 when the period is not a whole number of refreshes (the chain ends)
typedef struct { uint64_t last, c; } vkgrid;   // PEANUTS: c: DM_VK_FG_GRID_FRAC's unrounded chain (vkgrid_next_frac); on the other paths the point last taken
// PEANUTS(upstream-candidate): Android reports the queue lead required by its compositor; a future API timestamp alone is not a reachable display target.
// PEANUTS: DM_VK_FG_GRID_FRAC: the chain with the image's hold given in refreshes (vkgrid_next_deadline below gives it the period's whole number, as before)
static inline uint64_t vkgrid_next_steps(vkgrid *g, uint64_t anchor, uint64_t r, uint32_t hold, uint64_t now, uint64_t deadline_ns, int *late) {
    if (late) *late = 0;
    if (!hold || !anchor || !r) { g->last = g->c = 0; return 0; }
    uint64_t lead = deadline_ns > r / 2 ? deadline_ns : r / 2;   // PEANUTS: preserve the old fallback when display timing is unavailable
    uint64_t first = now + lead, t = g->last ? vkpanel_near(anchor, r, g->last + (uint64_t)hold * r) : 0;
    // (a target more than eight holds ahead cannot come from frames in the swapchain's queue: the clock or the grid moved, start again)
    if (t < first || t > first + 8ull * hold * r) { if (late) *late = g->last != 0; t = vkpanel_up(anchor, r, first); }
    g->last = g->c = t;
    return t;
}
static inline uint64_t vkgrid_next_deadline(vkgrid *g, uint64_t anchor, uint64_t r, uint64_t period_ns, uint64_t now, uint64_t deadline_ns, int *late) {
    return vkgrid_next_steps(g, anchor, r, vkpanel_hold(period_ns, r), now, deadline_ns, late);
}
// PEANUTS: callers without Android display metadata retain the previous fallback.
static inline uint64_t vkgrid_next(vkgrid *g, uint64_t anchor, uint64_t r, uint64_t period_ns, uint64_t now, int *late) {
    return vkgrid_next_deadline(g, anchor, r, period_ns, now, 0, late);
}
// PEANUTS: DM_VK_FG_GRID_FRAC (vka_present.c present_one): a game frame of H refreshes shared among n images, its generated ones then its own, when n does not
// divide H (x3 at 30 fps on 120 Hz: 4 refreshes, 3 images; x2 at 30 fps on 90 Hz: 3 and 2). Image j (1..n) is ceil(j*H/n) refreshes after the game's image of
// the frame before, so each one is held floor(H/n) or one refresh more (the even spread, as close to the cadence as whole refreshes allow), the longer holds
// first: on the game's own image, which has no interpolation in it, and the generated ones as late as they can be, so the game's image is shown a refresh
// sooner after its queueing than with the long hold anywhere else (the generated images are queued first and bound the chain). 0: n over H (two images in one
// refresh) or j out of range
static inline uint32_t vkgrid_frac_step(uint32_t H, uint32_t n, uint32_t j) {
    if (!H || !n || n > H || !j || j > n) return 0;
    return (j * H + n - 1) / n - ((j - 1) * H + n - 1) / n;
}
// PEANUTS: DM_VK_FG_GRID_FRAC: game frames in a row (slow, counted once a game frame) whose period, the hold's (hold_ns: a hold for n images, at least the declared
// period and unrounded when no whole number), at 98 %, is beyond the tolerance (0.15 refresh) of the declared period's whole number of refreshes: the game does not keep
// it. 0 when the hold is a whole number (the grid as before) or the declared period is none. (98 % here; the unrounded chain's speed is the pct of vkgrid_fg_path)
// vkgrid_fg_slow_tol takes the tolerance in hundredths of a refresh (tol, 0-15; vkgrid_fg_slow: 15). With the unrounded chain (vkgrid_fg_path) it is 0: at 15, x3
// under a 30 fps limit at 120 Hz is not slow until 28.3 fps, and from 28.3 to 30 fps the even sharing (2-1-1, four refreshes) runs faster than the game, every image
// waits for it and long images follow (simulated with a model of the present thread: about 120-360 a minute at 28.6-29.3 fps). At 0 the game is slow under 29.4 fps
static inline uint32_t vkgrid_fg_slow_tol(uint32_t slow, uint64_t hold_ns, uint32_t n, uint64_t game_ns, uint64_t r, uint32_t tol) {
    uint32_t Hd = vkpanel_hold(game_ns, r);
    if (!r || !n || !Hd || vkpanel_hold(hold_ns, r)) return 0;
    if (tol > 15) tol = 15;
    return hold_ns * n * 98u / 100u > (uint64_t)Hd * r + r * (uint64_t)tol / 100u ? slow + 1 : 0;
}
static inline uint32_t vkgrid_fg_slow(uint32_t slow, uint64_t hold_ns, uint32_t n, uint64_t game_ns, uint64_t r) {
    return vkgrid_fg_slow_tol(slow, hold_ns, n, game_ns, r, 15);
}
// PEANUTS: DM_VK_FG_GRID_FRAC, for a game frame whose period is no whole number of refreshes, or that the game does not keep (25 fps under a 30 fps limit; any rate on
// a panel the limit does not divide: 30 fps at 144 Hz, 25 or 45 fps at 120 Hz). The chain keeps its time unrounded (c) and adds the hold as it is, a fraction of a
// refresh; each image takes the grid point nearest that time, at least a refresh after the image before (never two in one refresh), at least the lead from now. A late
// image takes the first point it can have and the chain goes on from there, as in vkgrid_next_steps, whose last point this shares (a frame on either path follows a
// frame on the other without two images on one point). The caller gives a hold a little under the game's (98 %): a chain at the game's own rate
// or slower fills the swapchain, which slows the game and lengthens the interval the hold comes from (the loop x3 had on the chain of desired times). 0: a hold under
// a refresh (more images than refreshes), no grid
// again_ns (vkgrid_next_frac_lead): the lead a start-over takes, at least deadline_ns (vkgrid_next_frac: the same)
static inline uint64_t vkgrid_next_frac_lead(vkgrid *g, uint64_t anchor, uint64_t r, uint64_t hold_ns, uint64_t now, uint64_t deadline_ns, uint64_t again_ns, int *late) {
    if (late) *late = 0;
    if (!anchor || !r || hold_ns < r) { g->last = g->c = 0; return 0; }
    uint64_t lead = deadline_ns > r / 2 ? deadline_ns : r / 2, first = now + lead, t = 0, c = 0;
    if (g->last) { c = g->c + hold_ns; t = vkpanel_near(anchor, r, c); if (t < g->last + r) t = g->last + r; }
    if (t < first || t > first + 8ull * hold_ns + r) { if (late) *late = g->last != 0; t = vkpanel_up(anchor, r, again_ns > lead ? now + again_ns : first); c = t; }
    g->last = t; g->c = c;
    return t;
}
static inline uint64_t vkgrid_next_frac(vkgrid *g, uint64_t anchor, uint64_t r, uint64_t hold_ns, uint64_t now, uint64_t deadline_ns, int *late) {
    return vkgrid_next_frac_lead(g, anchor, r, hold_ns, now, deadline_ns, deadline_ns, late);
}
// PEANUTS: DM_VK_FG_GRID_FRAC: the grid's path for frame generation's image j of n (the game's own image last, n = generated + 1), decided once a game frame at its
// first image and kept for all its images (vka_present.c present_one, the present thread's state in s). mode: bits, 1 the even sharing of a whole period, 2 the
// unrounded chain (DM_VK_FG_GRID_FRAC=1 asks both, 3; each alone is for t_android_fgfrac). A hold that is a whole number of refreshes keeps it (VKFG_WHOLE, steps: the grid as before). Otherwise:
//  - the game keeps its declared period (fewer than need frames in a row slower, vkgrid_fg_slow) and that is a whole number H of refreshes, n <= H:
//    n not dividing H (x3 at 30 fps on 120 Hz: 2-1-1), VKFG_UNEVEN, steps vkgrid_frac_step; n dividing H (x2, x4 whose measured interval left the hold's tolerance
//    for a frame or two after a hitch), VKFG_CHAIN: the chain of desired times as before, which ends the grid's chain, so the grid starts again from the first point it
//    can have when the hold is whole again. Held on the grid instead, those frames kept the lateness of the hitch for good (+12-25 ms simulated, t_android_fgfrac.c hitches());
//  - else (a declared period of no whole number: 30 fps at 144 Hz, a 25 or 45 fps limit at 120 Hz; a game slower than its period), VKFG_UNROUNDED: vkgrid_next_frac
//    with fhold, pct % (90-99) of the hold: a chain a little faster than the game (at 100 % the queue filled and never emptied: 179 ms simulated at 144 Hz x4);
//  - VKFG_CHAIN when none applies (a hold under a refresh, mode off, n of 1, the frame's first image not seen).
// restart (the frame's first image): the frame before was on the unrounded chain and this one is not. The caller starts the grid's chain again (last 0): the chain
// below at 98 % of a slow game's interval lags the game for the frames its average takes to come down, and the whole holds after it go at the game's rate and never
// empty that queue (simulated: x2 36 -> 61 ms after 3 s at 22 fps, 1-9 images dropped at the restart instead, t_android_fgfrac.c restart_rules())
// leave (vka_present.c: need; 0 = at the first frame, the tests' comparison): the unrounded chain is left at the leave-th game frame in a row not slow (fast),
// the ones before kept on it, at pct % of its hold, never under a refresh (x4 back at 30 fps on 120 Hz: the pacer's hold of one refresh, 98 % of it under one).
// Left at the first such frame, a game whose rate sits near the tolerance's edge (x4 at 25 fps under 30: holds of 1.15-1.2 refreshes; x2 at 27 fps: 2.2) left it
// whenever its average came into the tolerance for one frame; the slow count then started from 0, and the frames until it reached need again took the chain of
// desired times, which drops a generated image a frame (simulated: x4 at 25 fps, 4 restarts a minute, 9-11 images dropped at each; x2 at 27 fps, 29 a minute, 2.5-3.7)
typedef struct { uint32_t slow, post, pwin, fast; uint8_t armed, was_unr, n, again; uint64_t fhold, pslack; } vkfgfrac;
enum { VKFG_WHOLE, VKFG_UNEVEN, VKFG_UNROUNDED, VKFG_CHAIN };
typedef struct { uint32_t steps, H; uint64_t fhold; int path, restart; } vkfgpath;
static inline vkfgpath vkgrid_fg_path(vkfgfrac *s, uint64_t hold_ns, uint64_t game_ns, uint64_t r, uint32_t n, uint32_t j, int mode, int pct, int need, int leave) {
    vkfgpath p = {0, 0, 0, VKFG_CHAIN, 0};
    uint32_t whole = vkpanel_hold(hold_ns, r);
    pct = pct < 90 ? 90 : pct > 99 ? 99 : pct; need = need < 1 ? 1 : need; leave = leave < 0 ? 0 : leave;
    // (the slow count's tolerance 0 with the unrounded chain, 15 without: without it a slow game takes the chain of desired times, which is worse)
    uint32_t tol = (mode & 2) ? 0u : 15u;
    if (j <= 1) { s->slow = vkgrid_fg_slow_tol(s->slow, hold_ns, n, game_ns, r, tol); s->fhold = hold_ns * (uint64_t)pct / 100u;
                  s->fast = s->n != n ? (uint32_t)leave : s->was_unr && !s->slow ? s->fast + 1 : 0;   // (leave: another number of images is not kept)
                  s->n = (uint8_t)n; s->armed = 1; }
    uint64_t kh = s->fhold >= r || hold_ns < r ? s->fhold : r;   // (leave: the hold kept on the unrounded chain)
    if (leave && s->was_unr && s->fast < (uint32_t)leave && (mode & 2) && n > 1 && r && s->armed && s->n == n && kh >= r) { p.fhold = kh; p.path = VKFG_UNROUNDED; }
    else if (whole) { p.steps = whole; p.path = VKFG_WHOLE; }
    else if ((mode & 3) && n > 1 && r && s->armed && s->n == n) {
        uint32_t Hd = vkpanel_hold(game_ns, r);
        if (s->slow < (uint32_t)need && Hd && n <= Hd) {
            if (Hd % n && (mode & 1)) {
                p.H = Hd; p.steps = vkgrid_frac_step(Hd, n, j); p.path = VKFG_UNEVEN;
            }
        } else if ((mode & 2) && s->fhold >= r) { p.fhold = s->fhold; p.path = VKFG_UNROUNDED; }
    }
    if (j <= 1) {
        p.restart = (s->was_unr && p.path != VKFG_UNROUNDED) || (s->again && (p.path == VKFG_WHOLE || p.path == VKFG_UNEVEN));
        if (s->was_unr && p.path != VKFG_UNROUNDED) { s->post = 60; s->pwin = 0; }   // (vkgrid_fg_slack watches the 60 frames after it)
        s->again = 0; s->was_unr = p.path == VKFG_UNROUNDED;
    }
    if (j >= n) s->armed = 0;
    return p;
}
// PEANUTS: DM_VK_FG_GRID_FRAC: after leaving the unrounded chain (vkgrid_fg_path's restart) the restart comes while the swapchain still holds the slow chain's
// images, which a game back at its rate then queues behind for good (simulated, x4 3 s at 22 fps: 45 -> 61 ms). For the 60 game frames after it, 15 frames in a row
// more than a refresh and 1 ms beyond the first point they could have start the chain again once more (again; a few images dropped, as the restart). Only after the
// unrounded chain (a game slower than its period for 8 frames), so x2 and x4 at their rate stay as before. Called with each image and the point it got
static inline void vkgrid_fg_slack(vkfgfrac *s, const vkfgpath *p, uint32_t j, uint64_t grid, uint64_t now, uint64_t lead, uint64_t r) {
    if (j > 1 || !s->post) return;
    uint64_t first = now + (lead > r / 2 ? lead : r / 2), sl = grid > first ? grid - first : 0;
    s->post--;
    if (!grid || !r || (p->path != VKFG_WHOLE && p->path != VKFG_UNEVEN)) s->post = s->pwin = 0;
    else { if (!s->pwin || sl < s->pslack) s->pslack = sl; if (++s->pwin >= 15) { if (s->pslack >= r + 1000000u) { s->again = 1; s->post = 0; } s->pwin = 0; } }
}
// PEANUTS: DM_VK_FG_GRID_FRAC: one image of frame generation's grid, as present_one places it and t_android_fgfrac checks it: the path (vkgrid_fg_path: pct 98,
// slow 8 frames, leave after rsw frames), the restart, the point, the slack reading. mode 0 keeps nothing of the path's state (a switch turned off live leaves no
// restart behind). A restart, or the unrounded chain, takes at least the deadline plus the slowest of the last 64 generations on the GPU (gmax, 0: not known;
// rounded up to 0.25 ms, at most 24/25 of a refresh) when the margin in force (margin, within lead) is lower: a restart has no reports to go by. Returns the point,
// 0 for the chain of desired times; out: the path taken
static inline uint64_t vkgrid_fg_place(vkgrid *g, vkfgfrac *s, uint64_t anchor, uint64_t r, uint64_t hold, uint64_t decl, uint32_t n, uint32_t j, uint64_t now,
                                       uint64_t lead, uint64_t margin, uint64_t gmax, int mode, uint32_t rsw, int *late, vkfgpath *out) {
    if (!mode) *s = (vkfgfrac){0};
    vkfgpath p = vkgrid_fg_path(s, hold, decl, r, n, j, mode, 98, 8, rsw);
    if (p.restart) g->last = g->c = 0;
    uint64_t again = 0;
    if (mode && (p.restart || p.fhold) && gmax) {
        uint64_t cush = (gmax + 249999) / 250000 * 250000, hi = r >= 2000000 && r <= 50000000 ? (r * 24 + 12) / 25 : 8000000ull;
        if (cush > hi) cush = hi;
        if (margin < cush && lead >= margin) again = lead - margin + cush;
    }
    uint64_t t = p.fhold ? vkgrid_next_frac_lead(g, anchor, r, p.fhold, now, lead, again, late)
                         : vkgrid_next_steps(g, anchor, r, p.steps, now, p.restart && again > lead ? again : lead, late);
    vkgrid_fg_slack(s, &p, j, t, now, lead, r);
    if (out) *out = p;
    return t;
}
#endif
