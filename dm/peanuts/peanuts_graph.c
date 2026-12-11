// PEANUTS: the host side of the overlay's frame-time graph (peanuts_graph.h). The launcher's block (slot 1) is kept packed; every game frame the bars are painted into
// the copy and the copy is given back to the host's overlay, so the graph moves at the game's frame rate while the rest of the block still changes twice a second.
#include "peanuts_graph.h"
#include "peanuts_frametime.h"
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

#define WINDOW PN_FT_CAP   // the frames the target is the median of (Hud.WINDOW)
#define VIS __attribute__((visibility("default")))

// A host without the overlay (Mac, tests) links without it
__attribute__((weak)) int nxhost_overlay_set(int slot, const void *px, int w, int h, int stride);
__attribute__((weak)) int nxhost_overlay_patch(int slot, int bw, int bh, int x, int y, int w, int h, const void *px, int stride);   // a part of a block given again (vka_present.c)
__attribute__((weak)) int nxhost_overlay_state(void);   // below 0: the present does not draw the overlay (DM_VK_OVERLAY=0, or its pipeline failed) and the launcher's views do

static pthread_mutex_t gr_mu = PTHREAD_MUTEX_INITIALIZER;
static uint8_t *gr_copy;       // the slot-1 block, w * h * 4 bytes
static int gr_w, gr_h;
static int g_rx, g_ry, g_rw, g_rh;   // the bars' box in the launcher's bitmap; g_rw or g_rh 0 = off
static int gr_shift;                 // the leading transparent rows moved to the bottom of the copy (a bottom corner): the box is that many rows higher
static _Atomic int gr_plain;   // pn_graph_plain: on-pace bars light grey (the pill) instead of green (the table, the default)
static _Atomic int gr_solid;   // pn_graph_solid: the table's bars, on pace in the menu's yellow and slow orange, solid
static _Atomic int gr_bars = PN_GRAPH_BARS;   // the columns the box is split into (pn_graph_bars: the table 48, the pill fewer)
static _Atomic int gr_corner = 1;    // the stats block's place, vka_ovl.h: 0 top left, 1 top right, 2 bottom left, 3 bottom right, 4 top centre, 6 bottom centre
// The free space of a foldable (dev.peanuts.FreeSpace, Bridge.overlayBands): the stats block cut in bands, each {dx, dy, dw, dh, sx, sy, sw, sh}: a rectangle of the
// launcher's window (bw_w x bw_h pixels) and the part of the block drawn there. bw_n 0 = none, the block goes in its corner
static pthread_mutex_t bw_mu = PTHREAD_MUTEX_INITIALIZER;
static int bw_band[PN_BANDS_MAX * 8], bw_n, bw_w, bw_h;
static _Atomic int bw_on;
static int pg_rect[4], pg_w, pg_h;   // the companion's page there (pn_graph_page), under bw_mu; pg_rect[2] 0 = none

static int cmpf(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return (x > y) - (x < y); }

static void put(uint8_t *p, uint32_t rgb, int alpha) {
    p[0] = (uint8_t)((((rgb >> 16) & 255) * alpha + 127) / 255);
    p[1] = (uint8_t)((((rgb >> 8) & 255) * alpha + 127) / 255);
    p[2] = (uint8_t)(((rgb & 255) * alpha + 127) / 255);
    p[3] = (uint8_t)alpha;
}

