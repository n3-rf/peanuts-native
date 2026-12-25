// Frame generation in the present (Lossless Scaling's LSFG, ported from Eden in engine/gfx/vk_android/lsfg, GPL-3.0-or-later): the present thread hands each game frame here
// before it presents it (vka_fg_frame, one call in vka_present.c present_main). The frame's picture (the window texture's crop) is copied into the chain's input, the shared
// passes run, and the generated frames between the previous game frame and this one are written to images of their own, which the present shows before the game frame,
// each held for an equal share of the game's measured frame interval (display timing). The work is one command buffer per game frame on the replay's queue: it waits for the
// frame's own timeline value as the present does, and the presents after it read the outputs in queue order behind a full barrier. Off by default; the user's own
// Lossless.dll (the launcher finds it and passes DM_LSFG_DLL) is read once. Without NX_LSFG (a build without the GPL folder) every call reports "not in this build".
// Settings: DM_LSFG=1, DM_LSFG_MULT=2..4, DM_LSFG_TARGET=0|fps, DM_LSFG_FLOW=0 (auto: the optical flow at the game's own resolution) or 25..100 (%), changed while running by
// nxhost_framegen_set (the launcher's in-game settings); DM_LSFG_QUALITY=1 LSFG's quality shader set instead of performance (nxhost_framegen_quality). What makes the
// generated frames is a backend (vka_fg_backend.h, picked once by DM_FG_BACKEND); the rest is shared
#include "vka.h"
#include "vk_android.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <math.h>
#include <sys/resource.h>   // vk-fggpu's priority
#ifdef NX_LSFG
#include "lsfg/lsfg.h"
#include "vka_fg_pace.h"   // closed-loop pacing math
#include "vka_fg_backend.h"   // what makes the generated frames: LSFG here
#endif

static _Atomic int g_on = -1, g_mult = 2, g_target, g_flow = 75, g_quality, g_state;   // g_state: 0 off, 1 generating, 2 on and not generating, -1 unavailable
static char g_reason[256] = "off";
static pthread_mutex_t g_rmu = PTHREAD_MUTEX_INITIALIZER;
static void reason(const char *fmt, const char *a) { pthread_mutex_lock(&g_rmu); snprintf(g_reason, sizeof g_reason, fmt, a); pthread_mutex_unlock(&g_rmu); }

static void settings_init(void) {
    int exp = -1;
    if (atomic_load(&g_on) != -1) return;
    const char *e;
    if ((e = getenv("DM_LSFG_MULT"))) atomic_store(&g_mult, atoi(e));
    if ((e = getenv("DM_LSFG_TARGET"))) atomic_store(&g_target, atoi(e));
    if ((e = getenv("DM_LSFG_FLOW"))) atomic_store(&g_flow, atoi(e));
    if ((e = getenv("DM_LSFG_QUALITY"))) atomic_store(&g_quality, atoi(e) != 0);
    e = getenv("DM_LSFG");
    atomic_compare_exchange_strong(&g_on, &exp, e && atoi(e) ? 1 : 0);
}

// let window display policy observe initialized requested FG state independently of rendering warm-up.
int nxhost_framegen_enabled(void) { settings_init(); return atomic_load(&g_on) > 0; }

void nxhost_framegen_set(int on, int multiplier, int target_rate, int flow_pct) {
    atomic_store(&g_mult, multiplier < 2 ? 2 : multiplier > 4 ? 4 : multiplier);
    atomic_store(&g_target, target_rate < 0 ? 0 : target_rate);
    atomic_store(&g_flow, flow_pct <= 0 ? 0 : flow_pct < 25 ? 25 : flow_pct > 100 ? 100 : flow_pct);
    atomic_store(&g_on, on ? 1 : 0);
    VLOG("frame generation: %s, x%d, target %d fps, flow %d%%", on ? "on" : "off", atomic_load(&g_mult), atomic_load(&g_target), atomic_load(&g_flow));
}
void nxhost_framegen_quality(int quality) {
    settings_init();
    if (atomic_exchange(&g_quality, quality != 0) != (quality != 0)) VLOG("frame generation: %s shaders", quality ? "quality" : "performance");
}

int nxhost_framegen_status(char *buf, int n) {
    settings_init();
    int st = atomic_load(&g_state);
    if (buf && n > 0) { pthread_mutex_lock(&g_rmu); snprintf(buf, (size_t)n, "%s", g_reason); pthread_mutex_unlock(&g_rmu); }
    return st;
}

#ifndef NX_LSFG
int vka_fg_frame(uint64_t serial, const int *crop, double period, uint64_t fence, int format,
                 double acq_s, double game_wait_s, vka_img **gen, double *hold, double *out_period, uint64_t *wait_ns) {
    (void)serial; (void)crop; (void)period; (void)fence; (void)format; (void)acq_s; (void)game_wait_s; (void)gen;
    settings_init(); *hold = 0; *out_period = 0; *wait_ns = 0;
    if (atomic_load(&g_on) > 0) { atomic_store(&g_state, -1); reason("%s", "not in this build (built without NX_LSFG)"); vka_fps_fg(-1, 1); }
    return 0;
}
const char *nxhost_framegen_backend(void) { return ""; }
void nxhost_framegen_backend_set(const char *name) { (void)name; }
uint64_t vka_fg_gpu_ns(int *known) { if (known) *known = 0; return 0; }   // DM_VK_FG_GRID
uint64_t vka_fg_gpu_max_ns(void) { return 0; }   // DM_VK_FG_GRID_FRAC
#else
enum { NFG = 3 };
static struct {
    int state;                         // 0 not tried, 1 ready (a backend loaded: be), -1 unavailable
    int ask;                           // the ask be was picked with (VKA_FG_ASK_*), valid while state is not 0: a different one chosen in game picks again
    const vka_fg_backend *be; int built; VkExtent2D ext; int flow;   // built: be is made for ext (and flow, when it uses one)
    int quality; size_t gens;   // gens: the outputs made, the generated frames a game frame can have (LSFG: the chain's; ZeroFG: all); quality: LSFG's shader set
    vka_img *out[LSFG_MAX_GENERATIONS]; VkImageView out_view[LSFG_MAX_GENERATIONS];
    VkCommandPool pool; struct { VkCommandBuffer cb; VkFence fence; vka_img *held; int timed, serial, flow, probed; size_t ng; uint64_t probe_count; unsigned cgen; int submitted; } fr[NFG]; unsigned fi;
    unsigned cgen, still_frames;   // cgen: the backend made (counted; the GPU time's average starts again); still_frames: game frames not generated for a still picture
    lsfg_pacer pacer; uint64_t count; uint32_t warm_streak; size_t prev_ng;   // prev_ng
    double out_period, longer_since;   // the output period the window's frame rate is set for, and since when a longer one is wanted
    // The still-picture check (still_*): the probe image of each submission copied to the host, the last one read, and how many game frames in a row matched
    VkBuffer probe_buf; VkDeviceMemory probe_mem; uint8_t *probe_map, *probe_last; VkDeviceSize probe_stride; VkExtent2D probe_ext; uint64_t probe_last_count; uint32_t still;
    int q_broken;   // the quality chain could not be made this run: performance (the status says so)
    int auto_flow, af_user, af_dir; double af_since, fg_ms, fg_at;   // the flow the GPU time allows (autoflow), the GPU time's average and when it was last measured
} F;

// The generator: the one running ("lsfg", "zerofg"; "" before one loaded or when none could), for the launcher's overlay. A choice made in game
// (nxhost_framegen_backend_set: "lsfg", "zerofg" or "auto") drops the running one at the next game frame and picks again, as DM_FG_BACKEND does at the start
static _Atomic int g_backend = -1, g_live_ask = -1;
const char *nxhost_framegen_backend(void) { int b = atomic_load(&g_backend); return b < 0 ? "" : vka_fg_backend_name(b); }
void nxhost_framegen_backend_set(const char *name) {
    int ask = vka_fg_backend_ask(name);
    if (ask == VKA_FG_ASK_UNKNOWN) { VRED("frame generation: generator %s chosen in game is not lsfg, zerofg or auto: ignored", name ? name : "(null)"); return; }
    atomic_store(&g_live_ask, ask);
}

