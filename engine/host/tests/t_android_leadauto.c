// PEANUTS: DM_VK_FG_LEAD_AUTO (engine/gfx/vk_android/vka_leadauto.h): frame generation's grid margin beyond the compositor's queue deadline, set from
// VK_GOOGLE_display_timing's reports. Checked on the parts: a late image raises the margin at once, once for all the images queued before the raise; a dropped image
// is told by a report with no time, with the next report's time, also when that next report is another stream's, or by IDs missing from the reports; two refreshes or more late raises nothing; only a steady stream is judged
// (vklead_steady: at its own cadence, 30 fps x4, 20 fps x3 at 120 and 60 Hz, 45-80 fps, 10 fps; not 5 fps nor after a hitch), and a loading screen of long holds teaches nothing; a run on time lowers it, after one window, then
// after twice as many windows for each raise, back to one after a calm 30 s (VKLA_CALM images at 120 a second); the bounds. Then a model of the phone on the grid's own chain (model() below), at 8 phases of the
// panel, against the margin fixed at 3 ms: a slow GPU that 3 ms leaves dropping images drops almost none; a fast one is no worse and its images wait no longer
// from queue to point. The model is not the phone (its chain keeps the swapchain's three refreshes to spare, the phone's fewer): it checks
// the margin runs away nowhere, not what it gives; without the floor a GPU too slow for the bound keeps the bound, with it the floor (the measured margin, as
// DM_VK_FG_GRID alone), one with no GPU time falls to none
#include <stdio.h>
#include <stdint.h>
#include "../../gfx/vk_android/vka_panel.h"
#include "../../gfx/vk_android/vka_leadauto.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)
static uint32_t g_seed = 2026;
static uint32_t rnd(void) { g_seed = g_seed * 1664525u + 1013904223u; return g_seed >> 8; }

enum { R = 8333333, DEADLINE = 9333443 };

// One image on time (own stream), reported after the next: desired d, shown half a refresh later
static void ontime(vklead *l, uint32_t id, uint64_t d) { vklead_queued(l, id); vklead_report(l, 1, id, d, d + R / 2, R); }