void pn_graph_draw(uint8_t *px, int stride, int x, int y, int w, int h, const float *ms, int n) {
    if (!px || !ms || n <= 0 || w <= 0 || h <= 0 || x < 0 || y < 0) return;
    int sx = x >= 2 ? x - 2 : 0;
    for (int r = 0; r < h; r++) {   // each row from the background left of it, so a background that changes from top to bottom (the pill's sheen, PillBg) shows no box
        uint8_t *row = px + (size_t)(y + r) * stride, bg[4];
        memcpy(bg, row + (size_t)sx * 4, 4);
        row += (size_t)x * 4;
        for (int c = 0; c < w; c++) memcpy(row + c * 4, bg, 4);
    }
    float tmp[WINDOW];
    int m = n < WINDOW ? n : WINDOW;
    const float *all = ms + (n - m);
    memcpy(tmp, all, (size_t)m * sizeof(float));
    qsort(tmp, (size_t)m, sizeof(float), cmpf);
    float target = m % 2 ? tmp[m / 2] : (tmp[m / 2 - 1] + tmp[m / 2]) * 0.5f;
    int bars = atomic_load(&gr_bars);
    int show = n < bars ? n : bars;
    float step = (float)w / bars;
    int gap = step > 3.0f ? 1 : 0;
    for (int i = 0; i < show; i++) {
        float f = ms[n - show + i];
        int col = bars - show + i;
        int x0 = (int)(col * step), x1 = (int)((col + 1) * step) - gap;
        if (x1 > w) x1 = w;
        if (x1 <= x0) x1 = x0 + 1 <= w ? x0 + 1 : w;
        int bucket = 0;
        if (target > 0 && f > 0) { bucket = (int)(f / (target * 2.0f) * 8); if (bucket > 7) bucket = 7; }
        int bh = h * (bucket + 1) / 8;
        if (bh < 1) bh = 1;
        int plain = atomic_load(&gr_plain), solid = atomic_load(&gr_solid);
        uint32_t rgb = f <= target * 1.15f ? (solid ? 0xFFD54F : plain ? 0xBDBDBD : 0x4CAF50) : f >= target * 2.0f ? 0xF44336 : solid || plain ? 0xFF9670 : 0xFFC107;   // very slow red; on pace / slow: green / yellow by default, light grey / orange (Look.BAD) on the pill (pn_graph_plain), yellow / orange on the table (pn_graph_solid)
        for (int r = h - bh; r < h; r++) {
            uint8_t *row = px + (size_t)(y + r) * stride + (size_t)x * 4;
            for (int c = x0; c < x1; c++) put(row + c * 4, rgb, solid ? 255 : 217);
        }
    }
}

static int rect_ok(void) { return g_rw > 0 && g_rh > 0 && g_rx >= 0 && g_ry - gr_shift >= 0 && g_rx + g_rw <= gr_w && g_ry - gr_shift + g_rh <= gr_h; }

static void draw_current(uint8_t *px, int stride) {
    float ms[WINDOW];
    int n = pn_ft_read(ms, WINDOW);
    if (n >= 10) pn_graph_draw(px, stride, g_rx, g_ry - gr_shift, g_rw, g_rh, ms, n);
}

// The block's leading rows that are fully transparent (alpha 0 across the row), at most h - 1: the launcher's safety margin at the top, for a top corner
static int lead_rows(const uint8_t *px, int stride, int w, int h) {
    int n = 0;
    while (n < h - 1) {
        const uint8_t *row = px + (size_t)n * stride;
        for (int c = 0; c < w; c++) if (row[c * 4 + 3]) return n;
        n++;
    }
    return n;
}

// The first `lead` rows moved below the others (a rotation of the rows), in place
void pn_graph_rotate_rows(uint8_t *px, int stride, int w, int h, int lead) {
    if (!px || lead <= 0 || lead >= h || w <= 0) return;
    size_t rb = (size_t)w * 4;
    uint8_t *tmp = malloc(rb * (size_t)lead);
    if (!tmp) return;
    for (int r = 0; r < lead; r++) memcpy(tmp + r * rb, px + (size_t)r * stride, rb);
    for (int r = lead; r < h; r++) memmove(px + (size_t)(r - lead) * stride, px + (size_t)r * stride, rb);
    for (int r = 0; r < lead; r++) memcpy(px + (size_t)(h - lead + r) * stride, tmp + r * rb, rb);
    free(tmp);
}

VIS void peanuts_ovl_block(int slot, void *px, int w, int h, int stride) {
    if (slot != 1) return;
    pthread_mutex_lock(&gr_mu);
    if (!px || w <= 0 || h <= 0 || stride < w * 4) { free(gr_copy); gr_copy = NULL; gr_w = gr_h = 0; gr_shift = 0; pthread_mutex_unlock(&gr_mu); return; }
    if (w != gr_w || h != gr_h || !gr_copy) {
        free(gr_copy);
        gr_copy = malloc((size_t)w * h * 4);
        gr_w = gr_copy ? w : 0; gr_h = gr_copy ? h : 0;
    }
    if (gr_copy) {
        int corner = atomic_load(&gr_corner);
        // a bottom place (bit 2): the margin's rows go below the text, in the caller's pixels (what the host draws) and in the copy; in bands, the launcher's rows are where it measured them
        gr_shift = corner & 2 && !atomic_load(&bw_on) ? lead_rows((const uint8_t *)px, stride, w, h) : 0;
        pn_graph_rotate_rows((uint8_t *)px, stride, w, h, gr_shift);
        for (int r = 0; r < h; r++) memcpy(gr_copy + (size_t)r * w * 4, (const uint8_t *)px + (size_t)r * stride, (size_t)w * 4);
        if (rect_ok()) { draw_current(gr_copy, w * 4); draw_current((uint8_t *)px, stride); }   // the caller's pixels too: no frame of stale bars
    }
    pthread_mutex_unlock(&gr_mu);
}

