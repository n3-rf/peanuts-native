// PEANUTS: DM_VK_FG_HOLD_PROBE: frame generation's hold kept from trapping the game at a fraction of its frame limit (vka_framegen.c vka_fg_frame).
// Each image of a game frame is shown for hold = the measured interval between game frames / (generated + 1), so that a game slower than its limit (25 fps under
// 30) gets its images spread over its own frame and not bunched at the start of it. That interval is measured on the present thread, and the present thread is
// held by the display: its acquire waits for a swapchain image while the compositor still holds the earlier ones. Once the hold is long, the display takes the
// images that slowly, the swapchain stays full, the present thread takes the game's next frame only when the display is done with the last one, and the game,
// held behind it, runs exactly as slowly as the hold says: the interval measured is the hold's own, (generated + 1) x hold, and it stays there. A hold within 0.15
// refresh of a whole number of refreshes is that number, so the interval comes out exactly at it: on a phone at 30 fps x4 on 120 Hz, a GPU spike when the
// screen unfolded left the hold at two refreshes (16.7 ms), and the game stayed at 15.0 fps, 60 images a second, with the GPU 27 % busy, until frame generation
// was switched off and on again (which resets the measure). Nothing in the measure itself can tell this from a game that is that slow.
//
// So it is tried: when the measured interval is more than VKFGH_SLOW times the game's frame period (at least its frame limit's) and the present thread found
// each game frame already waiting for it (it waited VKFGH_FED_S or less for it: the game was not the one late), for VKFGH_AFTER_S in a row, the hold is taken from
// the period instead of the measure for VKFGH_PROBE_S. A game held by the hold then runs at its limit again at once, and its measured interval with it, so the
// hold stays short when the probe ends. A game that is slow by itself stays slow: the probe is not kept, and the next one waits 5, 15, 30, then 60 s
// (the pacer's own probe back-off, lsfg_pacer.c). Its price is then a second of images bunched at the start of each game frame at most once a minute.
// Only under a frame limit (no limit, no period that is the game's own to go by: a game presenting on the host's tick declares 8.3 ms whatever it runs at).
// Free of Android and Vulkan so a unit test on Linux can check it (dm/host/tests/t_android_fghold.c)
#ifndef VKA_FGHOLD_H
#define VKA_FGHOLD_H
#include <stdint.h>

#define VKFGH_SLOW 1.15       // a measured interval this many times the period is slower than the limit (30 fps measures 33.4-34 ms; 15 fps, 66.7)
#define VKFGH_FED_S 0.0005    // the present thread waited this long or less for the game's frame: the frame was there first
#define VKFGH_AFTER_S 1.0     // slow and fed this long in a row before a probe
#define VKFGH_PROBE_S 1.0     // a probe's length
#define VKFGH_GAIN 0.85       // a probe is kept when the measured interval at its end is under this share of the one before it
enum { VKFGH_FAILS_MAX = 4 };

typedef struct {
    double since, until, next, before;   // slow and fed since; the probe's end (0: none); no probe before; the measured interval when it started
    uint32_t fails;                      // probes in a row not kept (the back-off)
    uint32_t probes, kept;               // totals, for the log
    int ended;                           // set when a probe ended at this call: 1 kept, -1 not kept (the caller's log; cleared at the next call)
} vkfghold;

static inline double vkfghold_backoff(uint32_t fails) { return fails <= 1 ? 5 : fails == 2 ? 15 : fails == 3 ? 30 : 60; }

// One game frame, at its hold. now: seconds; measured: the pacer's smoothed interval between game frames (s, 0 = none yet); period: the game's frame period,
// at least its frame limit's (s), or 0 with no frame limit; idle: what the present thread waited for this frame (s). Returns the interval the hold is to be
// taken from: measured, or period while a probe runs
static inline double vkfghold_interval(vkfghold *h, double now, double measured, double period, double idle) {
    h->ended = 0;
    if (period <= 0 || measured <= 0) { h->since = 0; h->until = 0; return measured; }   // (a probe cut short by a reset measure or a limit lifted: no verdict)
    if (h->until) {
        if (now < h->until) return period;
        h->until = 0; h->since = 0;
        if (measured < h->before * VKFGH_GAIN) { h->fails = 0; h->kept++; h->ended = 1; }
        else { h->fails = h->fails < VKFGH_FAILS_MAX ? h->fails + 1 : VKFGH_FAILS_MAX; h->next = now + vkfghold_backoff(h->fails); h->ended = -1; }
    }
    if (measured <= period * VKFGH_SLOW || idle > VKFGH_FED_S) { h->since = 0; return measured; }
    if (!h->since) h->since = now;
    if (now - h->since < VKFGH_AFTER_S || now < h->next) return measured;
    h->until = now + VKFGH_PROBE_S; h->before = measured; h->since = 0; h->probes++;
    return period;
}
static inline int vkfghold_probing(const vkfghold *h) { return h->until != 0; }
#endif
