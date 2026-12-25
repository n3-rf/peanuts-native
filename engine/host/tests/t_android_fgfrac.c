// PEANUTS: DM_VK_FG_GRID_FRAC (engine/gfx/vk_android/vka_panel.h vkgrid_frac_step, vkgrid_next_steps, vkgrid_fg_slow, vkgrid_next_frac, vkgrid_fg_path, vkgrid_fg_slack; vka_present.c present_one): frame generation's
// images on the panel's grid when a game frame's refreshes are no whole number for each image (x3 at 30 fps on 120 Hz: 4 refreshes, 3 images).
// Checked: the holds (each floor(H/n) or one more, summing to H, the longer ones first); the chain with a hold given in refreshes is the one before bit for bit
// (2,000,000 random calls against a verbatim copy of vkgrid_next_deadline as it was); every case where the hold is a whole number takes that number whatever the
// switch (x2, x4 at 30 fps on 120 Hz; x3 at 30 fps on 90 Hz; held 0.85-1.15 of the hold); and a model of the present thread (FIFO swapchain of 4: an image is
// queued only once the image three before it was latched; the compositor shows an image at the first refresh at or after its desired time) at x3, 30 fps,
// 120 Hz, 8 phases: with the grid every game frame 4 refreshes after the last but at a late frame, no two images in one refresh, the game's image a refresh after
// the burst's last generated one, never held by the swapchain; the chain as before (each image one hold after the last, the hold from the interval measured on
// this thread) runs slower than the panel (measured on a phone: fewer than 29.9 frames a second, frames of five refreshes). Then the rates outside the hold's tolerance
// (a game slower than its limit, 30/25 frame by frame, a 25 or 45 fps limit, 144 Hz): the counter of frames the game does not keep its period, the unrounded chain
// (no two images in one refresh, none before the lead, its points averaging the hold, either path after the other), and the present thread at those rates: no image
// dropped, the game's rate shown. The restart (restart_rules, restart_edge): the unrounded chain left at the 8th frame in a row that keeps the period, a game at the
// hold's tolerance (x4 at 25 fps, x2 at 27 fps) no longer restarting the chain at each frame in it, the restart's lead; with DM_VK_FG_GRID_FRAC=0 nothing of it
// (default_off). The slow count's tolerance (slow_tol): the slow detector at 28.8 and 29.8 fps, 0 against 15
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "../../gfx/vk_android/vka_panel.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)
static uint64_t g_seed = 0x2026112300ull;
static uint32_t rnd(void) { g_seed = g_seed * 6364136223846793005ull + 1442695040888963407ull; return (uint32_t)(g_seed >> 33); }
static uint64_t rnd64(void) { return ((uint64_t)rnd() << 31) ^ rnd(); }

// vka_panel.h vkgrid_next_deadline before DM_VK_FG_GRID_FRAC, verbatim
static inline uint64_t old_next_deadline(vkgrid *g, uint64_t anchor, uint64_t r, uint64_t period_ns, uint64_t now, uint64_t deadline_ns, int *late) {
    uint32_t hold = vkpanel_hold(period_ns, r);
    if (late) *late = 0;
    if (!hold || !anchor) { g->last = 0; return 0; }
    uint64_t lead = deadline_ns > r / 2 ? deadline_ns : r / 2;
    uint64_t first = now + lead, t = g->last ? vkpanel_near(anchor, r, g->last + (uint64_t)hold * r) : 0;
    if (t < first || t > first + 8ull * hold * r) { if (late) *late = g->last != 0; t = vkpanel_up(anchor, r, first); }
    g->last = t;
    return t;
}

enum { R120 = 8333333, R90 = 11111111, R60 = 16666667, R144 = 6944444, DEADLINE = 9333443, MARGIN = 3000000, P30 = 33333333 };

// present_one's frame generation grid block with DM_VK_FG_GRID_FRAC is vka_panel.h vkgrid_fg_place, called here as present_one calls it: the path once a game
// frame, the restart, the chain, the slack reading. Returns the point, 0 for the chain of desired times.
// t_rsw: the restart's rules (1, as present_one: the unrounded chain left after 8 frames; 0 leaves it at the first frame, for comparison); t_again: the lead a
// restart and a start-over take (the deadline plus the slowest generation when the margin in force is lower; 0: nothing more), given to vkgrid_fg_place as that
// slowest generation over a margin of 0; t_restarts: fgp.restart counted
static int t_rsw = 1; static unsigned t_restarts; static uint64_t t_again;
static uint64_t v2_place(vkgrid *g, vkfgfrac *s, uint64_t anchor, uint64_t r, uint64_t hold, uint64_t decl, uint32_t n, uint32_t j, uint64_t now, uint64_t lead,
                         int mode, int pct, int *late, vkfgpath *out) {
    (void)pct;   // (98, as present_one)
    vkfgpath p; uint64_t gmax = t_rsw && t_again > lead ? t_again - lead : 0;
    uint64_t t = vkgrid_fg_place(g, s, anchor, r, hold, decl, n, j, now, lead, 0, gmax, mode, t_rsw ? 8 : 0, late, &p);
    if (p.restart) t_restarts++;
    if (out) *out = p;
    return t;
}

static void steps(void) {
    for (uint32_t H = 1; H <= 12; H++)
        for (uint32_t n = 1; n <= 14; n++) {
            uint32_t sum = 0, at = 0;
            for (uint32_t j = 1; j <= n; j++) {
                uint32_t s = vkgrid_frac_step(H, n, j);
                if (n > H) { CHECK(s == 0, "H %u n %u: %u images over %u refreshes get no hold (%u)", H, n, n, H, s); continue; }
                CHECK(s == H / n || s == H / n + 1, "H %u n %u j %u: hold %u, not %u or %u", H, n, j, s, H / n, H / n + 1);
                sum += s; at += s;
                CHECK(at * n >= j * H && at * n < j * H + n, "H %u n %u j %u: at %u, not the first whole refresh at or after j*H/n", H, n, j, at);
            }
            if (n <= H) CHECK(sum == H, "H %u n %u: holds sum to %u", H, n, sum);
        }
    CHECK(vkgrid_frac_step(4, 3, 0) == 0 && vkgrid_frac_step(4, 3, 4) == 0 && vkgrid_frac_step(0, 3, 1) == 0 && vkgrid_frac_step(4, 0, 1) == 0, "out of range");
    // a few cadences, worked out by hand
    struct { uint32_t H, n, s[4]; } t[] = {{4, 3, {2, 1, 1}}, {3, 2, {2, 1}}, {6, 4, {2, 1, 2, 1}}, {5, 2, {3, 2}}, {5, 3, {2, 2, 1}}, {5, 4, {2, 1, 1, 1}}, {4, 4, {1, 1, 1, 1}}, {4, 2, {2, 2}}};
    for (unsigned k = 0; k < sizeof t / sizeof t[0]; k++)
        for (uint32_t j = 1; j <= t[k].n; j++) CHECK(vkgrid_frac_step(t[k].H, t[k].n, j) == t[k].s[j - 1], "H %u n %u j %u: %u", t[k].H, t[k].n, j, vkgrid_frac_step(t[k].H, t[k].n, j));
}

