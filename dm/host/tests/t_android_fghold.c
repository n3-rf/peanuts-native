// PEANUTS: DM_VK_FG_HOLD_PROBE (dm/gfx/vk_android/vka_fghold.h): frame generation's hold, taken from the interval measured between game frames, kept from trapping
// the game at a fraction of its limit. Checked on the parts: no probe under no frame limit, nor for a game that keeps the present thread waiting, nor before
// VKFGH_AFTER_S; the probe's length; one that brings the interval down is kept and the back-off starts over; one that does not waits 5, 15, 30, then 60 s; a measure
// reset ends one with no verdict. Then a model of the phone's present thread (model() below): a game at 30 fps x4 on 120 Hz behind a present thread that a full
// swapchain holds to the display, the pacer's smoothing and the hold's rounding to whole refreshes as in vka_framegen.c. Without the probe a GPU spike of 2 s
// leaves it at 15 fps for good (as on the phone when its screen unfolded); with it, it is back at 30 fps within 3 s of the spike's end. A game slow by itself (22
// fps under 30) keeps its own hold all but a second a minute once the back-off is at its end; a steady game at its limit is never probed
#include <stdio.h>
#include <stdint.h>
#include <math.h>
#include "../../gfx/vk_android/vka_fghold.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void parts(void) {
    const double P = 1.0 / 30;
    vkfghold h = {0};
    // no frame limit: the measure, never a probe
    for (double t = 0; t < 10; t += 0.0667) CHECK(vkfghold_interval(&h, t, 0.0667, 0, 0) == 0.0667, "no limit");
    CHECK(!h.probes, "no limit: %u probes", h.probes);
    // a game that keeps the present thread waiting for it (idle) is slow by itself: never probed
    h = (vkfghold){0};
    for (double t = 0; t < 10; t += 0.0667) CHECK(vkfghold_interval(&h, t, 0.0667, P, 0.002) == 0.0667, "idle");
    CHECK(!h.probes, "idle: %u probes", h.probes);
    // within VKFGH_SLOW of the period: never probed (30 fps measures a little long)
    h = (vkfghold){0};
    for (double t = 0; t < 10; t += 0.034) CHECK(vkfghold_interval(&h, t, 0.0375, P, 0) == 0.0375, "near the period");
    CHECK(!h.probes, "near the period: %u probes", h.probes);
    // slow and fed: the probe after VKFGH_AFTER_S, VKFGH_PROBE_S long; kept when the measure comes down, and the back-off starts over
    h = (vkfghold){0};
    double t = 0, first = -1, end = -1;
    for (; t < 3; t += 0.0667) { double r = vkfghold_interval(&h, t, t < first + VKFGH_PROBE_S || first < 0 ? 0.0667 : 0.0340, P, 0);
        if (r == P && first < 0) first = t;
        if (h.ended) { end = t; break; } }
    CHECK(first >= VKFGH_AFTER_S - 1e-9 && first < VKFGH_AFTER_S + 0.07, "probe at %.3f s", first);
    CHECK(end >= first + VKFGH_PROBE_S - 1e-9 && end < first + VKFGH_PROBE_S + 0.07 && h.ended == 1 && h.kept == 1 && !h.fails, "kept at %.3f s (%d, %u)", end, h.ended, h.fails);
    // not kept: 5, 15, 30, 60, 60 s between the end of one and the start of the next
    h = (vkfghold){0};
    double ends[8] = {0}, starts[8] = {0}; int ne = 0, ns = 0;
    for (t = 0; t < 400 && ns < 6; t += 0.0667) {
        int was = vkfghold_probing(&h);
        vkfghold_interval(&h, t, 0.0667, P, 0);
        if (!was && vkfghold_probing(&h) && ns < 8) starts[ns++] = t;
        if (h.ended == -1 && ne < 8) ends[ne++] = t;
    }
    const double want[] = {5, 15, 30, 60, 60};
    for (int i = 0; i < 5 && i + 1 < ns; i++) {
        double gap = starts[i + 1] - ends[i];   // (the run of VKFGH_AFTER_S is counted from the end, so it is hidden under the back-off)
        CHECK(gap >= want[i] - 1e-9 && gap < want[i] + 0.07, "back-off %d: %.2f s, want %.0f", i, gap, want[i]);
    }
    CHECK(h.fails == VKFGH_FAILS_MAX && h.kept == 0, "fails %u", h.fails);
    // a measure reset (the pacer's stabilize) or the limit lifted while probing: the probe ends with no verdict
    h = (vkfghold){0};
    for (t = 0; !vkfghold_probing(&h) && t < 5; t += 0.0667) vkfghold_interval(&h, t, 0.0667, P, 0);
    CHECK(vkfghold_probing(&h), "probing");
    CHECK(vkfghold_interval(&h, t, 0, P, 0) == 0 && !vkfghold_probing(&h) && !h.ended && !h.fails, "reset: no verdict");
}