void pn_graph_plain(int on) { atomic_store(&gr_plain, on ? 1 : 0); }
void pn_graph_solid(int on) { atomic_store(&gr_solid, on ? 1 : 0); }
void pn_graph_bars(int n) { atomic_store(&gr_bars, n >= 1 && n <= PN_GRAPH_BARS ? n : PN_GRAPH_BARS); }

void pn_graph_corner(int corner) { atomic_store(&gr_corner, (corner >= 0 && corner <= 4) || corner == 6 ? corner : 1); }

// The corner of an overlay slot for the host's present (vka_present.c): the stats block (slot 1) where the launcher says; the build tag (slot 0, top left) moves to the
// top right when the stats block is top left
VIS int peanuts_ovl_corner(int slot, int dflt) {
    int c = atomic_load(&gr_corner);
    if (slot == 1) return c;
    if (slot == 0 && c == 0) return 1;
    return dflt;
}

void pn_graph_bands(const int *b, int n, int vw, int vh) {
    if (!b || n <= 0 || vw <= 0 || vh <= 0) n = 0;
    if (n > PN_BANDS_MAX) n = PN_BANDS_MAX;
    pthread_mutex_lock(&bw_mu);
    if (n) memcpy(bw_band, b, (size_t)n * 8 * sizeof(int));
    bw_n = n; bw_w = vw; bw_h = vh;
    atomic_store(&bw_on, n > 0);
    pthread_mutex_unlock(&bw_mu);
}

// The window the layout was made for (vw x vh) has the display's shape (ew x eh, as the user sees it), within 3 %: a swapchain of the window's size, or scaled to it.
// Not during a turn or a fold: the display has its new shape a few presents before the launcher's new layout (or the other way round), and the old layout stretched
// to the new shape put the companion and the stats in the wrong place, at the wrong size, until the next layout
static int pn_same_shape(int vw, int vh, int ew, int eh) {
    int64_t a = (int64_t)vw * eh, b = (int64_t)vh * ew;
    return vw > 0 && vh > 0 && (a > b ? a - b : b - a) * 100 <= (a > b ? a : b) * 3;
}

// The bands of slot 1 for the host's present (vka_freespace.inc fs_bands), their rectangles taken from the window's pixels to the display's (ew x eh): the same where
// the swapchain is the window's size, scaled where it is not (a fixed surface size). The block's own part is unchanged. How many were written, 0 = the block's corner,
// -1 = the block not drawn at this present (the layout was made for a window of another shape: a turn or a fold in progress)
VIS int peanuts_ovl_bands(int slot, int ew, int eh, int *out, int max) {
    if (slot != 1 || !out || max <= 0 || ew <= 0 || eh <= 0 || !atomic_load(&bw_on)) return 0;
    pthread_mutex_lock(&bw_mu);
    if (!pn_same_shape(bw_w, bw_h, ew, eh)) { pthread_mutex_unlock(&bw_mu); return -1; }
    int n = bw_n < max ? bw_n : max;
    for (int i = 0; i < n; i++) {
        const int *q = bw_band + i * 8;
        int *o = out + i * 8;
        int x0 = (int)((int64_t)q[0] * ew / bw_w), y0 = (int)((int64_t)q[1] * eh / bw_h);
        int x1 = (int)((int64_t)(q[0] + q[2]) * ew / bw_w), y1 = (int)((int64_t)(q[1] + q[3]) * eh / bw_h);
        o[0] = x0; o[1] = y0; o[2] = x1 - x0; o[3] = y1 - y0;
        o[4] = q[4]; o[5] = q[5]; o[6] = q[6]; o[7] = q[7];
    }
    pthread_mutex_unlock(&bw_mu);
    return n;
}

void pn_graph_page(int x, int y, int w, int h, int vw, int vh) {
    if (w <= 0 || h <= 0 || vw <= 0 || vh <= 0) w = h = vw = vh = 0;
    pthread_mutex_lock(&bw_mu);
    pg_rect[0] = x; pg_rect[1] = y; pg_rect[2] = w; pg_rect[3] = h; pg_w = vw; pg_h = vh;
    pthread_mutex_unlock(&bw_mu);
}