// the chain with the hold's whole number given is the chain before, bit for bit, also on the late and far paths and with no anchor, period or refresh
static void same_chain(void) {
    vkgrid a = {0}, b = {0}; unsigned diff = 0, late_paths = 0;
    for (int i = 0; i < 2000000; i++) {
        uint64_t r = (rnd() % 8 == 0) ? 0 : 5000000 + rnd() % 20000000, anchor = (rnd() % 16 == 0) ? 0 : 1000000000ull + rnd64() % 100000000000ull;
        uint64_t period = (rnd() % 16 == 0) ? 0 : (r ? r * (1 + rnd() % 6) + (int64_t)(rnd() % (r / 2 + 1)) - (int64_t)(r / 4) : rnd() % 50000000);
        uint64_t now = anchor + rnd64() % 2000000000ull - 1000000000ull, dl = rnd() % 4 ? DEADLINE + rnd() % 8000000 : 0;
        if (rnd() % 4 == 0) { a.last = b.last = rnd() % 2 ? 0 : now + rnd64() % 400000000ull - 100000000ull; }
        int la = -1, lb = -1;
        uint64_t x = old_next_deadline(&a, anchor, r, period, now, dl, &la);
        uint64_t y = vkgrid_next_steps(&b, anchor, r, vkpanel_hold(period, r), now, dl, &lb);
        uint64_t z = vkgrid_next_deadline(&b, anchor, r, period, now, dl, NULL); (void)z;   // (the wrapper, with no late pointer)
        b.last = a.last;   // (z moved b on; both chains go on from the old one's state)
        diff += x != y || la != lb; late_paths += la == 1;
    }
    CHECK(diff == 0, "%u of 2000000 calls differ from the chain before", diff);
    CHECK(late_paths > 1000, "the late path was taken %u times only", late_paths);
}

// every hold that is a whole number of refreshes keeps it, switch on or off: x2 and x4 at 30 fps on 120 Hz, x3 at 30 fps on 90 Hz, x2 at 30 fps on 60 Hz
static void integer_cases(void) {
    struct { uint64_t r; uint32_t n; } c[] = {{R120, 4}, {R120, 2}, {R90, 3}, {R60, 2}, {R120, 3}};
    unsigned same = 0, total = 0, shared = 0;
    for (unsigned k = 0; k < sizeof c / sizeof c[0]; k++) {
        vkfgfrac s0 = {0}, s1 = {0};
        for (int i = 0; i < 20000; i++) {
            uint64_t hold = (uint64_t)((double)P30 / c[k].n * (0.85 + (rnd() % 30001) / 100000.0));   // the measured interval runs long or short of the period
            uint64_t game = P30 + (rnd() % 2 ? (uint64_t)(rnd() % 2000000) : 0);
            for (uint32_t j = 1; j <= c[k].n; j++) {
                vkfgpath a = vkgrid_fg_path(&s0, hold, game, c[k].r, c[k].n, j, 0, 98, 8, 0), b = vkgrid_fg_path(&s1, hold, game, c[k].r, c[k].n, j, 3, 98, 8, 0);
                CHECK(a.steps == vkpanel_hold(hold, c[k].r) && !a.H && !a.fhold && !a.restart, "switch off: %u, not the hold's %u", a.steps, vkpanel_hold(hold, c[k].r));
                if (vkpanel_hold(hold, c[k].r)) { total++; same += b.steps == a.steps && b.path == VKFG_WHOLE; }   // (a restart after a frame off the whole number: last 0, as the chain before left it)
                else shared += b.path == VKFG_UNEVEN;
            }
        }
    }
    CHECK(same == total && total > 0, "a whole-number hold changed with the switch on: %u of %u the same", same, total);
    CHECK(shared > 0, "no hold was shared (x3 on 120 Hz)");
}

// vkgrid_fg_path's rules, one by one
static void path_rules(void) {
    vkfgfrac s = {0}; vkfgpath p;
    for (uint32_t j = 1; j <= 3; j++) { p = vkgrid_fg_path(&s, P30 / 3, P30, R120, 3, j, 3, 98, 8, 0); CHECK(p.path == VKFG_UNEVEN && p.H == 4 && p.steps == (j == 1 ? 2u : 1u), "x3 30 fps: image %u path %d steps %u", j, p.path, p.steps); }
    // A: x4 (x2) whose hold left its tolerance for a frame or two, the game at its rate: the chain of desired times, as before
    s = (vkfgfrac){0};
    for (uint32_t j = 1; j <= 4; j++) { p = vkgrid_fg_path(&s, 10000000, P30, R120, 4, j, 3, 98, 8, 0); CHECK(p.path == VKFG_CHAIN && !p.steps && !p.fhold, "x4 hold 10 ms, not slow: image %u path %d", j, p.path); }
    s = (vkfgfrac){0};
    for (uint32_t j = 1; j <= 2; j++) { p = vkgrid_fg_path(&s, 18500000, P30, R120, 2, j, 3, 98, 8, 0); CHECK(p.path == VKFG_CHAIN, "x2 hold 18.5 ms, not slow: path %d", p.path); }
    // 8 frames in a row slower: the unrounded chain at 98 %; then back: one restart
    s = (vkfgfrac){0}; int unr = 0, rs = 0;
    for (int f = 0; f < 20; f++) for (uint32_t j = 1; j <= 4; j++) {
        p = vkgrid_fg_path(&s, f < 12 ? 10000000 : P30 / 4, P30, R120, 4, j, 3, 98, 8, 0);
        if (j == 1) { unr += p.path == VKFG_UNROUNDED; rs += p.restart; if (f == 7) CHECK(p.path == VKFG_UNROUNDED && p.fhold == 9800000, "x4 25 fps, frame 8: path %d hold %llu", p.path, (unsigned long long)p.fhold); }
        if (f == 12 && j == 1) CHECK(p.path == VKFG_WHOLE && p.restart, "x4 back at 30 fps: whole, restarted (%d %d)", p.path, p.restart);
    }
    CHECK(unr == 5 && rs == 1, "x4 slow frames 8-12 on the unrounded chain (%d), one restart (%d)", unr, rs);
    // a declared period of no whole number: the unrounded chain at once; PCT bounded at 99 (100 filled the queue for good)
    s = (vkfgfrac){0}; p = vkgrid_fg_path(&s, P30 / 3, P30, R144, 3, 1, 3, 98, 8, 0); CHECK(p.path == VKFG_UNROUNDED && p.fhold == (uint64_t)(P30 / 3) * 98 / 100, "144 Hz x3: path %d", p.path);
    s = (vkfgfrac){0}; p = vkgrid_fg_path(&s, P30 / 3, P30, R144, 3, 1, 3, 100, 8, 0); CHECK(p.fhold == (uint64_t)(P30 / 3) * 99 / 100, "PCT 100 taken as 99");
    s = (vkfgfrac){0}; p = vkgrid_fg_path(&s, P30 / 3, P30, R144, 3, 1, 3, 50, 8, 0); CHECK(p.fhold == (uint64_t)(P30 / 3) * 90 / 100, "PCT 50 taken as 90");
    // the switch's bits: 1 alone, no unrounded chain; 2 alone, no even sharing
    s = (vkfgfrac){0}; p = vkgrid_fg_path(&s, P30 / 3, P30, R144, 3, 1, 1, 98, 8, 0); CHECK(p.path == VKFG_CHAIN, "bit 1 alone at 144 Hz: path %d", p.path);
    s = (vkfgfrac){0}; p = vkgrid_fg_path(&s, P30 / 3, P30, R120, 3, 1, 2, 98, 8, 0); CHECK(p.path == VKFG_CHAIN, "bit 2 alone, x3 at 30 fps: path %d", p.path);
    // a frame's later image whose first one was not seen: the chain of desired times; the slow count reset with the state (frame generation off)
    s = (vkfgfrac){0}; p = vkgrid_fg_path(&s, P30 / 3, P30, R120, 3, 2, 3, 98, 8, 0); CHECK(p.path == VKFG_CHAIN, "rank 2 first: path %d", p.path);
    // more images than refreshes (the refresh cap off), x4 on 90 Hz: no grid
    s = (vkfgfrac){0}; p = vkgrid_fg_path(&s, P30 / 4, P30, R90, 4, 1, 3, 98, 8, 0); CHECK(p.path == VKFG_CHAIN || (p.path == VKFG_UNROUNDED && p.fhold >= R90) || p.path == VKFG_WHOLE, "x4 at 30 fps on 90 Hz: path %d", p.path);
    CHECK(!(p.path == VKFG_UNROUNDED), "x4 on 90 Hz: 8.1 ms an image is under a refresh, no unrounded chain");
}