// The model: one present thread, one game. Times in seconds. The display shows one image a refresh at most, at the first refresh at or after its desired time
// (the chain of desired times one hold apart, from the queue time plus a lead); an image's acquire waits until the image Q before it has been taken off the
// screen (a swapchain of Q + 1). The game runs a frame in its work time once its limiter's tick (phase kept, as hle_fpslock.c) and the present thread allow:
// it is at most B frames ahead of the present thread (the window textures it waits for). The pacer smooths the present thread's interval between game frames
// (0.25, reset over 0.1 s, as lsfg_pacer.c), and the hold is that interval / 4, a whole number of refreshes when within 0.15 of one (vka_fg_frame)
typedef struct { double fps_end, fps_spike_end; uint32_t probes, kept; double probe_s, hold_end; } result;
enum { Q = 3, B = 2, NI = 4 };
static result model(int probe, int fed, double work, double spike_from, double spike_to, double spike_work, double run_s) {
    const double R = 1.0 / 120, P = 1.0 / 30, lead = 0.012, pw = 0.0006;
    double disp[1 << 16]; uint32_t nimg = 0;   // display times of the images queued
    double start[1 << 14]; uint32_t nf = 0;   // the present thread's start of each game frame
    double end_prev = 0, desired = 0, hold_prev = 0, smoothed = 0, last_start = 0, tick = 0, idle_acc = 0;
    double ready = work;   // the game's frame 0 is handed over then
    vkfghold h = {0}; result res = {0};
    double t = 0; uint32_t frames_after = 0; double after_t0 = -1;
    while (t < run_s && nf < (1u << 14) - 1 && nimg < (1u << 16) - NI) {
        // the present thread takes the game's frame
        double s = ready > end_prev ? ready : end_prev, idle = ready > end_prev ? ready - end_prev : 0;
        idle_acc = fed ? 0 : idle;   // (fed: a game whose slowness the present thread does not see as waits, a GPU-bound one)
        start[nf++] = s;
        double interval = last_start > 0 ? s - last_start : 0; last_start = s;
        if (interval > 0.1) smoothed = 0; else if (interval > 0) smoothed = smoothed > 0 ? smoothed + (interval - smoothed) * 0.25 : interval;
        double m = smoothed;
        if (probe) { double r = vkfghold_interval(&h, s, smoothed, P, idle_acc); if (r > 0) m = r; if (h.ended == 1) res.kept++; }
        double iv = m > 0 ? m : P; if (iv < P) iv = P;
        double hold = iv / NI, r = hold / R, w = floor(r + 0.5); if (w >= 1 && fabs(r - w) <= 0.15) hold = w * R;
        // its images: each acquired once the one Q before it is off the screen (shown, and the next one up), queued, given its desired time and shown
        double q = s;
        for (int i = 0; i < NI; i++) {
            uint32_t j = nimg;
            if (j >= Q + 1 && disp[j - Q] > q) q = disp[j - Q];   // (image j - Q - 1 is freed when image j - Q is shown)
            q += pw;
            desired = j && desired + hold_prev > q + lead ? desired + hold_prev : q + lead;
            hold_prev = hold;
            double d = ceil(desired / R - 1e-9) * R; if (j && d < disp[j - 1] + R - 1e-9) d = disp[j - 1] + R;
            disp[nimg++] = d;
        }
        end_prev = q;
        // the game's next frame: no more than B ahead of the present thread (it may start once frame nf - B has been taken), then its limiter's tick, then its work
        double g = ready; if (nf >= B && start[nf - B] > g) g = start[nf - B];
        if (tick > g && tick - g <= P) g = tick;
        tick = (tick > g || (tick && g - tick < P / 2) ? tick : g) + P;
        double wk = g >= spike_from && g < spike_to ? spike_work : work;
        ready = g + wk;
        t = s;
        if (vkfghold_probing(&h)) res.probe_s += interval > 0 && interval < 0.2 ? interval : 0;
        if (t >= run_s - 5) { if (after_t0 < 0) after_t0 = t; frames_after++; }
        res.hold_end = hold;
    }
    res.fps_end = after_t0 >= 0 && t > after_t0 ? (frames_after - 1) / (t - after_t0) : 0;
    // the rate in the 2 s to 3 s after the spike's end
    uint32_t a = 0; double t0 = -1, t1 = 0;
    for (uint32_t i = 0; i < nf; i++) if (start[i] >= spike_to + 2 && start[i] < spike_to + 3) { if (t0 < 0) t0 = start[i]; t1 = start[i]; a++; }
    res.fps_spike_end = a > 1 ? (a - 1) / (t1 - t0) : 0;
    res.probes = h.probes;
    return res;
}