static double mono_s(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void unavailable(const char *why, const char *a) { F.state = -1; atomic_store(&g_backend, -1); reason(why, a); atomic_store(&g_state, -1); VRED("frame generation unavailable: %s", g_reason); }

// The device must have what the shaders use (Float16, StorageImageExtendedFormats, StorageImageWriteWithoutFormat), null descriptors, and storage images of the chain's formats
static const char *device_miss(void) {
    VkPhysicalDeviceVulkan12Features f12 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    VkPhysicalDeviceFeatures2 f2 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, .pNext = &f12};
    vk.vkGetPhysicalDeviceFeatures2(V.pd, &f2);
    const char *miss = !f12.shaderFloat16 ? "shaderFloat16" : !f2.features.shaderStorageImageExtendedFormats ? "shaderStorageImageExtendedFormats"
                     : !f2.features.shaderStorageImageWriteWithoutFormat ? "shaderStorageImageWriteWithoutFormat" : !V.null_desc ? "null descriptors (robustness2)" : NULL;
    VkFormat fmts[3] = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_R8_UNORM, VK_FORMAT_R16G16B16A16_SFLOAT};
    for (int i = 0; i < 3 && !miss; i++) {
        VkFormatProperties fp; vk.vkGetPhysicalDeviceFormatProperties(V.pd, fmts[i], &fp);
        if (!(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT) || !(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT)) miss = "storage images of R8, RGBA8 or RGBA16F";
    }
    return miss;
}

// ---------- LSFG, the backend that reads the player's Lossless.dll ----------
static struct { lsfg_modules mods; lsfg_chain *chain; int loaded; size_t gens; int quality, serial; } L;   // gens, quality: for the next build (vka_fg_frame); serial: DM_LSFG_SCHED=0 for the next record
static int lsfg_load(char *why, int n) {
    const char *miss = device_miss();
    if (miss) { snprintf(why, (size_t)n, "the GPU lacks %s", miss); return 0; }
    if (L.loaded) return 1;   // picked again in the same run (a switch back from ZeroFG in game): the DLL's modules are still here
    const char *path = getenv("DM_LSFG_DLL");
    if (!path || !*path) { snprintf(why, (size_t)n, "%s", "no Lossless.dll (the launcher looks in Documents/Emulation/bios, Switch2 and the app's files; or pick it in the launcher)"); return 0; }
    uint64_t t0 = now_ns();
    int r = lsfg_dll_load(path, &L.mods);
    if (r) { snprintf(why, (size_t)n, "%s: %s", path, lsfg_status_name(r)); return 0; }
    VLOG("frame generation: %d shaders from %s (%.1f ms)%s", L.mods.n, path, (now_ns() - t0) / 1e6, L.mods.quality ? ", with the quality set" : ", no quality set in this DLL");
    L.loaded = 1;
    return 1;
}
static int lsfg_build(VkExtent2D e, int flow, vka_img *const outs[LSFG_MAX_GENERATIONS], VkImageView views[LSFG_MAX_GENERATIONS]) {
    VkImage imgs[LSFG_MAX_GENERATIONS] = {0};   // only the first L.gens are made (vka_framegen.c rebuild_now)
    for (size_t i = 0; i < L.gens && i < LSFG_MAX_GENERATIONS; i++) imgs[i] = outs[i]->img;
    uint64_t t0 = now_ns();
    L.chain = lsfg_chain_new(&L.mods, e, flow ? flow / 100.0f : 1.0f, L.gens, L.quality, imgs, views);
    if (!L.chain) return 0;
    VLOG("frame generation: chain for %ux%u, %s shaders, up to %zu generated frames, made in %.1f ms", e.width, e.height, L.quality ? "quality" : "performance", L.gens, (now_ns() - t0) / 1e6);
    return 1;
}
static VkImage lsfg_input(uint64_t count) { return lsfg_chain_input(L.chain, count); }
static size_t lsfg_record(VkCommandBuffer cb, unsigned slot, uint64_t count, int warm, size_t ng) {
    (void)slot;
    if (warm) lsfg_chain_shared(L.chain, cb, count);
    if (ng) lsfg_chain_generate(L.chain, cb, count, ng, L.serial);   // all ng together (the wavefront), or one after another with DM_LSFG_SCHED=0
    return ng;
}
static void lsfg_free(void) { lsfg_chain_free(L.chain); L.chain = NULL; }
static int lsfg_debug(lsfg_dbg_img *out, int max) { return lsfg_chain_debug_images(L.chain, out, max); }
static const vka_fg_backend LSFG = {"lsfg", NFG, 1, lsfg_load, lsfg_build, NULL, lsfg_input, lsfg_record, lsfg_free, lsfg_debug};

// The backend, picked once when frame generation first runs (DM_FG_BACKEND, vka_fg_backend.h); one log line says which and why
#ifdef NX_ZEROFG
extern const vka_fg_backend vka_fg_zerofg;   // vka_fg_zerofg.c
#endif
static const vka_fg_backend *const BACKENDS[VKA_FG_NBACKENDS] = {[VKA_FG_LSFG] = &LSFG,
#ifdef NX_ZEROFG
    [VKA_FG_ZEROFG] = &vka_fg_zerofg,
#endif
};
static int load(void) {
    if (F.state) return F.state > 0;
    const char *e = getenv("DM_FG_BACKEND");
    int live = atomic_load(&g_live_ask), ask = vka_fg_backend_ask(e), built[VKA_FG_NBACKENDS], order[VKA_FG_NBACKENDS];
    if (live >= 0) { ask = live; e = vka_fg_ask_name(live); }   // chosen in game since the start
    F.ask = ask;
    for (int b = 0; b < VKA_FG_NBACKENDS; b++) built[b] = BACKENDS[b] != NULL;
    if (ask == VKA_FG_ASK_UNKNOWN) VRED("frame generation: DM_FG_BACKEND=%s is not lsfg, zerofg or auto: auto", e);
    int n = vka_fg_backend_order(ask, built, order);
    if (!n) { unavailable("DM_FG_BACKEND=%s: not in this build", e); return 0; }
    char why[VKA_FG_NBACKENDS][200];
    for (int i = 0; i < n; i++) {
        const vka_fg_backend *b = BACKENDS[order[i]];
        why[i][0] = 0;
        if (!b->load(why[i], (int)sizeof why[i])) continue;
        if (ask == VKA_FG_ASK_LSFG || ask == VKA_FG_ASK_ZEROFG) VLOG("frame generation: %s (DM_FG_BACKEND=%s)", b->name, e);
        else if (!i) VLOG("frame generation: %s (auto: %s)", b->name, order[i] == VKA_FG_LSFG ? "Lossless.dll loaded" : "LSFG is not in this build");
        else VLOG("frame generation: %s (auto: %s not available: %s)", b->name, BACKENDS[order[0]]->name, why[0]);
        F.be = b; F.state = 1; atomic_store(&g_backend, order[i]);
        return 1;
    }
    if (n == 1) { unavailable("%s", why[0]); return 0; }
    char all[420]; snprintf(all, sizeof all, "%s: %s; %s: %s", BACKENDS[order[0]]->name, why[0], BACKENDS[order[1]]->name, why[1]);
    unavailable("%s", all);
    return 0;
}

static void teardown(void) {
    if (!F.built && !F.out[0]) return;
    vka_queue_idle();   // (a CPU wait: a gate holding the queue opens, vka_dev.c)
    for (int i = 0; i < NFG; i++) if (F.fr[i].held) { vka_tex_drop(F.fr[i].held); F.fr[i].held = NULL; }
    if (F.be) F.be->free();
    F.built = 0;
    for (int i = 0; i < LSFG_MAX_GENERATIONS; i++) {
        if (F.out_view[i]) vk.vkDestroyImageView(V.dev, F.out_view[i], NULL);
        F.out_view[i] = VK_NULL_HANDLE;
        if (F.out[i]) vka_tex_drop(F.out[i]);   // the last reference: destroyed by vka_tex.c (with the views the present made of it)
        F.out[i] = NULL;
    }
    lsfg_pacer_reset(&F.pacer); F.count = 0; F.warm_streak = 0; F.prev_ng = 0; F.out_period = 0; F.longer_since = 0;
    if (F.probe_buf) vk.vkDestroyBuffer(V.dev, F.probe_buf, NULL);
    if (F.probe_mem) vk.vkFreeMemory(V.dev, F.probe_mem, NULL);
    free(F.probe_last);
    F.probe_buf = VK_NULL_HANDLE; F.probe_mem = VK_NULL_HANDLE; F.probe_map = F.probe_last = NULL; F.probe_last_count = 0; F.still = 0;
    for (int i = 0; i < NFG; i++) F.fr[i].probed = 0;
    F.fg_ms = 0; F.fg_at = 0;
}