// The present thread, its swapchain and the compositor (as measured on a phone, in traces): an image is queued once the
// image three before it was latched (shown less a refresh) plus 0.5-2.4 ms; the compositor shows it at the first refresh at or after its desired time, at least the
// deadline after its queueing; the game's frame is ready every 33.3 ms with ~1 ms of jitter and a late one now and then. frac: the grid with vkgrid_fg_steps;
// else the chain as before: each image one hold after the last desired time (or now), the hold from the interval between game frames taken by this thread,
// smoothed as lsfg_pacer.c does (0.25), never under the game's period
typedef struct { double fps, five, lat_ms; unsigned same_refresh, held_gen1, late, frames; } model_out;
static model_out model(int frac, uint64_t phase, int seconds, int hitches, int waiting) {
    enum { N = 3 };
    const uint64_t r = R120, V0 = 1000000000ull + phase;
    uint64_t shown[4] = {0}, nimg = 0, t = V0, last_desired = 0, take_prev = 0, prev_shown = 0, real_prev = 0, real_first = 0;
    double ema = 0; vkgrid g = {0}; vkfgfrac fs = {0}; model_out o = {0};
    int frames = seconds * 30; uint64_t lat_sum = 0; unsigned lat_n = 0, spans = 0;
    for (int k = 0; k < frames; k++) {
        uint64_t ready = waiting ? 0 : V0 + 5000000 + (uint64_t)k * 4 * r + rnd() % 1000000 + (hitches && rnd() % 300 == 0 ? rnd() % r : 0);
        uint64_t take = t > ready ? t : ready;
        if (take_prev) { double iv = (double)(take - take_prev); ema = ema > 0 ? ema + (iv - ema) * 0.25 : iv; }
        take_prev = take;
        double interval = ema > P30 ? ema : P30, hold = interval / N, w = (double)(uint64_t)(hold / r + 0.5);
        if (w >= 1 && hold / r - w < 0.15 && w - hold / r < 0.15) hold = w * r;
        t = take; uint64_t gen1_q = 0;
        for (uint32_t j = 1; j <= N; j++) {
            uint64_t gate = nimg >= 3 ? shown[(nimg - 3) % 4] - r + 500000 + rnd() % 1900000 : 0;   // (measured: 0.5-2.4 ms)
            if (gate > t) { t = gate; if (j == 1) o.held_gen1++; }
            uint64_t q = t, want;
            if (frac) {
                int late = 0; uint64_t p = v2_place(&g, &fs, V0, r, (uint64_t)hold, P30, N, j, q, DEADLINE + MARGIN, 3, 98, &late, NULL); o.late += late;
                want = p - r / 2;
            } else {
                want = last_desired ? last_desired + (uint64_t)hold : q; if (want < q) want = q; last_desired = want; want -= r / 2;
            }
            uint64_t at = want > q + DEADLINE ? want : q + DEADLINE, v = vkpanel_up(V0, r, at);
            if (v <= prev_shown) { o.same_refresh += v == prev_shown; v = prev_shown + (v < prev_shown ? 0 : 0); }
            prev_shown = v; shown[nimg % 4] = v; nimg++;
            if (j == 1) gen1_q = q;
            if (j == N) {
                if (k >= 60) { lat_sum += v - gen1_q; lat_n++; if (real_prev) { spans++; o.five += (v - real_prev + r / 2) / r >= 5; } if (!real_first) real_first = v; }
                real_prev = v;
            }
            t = q + 280000 + rnd() % 270000 + (j < N ? 150000 : 0);   // vkQueuePresentKHR (measured p50 0.33, p95 0.55 ms)
        }
    }
    o.frames = spans; o.five = spans ? 100.0 * o.five / spans : 0; o.lat_ms = lat_n ? lat_sum / 1e6 / lat_n : 0;
    o.fps = spans ? spans / ((real_prev - real_first) / 1e9) : 0;
    return o;
}

static void present_model(void) {
    double lat_f = 0, lat_o = 0, fps_o = 0, five_o = 0;
    for (int ph = 0; ph < 8; ph++) {
        uint64_t seed = g_seed;
        model_out f0 = model(1, (uint64_t)ph * R120 / 8, 20, 0, 0);   // no late game frame: the chain where it started, a refresh at most from the first point it could have
        CHECK(f0.lat_ms >= (2 * R120 + DEADLINE + MARGIN) / 1e6 && f0.lat_ms <= (2 * R120 + DEADLINE + MARGIN + R120) / 1e6 + 1.0 && f0.late == 0,
              "grid, phase %d/8, steady: first image to game image %.1f ms, %u late", ph, f0.lat_ms, f0.late);
        model_out f = model(1, (uint64_t)ph * R120 / 8, 120, 1, 0);
        CHECK(f.same_refresh == 0, "grid, phase %d/8: %u images in a refresh already taken", ph, f.same_refresh);
        CHECK(f.five < 1.0, "grid, phase %d/8: %.2f %% of game frames held 5 refreshes (late frames only)", ph, f.five);
        CHECK(f.fps > 29.95 && f.fps < 30.05, "grid, phase %d/8: %.3f fps", ph, f.fps);
        CHECK(f.held_gen1 == 0, "grid, phase %d/8: the swapchain held a burst's first image %u times", ph, f.held_gen1);
        g_seed = seed;
        model_out o = model(0, (uint64_t)ph * R120 / 8, 120, 1, 1);   // the chain before: the game's frame always waiting for this thread (measured: every image waited for the swapchain)
        lat_f += f.lat_ms / 8; lat_o += o.lat_ms / 8; fps_o += o.fps / 8; five_o += o.five / 8;
        CHECK(o.lat_ms > f.lat_ms + 8, "phase %d/8: the chain before %.1f ms, the grid %.1f", ph, o.lat_ms, f.lat_ms);
    }
    CHECK(fps_o < 29.9 && five_o > 3, "the chain before should run slow (as measured on a phone): %.2f fps, %.1f %% at 5 refreshes", fps_o, five_o);
    printf("x3, 30 fps, 120 Hz, 8 phases: first generated image queued to the game's image shown %.1f ms with the grid, %.1f ms with the chain before (%.2f fps, %.1f %% of frames at 5 refreshes)\n",
           lat_f, lat_o, fps_o, five_o);
}

// vkgrid_fg_slow: a game that does not keep its declared period, counted once a game frame; never for a whole hold or a declared period of no whole number
static void slow_count(void) {
    CHECK(vkgrid_fg_slow(3, 40000000 / 3, 3, P30, R120) == 4, "x3, 25 fps under a 30 fps limit: counts");
    CHECK(vkgrid_fg_slow(3, P30 / 3, 3, P30, R120) == 0, "x3 at 30 fps: the declared period is kept");
    CHECK(vkgrid_fg_slow(3, 34400000 / 3, 3, P30, R120) == 0, "x3, the interval the full swapchain lengthened to 34.4 ms: kept (the loop is not followed)");
    CHECK(vkgrid_fg_slow(3, 40000000 / 4, 4, P30, R120) == 4, "x4, 25 fps under 30: counts");
    CHECK(vkgrid_fg_slow(3, 37000000 / 4, 4, P30, R120) == 0, "x4 at 27 fps: its hold is whole (the grid as before)");
    CHECK(vkgrid_fg_slow(3, 40000000 / 3, 3, 40000000, R120) == 0, "a declared 25 fps (4.8 refreshes): none to keep");
    CHECK(vkgrid_fg_slow(3, 40000000 / 3, 3, P30, 0) == 0 && vkgrid_fg_slow(3, 40000000 / 3, 0, P30, R120) == 0, "no refresh, no images");
}

