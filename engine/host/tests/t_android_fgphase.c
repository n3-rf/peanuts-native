// PEANUTS: DM_VK_FG_PHASE (engine/gfx/vk_android/vka_fgphase.h, with a fixed aim here): the frame limiter's phase held against the panel's grid with frame generation. A model of the loop
// as it runs on the phone: the limiter's tick (the two lines of hle_fpslock.c fps_limit_wait, copied below as they were and as they are), the hand-over to the
// present thread 0.8 ms later, four images a game frame on the chain of grid times (vka_panel.h vkgrid_next_deadline), the reading at the first generated image
// (vka_present.c reads the least over the whole burst, at the game's own image: the same here as long as the first image is the tightest, which it is in this
// model; vka_present.c's own reading is not run here) and the wait it asks of the next tick. Checked: it settles from any phase and from a chain one or two refreshes too far ahead, with no late image and every
// image one refresh after the last; it then asks for nothing more (dead band); it only ever waits; released, it asks for nothing until it has new readings; with
// the switch off (no wait asked) the limiter's lines give what they gave; a game with uneven frames gets more to spare and fewer late frames than the first ones
#include <stdio.h>
#include <stdint.h>
#include "../../gfx/vk_android/vka_panel.h"
#include "../../gfx/vk_android/vka_fgphase.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)
static uint32_t g_seed = 2026;
static uint32_t rnd(void) { g_seed = g_seed * 1664525u + 1013904223u; return g_seed >> 8; }

enum { R = 8333333, DEADLINE = 9333443, LEAD = DEADLINE + 3000000, AIM = 2500000 };

// hle_fpslock.c fps_limit_wait, from "if (next > now ..." on: as it was, and as it is with the wait ph (0 = nothing asked). Returns the time the game goes on at
static uint64_t tick_was(uint64_t *next, uint64_t now, uint64_t period) {
    if (*next > now && *next - now <= period) { now = *next; }
    *next = (*next > now || (*next && now - *next < period / 2) ? *next : now) + period;
    return now;
}
static uint64_t tick_is(uint64_t *next, uint64_t now, uint64_t period, uint64_t ph) {
    *next += ph;
    if (*next > now && *next - now <= period + ph) { now = *next; }
    *next = (*next > now || (*next && now - *next < period / 2) ? *next : now) + period;
    return now;
}

typedef struct {
    vkgrid g; vkfgphase p; uint64_t next, tick_prev, target_prev, pending; int on;   // pending: the wait asked at the last frame, taken at the next tick (vka_fg_phase_delay)
    // results
    uint64_t waited, wait_max; int late, late1, uneven, hurried, frames; int64_t spare_last; double lead_sum;
} sim;
// One game frame: jit_ns is how much later than usual the frame reaches the present thread. kick: refreshes added to the chain before the frame (a stale chain)
static void frame(sim *s, uint64_t anchor, int64_t jit_ns, int kick) {
    uint64_t ph = s->on ? s->pending : 0; s->pending = 0;
    uint64_t now = s->next ? s->next - 12000000 : anchor + 1000000;   // the game is done 12 ms before its tick
    uint64_t t = s->on ? tick_is(&s->next, now, 4 * R, ph) : tick_was(&s->next, now, 4 * R);
    if (s->tick_prev && t - s->tick_prev < 4ull * R) s->hurried++;
    s->tick_prev = t; s->waited += ph; if (ph > s->wait_max) s->wait_max = ph;
    if (kick) s->g.last += (uint64_t)kick * R;
    static const uint64_t after[4] = {0, 500000, 5000000, 10000000};   // the four images are queued this long after the first
    uint64_t t0 = (uint64_t)((int64_t)t + 800000 + jit_ns);
    for (int k = 0; k < 4; k++) {
        int late = 0; uint64_t tq = t0 + after[k], tg = vkgrid_next_deadline(&s->g, anchor, R, R, tq, LEAD, &late);
        if (s->target_prev && tg - s->target_prev != R) s->uneven++;
        s->target_prev = tg; s->late += late;
        if (late && s->on) vkfgphase_late(&s->p);
        if (!k) {
            int64_t spare = (int64_t)(tg - (tq + LEAD)); s->spare_last = spare; s->late1 += late; s->lead_sum += (double)(tg - tq);
            if (s->on) s->pending = vkfgphase_sample(&s->p, spare, late, AIM);
        }
    }
    s->frames++;
}