// The still-picture check (DM_LSFG_STILL=0: off, live). Between two identical game frames frame generation makes identical frames: GPU time and power for nothing (a paused
// menu, a loading screen, a still dialogue box). Each submission that runs the shared passes copies the chain's small flow image (lsfg_chain_probe, R8 at 1/4 of the flow's
// size) into a host-visible buffer; once its fence is done (looked at without waiting, in frame order) it is compared byte for byte with the frame before. After two
// matches in a row (three identical frames) the next game frames generate nothing until one differs. Exact equality only: a frame that changes at all generates, so motion
// is never cut, and the decision is a frame late at most (the first moving frame after a still stretch has no generated frame before it)
static int probe_make(VkExtent2D e) {
    F.probe_ext = e;
    VkDeviceSize n = (VkDeviceSize)e.width * e.height; F.probe_stride = (n + 255) & ~(VkDeviceSize)255;
    VkBufferCreateInfo bi = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = F.probe_stride * NFG, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT};
    VkResult r = vk.vkCreateBuffer(V.dev, &bi, NULL, &F.probe_buf);
    VkMemoryRequirements mr = {0}; if (!r) vk.vkGetBufferMemoryRequirements(V.dev, F.probe_buf, &mr);
    uint32_t t = r ? UINT32_MAX : vka_mem_type(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, 0);
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = mr.size, .memoryTypeIndex = t};
    if (!r && t == UINT32_MAX) r = VK_ERROR_OUT_OF_DEVICE_MEMORY;
    if (!r) r = vk.vkAllocateMemory(V.dev, &ai, NULL, &F.probe_mem);
    if (!r) r = vk.vkBindBufferMemory(V.dev, F.probe_buf, F.probe_mem, 0);
    void *map = NULL; if (!r) r = vk.vkMapMemory(V.dev, F.probe_mem, 0, VK_WHOLE_SIZE, 0, &map);
    if (!r && !(F.probe_last = malloc((size_t)n))) r = VK_ERROR_OUT_OF_HOST_MEMORY;
    if (r) { VRED("frame generation: still-picture buffer: %d (the check is off)", r); if (F.probe_buf) vk.vkDestroyBuffer(V.dev, F.probe_buf, NULL); if (F.probe_mem) vk.vkFreeMemory(V.dev, F.probe_mem, NULL);
             F.probe_buf = VK_NULL_HANDLE; F.probe_mem = VK_NULL_HANDLE; return 0; }
    F.probe_map = map;
    return 1;
}
static void probe_poll(void) {   // every finished submission's probe, oldest first
    for (;;) {
        int j = -1;
        for (int i = 0; i < NFG; i++) if (F.fr[i].probed && (j < 0 || F.fr[i].probe_count < F.fr[j].probe_count)) j = i;
        if (j < 0 || vk.vkWaitForFences(V.dev, 1, &F.fr[j].fence, VK_TRUE, 0) != VK_SUCCESS) return;
        F.fr[j].probed = 0;
        size_t n = (size_t)F.probe_ext.width * F.probe_ext.height; const uint8_t *p = F.probe_map + (size_t)j * F.probe_stride;
        int same = F.probe_last_count && F.fr[j].probe_count == F.probe_last_count + 1 && !memcmp(p, F.probe_last, n);
        F.still = same ? F.still + 1 : 0;
        memcpy(F.probe_last, p, n); F.probe_last_count = F.fr[j].probe_count;
    }
}

// An output as a vka_img, so the present shows it as it shows the window texture (blit or the rotated copy) and keeps it alive while it reads it
static vka_img *out_new(VkExtent2D e, int i, VkImageView *view) {
    vka_img *im = calloc(1, sizeof *im);
    if (!im) return NULL;
    im->serial = 0xF6000000ull + (uint64_t)i; im->refs = 1; im->inited = 1; im->gpu_owned = 1;
    im->f = (vka_fmt){VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_R8G8B8A8_UNORM, 0, 0, 4, 1, 1};
    im->d.target = NVN_TEXTURE_TARGET_2D; im->d.width = e.width; im->d.height = e.height;
    im->usage = VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT;
    im->aspect = VK_IMAGE_ASPECT_COLOR_BIT; im->w = e.width; im->h = e.height; im->depth = im->layers = im->levels = im->samples = 1;
    VkImageCreateInfo ci = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = im->f.vk, .extent = {e.width, e.height, 1}, .mipLevels = 1, .arrayLayers = 1,
        .samples = VK_SAMPLE_COUNT_1_BIT, .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = im->usage};
    VkResult r = vk.vkCreateImage(V.dev, &ci, NULL, &im->img);
    VkMemoryRequirements mr = {0}; if (!r) vk.vkGetImageMemoryRequirements(V.dev, im->img, &mr);
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = mr.size, .memoryTypeIndex = vka_mem_type(mr.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, 0)};
    if (!r && ai.memoryTypeIndex == UINT32_MAX) r = VK_ERROR_OUT_OF_DEVICE_MEMORY;
    if (!r) r = vk.vkAllocateMemory(V.dev, &ai, NULL, &im->m.dm);   // its own allocation (vka_imem with no block; size 0: not in the image memory stats)
    if (!r) r = vk.vkBindImageMemory(V.dev, im->img, im->m.dm, 0);
    VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = im->img, .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = im->f.vk, .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
    if (!r) r = vk.vkCreateImageView(V.dev, &vi, NULL, view);
    if (r) { VRED("frame generation: output image %ux%u: %d", e.width, e.height, r); vka_tex_drop(im); return NULL; }
    return im;
}
vka_img *vka_fg_image_new(VkExtent2D e, int i, VkImageView *view) { return out_new(e, i, view); }   // for a backend's own images (vka_fg_backend.h)

static VkFormat raw_unorm_twin(VkFormat f) {   // as vka_present.c's
    switch (f) {
    case VK_FORMAT_R8G8B8A8_SRGB: return VK_FORMAT_R8G8B8A8_UNORM;
    case VK_FORMAT_B8G8R8A8_SRGB: return VK_FORMAT_B8G8R8A8_UNORM;
    case VK_FORMAT_A8B8G8R8_SRGB_PACK32: return VK_FORMAT_A8B8G8R8_UNORM_PACK32;
    default: return f;
    }
}
// The window texture's own format when it shares an image of another format (vka_tex.c same_shape; vka_present.c present_fmt presents it through a view in that format),
// else VK_FORMAT_UNDEFINED. Fire Emblem Fortune's Weave's RGBA8 window textures can lie over its A2B10G10R10 target's image when that image is still alive at their first
// use: a blit reads the image's format, the chain got the RGBA8 bits as 10:10:10:2, and every generated frame was blue/violet noise while the game's own frames were clean.
static VkFormat own_fmt(const vka_img *im, int format) {
    VkFormat own = raw_unorm_twin(im->f.vk); vka_fmt wf;
    if (!format || !vka_fmt_of(format, &wf)) return VK_FORMAT_UNDEFINED;
    VkFormat w = raw_unorm_twin(wf.vk);
    if (w == own || !(vkfl_has(&im->fl, im->f.vk, w) || vkfl_has(&im->fl, im->f.vk, wf.vk))) return VK_FORMAT_UNDEFINED;
    return w;
}