// The slow count's tolerance (vkgrid_fg_slow_tol): x3 under a 30 fps limit at 120 Hz, a game at 28.8 fps is slow at 0 and not at 15; at 29.8 fps not at
// either (the 98 %); the path with bit 2 (tolerance 0) the unrounded chain from the 8th such frame; with bit 1 alone (tolerance 15) the even sharing
static void slow_tol(void) {
    const uint64_t p288 = 1000000000ull * 10 / 288, p298 = 1000000000ull * 10 / 298;
    CHECK(vkgrid_fg_slow_tol(0, p288 / 3, 3, P30, R120, 15) == 0, "x3 at 28.8 fps, tolerance 15: not slow (the blind range)");
    CHECK(vkgrid_fg_slow_tol(0, p288 / 3, 3, P30, R120, 0) == 1, "x3 at 28.8 fps, tolerance 0: slow");
    CHECK(vkgrid_fg_slow_tol(0, p298 / 3, 3, P30, R120, 0) == 0, "x3 at 29.8 fps, tolerance 0: not slow");
    CHECK(vkgrid_fg_slow_tol(0, P30 / 3, 3, P30, R120, 0) == 0, "x3 at 30 fps, tolerance 0: not slow");
    CHECK(vkgrid_fg_slow_tol(2, p288 / 3, 3, P30, R120, 99) == vkgrid_fg_slow(2, p288 / 3, 3, P30, R120), "over 15: 15");
    for (int t = 1; t < 3; t++) {
        int mode = t == 2 ? 1 : 3;   // (t 1: tolerance 0 with bit 2; 2: 15 with bit 1 alone)
        vkfgfrac s = {0}; int unr = 0, uneven = 0;
        for (int k = 0; k < 20; k++)
            for (uint32_t j = 1; j <= 3; j++) {
                vkfgpath fp = vkgrid_fg_path(&s, p288 / 3, P30, R120, 3, j, mode, 98, 8, 8);
                if (k >= 8) { unr += fp.path == VKFG_UNROUNDED; uneven += fp.path == VKFG_UNEVEN; }
            }
        if (t == 1) CHECK(unr == 36 && uneven == 0, "tolerance 0 with bit 2: %d unrounded, %d even of 36", unr, uneven);
        else CHECK(uneven == 36 && unr == 0, "case %d (the tolerance as before): %d even, %d unrounded of 36", t, uneven, unr);
    }
}

// vkgrid_next_frac: never two images on one point, never one before the lead, a late image the first point it can have; the chain's points average the hold;
// a frame on either path after a frame on the other keeps the one-refresh gap (the shared last point)
static void frac_chain(void) {
    const uint64_t r = R120, A = 1000000000ull, lead = DEADLINE + MARGIN;
    vkgrid g = {0}; uint64_t now = A, prev = 0, first_t = 0, t = 0; unsigned twice = 0, early = 0, late_n = 0, n = 0;
    for (int i = 0; i < 200000; i++) {
        uint64_t hold = r + rnd() % (2 * r);   // 1-3 refreshes, any fraction
        int late = 0, path = rnd() % 3;
        t = path ? vkgrid_next_frac(&g, A, r, hold, now, lead, &late) : vkgrid_next_steps(&g, A, r, 1 + rnd() % 3, now, lead, &late);
        CHECK(t, "no point (%d)", i);
        twice += prev && t < prev + r; early += t < now + lead; late_n += late;
        if (late) CHECK(t == vkpanel_up(A, r, now + lead), "a late image not at the first point it can have");
        prev = t; now = rnd() % 4 ? t - lead - rnd() % r : t + rnd() % (2 * r);   // (the thread mostly in time for the next point, now and then late)
    }
    CHECK(twice == 0 && early == 0, "%u images a refresh after the one before or less, %u before the lead", twice, early);
    CHECK(late_n > 1000, "the late path taken %u times only", late_n);
    // a steady chain (the thread always well ahead): 1.2 refreshes an image gives 6 refreshes for 5 images, held 1 or 2
    g = (vkgrid){0}; now = A; n = 0; unsigned two = 0, other = 0;
    for (int i = 0; i < 1000; i++) {
        uint64_t x = vkgrid_next_frac(&g, A, r, r * 6 / 5, now, lead, NULL);
        if (i == 100) first_t = x;
        if (i > 100) { uint64_t d = (x - t + r / 2) / r; two += d == 2; other += d != 1 && d != 2; n++; }
        t = x; now = x - lead - r;   // (queued a refresh before it must be)
    }
    CHECK(other == 0 && two * 5 > n * 9 / 10 && two * 5 < n * 11 / 10, "1.2 refreshes an image: %u held 2 of %u, %u held neither 1 nor 2", two, n, other);
    CHECK((t - first_t + r / 2) / r * 5 == 899ull * 6 || (t - first_t + r / 2) / r * 5 + 6 > 899ull * 6, "1.2 refreshes an image: %llu refreshes for 899", (unsigned long long)((t - first_t) / r));
    CHECK(vkgrid_next_frac(&g, A, r, r - 1, now, lead, NULL) == 0 && g.last == 0, "a hold under a refresh: no grid, the chain ends");
}

// The present thread at any rate: the game ready at its own times (periods[k % np]), its declared period decl (the frame limit's), the decision present_one makes
// with the switch on (vkgrid_fg_slow once a game frame at its first image, vkgrid_fg_steps, else vkgrid_next_frac at 98 %, else the chain of desired times), or the
// chain of desired times alone (frac 0, outside the hold's tolerance as before). Counts images that would share a refresh (the compositor drops the first)
typedef struct { double fps, lat_ms; unsigned same_refresh, late, frac_frames, frames; } model2_out;
static model2_out model2(int frac, uint32_t N, uint64_t r, uint64_t decl, const uint64_t *periods, unsigned np, uint64_t phase, int seconds) {
    const uint64_t V0 = 1000000000ull + phase;
    uint64_t shown[4] = {0}, nimg = 0, t = V0, last_desired = 0, take_prev = 0, prev_shown = 0, real_prev = 0, real_first = 0, C = 0;
    double ema = 0; vkgrid g = {0}; vkfgfrac fs = {0}; model2_out o = {0}; uint64_t lat_sum = 0; unsigned lat_n = 0, spans = 0;
    int frames = (int)((uint64_t)seconds * 1000000000ull / periods[0]);
    for (int k = 0; k < frames; k++) {
        uint64_t ready = V0 + 5000000 + C + rnd() % 1000000; C += periods[k % np];
        uint64_t take = t > ready ? t : ready;
        if (take_prev) { double iv = (double)(take - take_prev); ema = ema > 0 ? ema + (iv - ema) * 0.25 : iv; }
        take_prev = take;
        double interval = ema > (double)decl ? ema : (double)decl, h = interval / N, w = (double)(uint64_t)(h / r + 0.5);
        if (w >= 1 && h / r - w < 0.15 && w - h / r < 0.15) h = w * r;
        uint64_t hold = (uint64_t)h; uint32_t whole = vkpanel_hold(hold, r);
        t = take; uint64_t gen1_q = 0; int fr_frac = 0;
        for (uint32_t j = 1; j <= N; j++) {
            uint64_t gate = nimg >= 3 ? shown[(nimg - 3) % 4] - r + 500000 + rnd() % 1900000 : 0;
            if (gate > t) t = gate;
            uint64_t q = t, want = 0, p = 0; int late = 0;
            if (frac) {
                vkfgpath fp; p = v2_place(&g, &fs, V0, r, hold, decl, N, j, q, DEADLINE + MARGIN, 3, 98, &late, &fp);
                fr_frac |= fp.path == VKFG_UNROUNDED; o.late += late;
            } else p = vkgrid_next_steps(&g, V0, r, whole, q, DEADLINE + MARGIN, &late);
            if (p) { want = p - r / 2; last_desired = 0; }
            else { want = last_desired ? last_desired + (hold > r ? hold : r) : q; if (want < q) want = q; last_desired = want; want -= r / 2; }
            uint64_t at = want > q + DEADLINE ? want : q + DEADLINE, v = vkpanel_up(V0, r, at);
            if (v <= prev_shown) { o.same_refresh += k >= 60; v = prev_shown; }
            prev_shown = v; shown[nimg % 4] = v; nimg++;
            if (j == 1) gen1_q = q;
            if (j == N) {
                if (k >= 60) { lat_sum += v - gen1_q; lat_n++; if (real_prev) spans++; if (!real_first) real_first = v; }
                real_prev = v;
            }
            t = q + 280000 + rnd() % 270000 + (j < N ? 150000 : 0);
        }
        o.frac_frames += fr_frac && k >= 60;
    }
    o.frames = spans; o.lat_ms = lat_n ? lat_sum / 1e6 / lat_n : 0; o.fps = spans ? spans / ((real_prev - real_first) / 1e9) : 0;
    return o;
}