VIS int peanuts_page_rect(int ew, int eh, int out[4]) {
    if (!out || ew <= 0 || eh <= 0) return 0;
    pthread_mutex_lock(&bw_mu);
    int ok = pg_rect[2] > 0 && pg_rect[3] > 0 && pn_same_shape(pg_w, pg_h, ew, eh);   // a turn or a fold in progress: not drawn until the new layout
    if (ok) {
        int x0 = (int)((int64_t)pg_rect[0] * ew / pg_w), y0 = (int)((int64_t)pg_rect[1] * eh / pg_h);
        int x1 = (int)((int64_t)(pg_rect[0] + pg_rect[2]) * ew / pg_w), y1 = (int)((int64_t)(pg_rect[1] + pg_rect[3]) * eh / pg_h);
        out[0] = x0; out[1] = y0; out[2] = x1 - x0; out[3] = y1 - y0;
        ok = out[2] > 0 && out[3] > 0;
    }
    pthread_mutex_unlock(&bw_mu);
    return ok;
}

void pn_graph_rect(int x, int y, int w, int h) {
    pthread_mutex_lock(&gr_mu);
    g_rx = x; g_ry = y; g_rw = w; g_rh = h;
    pthread_mutex_unlock(&gr_mu);
}

void pn_graph_frame(void) {
    if (!nxhost_overlay_set) return;
    if (nxhost_overlay_state && nxhost_overlay_state() < 0) return;   // nobody shows this copy: the launcher's views draw the block, with the bars peanuts_ovl_block painted
    pthread_mutex_lock(&gr_mu);
    if (gr_copy && rect_ok()) {
        draw_current(gr_copy, gr_w * 4);
        // In bands (the free space of a foldable) the block is several times its corner size: only the bars' box goes again, not the whole block, at every frame.
        // The host falls back to the whole block when it holds no block of this size
        int y = g_ry - gr_shift;
        if (!(atomic_load(&bw_on) && nxhost_overlay_patch && nxhost_overlay_patch(1, gr_w, gr_h, g_rx, y, g_rw, g_rh, gr_copy + ((size_t)y * gr_w + g_rx) * 4, gr_w * 4)))
            nxhost_overlay_set(1, gr_copy, gr_w, gr_h, gr_w * 4);   // copies the pixels itself; under the lock so the launcher cannot replace the copy meanwhile
    }
    pthread_mutex_unlock(&gr_mu);
}

#if defined(__ANDROID__)
#include <jni.h>
JNIEXPORT void JNICALL Java_dev_peanuts_Bridge_graphRect(JNIEnv *env, jclass cls, jint x, jint y, jint w, jint h) {
    (void)env; (void)cls;
    pn_graph_rect(x, y, w, h);
}
JNIEXPORT void JNICALL Java_dev_peanuts_Bridge_graphPlain(JNIEnv *env, jclass cls, jboolean on) {
    (void)env; (void)cls;
    pn_graph_plain(on);
}
JNIEXPORT void JNICALL Java_dev_peanuts_Bridge_graphSolid(JNIEnv *env, jclass cls, jboolean on) {
    (void)env; (void)cls;
    pn_graph_solid(on);
}
JNIEXPORT void JNICALL Java_dev_peanuts_Bridge_graphBars(JNIEnv *env, jclass cls, jint n) {
    (void)env; (void)cls;
    pn_graph_bars(n);
}
JNIEXPORT void JNICALL Java_dev_peanuts_Bridge_overlayCorner(JNIEnv *env, jclass cls, jint corner) {
    (void)env; (void)cls;
    pn_graph_corner(corner);
}
JNIEXPORT void JNICALL Java_dev_peanuts_Bridge_pageRect(JNIEnv *env, jclass cls, jint x, jint y, jint w, jint h, jint vw, jint vh) {
    (void)env; (void)cls;
    pn_graph_page(x, y, w, h, vw, vh);
}
JNIEXPORT void JNICALL Java_dev_peanuts_Bridge_overlayBands(JNIEnv *env, jclass cls, jintArray bands, jint n, jint vw, jint vh) {
    (void)cls;
    if (!bands || n <= 0) { pn_graph_bands(NULL, 0, 0, 0); return; }
    jsize len = (*env)->GetArrayLength(env, bands);
    if (n > len / 8) n = len / 8;
    if (n > PN_BANDS_MAX) n = PN_BANDS_MAX;
    int tmp[PN_BANDS_MAX * 8];
    (*env)->GetIntArrayRegion(env, bands, 0, n * 8, tmp);
    pn_graph_bands(tmp, n, vw, vh);
}
#endif