static void parts(void) {
    vklead l; uint64_t t = 1000000000ull;
    // the start is bounded
    vklead_init(&l, 20000000); CHECK(l.lead == VKLA_HI_NS, "start bounded: %llu", (unsigned long long)l.lead);
    // the bound 24/25 of a refresh: 8 ms at 120 Hz exactly; at 60 Hz raises go on past 8 ms; a bound lowered holds at once; no refresh known, 8 ms
    {   vklead m; vklead_init(&m, 0); vklead_set_refresh(&m, 8333333); CHECK(vklead_hi(&m) == VKLA_HI_NS, "120 Hz: bound %llu", (unsigned long long)vklead_hi(&m));
        vklead_set_refresh(&m, 16666667); for (uint32_t id = 1; id <= 40; id++) { vklead_queued(&m, id); vklead_event(&m, id); }
        CHECK(vklead_margin(&m) == m.hi && m.hi == 16000000, "60 Hz: margin %llu, bound %llu", (unsigned long long)vklead_margin(&m), (unsigned long long)m.hi);
        vklead_set_refresh(&m, 6944444); CHECK(vklead_margin(&m) == m.hi, "144 Hz: margin %llu, bound %llu", (unsigned long long)vklead_margin(&m), (unsigned long long)m.hi);
        vklead_floor(&m, 30000000); CHECK(m.floor == VKLA_FLOOR_MAX_NS && vklead_margin(&m) == VKLA_FLOOR_MAX_NS, "floor bounded as the measured margin, not by a refresh: %llu", (unsigned long long)vklead_margin(&m));
        vklead_floor(&m, 0);
        vklead_set_refresh(&m, 0); CHECK(vklead_hi(&m) == VKLA_HI_NS, "no refresh: bound %llu", (unsigned long long)vklead_hi(&m)); }

    // a late image raises at once; the images queued before that raise do not raise again; one queued after it does
    vklead_init(&l, 2000000);
    for (uint32_t id = 1; id <= 10; id++) vklead_queued(&l, id);   // ids 1-10 queued under 2 ms, reports 2-3 images late
    vklead_report(&l, 1, 3, t, t + R / 2 + R, R);              // id 3 shown a refresh late (judged at the next report)
    vklead_report(&l, 1, 4, t + R, t + R + R / 2 + R, R);      // id 4 late too: judged now, 3 raised
    CHECK(l.lead == 3000000 && l.ups == 1 && l.late == 1, "late raise: lead %llu ups %u late %u", (unsigned long long)l.lead, l.ups, l.late);
    vklead_report(&l, 1, 5, t + 2 * R, t + 2 * R + R / 2 + R, R);   // judges 4: queued before the raise (bump at 10)
    CHECK(l.lead == 3000000 && l.ups == 1 && l.late == 2, "hold-off: lead %llu ups %u late %u", (unsigned long long)l.lead, l.ups, l.late);
    vklead_queued(&l, 11);
    vklead_report(&l, 1, 11, t + 3 * R, t + 3 * R + R / 2 + R, R);  // judges 5 (held off), 11 pending
    vklead_report(&l, 1, 12, t + 4 * R, t + 4 * R + R / 2, R);          // judges 11: after the raise, raises
    CHECK(l.lead == 4000000 && l.ups == 2, "raise after hold-off: lead %llu ups %u", (unsigned long long)l.lead, l.ups);
    // half a refresh off (a panel's phase moved: shown a refresh after its desired time, a few ns either side) is counted apart, neither late nor on time;
    // a refresh late (1.5) still raises, two late (2.5) is far
    vklead_init(&l, 2000000);
    vklead_queued(&l, 1); vklead_report(&l, 1, 1, t, t + R + 3, R);
    vklead_queued(&l, 2); vklead_report(&l, 1, 2, t + R, t + R + R - 50, R);
    vklead_queued(&l, 3); vklead_report(&l, 1, 3, t + 2 * R, t + 2 * R + R / 2 + R, R);
    vklead_queued(&l, 4); vklead_report(&l, 1, 4, t + 3 * R, t + 3 * R + R / 2 + 2 * R, R);
    vklead_report(&l, 1, 5, t + 4 * R, t + 4 * R + R / 2, R);
    CHECK(l.phase == 2 && l.late == 1 && l.ups == 1 && l.far == 1 && l.lead == 3000000, "half a refresh off: phase %u late %u ups %u far %u lead %llu", l.phase, l.late, l.ups, l.far, (unsigned long long)l.lead);
    // shown less than a refresh after its desired time is on time
    vklead_init(&l, 2000000);
    vklead_queued(&l, 1); vklead_report(&l, 1, 1, t, t + R - 1000, R); vklead_report(&l, 1, 2, t + R, t + R + R / 2, R);
    CHECK(l.ups == 0 && l.shown == 1 && l.late == 0, "on time: ups %u", l.ups);

    // dropped: reported with no time, or with the time of the next report, also another stream's (a game frame after a generated image)
    vklead_init(&l, 2000000);
    vklead_queued(&l, 1); vklead_report(&l, 1, 1, t, 0, R); vklead_report(&l, 1, 2, t + R, t + R + R / 2, R);
    CHECK(l.dropped == 1 && l.ups == 1, "dropped (no time): %u %u", l.dropped, l.ups);
    vklead_init(&l, 2000000);
    vklead_queued(&l, 1); vklead_report(&l, 1, 1, t, t + R + R / 2, R); vklead_report(&l, 0, 77, t + R, t + R + R / 2, R);
    CHECK(l.dropped == 1 && l.ups == 1 && !l.pend, "dropped (next stream's time): %u %u", l.dropped, l.ups);
    // missing from the reports: dropped, one raise for all; queued before the last raise, no raise
    vklead_init(&l, 2000000);
    for (uint32_t i = 1; i <= 8; i++) vklead_queued(&l, i);
    vklead_missing(&l, 2, 5);
    CHECK(l.missing == 2 && l.dropped == 2 && l.ups == 1 && l.lead == 3000000, "missing: %u %u %u %llu", l.missing, l.dropped, l.ups, (unsigned long long)l.lead);
    vklead_missing(&l, 1, 7);
    CHECK(l.missing == 3 && l.ups == 1 && l.lead == 3000000, "missing, held off: %u %u %llu", l.missing, l.ups, (unsigned long long)l.lead);
    vklead_missing(&l, 0, 9);
    CHECK(l.missing == 3 && l.ups == 1, "none missing: %u %u", l.missing, l.ups);
    vklead_init(&l, 2000000);
    vklead_report(&l, 0, 1, t, 0, R); vklead_report(&l, 0, 2, t, t, R);
    CHECK(l.ups == 0 && l.dropped == 0 && l.shown == 0, "another stream's reports are not judged");

    // the fall: one window, then twice as many after a raise, back to one after a calm minute; the floor
    vklead_init(&l, 1000000); uint32_t id = 0; uint64_t d = t;
    for (int i = 0; i < VKLA_WIN + 1; i++) ontime(&l, ++id, d += R);
    CHECK(l.lead == 750000 && l.downs == 1, "fall after a window: %llu", (unsigned long long)l.lead);
    vklead_queued(&l, ++id); vklead_report(&l, 1, id, d += R, 0, R);    // dropped
    for (int i = 0; i < 2 * VKLA_WIN - 2; i++) ontime(&l, ++id, d += R);
    CHECK(l.lead == 1750000 && l.downs == 1 && l.wait == 2, "no fall before two windows: %llu downs %u wait %u", (unsigned long long)l.lead, l.downs, l.wait);
    for (int i = 0; i < 4; i++) ontime(&l, ++id, d += R);
    CHECK(l.lead == 1500000 && l.downs == 2, "fall after two windows: %llu downs %u", (unsigned long long)l.lead, l.downs);
    for (int i = 0; i < 6; i++) { vklead_queued(&l, ++id); vklead_report(&l, 1, id, d += R, 0, R); for (int k = 0; k < 4; k++) ontime(&l, ++id, d += R); }
    CHECK(l.wait == VKLA_BACKOFF_MAX, "backoff bounded: %u", l.wait);
    for (int i = 0; i < VKLA_CALM + 2; i++) ontime(&l, ++id, d += R);
    CHECK(l.wait == 1, "a calm minute: wait %u", l.wait);
    vklead_init(&l, 100000);
    for (int i = 0; i < 3 * VKLA_WIN; i++) ontime(&l, ++id, d += R);
    CHECK(l.lead == VKLA_LO_NS && l.downs == 1, "floor: %llu downs %u", (unsigned long long)l.lead, l.downs);
    vklead_init(&l, VKLA_HI_NS - 500000);
    vklead_queued(&l, ++id); vklead_report(&l, 1, id, d += R, 0, R); vklead_report(&l, 1, id + 1, d + R, d + R + R / 2, R);
    CHECK(l.lead == VKLA_HI_NS, "ceiling: %llu", (unsigned long long)l.lead);

    // the floor: rounded up to a quarter of a millisecond; the margin in force never under it; a raise from the margin in force; the reports' margin falls under it
    // unseen, and the floor coming down leaves that margin
    vklead_init(&l, 1000000); vklead_floor(&l, 3100000);
    CHECK(l.floor == 3250000 && vklead_margin(&l) == 3250000, "floor: %llu, margin %llu", (unsigned long long)l.floor, (unsigned long long)vklead_margin(&l));
    vklead_queued(&l, 1); vklead_report(&l, 1, 1, t, 0, R); vklead_report(&l, 1, 2, t + R, t + R + R / 2, R);
    CHECK(l.lead == 4250000 && vklead_margin(&l) == 4250000, "a raise from the floor: %llu", (unsigned long long)l.lead);
    id = 100; d = t + 10 * R;
    for (int i = 0; i < 40 * VKLA_WIN * VKLA_BACKOFF_MAX; i++) ontime(&l, ++id, d += R);
    CHECK(l.lead == VKLA_LO_NS && vklead_margin(&l) == 3250000 && l.downs == 4, "falls to the floor in sight: lead %llu, margin %llu, downs %u", (unsigned long long)l.lead, (unsigned long long)vklead_margin(&l), l.downs);
    vklead_floor(&l, 0);
    CHECK(vklead_margin(&l) == VKLA_LO_NS, "the floor gone: %llu", (unsigned long long)vklead_margin(&l));
    vklead_floor(&l, 11000000);
    CHECK(vklead_margin(&l) == 11000000, "a floor above the learnt part's bound (a slow GPU at 120 Hz) is the margin: %llu", (unsigned long long)vklead_margin(&l));
    vklead_floor(&l, 0);
    // a panel that stays half a refresh off: those images raise nothing and count as on time for the fall
    vklead_init(&l, 4000000); id = 5000; d = t;
    for (int i = 0; i < 4 * VKLA_WIN; i++) { vklead_queued(&l, ++id); d += R; vklead_report(&l, 1, id, d, d + R + 3, R); }
    CHECK(l.phase >= 4 * VKLA_WIN - 2 && l.ups == 0 && l.downs >= 3 && l.lead < 4000000, "half a refresh off for good: phase %u ups %u downs %u lead %llu", l.phase, l.ups, l.downs, (unsigned long long)l.lead);

    // two refreshes or more late raises nothing, and ends the run on time
    vklead_init(&l, 2000000);
    vklead_queued(&l, 1); vklead_report(&l, 1, 1, t, t + R / 2 + 2 * R, R); vklead_report(&l, 1, 2, t + 3 * R, t + 3 * R + R / 2, R);
    CHECK(l.ups == 0 && l.far == 1 && l.late == 0 && l.lead == 2000000, "far late: ups %u far %u", l.ups, l.far);

    // steady: judged after VKLA_SETTLE timed images in a row each within three mean gaps plus two refreshes of the last; in time, at any cadence
    vklead_init(&l, 2000000); uint64_t q = t; int n = 0;
    for (int i = 0; i < 300; i++) n += vklead_steady(&l, q += R, 1, R);
    CHECK(n == 300 - VKLA_SETTLE - 1, "30 fps x4 at 120 Hz (a refresh apart): %d judged", n);
    n = vklead_steady(&l, q += 6 * R, 1, R);   // a hitch of 6 refreshes: start over
    for (int i = 0; i < VKLA_SETTLE - 2; i++) n += vklead_steady(&l, q += R, 1, R);
    CHECK(n == 0, "a hitch starts over: %d judged", n);
    for (int hz = 0; hz < 2; hz++) {   // 20 fps x3: generated images two refreshes apart, then four (the game frame between), at 120 Hz; one and two at 60 Hz
        uint64_t rr = hz ? 2 * R : R; vklead_init(&l, 2000000); n = 0;
        for (int i = 0; i < 400; i++) n += vklead_steady(&l, q += (i & 1 ? 4 * R : 2 * R) + (uint64_t)(rnd() % 1000000), 1, rr);
        CHECK(n >= 400 - VKLA_SETTLE - 2, "20 fps x3 at %s Hz: %d judged", hz ? "60" : "120", n);
    }
    vklead_init(&l, 2000000); n = 0;   // a game wandering between 45 and 80 fps under a limit of 120, no frame generation
    for (int i = 0; i < 600; i++) n += vklead_steady(&l, q += 12500000 + (uint64_t)(rnd() % 9700000), 1, R);
    CHECK(n >= 600 - VKLA_SETTLE - 2, "45-80 fps: %d judged", n);
    vklead_init(&l, 2000000); n = 0;   // 10 fps alone: judged; 5 fps: never
    for (int i = 0; i < 400; i++) n += vklead_steady(&l, q += 100000000, 1, R);
    CHECK(n == 400 - VKLA_SETTLE - 1, "10 fps: %d judged", n);
    vklead_init(&l, 2000000); n = 0;
    for (int i = 0; i < 400; i++) n += vklead_steady(&l, q += 200000000, 1, R);
    CHECK(n == 0, "5 fps is never judged: %d", n);
    vklead_init(&l, 2000000); n = 0;
    for (int i = 0; i < 400; i++) n += vklead_steady(&l, q += R, 0, R);
    CHECK(n == 0, "untimed images are never judged: %d", n);

    // a phone's loading screen: images seconds apart at long holds, every one shown late, none dropped. The margin stays
    vklead_init(&l, 3000000); q = t;
    for (uint32_t i = 1; i <= 900; i++) {
        uint32_t hold = 40 + i % 24; q += (uint64_t)hold * R + (i % 7) * 1000000ull;
        vklead_queued(&l, i);
        vklead_report(&l, vklead_steady(&l, q, 1, R), i, q + DEADLINE, q + DEADLINE + R / 2 + (uint64_t)(1 + i % 3) * R, R);
    }
    CHECK(l.lead == 3000000 && l.ups == 0, "loading: margin %llu, raised %u", (unsigned long long)l.lead, l.ups);
}