static void present_model2(void) {
    static const uint64_t p25[] = {40000000}, p27[] = {37037037}, p30[] = {P30}, alt[] = {P30, 40000000}, p45[] = {22222222};
    struct { const char *name; uint32_t N; uint64_t r, decl; const uint64_t *p; unsigned np; double fps; } c[] = {
        {"x4, 120 Hz, 25 fps under a 30 fps limit", 4, R120, P30, p25, 1, 25.0},
        {"x3, 120 Hz, 25 fps under a 30 fps limit", 3, R120, P30, p25, 1, 25.0},
        {"x2, 120 Hz, 27 fps under a 30 fps limit", 2, R120, P30, p27, 1, 27.0},
        {"x3, 120 Hz, 30 and 25 fps frame by frame", 3, R120, P30, alt, 2, 27.27},
        {"x4, 120 Hz, a 25 fps limit", 4, R120, 40000000, p25, 1, 25.0},
        {"x3, 144 Hz, 30 fps", 3, R144, P30, p30, 1, 30.0},
        {"x4, 144 Hz, 30 fps", 4, R144, P30, p30, 1, 30.0},
        {"x2, 120 Hz, a 45 fps limit", 2, R120, 22222222, p45, 1, 45.0},
    };
    for (unsigned k = 0; k < sizeof c / sizeof c[0]; k++) {
        double same_o = 0, lat = 0, lat_o = 0, fps = 0; unsigned same = 0, fr = 0, n = 0;
        for (int ph = 0; ph < 4; ph++) {
            model2_out f = model2(1, c[k].N, c[k].r, c[k].decl, c[k].p, c[k].np, (uint64_t)ph * c[k].r / 4, 60);
            model2_out o = model2(0, c[k].N, c[k].r, c[k].decl, c[k].p, c[k].np, (uint64_t)ph * c[k].r / 4, 60);
            same += f.same_refresh; fr += f.frac_frames; n += f.frames; lat += f.lat_ms / 4; fps += f.fps / 4; same_o += o.same_refresh / 4.0; lat_o += o.lat_ms / 4;
        }
        CHECK(same == 0, "%s: %u images in a refresh already taken with the switch on", c[k].name, same);
        CHECK(fps > c[k].fps * 0.995 && fps < c[k].fps * 1.005, "%s: %.2f fps, the game's %.2f", c[k].name, fps, c[k].fps);
        printf("%s: switch on %.0f %% of game frames on the unrounded chain, 0 images dropped, %.2f fps, first generated image queued to the game's image shown %.1f ms; "
               "as before %.0f images a minute dropped, %.1f ms\n", c[k].name, 100.0 * fr / (n ? n : 1), fps, lat, same_o, lat_o);
    }
}

// Defect A: x2 and x4 compared with the code before over SEQUENCES of images, not call by call: the game at 30 fps with hitches (one interval of 40-150 ms
// now and then, which takes the smoothed interval and the hold out of its tolerance for a few frames), the thread's times as they come. The hold is the one
// vka_framegen.c makes (lsfg_pacer's 0.25 average, at least the period, a whole number within 0.15). Before: vkgrid_next_deadline, else the chain of desired times
// (last 0). Expected: the same point, lateness and last point for every image. Then slow episodes (8 frames or more at 40-45 ms): differences only from the 8th slow
// frame to the restart after them (and the 60 frames watched after it)
static void sequences(void) {
    const uint64_t A = 1000000000ull, lead = DEADLINE + MARGIN;
    for (int slowtest = 0; slowtest < 2; slowtest++) {
        unsigned long imgs = 0, diff = 0, outside = 0, nonwhole = 0, slowrule = 0; long last_slow_end = -1000, last_rule = -1000;
        for (int run = 0; run < 40; run++) {
            uint32_t n = run % 2 ? 2 : 4; vkgrid go = {0}, gn = {0}; vkfgfrac fs = {0}; double ema = 0; uint64_t now = A + rnd() % R120; int slow_left = 0;
            for (long f = 0; f < 25000; f++) {
                double iv = P30 + (rnd() % 1000) * 1000.0;
                if (rnd() % 150 == 0) iv = 40000000.0 + (rnd() % 110) * 1000000.0;                           // a hitch
                if (slowtest && !slow_left && rnd() % 400 == 0) slow_left = 8 + rnd() % 90;                  // a slow episode
                if (slow_left) { iv = 40000000.0 + (rnd() % 5000000); if (!--slow_left) last_slow_end = f; }
                ema = iv > 1e8 ? 0 : ema > 0 ? ema + (iv - ema) * 0.25 : iv;
                double interval = ema > P30 ? ema : P30, h = interval / n, x = h / R120, w = (double)(uint64_t)(x + 0.5);
                if (w >= 1 && (x > w ? x - w : w - x) <= 0.15) h = w * R120;
                uint64_t hold = (uint64_t)h; nonwhole += !vkpanel_hold(hold, R120);
                for (uint32_t j = 1; j <= n; j++) {
                    now += rnd() % 4 ? rnd() % 2000000 : rnd() % 30000000;
                    int la = 0, lb = 0;
                    uint64_t a = old_next_deadline(&go, A, R120, hold, now, lead, &la);
                    uint64_t b = v2_place(&gn, &fs, A, R120, hold, P30, n, j, now, lead, 3, 98, &lb, NULL);
                    imgs++;
                    if (j == 1 && fs.slow >= 8) last_rule = f;   // (the rule's own slow episodes: two hitches close together keep the hold off its whole number 8 frames)
                    if (a != b || la != lb || go.last != gn.last) { diff++; if (f - last_rule <= 70) slowrule++; else outside += f - last_slow_end > 120 && !slow_left; }
                }
                now += (uint64_t)iv - (now % 1000);   // (the next frame about a period on)
            }
        }
        CHECK(outside == 0, "x2/x4 sequences%s: %lu images differ from before away from a slow episode", slowtest ? " with slow episodes" : " with hitches", outside);
        printf("x2/x4 sequences%s: %lu images, %lu with a hold off its whole number, %lu different from before, all within 70 frames of %s\n", slowtest ? " with slow episodes" : " with hitches",
               imgs, nonwhole, diff, slowtest ? "a slow episode" : "8 slow frames in a row (two hitches close together)");
        if (!slowtest) CHECK(slowrule == diff, "hitches: %lu differences, %lu of them by the slow rule", diff, slowrule);
    }
}

