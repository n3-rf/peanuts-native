// PEANUTS: DM_VK_FG_PHASE's room (vka_fgphase_auto.h) on the limiter's phase (vka_fgphase.h). The model of t_android_fgphase.c (the limiter's tick,
// the hand-over 0.8 ms later, four images a game frame on vkgrid_next_deadline, the wait taken at the next tick), with the reading taken at the burst's last
// image (the least cushion of its four), aimed at margin + room. Checked: the histogram's counts against a count from scratch; the room chosen for thin,
// wide and hitch-only jitter; it falls slowly and rises at once; drops add to it; off, the chain and the ticks are what they were; in the loop, never
// hurried, waits bounded, a lower lead than the ratchet (whose growth after late frames stays on top of the room), a larger room for a more uneven game, and "off" for a game too uneven to gain anything
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include "../../gfx/vk_android/vka_panel.h"
#include "../../gfx/vk_android/vka_fgphase.h"
#include "../../gfx/vk_android/vka_fgphase_auto.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)
static uint32_t g_seed = 2026;
static uint32_t rnd(void) { g_seed = g_seed * 1664525u + 1013904223u; return g_seed >> 8; }

enum { R = 8333333, DEADLINE = 9333443, MARGIN = 3000000, LEAD = DEADLINE + MARGIN };
#define PER_MIN 1800.0   // readings a minute at 30 fps
#define COST (R / 1e6)   // the weight of a late start a minute: one refresh (vka_present.c)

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
    vkgrid g; vkfgphase p; vkfgauto a; uint64_t next, tick_prev, pending; int on;
    uint64_t waited, wait_max; int late, hurried, frames; double lead_sum; uint64_t room_sum;
} sim;
// One game frame; jit_ns: how much later than usual it reaches the present thread
static void frame(sim *s, uint64_t anchor, int64_t jit_ns) {
    uint64_t ph = s->on ? s->pending : 0; s->pending = 0;
    uint64_t now = s->next ? s->next - 12000000 : anchor + 1000000;
    uint64_t t = s->on ? tick_is(&s->next, now, 4 * R, ph) : tick_was(&s->next, now, 4 * R);
    if (s->tick_prev && t - s->tick_prev < 4ull * R) s->hurried++;
    s->tick_prev = t; s->waited += ph; if (ph > s->wait_max) s->wait_max = ph;
    static const uint64_t after[4] = {0, 500000, 5000000, 10000000};
    uint64_t t0 = (uint64_t)((int64_t)t + 800000 + jit_ns);
    int64_t least = INT64_MAX, would = INT64_MAX; int blate = 0;
    for (int k = 0; k < 4; k++) {
        int late = 0; uint64_t was = s->g.last, tq = t0 + after[k], tg = vkgrid_next_deadline(&s->g, anchor, R, R, tq, LEAD, &late);
        int64_t c = (int64_t)(tg - (tq + DEADLINE));
        int64_t cw = late && was ? (int64_t)(vkpanel_near(anchor, R, was + R) - (tq + DEADLINE)) : c;   // the cushion it had on the old chain
        if (c < least) least = c;
        if (cw < would) would = cw;
        s->late += late; blate |= late;
        if (late && s->on) vkfgphase_late(&s->p);
        if (!k) s->lead_sum += (double)(tg - tq);
    }
    if (s->on) {   // the burst's reading, at its last image (vka_present.c, the real image's branch)
        int64_t ref = vkfgphase_least(&s->p);
        if (ref != INT64_MIN) vkfgauto_excess(&s->a, ref - (blate ? would : least), PER_MIN, COST);
        s->pending = vkfgphase_sample(&s->p, least, blate, MARGIN + vkfgauto_room(&s->a));
        s->room_sum += vkfgauto_room(&s->a);
    }
    s->frames++;
}
// as measured on the phone (t_android_fgphase.c): a third 2.1 ms early, 1 % up to 2.4 ms late, one in a thousand 3.5-7 ms late; times scale
static int64_t jitter(double scale) {
    uint32_t x = rnd() % 1000;
    int64_t j = x < 330 ? -2100000 + (int64_t)(rnd() % 400000) : x < 989 ? (int64_t)(rnd() % 800000) : x < 999 ? 1000000 + (int64_t)(rnd() % 1400000) : 3500000 + (int64_t)(rnd() % 3500000);
    return (int64_t)(j * scale);
}