int main(void) {
    parts();
    // a steady game at its limit: 30 fps, the hold one refresh, never probed
    result r = model(1, 0, 0.012, 1e9, 1e9, 0, 60);
    printf("steady 30 fps: %.2f fps at the end, hold %.2f ms, %u probes\n", r.fps_end, r.hold_end * 1e3, r.probes);
    CHECK(fabs(r.fps_end - 30) < 0.3 && r.probes == 0 && fabs(r.hold_end - 1.0 / 120) < 1e-6, "steady: %.2f fps, %u probes", r.fps_end, r.probes);
    // the trap: a 2 s spike (the game's frame 64 ms); without the probe the game stays at 15 fps, images two refreshes each
    r = model(0, 0, 0.012, 10, 12, 0.064, 60);
    printf("spike, no probe: %.2f fps 2-3 s after it, %.2f at the end, hold %.2f ms\n", r.fps_spike_end, r.fps_end, r.hold_end * 1e3);
    CHECK(fabs(r.fps_end - 15) < 0.3 && fabs(r.hold_end - 2.0 / 120) < 1e-6, "the model has the trap: %.2f fps, hold %.2f ms", r.fps_end, r.hold_end * 1e3);
    // with the probe: back at 30 within 3 s of the spike's end, one probe, kept
    r = model(1, 0, 0.012, 10, 12, 0.064, 60);
    printf("spike, probe: %.2f fps 2-3 s after it, %.2f at the end, hold %.2f ms, %u probes, %u kept\n", r.fps_spike_end, r.fps_end, r.hold_end * 1e3, r.probes, r.kept);
    CHECK(fabs(r.fps_spike_end - 30) < 0.5 && fabs(r.fps_end - 30) < 0.3 && r.probes == 1 && r.kept == 1 && fabs(r.hold_end - 1.0 / 120) < 1e-6,
          "recovers: %.2f fps after, %.2f at the end, %u probes, %u kept", r.fps_spike_end, r.fps_end, r.probes, r.kept);
    // a game slow by itself (45 ms a frame under 30 fps): it keeps its own rate; any probe is not kept and backs off
    r = model(1, 0, 0.045, 1e9, 1e9, 0, 600);
    result r0 = model(0, 0, 0.045, 1e9, 1e9, 0, 600);
    printf("slow game: %.2f fps (%.2f without), %u probes, %u kept, %.1f s probing in 600 s\n", r.fps_end, r0.fps_end, r.probes, r.kept, r.probe_s);
    CHECK(fabs(r.fps_end - r0.fps_end) < 0.3 && r.kept == 0 && r.probes <= 13 && r.probe_s <= 13.5, "slow game: %.2f fps, %u probes, %u kept, %.1f s", r.fps_end, r.probes, r.kept, r.probe_s);
    // the same game whose present thread never waits for it (a GPU-bound game the present thread waits for on the GPU instead): probed, never kept, at most a
    // second a minute once backed off, and its rate the same at the end
    r = model(1, 1, 0.045, 1e9, 1e9, 0, 600);
    printf("slow game, fed: %.2f fps (%.2f without), %u probes, %u kept, %.1f s probing in 600 s\n", r.fps_end, r0.fps_end, r.probes, r.kept, r.probe_s);
    CHECK(fabs(r.fps_end - r0.fps_end) < 0.3 && r.kept == 0 && r.probes >= 5 && r.probes <= 13 && r.probe_s <= 13.5, "slow game, fed: %.2f fps, %u probes, %u kept, %.1f s", r.fps_end, r.probes, r.kept, r.probe_s);
    printf(fails ? "%d FAILED\n" : "all passed\n", fails);
    return fails != 0;
}