// A model with the game's back-pressure: the frame limiter on a fixed 33.3 ms grid, the game no more than 8 frames ahead of the present thread
// (the present queue, vka_present.c PQ), lsfg_pacer's average with its burst rule and its reset over 100 ms (1 s without generated images), the refresh cap, the
// swapchain (an image queued at the latch of the image three before plus 0.5-2.4 ms), the compositor. One hitch, or one slow episode, at 10 s. dec 0: the code before
// (vkgrid_next_deadline), 1: this one (v2_place). Latency: the game's frame ready to its own image shown; base before the event, after: from 3 s after its end
// fb_spike_ns / fb_spike_every: the game's frame late by that much one frame in that many, at random (SPIKE, SPIKE_EVERY). sp5: the game's own
// images on screen for 5 refreshes or more (a late frame); sp3: for 3 or fewer (the frame after a late one)
typedef struct { unsigned drops, sp3, sp5; double base, after, all; uint64_t sum; } fb_out;
// fb_var_ns: the slow frames' period (slowp) is slowp +- up to that, at random (a game near the hold's tolerance: the restart's rules); fb_lead: the lead,
// DEADLINE + MARGIN unless set (a low automatic margin)
static uint64_t fb_spike_ns, fb_var_ns, fb_lead; static unsigned fb_spike_every;
static fb_out feedback(int dec, int N, uint64_t r, uint64_t hitch_ns, int slown, uint64_t slowp) {
    enum { K = 1300, Q = 8, S = 4 }; static uint64_t G[K], take[K]; uint64_t shown[16] = {0}; unsigned long nimg = 0; fb_out o = {0};
    uint64_t sd = g_seed; g_seed = 0x1234567ull;
    const uint64_t V0 = 1000000000ull, P = P30; vkgrid g = {0}; vkfgfrac fs = {0};
    uint64_t tfree = V0, prev_shown = 0, last_desired = 0, take_prev = 0, stable_until = 0, jit_prev = 0, prev_real = 0; double ema = 0, bs = 0, as = 0, ls = 0; unsigned bn = 0, an = 0, ln = 0;
    t_restarts = 0;
    int kh = 300; const uint64_t lead = fb_lead ? fb_lead : DEADLINE + MARGIN;
    for (int k = 0; k < K; k++) {
        uint64_t sv = slowp; if (fb_var_ns) sv = slowp - fb_var_ns + rnd() % (2 * fb_var_ns);
        uint64_t rel = k >= Q ? take[k - Q] : 0, work = k ? G[k - 1] - (G[k - 1] > jit_prev ? jit_prev : 0) + (k > kh && k <= kh + slown ? sv : 0) : 0;
        uint64_t gt = V0 + 5000000 + (uint64_t)k * P; if (k && G[k - 1] + 1 > gt) gt = V0 + 5000000 + ((G[k - 1] - V0 - 5000000) / P + 1) * P;
        gt = gt < rel ? rel : gt; gt = gt < work ? work : gt;
        uint64_t jit = rnd() % 1000000; if (fb_spike_every && rnd() % fb_spike_every == 0) jit += fb_spike_ns; jit_prev = jit; gt += jit; if (k == kh) gt += hitch_ns;
        G[k] = gt; uint64_t tk = tfree > gt ? tfree : gt; take[k] = tk;
        int ng = N - 1;
        if (take_prev) { double iv = (double)(tk - take_prev);
            if (ema > 0 && iv < ema / 3) ng = 0;
            else if (iv > 100000000.0) { ema = 0; stable_until = tk + 1000000000ull; ng = 0; }
            else if (tk < stable_until) ng = 0;
            else ema = ema > 0 ? ema + (iv - ema) * 0.25 : iv; }
        take_prev = tk; if (!ema) ng = 0;
        { double nr = (ema > P ? ema : P) / (double)r; int fit = nr < 1.9 ? 0 : (int)(nr + 0.1) - 1; if (ng > fit) ng = fit; }
        double interval = ema > (double)P ? ema : (double)P, h = ng ? interval / (ng + 1) : (double)P;
        if (ng) { double x = h / r, w = (double)(uint64_t)(x + 0.5); if (w >= 1 && (x > w ? x - w : w - x) <= 0.15) h = w * r; }
        uint64_t t = tk; int nn = ng + 1;
        for (int j = 1; j <= nn; j++) {
            uint64_t gate = nimg >= (unsigned)(S - 1) ? shown[(nimg - (S - 1)) % 16] - r + 500000 + rnd() % 1900000 : 0;
            if (gate > t) t = gate;
            uint64_t q = t, period = (uint64_t)h, want, pt; int late = 0; if (period < r) period = r;
            pt = dec ? v2_place(&g, &fs, V0, r, period, P, (uint32_t)nn, (uint32_t)j, q, lead, 3, 98, &late, NULL) : old_next_deadline(&g, V0, r, period, q, lead, &late);
            if (pt) { want = pt - r / 2; last_desired = 0; }
            else { want = last_desired ? last_desired + period : q; if (want < q) want = q; last_desired = want; want -= r / 2; }
            uint64_t at = want > q + DEADLINE ? want : q + DEADLINE, v = vkpanel_up(V0, r, at);
            if (v <= prev_shown) { o.drops++; v = prev_shown; }
            prev_shown = v; shown[nimg % 16] = v; nimg++; o.sum = o.sum * 31 + v;
            if (j == nn && nn > 1) { if (k > 60 && prev_real) { uint64_t sp = (v - prev_real + r / 2) / r; o.sp3 += sp <= 3; o.sp5 += sp >= 5; } prev_real = v; }
            if (j == nn) { double l = (v - G[k]) / 1e6; if (k > 60 && k < kh) { bs += l; bn++; } if (k > kh + slown + 90) { as += l; an++; } if (k > 60) { ls += l; ln++; } }
            t = q + 280000 + rnd() % 270000 + (j < nn ? 150000 : 0);
        }
        tfree = t;
    }
    g_seed = sd; o.base = bn ? bs / bn : 0; o.after = an ? as / an : 0; o.all = ln ? ls / ln : 0;
    return o;
}
static void feedback_cases(void) {
    // x2, x4 with a hitch: the same images as before, image for image
    for (int N = 2; N <= 4; N += 2)
        for (uint64_t hz = 0; hz <= 150000000; hz += 10000000) {
            fb_out a = feedback(0, N, R120, hz, 0, 0), b = feedback(1, N, R120, hz, 0, 0);
            CHECK(a.sum == b.sum && a.drops == b.drops, "x%d, hitch %llu ms: not the images of before (%u / %u dropped, latency after %.1f / %.1f)", N, (unsigned long long)(hz / 1000000), a.drops, b.drops, a.after, b.after);
        }
    // x3 with a hitch: at most 3 images dropped. A hitch of 30 ms or more makes the frames after it slow for the slow count at tolerance 0: the unrounded chain,
    // then the restart, which takes the hitch's lateness back (back to its base). A shorter one (10, 20 ms) keeps its lateness, one or two refreshes, for good: the
    // chain only moves later, as the whole grid's. The chain before drops ~180 a minute here (the regime the model falls in)
    for (uint64_t hz = 0; hz <= 90000000; hz += 10000000) {
        fb_out b = feedback(1, 3, R120, hz, 0, 0);
        CHECK(b.drops <= 3 && b.after < b.base + (hz >= 30000000 ? 1.0 : hz / 1e6 + 1.0), "x3, hitch %llu ms: %u dropped, %.1f ms after for %.1f before", (unsigned long long)(hz / 1000000), b.drops, b.after, b.base);
        printf("x3, hitch %llu ms: %u dropped, %.1f ms after (base %.1f)\n", (unsigned long long)(hz / 1000000), b.drops, b.after, b.base);
    }
    // 3 s slower (22, 25, 27.8 fps) then 30 fps again: back to the base (the restart leaving the unrounded chain), a few images dropped then;
    // no worse than before (x4 at 27.8 fps stays in its hold's tolerance: the whole grid as before, its lateness kept)
    const uint64_t sp[] = {45454545, 40000000, 36000000};
    for (int N = 2; N <= 4; N++)
        for (int i = 0; i < 3; i++) {
            fb_out a = feedback(0, N, R120, 0, (int)(3000000000ull / sp[i]), sp[i]), b = feedback(1, N, R120, 0, (int)(3000000000ull / sp[i]), sp[i]);
            CHECK(b.after < (a.after > b.base ? a.after : b.base) + 1.0 && b.drops <= 15, "x%d, 3 s at %.1f fps: %.1f ms after for %.1f before (%.1f with the code before), %u dropped", N, 1e9 / sp[i], b.after, b.base, a.after, b.drops);
            printf("x%d, 3 s at %.1f fps then 30: before %u dropped, %.1f ms after (base %.1f); now %u dropped, %.1f ms after (base %.1f)\n", N, 1e9 / sp[i], a.drops, a.after, a.base, b.drops, b.after, b.base);
        }
}