// The model of the phone, on the grid's own chain (vka_panel.h vkgrid_next_deadline: a point one refresh after the last, or the first point at least the deadline
// plus the margin from now when that one is too near; the chain only moves later). An image every refresh at the session's phase, 0-0.3 ms late, and one in
// 240 up to a refresh late (the game's hitches: they move the chain later when the margin leaves no room). g_ns: the time the image still needs on the GPU once
// queued, plus up to jit_ns. Shown on its point when done the deadline before it, otherwise the next image is shown in its place; the report comes 3 images later.
// auto 0: the margin stays at start (a fixed margin). Gives the images dropped in the last part and their mean time from queue to point (ms)
typedef struct { uint32_t id; uint64_t desired, actual; int own; } rep;
typedef struct { int drops; double queue_ms; } simres;
static simres sim(int autom, uint64_t start, uint64_t phase, uint64_t g_ns, uint64_t jit_ns, int seconds, int tail_seconds, vklead *l) {
    vklead_init(l, start); if (autom == 2) vklead_floor(l, g_ns + jit_ns * 9 / 10);   // 2: with the floor, the GPU time's p90 (vka_fg_gpu_ns)
    vkgrid gr = {0}; rep q[8]; int nq = 0; simres res = {0, 0}; double qsum = 0; int qn = 0; uint64_t pts[4] = {0};
    int n = seconds * 120, tail = n - tail_seconds * 120; const uint64_t anchor = 1000000000ull;
    for (int i = 0; i < n; i++) {
        uint64_t t = anchor + (uint64_t)i * R + phase + rnd() % 300000;
        if (rnd() % 240 == 0) t += rnd() % R;
        if (t < pts[i & 3]) t = pts[i & 3];   // the swapchain's 4 images: one is free once the image 3 before this one is shown
        uint64_t grid = vkgrid_next_deadline(&gr, anchor, R, R, t, DEADLINE + (autom ? vklead_margin(l) : start), NULL);
        uint64_t done = t + g_ns + (jit_ns ? rnd() % jit_ns : 0);
        uint32_t id = 0x80000000u | (uint32_t)(i + 1);
        vklead_queued(l, id);
        rep r = {id, grid - R / 2, done + DEADLINE <= grid ? grid : 0, vklead_steady(l, t, 1, R)};
        pts[(i + 3) & 3] = grid;
        if (i >= tail) { if (!r.actual) res.drops++; qsum += (grid - t) / 1e6; qn++; }
        if (nq && !q[nq - 1].actual) q[nq - 1].actual = r.actual;   // a dropped image is reported with the time of the one shown in its place
        q[nq++] = r;
        if (nq > 3) { vklead_report(l, q[0].own, q[0].id, q[0].desired, q[0].actual, R); for (int k = 1; k < nq; k++) q[k - 1] = q[k]; nq--; }
    }
    res.queue_ms = qn ? qsum / qn : 0;
    return res;
}

