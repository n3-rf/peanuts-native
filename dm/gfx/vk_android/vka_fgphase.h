// PEANUTS: DM_VK_FG_PHASE: the frame limiter's phase held against the panel's grid while frame generation's images are on it (DM_VK_FG_GRID, vka_present.c).
// The limiter's tick (hle_fpslock.c) hands a game frame to the present thread, whose first generated image takes the first grid point at least the compositor's
// queue deadline plus DM_VK_FG_LEAD_US away. The tick runs on the panel's period (DM_VK_PACE_PANEL) but at whatever phase it started with, so that image has
// between nothing and a whole refresh to spare, and the chain of times only moves later: after one late frame every image has a refresh more to spare, for good.
// On a Galaxy S26 Ultra at 30 fps x4 (2026-11-22) the first generated image was queued 14.7-17.5 ms before its refresh where 12.3 are asked for, and 23-25 or
// 31.7 ms once the chain had moved one or two refreshes later (trace-lat100-grid1.log: 41.5, then 49.8, then 56.8 ms from the hand-over to the real image shown).
//
// The spare time is taken out by waiting, never by hurrying: each game frame the present thread reads the first generated image's spare time (its grid point minus
// the first time it could have had), and when the least of the last VKFGP_WIN readings is more than the aim plus a dead band, the limiter's next tick comes up to
// VKFGP_STEP_NS later. The game then presents later for the same refresh. A tick is never brought forward, so the game never runs faster than its limit; a chain a
// refresh too far ahead is caught up with by a refresh of small waits (about 1.2 s at 30 fps), with no image dropped (DM_VK_FG_PULLBACK drops one). When a frame
// still comes late (the chain moves a refresh later) less than VKFGP_OFTEN frames after the last late one, the aim grows by VKFGP_BUMP_NS, up to VKFGP_BUMP_MAX_NS
// more, and shrinks again after VKFGP_CALM frames without one: a game whose frames often come late keeps more to spare.
// The parts here are free of Android and Vulkan so a unit test on Linux can check them (dm/host/tests/t_android_fgphase.c)
#ifndef VKA_FGPHASE_H
#define VKA_FGPHASE_H
#include <stdint.h>

enum {
    VKFGP_WIN = 8,                // readings the least of which is steered (0.27 s at 30 fps): one early frame does not count, a late one does at once
    VKFGP_STEP_NS = 250000,       // the longest wait added to one tick (0.75 % of a 33.3 ms frame)
    VKFGP_BAND_NS = 300000,       // spare time above the aim that is left alone
    VKFGP_BUMP_NS = 500000,       // added to the aim at a late first image that comes less than VKFGP_OFTEN game frames after the last one
    VKFGP_OFTEN = 300,            // (10 s at 30 fps: a late frame now and then is paid for when it comes, not by every frame before it)
    VKFGP_BUMP_MAX_NS = 4000000,  // the most the aim grows by
    VKFGP_CALM = 1800,            // game frames without a late one (60 s at 30 fps) after which the aim shrinks by VKFGP_DECAY_NS
    VKFGP_DECAY_NS = 250000,
    VKFGP_STALE_NS = 100000000,   // a wait asked for longer ago than this is not taken (the limiter was not ticking: a movie, a pause)
};
typedef struct {
    int64_t ring[VKFGP_WIN];      // the last readings of the spare time, less the waits asked for since each was taken
    uint32_t n, at;               // readings held; the ring's write index
    uint32_t dirty, skip;         // the chain moved (a late image): the readings held are of the old chain; (a pull back): the next reading too
    uint64_t key;                 // what the readings were taken under (the caller's: hold, swapchain, panel, lead); 0 = released
    uint64_t bump; uint32_t calm; // the aim's growth after late frames; game frames since the last late one
    uint64_t goal;                // the aim at the last reading (for the log)
    // the caller's log window (the caller clears it) and totals
    uint64_t w_asked; int64_t w_sum, w_min; uint32_t w_n, w_late, w_released;
    uint64_t asked_all; uint32_t late_all;
} vkfgphase;

// The readings are dropped (a switch, another hold or multiplier, a new swapchain, the panel's grid measured again or moved): nothing is asked for until
// VKFGP_WIN new ones are in. The aim's growth stays: it follows how unevenly the game's frames come, not the chain
static inline void vkfgphase_release(vkfgphase *p) { if (p->n || p->key) p->w_released++; p->n = p->at = 0; p->dirty = p->skip = 0; p->key = 0; }
static inline void vkfgphase_late(vkfgphase *p) { p->dirty = 1; }     // an image of any rank started the chain over: its times are a refresh or more later
static inline void vkfgphase_pulled(vkfgphase *p) { p->skip = 1; }    // DM_VK_FG_PULLBACK took a refresh off the chain: the reading in hand is of the old one

// One reading, at a game frame's first generated image: spare_ns = its grid point minus the first time it could have had (>= 0), late = it started the chain over
// (then spare_ns is of the new chain). Returns the wait to add to the limiter's next tick (0 to VKFGP_STEP_NS)
static inline uint64_t vkfgphase_sample(vkfgphase *p, int64_t spare_ns, int late, uint64_t aim_ns) {
    if (late) { p->late_all++; p->w_late++; if (p->calm < VKFGP_OFTEN) p->bump = p->bump + VKFGP_BUMP_NS > VKFGP_BUMP_MAX_NS ? VKFGP_BUMP_MAX_NS : p->bump + VKFGP_BUMP_NS; p->calm = 0; p->dirty = 1; }
    else if (++p->calm >= VKFGP_CALM) { p->calm = 0; p->bump = p->bump > VKFGP_DECAY_NS ? p->bump - VKFGP_DECAY_NS : 0; }
    p->goal = aim_ns + p->bump;
    if (p->skip) { p->skip = p->dirty = 0; p->n = p->at = 0; return 0; }
    if (p->dirty) { p->dirty = 0; p->n = p->at = 0; }
    if (spare_ns < 0) spare_ns = 0;
    p->ring[p->at++ % VKFGP_WIN] = spare_ns; if (p->n < VKFGP_WIN) p->n++;
    if (!p->w_n || spare_ns < p->w_min) p->w_min = spare_ns;
    p->w_sum += spare_ns; p->w_n++;
    if (p->n < VKFGP_WIN) return 0;
    int64_t least = p->ring[0];
    for (uint32_t i = 1; i < VKFGP_WIN; i++) if (p->ring[i] < least) least = p->ring[i];
    int64_t over = least - (int64_t)p->goal;
    if (over <= VKFGP_BAND_NS) return 0;   // on the aim, or with less to spare than aimed at: a tick is never brought forward (the next late frame moves the chain, and the wait starts from there)
    uint64_t d = (uint64_t)over / 2; if (d > VKFGP_STEP_NS) d = VKFGP_STEP_NS;
    for (uint32_t i = 0; i < VKFGP_WIN; i++) p->ring[i] -= (int64_t)d;   // the readings held as they would be after this wait
    p->w_asked += d; p->asked_all += d;
    return d;
}
#endif