// x3 in the model with the game's spikes (10-20 ms, one frame in 30-300): nothing dropped
static void spikes(void) {
    const unsigned sk[][2] = {{10, 60}, {12, 45}, {15, 90}, {20, 60}, {10, 30}, {20, 30}, {10, 150}, {10, 300}};
    for (unsigned i = 0; i < sizeof sk / sizeof *sk; i++) {
        fb_spike_ns = sk[i][0] * 1000000ull; fb_spike_every = sk[i][1];
        fb_out a = feedback(1, 3, R120, 0, 0, 0);
        printf("x3, %u ms spikes one frame in %u: %u frames of 5+ refreshes, %.1f ms; %u dropped\n", sk[i][0], sk[i][1], a.sp5, a.all, a.drops);
        CHECK(a.drops == 0, "spikes %u/%u: %u dropped", sk[i][0], sk[i][1], a.drops);
    }
    fb_spike_ns = 0; fb_spike_every = 0;
}

// The restart's rules (vka_present.c, with the unrounded chain): the unrounded chain is left after 8 game frames in a row that keep the period (leave),
// not at the first one. The rules: x4 slow 12 frames then back at 30 fps, kept 7 more frames at a hold of one refresh (98 % of it would be under one), then one
// restart to the whole grid at the 8th; one frame in the tolerance among slow ones: no restart at all (one with leave 0, as before); bit 2 off, no leave; a change of the
// number of images ends it. The lead a restart and a start-over take (again): never under it, the chain's points unchanged when it is the lead
static void restart_rules(void) {
    vkfgfrac s = {0}; vkfgpath p; int unr = 0, rs = 0, at = -1;
    for (int f = 0; f < 30; f++) for (uint32_t j = 1; j <= 4; j++) {
        p = vkgrid_fg_path(&s, f < 12 ? 10000000 : P30 / 4, P30, R120, 4, j, 3, 98, 8, 8);
        if (j == 1) { unr += p.path == VKFG_UNROUNDED; rs += p.restart; if (p.restart) at = f; if (f >= 12 && f < 19) CHECK(p.path == VKFG_UNROUNDED && p.fhold == R120, "x4 back at 30 fps, frame %d: path %d hold %llu (kept at a refresh)", f, p.path, (unsigned long long)p.fhold); }
        if (j > 1 && f >= 12 && f < 19) CHECK(p.path == VKFG_UNROUNDED, "x4 back at 30 fps, frame %d image %u: path %d", f, j, p.path);
    }
    CHECK(unr == 12 && rs == 1 && at == 19, "x4 slow 12 frames then 30 fps, leave 8: %d frames on the unrounded chain (12), %d restarts at frame %d (1 at 19, the 8th at 30 fps)", unr, rs, at);
    for (int leave = 0; leave <= 8; leave += 8) {
        s = (vkfgfrac){0}; rs = 0; int chain = 0;
        for (int f = 0; f < 60; f++) for (uint32_t j = 1; j <= 4; j++) {   // x4 at 25 fps (hold 10 ms), the average in the tolerance (9.5 ms, rounded by the pacer: 8.33) at frame 30
            p = vkgrid_fg_path(&s, f == 30 ? R120 : 10000000, P30, R120, 4, j, 3, 98, 8, leave);
            if (j == 1) { rs += p.restart; chain += f > 8 && p.path == VKFG_CHAIN; }
        }
        if (leave) CHECK(rs == 0 && chain == 0, "x4 25 fps, one frame in the tolerance, leave 8: %d restarts, %d frames on the chain of desired times (0, 0)", rs, chain);
        else CHECK(rs == 1 && chain == 7, "x4 25 fps, one frame in the tolerance, leave 0 (as before): %d restarts, %d frames on the chain of desired times (1, 7)", rs, chain);
    }
    s = (vkfgfrac){0};   // bit 1 alone: never on the unrounded chain, nothing kept
    for (int f = 0; f < 20; f++) for (uint32_t j = 1; j <= 4; j++) { p = vkgrid_fg_path(&s, f < 12 ? 10000000 : P30 / 4, P30, R120, 4, j, 1, 98, 8, 8); CHECK(p.path != VKFG_UNROUNDED && !p.restart, "bit 1 alone: path %d restart %d", p.path, p.restart); }
    s = (vkfgfrac){0}; rs = 0;   // x4 slow, then x3 (another number of images): not kept, the restart at once
    for (int f = 0; f < 14; f++) { uint32_t n = f < 12 ? 4 : 3; for (uint32_t j = 1; j <= n; j++) { p = vkgrid_fg_path(&s, f < 12 ? 10000000 : P30 / 3, P30, R120, n, j, 3, 98, 8, 8); if (j == 1) rs += p.restart; if (f == 12) CHECK(p.path != VKFG_UNROUNDED, "n 4 -> 3: kept on the unrounded chain (image %u)", j); } }
    CHECK(rs == 1, "n 4 -> 3: %d restarts (1)", rs);
    {   // vkgrid_next_frac_lead: a start-over at the first point after now + again; again at or under the lead: vkgrid_next_frac's points
        const uint64_t A = 1000000000ull, r = R120, lead = DEADLINE, ag = DEADLINE + MARGIN; vkgrid a = {0}, b = {0}; uint64_t now = A + 123456; unsigned starts = 0;
        for (int i = 0; i < 200000; i++) {
            now += rnd() % 3 ? 9000000 + rnd() % 2000000 : rnd() % 30000000; int la = 0, lb = 0;
            uint64_t hold = r + rnd() % (2 * r), x = vkgrid_next_frac_lead(&a, A, r, hold, now, lead, ag, &la), y = vkgrid_next_frac(&b, A, r, hold, now, lead, &lb);
            CHECK(x >= now + lead, "a point before the lead (%d)", i);
            if (la || i == 0) { starts++; CHECK(x >= now + ag && x < now + ag + r, "a start-over at %lld ns from now (again %llu)", (long long)(x - now), (unsigned long long)ag); }
            if (i == 0 || la) b = a;   // (the same chain after a start-over, to compare the points between them)
            else if (!lb) CHECK(x == y, "between start-overs: %llu, not vkgrid_next_frac's %llu", (unsigned long long)x, (unsigned long long)y);
        }
        CHECK(starts > 1000, "start-overs: %u", starts);
        vkgrid c = {0}, d = {0}; now = A;
        for (int i = 0; i < 100000; i++) { now += rnd() % 25000000; uint64_t hold = r + rnd() % (2 * r); int lc = 0, ld = 0;
            CHECK(vkgrid_next_frac_lead(&c, A, r, hold, now, ag, lead, &lc) == vkgrid_next_frac(&d, A, r, hold, now, ag, &ld) && lc == ld && c.last == d.last && c.c == d.c, "again under the lead: not vkgrid_next_frac (%d)", i); }
    }
}
// The present thread with a game near the hold's tolerance (the model with the game's back-pressure, feedback): from 10 s on, x4 at 25 fps under a 30 fps
// limit (39.5 ms +- 3 a frame) and x2 at 27 fps (36.5 +- 3): restarts, images dropped and latency with the restart's rules off (t_rsw 0: the unrounded chain left at the first frame) and on, at the
// fixed margin and at a margin of 0 (a learnt margin gone low). Expected: far fewer restarts, fewer images dropped, latency within 5 ms (x2 at 27.4 fps: +4, the unrounded chain kept where the whole grid had its frames in the tolerance); with the margin at 0 the
// start-overs at the fixed margin. And a game that comes back to 30 fps after 3 s slower: as before (feedback_cases), within 3 images
static void restart_edge(void) {
    const struct { int N; uint64_t p; } c[] = {{4, 39500000}, {2, 36500000}, {4, 40500000}, {2, 37500000}};
    for (unsigned i = 0; i < sizeof c / sizeof *c; i++)
        for (int m = 0; m < 2; m++) {
            fb_var_ns = 3000000; fb_lead = m ? DEADLINE : 0; t_again = m ? DEADLINE + MARGIN : 0;
            t_rsw = 0; fb_out a = feedback(1, c[i].N, R120, 0, 2000, c[i].p); unsigned ra = t_restarts;
            t_rsw = 1; fb_out b = feedback(1, c[i].N, R120, 0, 2000, c[i].p); unsigned rb = t_restarts;
            printf("x%d at %.1f fps (+-3 ms), margin %s: left at the first frame %u restarts, %u dropped, %.1f ms; after 8 frames %u restarts, %u dropped, %.1f ms (33 s)\n",
                   c[i].N, 1e9 / c[i].p, m ? "0" : "3 ms", ra, a.drops, a.all, rb, b.drops, b.all);
            CHECK(rb * 5 <= ra + 1 && b.drops <= a.drops && b.all <= a.all + 5.0, "x%d %.1f fps margin %d: restarts %u -> %u, dropped %u -> %u, %.1f -> %.1f ms", c[i].N, 1e9 / c[i].p, m, ra, rb, a.drops, b.drops, a.all, b.all);
        }
    fb_var_ns = 0; fb_lead = 0; t_again = 0;
    const uint64_t sp[] = {45454545, 40000000, 36000000};
    for (int N = 2; N <= 4; N++)
        for (int i = 0; i < 3; i++) {
            t_rsw = 0; fb_out a = feedback(1, N, R120, 0, (int)(3000000000ull / sp[i]), sp[i]); t_rsw = 1; fb_out b = feedback(1, N, R120, 0, (int)(3000000000ull / sp[i]), sp[i]);
            CHECK(b.drops <= a.drops + 3 && b.after <= a.after + 1.0, "x%d, 3 s at %.1f fps then 30: %u dropped, %.1f ms after (%u, %.1f with RESTART=0)", N, 1e9 / sp[i], b.drops, b.after, a.drops, a.after);
        }
    t_rsw = 1;
}