static void model(void) {
    vklead l;
    struct { const char *what; uint64_t g, jit; } c[] = {
        {"slow GPU 6-6.5 ms", 6000000, 500000},
        {"GPU 2.6-3.6 ms (a measured phone's 3.1)", 2600000, 1000000},
        {"fast GPU 1-1.5 ms", 1000000, 500000},
    };
    for (int k = 0; k < 3; k++) {
        int worst = 0, worst_fixed = 0; double qa = 0, qf = 0; uint64_t lmin = UINT64_MAX, lmax = 0; uint32_t ups = 0;
        for (int ph = 0; ph < 8; ph++) {
            uint32_t seed = g_seed;
            simres a = sim(1, 3000000, (uint64_t)ph * R / 8, c[k].g, c[k].jit, 600, 300, &l);
            if (l.lead < lmin) lmin = l.lead;
            if (l.lead > lmax) lmax = l.lead;
            ups += l.ups;
            g_seed = seed;   // the same session with the margin fixed at 3 ms
            simres f = sim(0, 3000000, (uint64_t)ph * R / 8, c[k].g, c[k].jit, 600, 300, &l);
            if (a.drops > worst) worst = a.drops;
            if (f.drops > worst_fixed) worst_fixed = f.drops;
            qa += a.queue_ms / 8; qf += f.queue_ms / 8;
            CHECK(a.drops <= 30, "%s, phase %d/8: %d dropped in the last 5 minutes (36000 images)", c[k].what, ph, a.drops);
            CHECK(a.drops <= f.drops + 10, "%s, phase %d/8: %d dropped, %d with 3 ms", c[k].what, ph, a.drops, f.drops);
        }
        printf("%s: margin %.2f-%.2f ms after 10 minutes over 8 phases, %.1f raises a session; last 5 minutes: at most %d dropped (3 ms: %d), queue to point %.2f ms (3 ms: %.2f)\n",
               c[k].what, lmin / 1e6, lmax / 1e6, ups / 8.0, worst, worst_fixed, qa, qf);
        if (k == 2) CHECK(qa <= qf, "fast GPU: queue to point %.2f ms, %.2f with 3 ms", qa, qf);
        if (k == 0) CHECK(worst_fixed > 3 * worst + 10, "slow GPU: 3 ms should drop more (%d) than the margin set from the reports (%d)", worst_fixed, worst);
    }
    // with the floor at the GPU time's p90 (vka_fg_gpu_ns): the margin in force never under it, and no worse than without
    for (int k = 0; k < 3; k++) {
        int worst = 0; uint64_t lmin = UINT64_MAX;
        for (int ph = 0; ph < 8; ph++) {
            simres a = sim(2, 3000000, (uint64_t)ph * R / 8, c[k].g, c[k].jit, 600, 300, &l);
            if (a.drops > worst) worst = a.drops;
            if (vklead_margin(&l) < lmin) lmin = vklead_margin(&l);
            CHECK(vklead_margin(&l) >= c[k].g + c[k].jit * 9 / 10, "%s with the floor, phase %d/8: margin %llu", c[k].what, ph, (unsigned long long)vklead_margin(&l));
            CHECK(a.drops <= 10, "%s with the floor, phase %d/8: %d dropped", c[k].what, ph, a.drops);
        }
        printf("%s with the floor: margin at least %.2f ms after 10 minutes, at most %d dropped in the last 5 minutes\n", c[k].what, lmin / 1e6, worst);
    }
    // a GPU slower than the learnt part's bound (11 ms at 120 Hz): with the floor, no more drops than DM_VK_FG_GRID's measured margin alone (fixed at that p90)
    {   int wa = 0, wf = 0;
        for (int ph = 0; ph < 8; ph++) {
            uint32_t seed = g_seed; simres a = sim(2, 3000000, (uint64_t)ph * R / 8, 11000000, 500000, 600, 300, &l);
            g_seed = seed; simres f = sim(0, 11500000, (uint64_t)ph * R / 8, 11000000, 500000, 600, 300, &l);
            if (a.drops > wa) wa = a.drops;
            if (f.drops > wf) wf = f.drops;
        }
        printf("GPU 11-11.5 ms at 120 Hz: at most %d dropped with the floor, %d with the measured margin alone\n", wa, wf);
        CHECK(wa <= wf, "slow GPU over the bound: %d dropped with the floor, %d with the measured margin", wa, wf); }
    // without the floor, a GPU too slow for the bound keeps the bound
    sim(1, 3000000, 0, 20000000, 0, 60, 30, &l);
    CHECK(l.lead == VKLA_HI_NS, "too slow: %llu", (unsigned long long)l.lead);
    // no GPU time at all: the floor
    sim(1, 3000000, 0, 0, 0, 300, 30, &l);
    CHECK(l.lead == VKLA_LO_NS && l.ups == 0, "no GPU time: %llu ups %u", (unsigned long long)l.lead, l.ups);
}

int main(void) {
    parts(); model();
    if (fails) { printf("t_android_leadauto: %d failed\n", fails); return 1; }
    printf("t_android_leadauto: ok\n"); return 0;
}