int main(void) {
    const uint64_t anchor = 50000000000ull;
    // the histogram: above[] against a count from scratch over the window, through its wrap
    { static vkfgauto s; vkfgauto_init(&s); int bad = 0; static int64_t xs[VKFGA_W * 3];
      for (int i = 0; i < VKFGA_W * 3; i++) {
          xs[i] = (int64_t)(rnd() % 16000000) - 2000000; vkfgauto_excess(&s, xs[i], PER_MIN, COST);
          if (i % 997 == 0 || i == VKFGA_W * 3 - 1) {
              uint32_t c[VKFGA_NB] = {0}; int lo = i + 1 > VKFGA_W ? i + 1 - VKFGA_W : 0;
              for (int j = lo; j <= i; j++) for (uint32_t b = 0; b <= vkfgauto_bin(xs[j]); b++) c[b]++;
              if (memcmp(c, s.above, sizeof c) || s.n != (uint32_t)(i + 1 - lo)) bad++; } }
      CHECK(!bad, "histogram counts differ from a count from scratch %d times", bad); }

    // the room chosen: thin jitter -> near the floor; 2 % of readings 3-4 ms over -> past them; hitches of 30 ms only -> as if none; wide jitter -> larger
    { struct { const char *what; int pct2, hitch; uint64_t lo, hi; } c[] = {
          {"thin (0-0.5 ms)", 0, 0, VKFGA_LO_NS, 1500000}, {"2 % at 3-4 ms", 20, 0, 4000000, 6000000}, {"0.2 % hitches of 30 ms", 0, 2, VKFGA_LO_NS, 1500000} };
      for (int k = 0; k < 3; k++) {
          static vkfgauto s; vkfgauto_init(&s);
          for (int i = 0; i < VKFGA_W * 2; i++) { uint32_t x = rnd() % 1000; int64_t v = (int64_t)(rnd() % 500000);
              if (x < (uint32_t)c[k].pct2) v = 3000000 + (int64_t)(rnd() % 1000000); else if (x >= 1000u - (uint32_t)c[k].hitch) v = 30000000; vkfgauto_excess(&s, v, PER_MIN, COST); }
          CHECK(s.a >= c[k].lo && s.a <= c[k].hi, "%s: room %.2f ms, not in %.2f-%.2f", c[k].what, s.a / 1e6, c[k].lo / 1e6, c[k].hi / 1e6);
          printf("room for %s: %.2f ms\n", c[k].what, s.a / 1e6); }
      // a tail that thins slowly (exponential, 2 ms): the more a late start costs, the larger the room
      double prev = 0; for (int k = 0; k < 3; k++) { double cost = k == 0 ? 1.0 : k == 1 ? 4.0 : 16.0; static vkfgauto s; vkfgauto_init(&s); uint32_t sd = g_seed;
          for (int i = 0; i < VKFGA_W * 2; i++) { double u = (rnd() % 100000 + 1) / 100000.0; vkfgauto_excess(&s, (int64_t)(-log(u) * 0.7e6) - 1000000, PER_MIN, cost); }
          g_seed = sd; CHECK(s.a / 1e6 >= prev, "cost %.0f: room %.2f ms, under %.2f at a lower cost", cost, s.a / 1e6, prev); printf("exponential tail, cost %.0f: room %.2f ms\n", cost, s.a / 1e6); prev = s.a / 1e6; } }

    // it rises at once and falls VKFGA_DOWN_NS at most a choice; a drop adds VKFGA_G_UP_NS, once a reading however many come, which falls after VKFGA_G_CALM readings without one
    { static vkfgauto s; vkfgauto_init(&s); for (int i = 0; i < VKFGA_W; i++) vkfgauto_excess(&s, i % 10 ? 0 : 9000000, PER_MIN, COST);
      uint64_t hi = s.a; for (int i = 0; i < VKFGA_W; i++) vkfgauto_excess(&s, 0, PER_MIN, COST);
      CHECK(hi >= 8000000, "10 %% of readings 9 ms over: room %.2f ms", hi / 1e6);
      CHECK(hi - s.a <= (uint64_t)(VKFGA_W / VKFGA_EVERY) * VKFGA_DOWN_NS && s.a < hi, "falls %.2f ms in %d choices", (hi - s.a) / 1e6, VKFGA_W / VKFGA_EVERY);
      uint64_t r0 = vkfgauto_room(&s); for (int i = 0; i < 8; i++) vkfgauto_drop(&s);
      CHECK(vkfgauto_room(&s) == r0 + VKFGA_G_UP_NS && s.drops == 8, "eight drops in one burst: room %.2f ms from %.2f", vkfgauto_room(&s) / 1e6, r0 / 1e6);
      vkfgauto_excess(&s, 0, PER_MIN, COST); vkfgauto_drop(&s);
      CHECK(vkfgauto_room(&s) == r0 + 2 * VKFGA_G_UP_NS, "a drop in the next burst: room %.2f ms from %.2f", vkfgauto_room(&s) / 1e6, r0 / 1e6);
      for (int i = 0; i < VKFGA_G_CALM; i++) vkfgauto_excess(&s, 0, PER_MIN, COST);
      CHECK(s.g == 2 * VKFGA_G_UP_NS - VKFGA_G_DOWN_NS, "drop term after %d calm readings: %.2f ms", VKFGA_G_CALM, s.g / 1e6);
      for (int i = 0; i < 200; i++) { vkfgauto_drop(&s); vkfgauto_drop(&s); vkfgauto_excess(&s, 0, PER_MIN, COST); }
      CHECK(s.g == VKFGA_G_MAX_NS, "drop term bounded");
      // a hitch that took the term to its bound is gone in VKFGA_G_CALM readings a step (8 ms: 32 steps, 9,600 readings, 5.3 min at 30 fps)
      for (int i = 0; i < 32 * VKFGA_G_CALM; i++) vkfgauto_excess(&s, 0, PER_MIN, COST);
      CHECK(!s.g, "drop term after %d calm readings: %.2f ms", 32 * VKFGA_G_CALM, s.g / 1e6); }

    // switch off: the same loop without the reading gives the ticks and the chain of the ratchet (nothing read, nothing asked)
    { sim a = {0}, b = {0}; a.next = b.next = anchor + 400ull * R + 3000000; vkfgauto_init(&a.a); vkfgauto_init(&b.a); uint32_t sd = g_seed;
      for (int i = 0; i < 3000; i++) { frame(&a, anchor, jitter(1.0)); }
      g_seed = sd; for (int i = 0; i < 3000; i++) { frame(&b, anchor, jitter(1.0)); }
      CHECK(!a.waited && a.next == b.next && a.g.last == b.g.last && !a.a.seen, "off: %.3f ms waited, %u readings", a.waited / 1e6, a.a.seen); }

    // the loop: 20 minutes at 30 fps, the measured jitter at 1x, 2x and 4x, against the ratchet on the same frames
    double room_prev = 0;
    for (int sc = 0; sc < 3; sc++) for (int ph = 0; ph < 4; ph++) {
        double scale = sc == 0 ? 1.0 : sc == 1 ? 2.0 : 4.0;
        sim a = {0}, b = {0}; b.on = 1; vkfgauto_init(&a.a); vkfgauto_init(&b.a);
        a.next = b.next = anchor + 400ull * R + (uint64_t)ph * 2083333;
        uint32_t sd = g_seed;
        for (int i = 0; i < 36000; i++) frame(&a, anchor, jitter(scale));
        g_seed = sd; for (int i = 0; i < 36000; i++) frame(&b, anchor, jitter(scale));
        double la = a.lead_sum / a.frames / 1e6, lb = b.lead_sum / b.frames / 1e6, room = b.room_sum / (double)b.frames / 1e6;
        if (!ph) printf("jitter x%.0f: lead %.2f ms with the ratchet (%d late starts), %.2f with the auto room (%d late; room %.2f ms on average, %.2f at the end; %.1f ms waited)\n",
                        scale, la, a.late, lb, b.late, room, b.a.a / 1e6, b.waited / 1e6);
        CHECK(!b.hurried && b.wait_max <= VKFGP_STEP_NS, "x%.0f phase %d: %d ticks early, %.3f ms at most a tick", scale, ph, b.hurried, b.wait_max / 1e6);
        CHECK(lb <= la + 0.05, "x%.0f phase %d: lead %.2f ms with the auto room, %.2f with the ratchet", scale, ph, lb, la);
        CHECK(b.a.a <= VKFGA_HI_NS && b.a.a >= VKFGA_LO_NS, "room bounded");
        if (!ph && sc == 1) CHECK(room >= room_prev - 0.05, "x%.0f: room %.2f ms, under %.2f for a more even game", scale, room, room_prev);
        if (!ph) room_prev = room;
        // the room's price: a late start a minute more is worth COST ms, so beyond what the histogram foresees late starts stay within 2 x slope x 12 / COST a minute
        CHECK(b.late / 20.0 <= 2 * VKFGA_SLOPE * (VKFGA_HI_NS / 1e6) / COST + a.late / 20.0, "x%.0f phase %d: %.1f late starts a minute", scale, ph, b.late / 20.0);
    }
    // the bounds as shares of the refresh (vkfgauto_units): at 120 Hz the milliseconds of VKFGA_HI_NS etc. exactly; at 60 Hz twice them; a start not chosen yet moves with it, a
    // room chosen is only bounded; r = 0 gives the milliseconds back
    {   static vkfgauto s; vkfgauto_init(&s); vkfgauto_units(&s, 8333333);
        CHECK(s.hi == VKFGA_HI_NS && s.a0 == VKFGA_A0_NS && s.a == VKFGA_A0_NS && s.gmax == VKFGA_G_MAX_NS, "120 Hz: %llu %llu %llu", (unsigned long long)s.hi, (unsigned long long)s.a0, (unsigned long long)s.gmax);
        vkfgauto_units(&s, 16666667); CHECK(s.hi == 24000000 && s.a == 12000000 && s.gmax == 16000000, "60 Hz: %llu %llu %llu", (unsigned long long)s.hi, (unsigned long long)s.a, (unsigned long long)s.gmax);
        for (int i = 0; i < VKFGA_W; i++) vkfgauto_excess(&s, i % 50 ? 0 : 20000000, PER_MIN, COST);
        CHECK(s.a <= s.hi && s.a > VKFGA_HI_NS, "60 Hz: 2 %% of readings 20 ms over, room %.2f ms (over the 120 Hz bound)", s.a / 1e6);
        vkfgauto_units(&s, 6944444); CHECK(s.a <= s.hi && s.hi >= 9999999 && s.hi <= 10000000, "144 Hz: room %.2f ms, bound %.2f", s.a / 1e6, s.hi / 1e6);
        for (int i = 0; i < 40; i++) { vkfgauto_drop(&s); vkfgauto_excess(&s, 0, PER_MIN, COST); }
        CHECK(s.g == s.gmax, "144 Hz: drop term %.2f ms, bound %.2f", s.g / 1e6, s.gmax / 1e6);
        vkfgauto_units(&s, 0); CHECK(s.hi == VKFGA_HI_NS && s.gmax == VKFGA_G_MAX_NS, "r = 0: the milliseconds"); }
    printf(fails ? "t_android_fgphase_auto: %d FAILED\n" : "t_android_fgphase_auto: all passed\n", fails);
    return fails != 0;
}