static int rebuild_now(VkExtent2D e, int flow, size_t gens, int quality);
// On the present thread, which the game's thread waits for: the gates' time stands still meanwhile (vka_gate_host_stall), or a GPU wait for the game's next signal
// ran out during the chain's 327 ms and banned its event for the rest of the run
static int rebuild(VkExtent2D e, int flow, size_t gens, int quality) { vka_gate_host_stall(1); int ok = rebuild_now(e, flow, gens, quality); vka_gate_host_stall(0); return ok; }
static int rebuild_now(VkExtent2D e, int flow, size_t gens, int quality) {
    teardown();
    // Only the outputs the backend can write: LSFG's chain one per generated frame it has room for (all three before, two full-size RGBA8 images, 16.6 MB at 1080p,
    // never written at 2x); ZeroFG all of them (gens is LSFG_MAX_GENERATIONS for it: its first record lays them all out)
    for (size_t i = 0; i < gens && i < LSFG_MAX_GENERATIONS; i++) if (!(F.out[i] = out_new(e, (int)i, &F.out_view[i]))) { teardown(); return 0; }
    if (F.be == &LSFG) { L.gens = gens; L.quality = quality; }
    if (!F.be->build(e, flow, F.out, F.out_view)) { teardown(); return 0; }
    F.built = 1; F.ext = e; F.flow = flow; F.gens = gens; F.quality = quality; F.cgen++; F.still_frames = 0;
    if (F.be == &LSFG) { VkExtent2D pe; lsfg_chain_probe(L.chain, &pe); probe_make(pe); }   // the still-picture check (without the buffer it is off; LSFG only)
    return 1;
}

// GPU time of the frame generation (DM_LSFG_GPUTIME=0: off, live): a timestamp after the first barrier of each game frame's command buffer and one before its last,
// read back when its fence is next waited for. Every 600 game frames with generated frames, one log line: the average and the longest, the generated frames a game
// frame, and the order (DM_LSFG_SCHED). The copy of the window texture into the chain is in it
static struct { int ok; VkQueryPool qp; PFN_vkCmdResetQueryPool reset; PFN_vkCmdWriteTimestamp write; PFN_vkGetQueryPoolResults get; double tick; } T;
static struct { int serial; unsigned n, cgen; double sum, max, ng; } TA;   // over one chain and one order
static int gputime_ok(void) {
    if (T.ok) return T.ok > 0;
    T.ok = -1;
    PFN_vkCreateQueryPool create = (PFN_vkCreateQueryPool)vk.vkGetDeviceProcAddr(V.dev, "vkCreateQueryPool");
    T.reset = (PFN_vkCmdResetQueryPool)vk.vkGetDeviceProcAddr(V.dev, "vkCmdResetQueryPool");
    T.write = (PFN_vkCmdWriteTimestamp)vk.vkGetDeviceProcAddr(V.dev, "vkCmdWriteTimestamp");
    T.get = (PFN_vkGetQueryPoolResults)vk.vkGetDeviceProcAddr(V.dev, "vkGetQueryPoolResults");
    VkQueryPoolCreateInfo ci = {VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO, .queryType = VK_QUERY_TYPE_TIMESTAMP, .queryCount = 2 * NFG};
    uint32_t nq = 0; vk.vkGetPhysicalDeviceQueueFamilyProperties(V.pd, &nq, NULL);   // a queue without timestamps (as vka_exec.c ts_init)
    VkQueueFamilyProperties qfp[16]; if (nq > 16) nq = 16; vk.vkGetPhysicalDeviceQueueFamilyProperties(V.pd, &nq, qfp);
    if (V.qf >= nq || !qfp[V.qf].timestampValidBits ||
        !create || !T.reset || !T.write || !T.get || V.props.limits.timestampPeriod <= 0 || create(V.dev, &ci, NULL, &T.qp)) { VLOG("frame generation: no GPU timestamps"); return 0; }
    T.tick = V.props.limits.timestampPeriod;   // the driver's period (vka_dev.c corrects the known wrong ones); Banana's tick measured on the host clock (vka_ts_tick_ns) is not in this tree
    T.ok = 1;
    return 1;
}
static void gputime_take(unsigned k) {   // slot k's fence is signalled
    if (!F.fr[k].timed) return;
    F.fr[k].timed = 0;
    uint64_t t[2];
    if (F.fr[k].cgen != F.cgen) return;   // a sample of the chain before a rebuild (another mode or flow) is not counted for this one, nor labelled with its mode
    if (T.get(V.dev, T.qp, 2 * k, 2, sizeof t, t, 8, VK_QUERY_RESULT_64_BIT) || t[1] <= t[0]) return;
    if (TA.serial != F.fr[k].serial || TA.cgen != F.fr[k].cgen) { memset(&TA, 0, sizeof TA); TA.serial = F.fr[k].serial; TA.cgen = F.fr[k].cgen; }
    double ms = (double)(t[1] - t[0]) * T.tick / 1e6;
    if (F.fr[k].ng) { F.fg_ms = F.fg_ms > 0 ? F.fg_ms + (ms - F.fg_ms) * 0.1 : ms; F.fg_at = mono_s(); }   // (autoflow: this chain's frames that generated)
    TA.n++; TA.sum += ms; TA.ng += (double)F.fr[k].ng; if (ms > TA.max) TA.max = ms;
    if (TA.n == 600) {
        VLOG("frame generation: GPU %.2f ms a game frame on average (%.2f at most), %.2f generated frames a game frame, %s order, %s shaders, %ux%u flow %d%%; %u game frames "
             "not generated meanwhile for a still picture", TA.sum / TA.n, TA.max, TA.ng / TA.n, TA.serial ? "serial (DM_LSFG_SCHED=0)" : "wavefront",
             F.quality ? "quality" : "performance", F.ext.width, F.ext.height, F.flow, F.still_frames);
        int s = TA.serial; unsigned cg = TA.cgen; memset(&TA, 0, sizeof TA); TA.serial = s; TA.cgen = cg; F.still_frames = 0;
    }
}