// DM_VK_FG_GRID_FRAC=0, the default: present_one's block (v2_place with mode 0) is the code before (vkgrid_next_deadline) image for image,
// for every hold, whole or not: x2, x3 and x4 on 60, 90, 120 and 144 Hz, the game at 30 fps with hitches and slow episodes (nothing on the new paths, no restart)
static void default_off(void) {
    const uint64_t A = 1000000000ull, lead = DEADLINE + MARGIN, rs[4] = {R60, R90, R120, R144};
    unsigned long imgs = 0, diff = 0, other = 0, nonwhole = 0; int keep_rsw = t_rsw;
    for (int run = 0; run < 96; run++) {
        t_rsw = run >= 48; t_again = run % 2 ? DEADLINE + MARGIN + 2000000 : 0;   // (the restart's rules off and on, and its lead: nothing without the switch)
        uint32_t n = 2 + (uint32_t)(run % 3); uint64_t r = rs[(run / 3) % 4]; vkgrid go = {0}, gn = {0}; vkfgfrac fs = {0}; double ema = 0; uint64_t now = A + rnd() % r; int slow_left = 0;
        for (long f = 0; f < 6000; f++) {
            double iv = P30 + (rnd() % 1000) * 1000.0;
            if (rnd() % 150 == 0) iv = 40000000.0 + (rnd() % 110) * 1000000.0;
            if (!slow_left && rnd() % 400 == 0) slow_left = 8 + rnd() % 90;
            if (slow_left) { iv = 40000000.0 + (rnd() % 5000000); slow_left--; }
            ema = iv > 1e8 ? 0 : ema > 0 ? ema + (iv - ema) * 0.25 : iv;
            double interval = ema > P30 ? ema : P30, h = interval / n, x = h / r, w = (double)(uint64_t)(x + 0.5);
            if (w >= 1 && (x > w ? x - w : w - x) <= 0.15) h = w * r;
            uint64_t hold = (uint64_t)h; nonwhole += !vkpanel_hold(hold, r);
            for (uint32_t j = 1; j <= n; j++) {
                now += rnd() % 4 ? rnd() % 2000000 : rnd() % 30000000;
                int la = 0, lb = 0; vkfgpath p;
                uint64_t a = old_next_deadline(&go, A, r, hold, now, lead, &la);
                uint64_t b = v2_place(&gn, &fs, A, r, hold, P30, n, j, now, lead, 0, 98, &lb, &p);
                imgs++; diff += a != b || la != lb || go.last != gn.last;
                other += p.path == VKFG_UNEVEN || p.path == VKFG_UNROUNDED || p.restart || p.fhold || p.H;
            }
            now += (uint64_t)iv - (now % 1000);
        }
    }
    t_rsw = keep_rsw; t_again = 0;
    CHECK(diff == 0 && other == 0, "DM_VK_FG_GRID_FRAC=0: %lu of %lu images differ from the code before, %lu on a new path", diff, imgs, other);
    printf("DM_VK_FG_GRID_FRAC=0 (default): %lu images (%lu with a hold off its whole number), %lu different from the code before\n", imgs, nonwhole, diff);
}

int main(void) {
    steps(); same_chain(); integer_cases(); path_rules(); slow_count(); slow_tol(); frac_chain(); sequences(); present_model(); present_model2(); feedback_cases(); spikes(); restart_rules(); restart_edge(); default_off();
    if (fails) { printf("t_android_fgfrac: %d failed\n", fails); return 1; }
    printf("t_android_fgfrac: ok\n"); return 0;
}