int main(void) {
    const uint64_t anchor = 50000000000ull;
    // the limiter's lines with nothing asked are the ones they were: the same tick and the same next time for early, on time, late and very late frames, and a first one
    { uint64_t a = 0, b = 0; int bad = 0;
      for (int i = 0; i < 200000; i++) {
          uint64_t period = (rnd() & 1) ? 4ull * R : 16666666, base = a ? a : 1000000000ull;
          uint64_t now = base - 20000000 + rnd() % 60000000;
          if (i % 997 == 0) { a = b = 0; }
          if (i % 1013 == 0) now = base + 300000000;
          uint64_t x = tick_was(&a, now, period), y = tick_is(&b, now, period, 0);
          if (x != y || a != b) bad++;
      }
      CHECK(!bad, "with no wait asked the limiter's lines differ from what they were in %d of 200000 ticks", bad); }

    // any phase of the tick against the grid; a chain as it starts, one refresh and two refreshes too far ahead (the state a late frame leaves for good)
    for (int kick = 0; kick <= 2; kick++) for (int ph = 0; ph < 17; ph++) {
        sim s = {0}; s.on = 1; s.next = anchor + 400 * (uint64_t)R + (uint64_t)ph * 520833;   // 1/16 refresh steps
        frame(&s, anchor, 0, 0); frame(&s, anchor, 0, kick);
        int64_t spare0 = 0; for (int i = 0; i < 400; i++) { frame(&s, anchor, 0, 0); if (!i) spare0 = s.spare_last; }
        int64_t goal = AIM, want_wait = spare0 > goal ? spare0 - goal : 0;
        CHECK(!s.late && s.uneven <= (kick ? 1 : 0) && !s.hurried, "kick %d phase %d: %d late, %d images not one refresh after the last, %d ticks early", kick, ph, s.late, s.uneven, s.hurried);
        if (spare0 > goal + VKFGP_BAND_NS)
            CHECK(s.spare_last >= goal && s.spare_last <= goal + VKFGP_BAND_NS + 1000, "kick %d phase %d: settles at %.3f ms to spare (aim %.3f, from %.3f)", kick, ph, s.spare_last / 1e6, goal / 1e6, spare0 / 1e6);
        else CHECK(s.spare_last == spare0 && !s.waited, "kick %d phase %d: under the aim (%.3f ms) nothing is asked: %.3f ms waited", kick, ph, spare0 / 1e6, s.waited / 1e6);
        CHECK(s.wait_max <= VKFGP_STEP_NS && (int64_t)s.waited <= want_wait && (int64_t)s.waited + VKFGP_BAND_NS + 1000 >= want_wait, "kick %d phase %d: waited %.3f ms in all (%.3f over the aim), %.3f at most a tick", kick, ph, s.waited / 1e6, want_wait / 1e6, s.wait_max / 1e6);
        // dead band: settled, nothing more is asked
        uint64_t w = s.waited; for (int i = 0; i < 2000; i++) frame(&s, anchor, 0, 0);
        CHECK(s.waited == w && !s.late, "kick %d phase %d: %.3f ms more asked once settled, %d late", kick, ph, (s.waited - w) / 1e6, s.late);
        // a chain two refreshes ahead takes about 2 refreshes / 0.25 ms = 67 frames, never more than 80 here
        if (kick == 2) { sim q = {0}; q.on = 1; q.next = s.next; frame(&q, anchor, 0, 0); frame(&q, anchor, 0, 2); int n = 0; while (n < 400 && q.spare_last > goal + VKFGP_BAND_NS + 1000) { frame(&q, anchor, 0, 0); n++; }
            CHECK(n <= 80 + VKFGP_WIN, "kick 2 phase %d: %d frames to settle", ph, n); }
    }
    // switch off: nothing is asked, the chain and the ticks are what they were (the same run, with and without the reading: off never reads)
    { sim a = {0}, b = {0}; a.next = b.next = anchor + 400ull * R + 3000000;
      for (int i = 0; i < 500; i++) { frame(&a, anchor, 0, i == 3); frame(&b, anchor, 0, i == 3); }
      CHECK(!a.waited && a.next == b.next && a.g.last == b.g.last && a.spare_last == b.spare_last && !a.p.n && !a.p.asked_all, "switch off: %.3f ms waited", a.waited / 1e6); }

    // released (another hold, a new swapchain, the panel moved): nothing is asked until VKFGP_WIN new readings are in, whatever they say; the growth of the aim stays
    { vkfgphase p = {0}; int asked = 0;
      for (int i = 0; i < 20; i++) asked += vkfgphase_sample(&p, 9000000, 0, AIM) != 0;
      CHECK(asked == 20 - (VKFGP_WIN - 1), "%d waits asked in 20 readings well over the aim", asked);
      vkfgphase_sample(&p, 9000000, 1, AIM); uint64_t bump = p.bump; p.key = 5;
      vkfgphase_release(&p); asked = 0;
      for (int i = 0; i < VKFGP_WIN - 1; i++) asked += vkfgphase_sample(&p, 9000000, 0, AIM) != 0;
      CHECK(!asked && !p.key && p.bump == bump && bump == VKFGP_BUMP_NS, "released: %d waits asked before %d new readings, growth %llu", asked, VKFGP_WIN, (unsigned long long)p.bump);
      CHECK(vkfgphase_sample(&p, 9000000, 0, AIM) == VKFGP_STEP_NS, "the reading that fills the window asks for a step");
      // a late image of any rank: the readings held are dropped
      vkfgphase_late(&p); CHECK(vkfgphase_sample(&p, 9000000, 0, AIM) == 0 && p.n == 1, "after a late image the readings start again (%u held)", p.n);
      // the aim grows by a step a late first image, to its bound, and shrinks after VKFGP_CALM frames without one
      vkfgphase q = {0}; for (int i = 0; i < 20; i++) vkfgphase_sample(&q, 1000000, 1, AIM);
      { vkfgphase o = {0}; for (int k = 0; k < 5; k++) { for (int i = 0; i < VKFGP_OFTEN; i++) vkfgphase_sample(&o, 1000000, 0, AIM); vkfgphase_sample(&o, 1000000, 1, AIM); }
        CHECK(!o.bump && o.late_all == 5, "late frames %d frames apart do not grow the aim: %llu", VKFGP_OFTEN, (unsigned long long)o.bump); }
      CHECK(q.bump == VKFGP_BUMP_MAX_NS && q.goal == AIM + VKFGP_BUMP_MAX_NS, "growth after 20 late frames: %llu", (unsigned long long)q.bump);
      for (int i = 0; i < VKFGP_CALM; i++) vkfgphase_sample(&q, 1000000, 0, AIM);
      CHECK(q.bump == VKFGP_BUMP_MAX_NS - VKFGP_DECAY_NS, "growth after %d calm frames: %llu", VKFGP_CALM, (unsigned long long)q.bump);
      // under the aim nothing is asked, ever (a tick is never brought forward)
      vkfgphase u = {0}; asked = 0; for (int i = 0; i < 100; i++) asked += vkfgphase_sample(&u, AIM - 1000000, 0, AIM) != 0;
      CHECK(!asked, "under the aim: %d waits asked", asked); }

    // a game whose frames reach the present thread at uneven times, as measured on the phone (a third of them 2.1 ms early, 1 % up to 2.4 ms late,
    // one in a thousand 3.5-7 ms late). Without the switch the chain ends a refresh or two too far ahead; with it the first image's lead stays lower on average,
    // the game is never hurried, and late frames become rare once the aim has grown
    for (int ph = 0; ph < 4; ph++) {
        sim a = {0}, b = {0}; b.on = 1; a.next = b.next = anchor + 400ull * R + (uint64_t)ph * 2083333; int late_early = 0;
        uint32_t seed = g_seed;
        for (int pass = 0; pass < 2; pass++) { sim *s = pass ? &b : &a; g_seed = seed;
            for (int i = 0; i < 36000; i++) {   // 20 minutes at 30 fps
                uint32_t x = rnd() % 1000; int64_t j = x < 330 ? -2100000 + (int64_t)(rnd() % 400000) : x < 989 ? (int64_t)(rnd() % 800000) : x < 999 ? 1000000 + (int64_t)(rnd() % 1400000) : 3500000 + (int64_t)(rnd() % 3500000);
                frame(s, anchor, j, 0);
                if (pass && i == 5999) late_early = s->late1; } }
        double la = a.lead_sum / a.frames / 1e6, lb = b.lead_sum / b.frames / 1e6;
        printf("uneven frames, phase %d: first image queued %.2f ms before its refresh without the switch (%d late frames), %.2f ms with it (%d late, %d of them in the first 200 s; %.1f ms waited; aim +%.2f ms)\n",
               ph, la, a.late1, lb, b.late1, late_early, b.waited / 1e6, b.p.bump / 1e6);
        CHECK(!b.hurried && b.wait_max <= VKFGP_STEP_NS, "uneven, phase %d: %d ticks early, %.3f ms at most a tick", ph, b.hurried, b.wait_max / 1e6);
        CHECK(lb < la - 1.0, "uneven, phase %d: lead %.2f ms with the switch, %.2f without", ph, lb, la);
        CHECK(lb < (LEAD + AIM + VKFGP_BUMP_MAX_NS) / 1e6 + 3.0, "uneven, phase %d: lead %.2f ms", ph, lb);
        CHECK(b.late1 - late_early <= 40, "uneven, phase %d: %d late frames in the last 1000 s", ph, b.late1 - late_early);
        CHECK(b.p.bump <= VKFGP_BUMP_MAX_NS, "growth bounded");
    }
    printf(fails ? "t_android_fgphase: %d FAILED\n" : "t_android_fgphase: all passed\n", fails);
    return fails != 0;
}