// DM_LSFG_DUMP=<n> (live; set it again to another value to dump again): the next n game frames that generate write their chain's images and their generated frames as
// PNGs into the DM_CTL folder (lsfg-<count>-<name>.png), after the frame generation's submission is done; the present waits for it (a diagnostic: the frame hitches).
// RGBA8 as it is, R8 as grey, RGBA16F (motion) channel by channel as grey around 128 scaled to the largest magnitude, logged
static float half_f(uint16_t h) {
    uint32_t s = h >> 15, e = h >> 10 & 31, m = h & 1023; float v = e == 0 ? m / 16777216.0f : e == 31 ? 65504.0f : (1.0f + m / 1024.0f) * (float)(1u << e) / 32768.0f;
    return s ? -v : v;
}
static void fg_dump(unsigned k, uint64_t count, size_t ng) {
    lsfg_dbg_img im[16]; int n = F.be->debug_images ? F.be->debug_images(im, 12) : 0;   // (none: the generated frames only)
    for (size_t g = 0; g < ng && n < 16; g++) { static const char *gn[3] = {"gen0", "gen1", "gen2"}; im[n++] = (lsfg_dbg_img){F.out[g]->img, F.ext, VK_FORMAT_R8G8B8A8_UNORM, gn[g]}; }
    VkDeviceSize off[16], tot = 0;
    for (int i = 0; i < n; i++) { int bpp = im[i].fmt == VK_FORMAT_R8_UNORM ? 1 : im[i].fmt == VK_FORMAT_R16G16B16A16_SFLOAT ? 8 : 4; off[i] = tot; tot += ((VkDeviceSize)im[i].ext.width * im[i].ext.height * bpp + 255) & ~(VkDeviceSize)255; }
    vk.vkWaitForFences(V.dev, 1, &F.fr[k].fence, VK_TRUE, 2000000000ull);
    VkBuffer buf = VK_NULL_HANDLE; VkDeviceMemory mem = VK_NULL_HANDLE; void *map = NULL; VkCommandBuffer cb = VK_NULL_HANDLE; VkFence fe = VK_NULL_HANDLE;
    VkBufferCreateInfo bi = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = tot, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT};
    VkResult r = vk.vkCreateBuffer(V.dev, &bi, NULL, &buf);
    VkMemoryRequirements mr = {0}; if (!r) vk.vkGetBufferMemoryRequirements(V.dev, buf, &mr);
    uint32_t t = vka_mem_type(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, 0);
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = mr.size, .memoryTypeIndex = t};
    if (!r && t == UINT32_MAX) r = VK_ERROR_OUT_OF_DEVICE_MEMORY;
    if (!r) r = vk.vkAllocateMemory(V.dev, &ai, NULL, &mem);
    if (!r) r = vk.vkBindBufferMemory(V.dev, buf, mem, 0);
    if (!r) r = vk.vkMapMemory(V.dev, mem, 0, VK_WHOLE_SIZE, 0, &map);
    static VkCommandBuffer dcb;   // (one for every dump, from the frame generation's pool: the table has no vkFreeCommandBuffers)
    VkCommandBufferAllocateInfo ca = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = F.pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    if (!r && !dcb) r = vk.vkAllocateCommandBuffers(V.dev, &ca, &dcb);
    cb = dcb; if (!r) vk.vkResetCommandBuffer(cb, 0);
    VkFenceCreateInfo fi = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    if (!r) r = vk.vkCreateFence(V.dev, &fi, NULL, &fe);
    if (!r) {
        VkCommandBufferBeginInfo cbi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
        vk.vkBeginCommandBuffer(cb, &cbi); vka_barrier(cb);
        for (int i = 0; i < n; i++) { VkBufferImageCopy c = {off[i], 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {im[i].ext.width, im[i].ext.height, 1}}; vk.vkCmdCopyImageToBuffer(cb, im[i].img, VK_IMAGE_LAYOUT_GENERAL, buf, 1, &c); }
        VkMemoryBarrier mb = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
        vk.vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &mb, 0, NULL, 0, NULL);
        vk.vkEndCommandBuffer(cb);
        VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cb};
        pthread_mutex_lock(&V.qmu); r = vk.vkQueueSubmit(V.q, 1, &si, fe); pthread_mutex_unlock(&V.qmu);
        if (!r) r = vk.vkWaitForFences(V.dev, 1, &fe, VK_TRUE, 2000000000ull);
    }
    char line[600]; int o = snprintf(line, sizeof line, "frame generation: dump of game frame %llu (%zu generated, %ux%u, flow %d%%):", (unsigned long long)count, ng, F.ext.width, F.ext.height, F.flow);
    for (int i = 0; !r && i < n; i++) {
        int w = (int)im[i].ext.width, h = (int)im[i].ext.height; uint8_t *rgb = malloc((size_t)w * h * 3); if (!rgb) break;
        const uint8_t *s = (const uint8_t *)map + off[i]; float mx[3] = {0, 0, 0};
        if (im[i].fmt == VK_FORMAT_R16G16B16A16_SFLOAT) {
            const uint16_t *p = (const uint16_t *)s;
            for (size_t q = 0; q < (size_t)w * h; q++) for (int c = 0; c < 3; c++) { float v = fabsf(half_f(p[4 * q + c])); if (v > mx[c] && v < 65504.0f) mx[c] = v; }
            for (size_t q = 0; q < (size_t)w * h; q++) for (int c = 0; c < 3; c++) { float v = mx[c] > 0 ? half_f(p[4 * q + c]) / mx[c] : 0; if (v > 1) v = 1; if (v < -1) v = -1; rgb[3 * q + c] = (uint8_t)(128 + v * 127); }
        } else if (im[i].fmt == VK_FORMAT_R8_UNORM) { for (size_t q = 0; q < (size_t)w * h; q++) rgb[3 * q] = rgb[3 * q + 1] = rgb[3 * q + 2] = s[q]; }
        else { for (size_t q = 0; q < (size_t)w * h; q++) { rgb[3 * q] = s[4 * q]; rgb[3 * q + 1] = s[4 * q + 1]; rgb[3 * q + 2] = s[4 * q + 2]; } }
        char path[1200]; snprintf(path, sizeof path, "%s/lsfg-%llu-%s.png", vka_ctl_dir(), (unsigned long long)count, im[i].name);
        int ok = vka_png_rgb(path, rgb, w, h); free(rgb);
        if (o < (int)sizeof line) o += snprintf(line + o, sizeof line - (size_t)o, " %s %dx%d%s", im[i].name, w, h, ok ? "" : " (not written)");
        if (im[i].fmt == VK_FORMAT_R16G16B16A16_SFLOAT && o < (int)sizeof line) o += snprintf(line + o, sizeof line - (size_t)o, " [max %.3g %.3g %.3g]", mx[0], mx[1], mx[2]);
    }
    if (r) VLOG("frame generation: dump of game frame %llu failed (%d)", (unsigned long long)count, r); else VLOG("%s", line);
    if (fe) vk.vkDestroyFence(V.dev, fe, NULL);
    if (buf) vk.vkDestroyBuffer(V.dev, buf, NULL);
    if (mem) vk.vkFreeMemory(V.dev, mem, NULL);
}

static int fence_step(void *f) { return (int)vk.vkWaitForFences(V.dev, 1, (VkFence *)f, VK_TRUE, 100000000ull); }
// DM_VK_FG_GRID (vka_present.c present_one): the margin frame generation's grid adds to the compositor's deadline is the time a generation takes on the
// GPU, from its submission to its end, the 90th percentile of the last 64 timed. Its images are presented after the submission (present_one, below), so this is at least
// what is left of it when an image gets its time; it is all of it when a late chain starts again with the swapchain empty, the case the margin is for (with the
// swapchain full, the image's acquire waits and the generation is done before its time is chosen). The submission waits for the game frame's own work, so the figure is
// the phone's, the game's and the multiplier's, not a constant. A thread of its own waits for one submission at a time (the one handed over while it is idle); the
// slot's fence is not reset while it waits (fg_gw_release). Nothing runs while DM_VK_FG_GRID is 0 or DM_VK_FG_LEAD_US sets the margin
// (DM_VK_FG_LEAD_AUTO=1, vka_leadauto.h: the floor of the margin set from the display's reports, whatever DM_VK_FG_LEAD_US is)
static pthread_mutex_t g_gw_mu = PTHREAD_MUTEX_INITIALIZER; static pthread_cond_t g_gw_cv = PTHREAD_COND_INITIALIZER;
static VkFence g_gw_f; static int g_gw_slot = -1, g_gw_up;   // the submission's fence being waited for (slot -1: none)
static uint64_t g_gw_q;                                       // the submission being timed: when it was submitted
static uint64_t g_gw_s[64]; static unsigned g_gw_n; static _Atomic uint64_t g_gw_p90, g_gw_max; static _Atomic int g_gw_known;   // g_gw_max (DM_VK_FG_GRID_FRAC)
static int u64cmp(const void *a, const void *b) { uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b; return x < y ? -1 : x > y; }
static void fg_gw_record(uint64_t done) {   // (under g_gw_mu)
    g_gw_s[g_gw_n++ % 64] = done > g_gw_q ? done - g_gw_q : 0;
    if (g_gw_n >= 64 && g_gw_n % 16 == 0) { uint64_t c[64]; memcpy(c, g_gw_s, sizeof c); qsort(c, 64, sizeof c[0], u64cmp);
                                           atomic_store_explicit(&g_gw_p90, c[57], memory_order_relaxed); atomic_store_explicit(&g_gw_known, 1, memory_order_relaxed);
                                           atomic_store_explicit(&g_gw_max, c[63], memory_order_relaxed); }   // DM_VK_FG_GRID_FRAC
}
static void *fg_gw_main(void *a) {
    // At display priority (woken late, it would read the GPU slower than it is), not in the ADPF session: it only waits
    (void)a; pthread_setname_np(pthread_self(), "vk-fggpu"); setpriority(PRIO_PROCESS, 0, -8);
    pthread_mutex_lock(&g_gw_mu);
    for (;;) {
        while (!g_gw_f) pthread_cond_wait(&g_gw_cv, &g_gw_mu);
        VkFence f = g_gw_f; pthread_mutex_unlock(&g_gw_mu);
        VkResult r = vk.vkWaitForFences(V.dev, 1, &f, VK_TRUE, 1000000000ull); uint64_t done = now_ns();
        pthread_mutex_lock(&g_gw_mu);
        if (r == VK_SUCCESS) fg_gw_record(done);
        g_gw_f = VK_NULL_HANDLE; g_gw_slot = -1; pthread_cond_broadcast(&g_gw_cv);
    }
    return NULL;
}
static void fg_gw_take(unsigned k, VkFence f, uint64_t t) {   // after a submission made at t: time it when the thread is idle
    if (!VKA_ENV("DM_VK_FG_GRID", 0) || (VKA_ENV("DM_VK_FG_LEAD_US", -1) >= 0 && !VKA_ENV("DM_VK_FG_LEAD_AUTO", 0) && !VKA_ENV("DM_VK_FG_GRID_FRAC", 0))) return;   // DM_VK_FG_LEAD_AUTO's floor, DM_VK_FG_GRID_FRAC's cushion
    pthread_mutex_lock(&g_gw_mu);
    if (!g_gw_up) { pthread_t th; g_gw_up = pthread_create(&th, NULL, fg_gw_main, NULL) ? -1 : 1; if (g_gw_up > 0) pthread_detach(th); }
    if (g_gw_up > 0 && !g_gw_f) { g_gw_q = t; g_gw_f = f; g_gw_slot = (int)k; pthread_cond_signal(&g_gw_cv); }
    pthread_mutex_unlock(&g_gw_mu);
}
static void fg_gw_release(unsigned k) {   // before slot k's fence is reset: the thread is done waiting for it
    if (!g_gw_up) return;   // (no thread: nothing waits; g_gw_up is set once, on the present thread, as this runs)
    pthread_mutex_lock(&g_gw_mu); while (g_gw_slot == (int)k) pthread_cond_wait(&g_gw_cv, &g_gw_mu); pthread_mutex_unlock(&g_gw_mu);
}
uint64_t vka_fg_gpu_ns(int *known) { if (known) *known = atomic_load_explicit(&g_gw_known, memory_order_relaxed); return atomic_load_explicit(&g_gw_p90, memory_order_relaxed); }
uint64_t vka_fg_gpu_max_ns(void) { return atomic_load_explicit(&g_gw_max, memory_order_relaxed); }   // DM_VK_FG_GRID_FRAC (the slowest of the same 64; 0: not known)
int vka_fg_frame(uint64_t serial, const int *crop, double period, uint64_t fence, int format,
                 double acq_s, double game_wait_s, vka_img **gen, double *hold, double *out_period, uint64_t *wait_ns) {
    settings_init();
    *hold = 0; *out_period = 0; *wait_ns = 0;
    if (vka_hung()) return 0;
    int on = atomic_load(&g_on) > 0, mult = atomic_load(&g_mult), target = atomic_load(&g_target), flow = atomic_load(&g_flow);
    int live = atomic_load(&g_live_ask);
    if (F.state && vka_fg_backend_switch(live, F.ask)) {   // another generator chosen in game: drop this one (or its failure) and pick again
        VLOG("frame generation: %s chosen in game (was %s)", vka_fg_ask_name(live), F.be ? F.be->name : "unavailable");
        teardown(); F.state = 0; F.be = NULL; atomic_store(&g_backend, -1);
    }
    if (!on) {
        if (F.built) { teardown(); VLOG("frame generation off"); }
        // Off forgets a failure (LSFG without its DLL, say): the overlay and the panel say off, and the next on tries the choice again
        if (F.state < 0) { F.state = vka_fg_state_when_off(F.state); F.be = NULL; atomic_store(&g_backend, -1); }
        atomic_store(&g_state, 0); reason("%s", "off");
        vka_fps_fg(0, 1);
        return 0;
    }
    if (!load()) { vka_fps_fg(-1, 1); return 0; }
    // The game's frame period is never shorter than the host's frame limit allows (hle_fpslock.c): a game that asks for interval 1 (16.7 ms) but is held to 30 fps has two
    // refreshes of a 60 Hz panel a frame, room for one generated frame, and its output rate is 60, not 120. Donkey Kong Bananza's presents ride the host's tick
    // (DM_PRESENT_INTERVAL=display, 8.3 ms at 120 Hz) whatever its limit
    int nxhost_fps_limit_get(void) __attribute__((weak)), nxhost_fps_decoupled(void) __attribute__((weak));
    { int lim = &nxhost_fps_limit_get ? nxhost_fps_limit_get() : 0; if (lim > 0 && period < 1.0 / lim) period = 1.0 / lim; }
    // The window's frame rate: a shorter output period at once, a longer one only after it held for 2 s. DKB switches its own present interval between 1 and 2 (60 and
    // 30 fps) many times a minute, and each switch would change the panel's mode (120 <-> 60 Hz); the generated frames are paced by hold, not by the panel's rate
    double want = target > 0 ? 1.0 / target : period / (mult < 2 ? 2 : mult > 4 ? 4 : mult), tnow = mono_s();
    if (F.out_period <= 0 || want < F.out_period - 1e-4) { F.out_period = want; F.longer_since = 0; }
    else if (want > F.out_period + 1e-4) { if (!F.longer_since) F.longer_since = tnow; else if (tnow - F.longer_since >= 2.0) { F.out_period = want; F.longer_since = 0; } }
    else F.longer_since = 0;
    *out_period = F.out_period;
    vka_img *im = vka_tex_acquire(serial);
    if (!im) return 0;
    int cx = 0, cy = 0, cw = (int)im->w, ch = (int)im->h;
    if (crop && crop[2] > 0 && crop[3] > 0) { cx = crop[0]; cy = crop[1]; cw = crop[2]; ch = crop[3]; }
    if (im->rsc && crop && crop[2] > 0 && crop[3] > 0 && !vka_rs_rect(im, &cx, &cy, &cw, &ch)) { cx = cy = 0; cw = (int)im->w; ch = (int)im->h; }   // DM_RES_SCALE: the crop in a scaled window texture's pixels (the chain is then made at that size, as the present reads it)
    VkFormatProperties fp = {0}; vk.vkGetPhysicalDeviceFormatProperties(V.pd, im->f.vk, &fp);
    if (!im->inited || im->aspect != VK_IMAGE_ASPECT_COLOR_BIT || im->f.kind || im->samples != 1 || !(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_BLIT_SRC_BIT) || cw <= 0 || ch <= 0) {
        VRED_ONCE("frame generation: window texture serial %llu (format %#x) cannot be copied into the chain: not generating", (unsigned long long)im->serial, im->d.format);
        vka_tex_drop(im); F.warm_streak = 0; atomic_store(&g_state, 2); vka_fps_fg(2, 1); return 0;
    }
    // A window texture over an image of another format: copied bit for bit (both 32-bit formats, one sample) into the RGBA8 input (lsfg_chain.c LSFG_FORMAT), so the chain reads it in its own format.
    // Any other format has no such copy into the input: no frame generated
    VkFormat wv = own_fmt(im, format);
    if (wv && (wv != VK_FORMAT_R8G8B8A8_UNORM || !(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_TRANSFER_SRC_BIT) || !(im->usage & VK_IMAGE_USAGE_TRANSFER_SRC_BIT))) {
        VRED_ONCE("frame generation: window texture serial %llu (NVN format %#x, VkFormat %d) shares an image of VkFormat %d (owner serial %llu) and cannot be copied into the chain in its own format: not generating",
                  (unsigned long long)serial, format, wv, im->f.vk, (unsigned long long)im->serial);
        vka_tex_drop(im); F.warm_streak = 0; atomic_store(&g_state, 2); vka_fps_fg(2, 1); return 0;
    }
    if (wv) { static int told; if (!told++) VLOG("frame generation: window texture serial %llu (NVN format %#x, VkFormat %d) shares an image of VkFormat %d (owner serial %llu): copied in its own format",
                                                (unsigned long long)serial, format, wv, im->f.vk, (unsigned long long)im->serial); }
    VkExtent2D e = {(uint32_t)cw, (uint32_t)ch};
    // Room for the generated frames the settings can ask for (with LSFG each has working images of its own, lsfg_chain.c): the multiplier's, or all with a target rate.
    // A larger multiplier makes the chain again; a smaller one keeps it until it is made again for another reason. ZeroFG: all
    int is_lsfg = F.be == &LSFG;
    size_t gens = !is_lsfg || target > 0 ? LSFG_MAX_GENERATIONS : (size_t)((mult < 2 ? 2 : mult > 4 ? 4 : mult) - 1);
    // LSFG's shader set: quality when asked for and the DLL has it (else performance, said once in the log and in the status)
    int want_q = atomic_load(&g_quality);   // read once (the JNI thread may change it meanwhile)
    int quality = is_lsfg && want_q && L.mods.quality && !F.q_broken;
    if (is_lsfg && want_q && !L.mods.quality) VRED_ONCE("frame generation: quality asked for, but this Lossless.dll has no quality shader set: performance");
    // Autoflow (DM_LSFG_AUTOFLOW=<% of the game's frame interval>, live, default 0 = off here; Banana's 25): the flow resolution the user picked is the most it uses. While frame
    // generation's measured GPU time (DM_LSFG_GPUTIME; the average of the frames that generated, at this chain's flow) takes more than that share of the game's frame
    // interval for 2 s, the flow drops a step of 25 points (not under 25 %); while a step up would keep it under 0.8 of the share (the time taken to grow with the flow's
    // area) for 10 s, it rises a step, never above the user's. Each step makes the chain again (its pipelines are kept). The pacer only drops generated frames when the
    // game slows; this lowers their cost first. A backend without a flow (ZeroFG) is not made again for it
    {
        int user = flow > 0 ? flow : 100, budget = VKA_ENV("DM_LSFG_AUTOFLOW", 0);   // off by default (a flow the player did not pick, and Performance / Quality compared at the same flow)
        if (budget <= 0 || !F.be->uses_flow || !F.auto_flow || F.auto_flow > user || F.af_user != user) { F.auto_flow = user; F.af_user = user; F.af_dir = 0; }
        else if (F.fg_ms > 0 && tnow - F.fg_at < 1.0 && F.pacer.smoothed_interval > 0) {
            double share = F.fg_ms / (F.pacer.smoothed_interval * 1e3) * 100.0, up = F.auto_flow + 25 > user ? user : F.auto_flow + 25;
            int lo = F.auto_flow - 25 < 25 ? 25 : F.auto_flow - 25, hi = (int)up;
            int dir = share > budget && lo < F.auto_flow ? -1 : hi > F.auto_flow && share * (up / F.auto_flow) * (up / F.auto_flow) < budget * 0.8 ? 1 : 0;
            if (dir != F.af_dir) { F.af_dir = dir; F.af_since = tnow; }
            else if (dir && tnow - F.af_since >= (dir < 0 ? 2.0 : 10.0)) {
                int nf = dir < 0 ? lo : hi;
                VLOG("frame generation: flow %d%% -> %d%% (autoflow: GPU %.2f ms a game frame, %.0f%% of the %.1f ms game frame interval, DM_LSFG_AUTOFLOW=%d%%; the setting is %d%%)",
                     F.auto_flow, nf, F.fg_ms, share, F.pacer.smoothed_interval * 1e3, budget, user);
                F.auto_flow = nf; F.af_dir = 0; F.fg_ms = 0;
            }
        } else F.af_dir = 0;
        flow = F.auto_flow;
    }
    if (!F.built || F.ext.width != e.width || F.ext.height != e.height || (F.be->uses_flow && F.flow != flow) || F.gens < gens || F.quality != quality) {
        int ok = rebuild(e, flow, gens, quality);
        // a quality chain that cannot be made (pipelines, memory: about a fifth more working images) falls back to performance for the run instead of no frame generation
        if (!ok && quality) { F.q_broken = 1; quality = 0; VRED("frame generation: the quality chain could not be made: performance shaders for this run"); ok = rebuild(e, flow, gens, 0); }
        if (!ok) { vka_tex_drop(im); unavailable("%s", "the frame generation chain could not be made (see the [RED] lines)"); vka_fps_fg(-1, 1); return 0; }
    }
    F.pacer.decoupled = &nxhost_fps_decoupled && nxhost_fps_decoupled();   // the game's speed follows its measured rate (hle_fpslock.c sead_rate), not only held by the limiter
    F.pacer.min_base = (float)VKA_ENV("DM_LSFG_MIN_FPS", 30);   // its floor (live)
    // DM_VK_FG_REFRESH_CAP=0: no cap (a driver whose display timing reports a refresh the panel does not run at)
    uint64_t rns = VKA_ENV("DM_VK_FG_REFRESH_CAP", 1) ? vka_refresh_ns() : 0;
    uint64_t count = F.count;
    // break FIFO/display_timing slowdown feedback loop in vka_fg_pace_step
    vka_fg_pace_out po = vka_fg_pace_step(&F.pacer, &F.count, &F.warm_streak, F.gens, mult, target, period, rns, mono_s(), F.prev_ng, acq_s, game_wait_s);
    int warm = po.warm, capped = po.capped;
    size_t ng = po.ng;
    { static int was_thr, nthr;
      if (po.throttled && (!was_thr || nthr < 4) && nthr < 16) {
          nthr++;
          VLOG("frame generation: display backpressure detected (acq %.1f ms, game wait %.1f ms, smoothed %.1f ms -> %.1f ms, period %.1f ms)",
               acq_s * 1e3, game_wait_s * 1e3, F.pacer.smoothed_interval * 1e3, po.interval * 1e3, period * 1e3);
      }
      was_thr = po.throttled; }
    probe_poll();   // (the still-picture check: the submissions done since)
    // DM_LSFG_STILL=<n> identical game frames in a row first (default 8; 1 = Banana's 3; 0 = off): a game that shows each picture 2 or 3 times (20 fps animation,
    // 30 fps menus at 60) keeps its generated frames at the transitions, a menu or loading screen held still stops after a quarter of a second at 30 fps
    int still_n = VKA_ENV("DM_LSFG_STILL", 8); if (still_n == 1) still_n = 3;
    int still = ng && still_n > 0 && F.still + 1 >= (uint32_t)still_n && F.probe_buf;
    if (still) { ng = 0; F.pacer.issued = 0; F.still_frames++; }

    unsigned k = F.fi++ % (unsigned)F.be->slots;
    if (!F.fr[k].cb) {
        if (!F.pool) { VkCommandPoolCreateInfo pi = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, .queueFamilyIndex = V.qf}; vk.vkCreateCommandPool(V.dev, &pi, NULL, &F.pool); }
        VkCommandBufferAllocateInfo ai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = F.pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
        VkFenceCreateInfo fi = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, .flags = VK_FENCE_CREATE_SIGNALED_BIT};
        vk.vkAllocateCommandBuffers(V.dev, &ai, &F.fr[k].cb); vk.vkCreateFence(V.dev, &fi, NULL, &F.fr[k].fence);
    }
    if (F.fr[k].submitted) {
        VkResult wait = (VkResult)vka_fg_wait_bounded(fence_step, vka_hung, &F.fr[k].fence, VK_TIMEOUT);   // 100 ms steps until a GPU hang (vka_fg_pace.h)
        if (wait != VK_SUCCESS) {
            if (wait == VK_ERROR_DEVICE_LOST) vka_device_lost("vkWaitForFences on a frame generation submission");
            // The old input can still be in use. Skip the new one and leave the fence and command buffer for a later wait.
            vka_tex_drop(im); F.count = count; F.warm_streak = 0; F.pacer.issued = 0; F.prev_ng = 0;
            return 0;
        }
    }
    gputime_take(k); probe_poll();
    if (F.fr[k].held) { vka_tex_drop(F.fr[k].held); F.fr[k].held = NULL; }
    fg_gw_release(k);   // DM_VK_FG_GRID
    vk.vkResetFences(V.dev, 1, &F.fr[k].fence);
    VkCommandBuffer cb = F.fr[k].cb; vk.vkResetCommandBuffer(cb, 0);
    VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    vk.vkBeginCommandBuffer(cb, &bi);
    // DM_LSFG_SCHED=0 (live): the generated frames one after another with a barrier before every pass (Eden's order) instead of the wavefront (lsfg_chain.c), for A/B
    int in_order = !VKA_ENV("DM_LSFG_SCHED", 1), timed = ng && VKA_ENV("DM_LSFG_GPUTIME", 1) && gputime_ok();
    if (timed) T.reset(cb, T.qp, 2 * k, 2);
    vka_barrier(cb);   // the replay's writes to the window texture, and the presents still reading the outputs (earlier submissions)
    if (timed) T.write(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, T.qp, 2 * k);   // after the barrier above (TOP_OF_PIPE would count the work queued before it)
    if (F.be->begin) F.be->begin(cb);
    if (wv) {   // the same rectangle as the blit (1:1, no flip), without the read in the image's format
        VkImageCopy c = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {cx, cy, 0}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {(uint32_t)cw, (uint32_t)ch, 1}};
        vk.vkCmdCopyImage(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, F.be->input(count), VK_IMAGE_LAYOUT_GENERAL, 1, &c);
    } else {
        VkImageBlit b = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{cx, cy, 0}, {cx + cw, cy + ch, 1}}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {cw, ch, 1}}};
        vk.vkCmdBlitImage(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, F.be->input(count), VK_IMAGE_LAYOUT_GENERAL, 1, &b, VK_FILTER_NEAREST);
    }
    if (F.be == &LSFG) L.serial = in_order;
    ng = F.be->record(cb, k, count, warm, ng);   // the generated frames into F.out[0..ng): fewer when the backend could not record them
    if (timed) T.write(cb, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, T.qp, 2 * k + 1);
    F.fr[k].timed = timed; F.fr[k].serial = in_order; F.fr[k].ng = ng; F.fr[k].flow = F.flow; F.fr[k].cgen = F.cgen;
    vka_barrier(cb);   // the outputs for the presents after this
    if (warm && F.probe_buf && still_n > 0) {   // the still-picture check's probe, behind the barrier above (the shared passes wrote it)
        VkExtent2D pe; VkImage pimg = lsfg_chain_probe(L.chain, &pe);
        VkBufferImageCopy pc = {(VkDeviceSize)k * F.probe_stride, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {pe.width, pe.height, 1}};
        vk.vkCmdCopyImageToBuffer(cb, pimg, VK_IMAGE_LAYOUT_GENERAL, F.probe_buf, 1, &pc);
        VkMemoryBarrier hb = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
        vk.vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &hb, 0, NULL, 0, NULL);
        F.fr[k].probed = 1; F.fr[k].probe_count = count;
    }
    vk.vkEndCommandBuffer(cb);
    VkPipelineStageFlags st = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    VkTimelineSemaphoreSubmitInfo ti = {VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO, .waitSemaphoreValueCount = 1, .pWaitSemaphoreValues = &fence};
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, .pNext = &ti, .waitSemaphoreCount = fence ? 1 : 0, .pWaitSemaphores = &V.tl, .pWaitDstStageMask = &st,
                       .commandBufferCount = 1, .pCommandBuffers = &cb};
    // The game frame done on the GPU before the queue lock is taken, as the present's own pre-wait (vka_present.c present_one): on Turnip/KGSL a submission that waits for
    // a timeline value still pending can block inside vkQueueSubmit with the lock held. The time is the game's GPU wait for the pacer (*wait_ns, present_main).
    // DM_VK_PRESENT_PREWAIT=0 turns this off too
    if (fence && !vka_hung() && VKA_ENV("DM_VK_PRESENT_PREWAIT", -1) != 0 && fence <= __atomic_load_n(&V.tl_queued, __ATOMIC_ACQUIRE)) {
        uint64_t t0 = now_ns(); VkResult vka_tl_wait(VkSemaphore s, uint64_t v, uint64_t timeout_ns); vka_tl_wait(V.tl, fence, vka_hang_ns()); *wait_ns = now_ns() - t0;
    }
    // A hang declared during that wait: no submit that waits for a value never signalled while holding the lock. The frame is dropped as a failed submit is
    if (vka_hung()) { vka_tex_drop(im); F.fr[k].submitted = 0; F.count = count; F.warm_streak = 0; F.pacer.issued = 0; F.prev_ng = 0; F.fr[k].timed = 0; F.fr[k].probed = 0; return 0; }
    // Under the queue lock a value not yet handed to the queue is lowered to the last one that was (waiting for a later one would wait for a batch queued behind this
    // submission)
    uint64_t tsub = now_ns();   // DM_VK_FG_GRID (fg_gw_take)
    pthread_mutex_lock(&V.qmu);
    if (fence > V.tl_queued) { static _Atomic int n; if (atomic_fetch_add(&n, 1) < 4) VRED("frame generation waited for fence %llu, %llu is the last handed to the queue: waits for that", (unsigned long long)fence, (unsigned long long)V.tl_queued); fence = V.tl_queued; }
    VkResult r = vk.vkQueueSubmit(V.q, 1, &si, F.fr[k].fence); pthread_mutex_unlock(&V.qmu);
    if (!r) fg_gw_take(k, F.fr[k].fence, tsub);   // DM_VK_FG_GRID
    F.fr[k].submitted = r == VK_SUCCESS;   // teardown can release the held image without changing the fence
    F.fr[k].held = im;   // the window texture stays alive until this submission is done
    if (r == VK_ERROR_DEVICE_LOST) { vka_device_lost("a frame generation submission"); return 0; }
    if (r) {
        static _Atomic int n; if (atomic_fetch_add(&n, 1) < 8) VRED("frame generation submission %d", r);
        // No work will signal the reset fence or fill this input. Leave the slot idle and retry the same input index on the next game frame.
        vka_tex_drop(im); F.fr[k].held = NULL;
        F.count = count; F.warm_streak = 0; F.pacer.issued = 0; ng = 0; F.fr[k].timed = 0; F.fr[k].probed = 0;
    }
    { static int last, left; int d = VKA_ENV("DM_LSFG_DUMP", 0);   // (see fg_dump)
      if (d != last) { last = d; left = d > 0 ? d : 0; }
      if (left > 0 && ng) { left--; fg_dump(k, count, ng); } }
    for (size_t g = 0; g < ng; g++) gen[g] = F.out[g];
    F.prev_ng = ng;
    double interval = po.interval;
    if (ng) *hold = po.hold;
    int st2 = ng ? 1 : 2;
    static int was_capped, was_still;
    // Why nothing is generated, in the status the launcher shows ("waiting for a steady frame rate" covered every case before, also a game held under its floor for good)
    char idle[160] = "on, waiting for a steady frame rate";
    float base = F.pacer.smoothed_interval > 0 ? 1.0f / F.pacer.smoothed_interval : 0;
    if (st2 == 2 && target > 0 && warm && base > 0) {
        if (F.pacer.decoupled && base < lsfg_pacer_floor(&F.pacer))
            snprintf(idle, sizeof idle, "on, the game runs at %.0f fps, under the %.0f fps it is held to (DM_LSFG_MIN_FPS): generating would slow it", base, lsfg_pacer_floor(&F.pacer));
        else if (base >= target * 0.95f) snprintf(idle, sizeof idle, "on, the game itself reaches the %d fps target", target);
    }
    static char last_idle[160];
    int idle_changed = st2 == 2 && strcmp(idle, last_idle);
    // quality asked for with a Lossless.dll that has no quality set: the status says performance is used (the in-game panel's "Now:" line)
    int noq = is_lsfg && want_q && (!L.mods.quality || F.q_broken); static int was_noq;
    if (atomic_exchange(&g_state, st2) != st2 || noq != was_noq || (st2 == 2 && (capped != was_capped || still != was_still || idle_changed))) {
        was_noq = noq;
        snprintf(last_idle, sizeof last_idle, "%s", idle);
        char why[96]; snprintf(why, sizeof why, "on, the display runs at %.0f Hz: no refresh left for a generated frame", rns ? 1e9 / (double)rns : 0.0);
        reason("%s", st2 == 1 ? (noq ? (L.mods.quality ? "generating, performance shaders: the quality chain could not be made" : "generating, performance shaders: this Lossless.dll has no quality set") : "generating") : still ? "on, the picture is still: nothing to generate" : capped ? why : idle);
        { static double last; if (st2 == 2 && still && tnow - last >= 10.0) { last = tnow; VLOG("frame generation: the picture is still (%u identical game frames): not generating until it changes (at most a line in 10 s)", F.still + 1); } }
        static int ncap; if (st2 == 2 && capped && ncap++ < 4) VLOG("frame generation: not generating, %s (game frame period %.1f ms, measured %.1f ms)", why + 4, period * 1e3, F.pacer.smoothed_interval * 1e3);
        static int logged; if (st2 == 1 && !logged) { logged = 1; VLOG("frame generation: first %zu generated frame(s), game frame interval %.1f ms", ng, interval * 1e3); }
    }
    was_capped = st2 == 2 && capped; was_still = st2 == 2 && still;
    vka_fps_fg(st2, (int)ng + 1);
    return (int)ng;
}
#endif
