// PEANUTS: the free space of a foldable (dev.peanuts.FreeSpace), the host's side (the whole file; included once by vka_present.c, between ovl_image and ovl_draw,
// whose overlay state it reads and extends). The pure part, where a part of the overlay image goes on the display, is vka_freespace.h.
//
// Three things, all drawn into the game's own images by the present, as the overlay is (issue #34: a view over the game's SurfaceView that changes makes the
// window draw again on the GPU and gives the compositor a second moving layer):
//  - The stats block in bands (fs_bands): each band a part of the block into a rectangle of the display, the zones' backgrounds first, then the lines
//    (engine/peanuts/peanuts_graph.c peanuts_ovl_bands). The block is then not drawn in its corner.
//  - A part of a block given again (nxhost_overlay_patch, ovl_patch_up): the frame-time graph at every game frame. A present with only patches since the image last
//    took the blocks sends those parts, not the blocks.
//  - The companion's page (pg_draw): its own image, only the rows the runtime changed sent up, drawn into its rectangle with the linear sampler.
// Without Free space: one lock and one test per present (peanuts_page_rect), one atomic in peanuts_ovl_bands, and the overlay's whole-block path as before.
#include "vka_freespace.h"

__attribute__((weak)) int peanuts_ovl_bands(int slot, int ew, int eh, int *out, int max);   // the stats block's bands (engine/peanuts/peanuts_graph.c); 0 = its corner, -1 = not drawn
__attribute__((weak)) int peanuts_page_rect(int ew, int eh, int out[4]);   // the page's rectangle of the display (engine/peanuts/peanuts_graph.c); 0 = not shown there
__attribute__((weak)) int nxhost_peanuts_frame_size_try(int *w, int *h);   // the page's size (engine/peanuts/peanuts.c), 0 while busy; asking also tells the runtime the page is seen
__attribute__((weak)) int peanuts_page_take(void *dst, int w, int h, int all, int r[4]);   // the page's rows changed since the last take (engine/peanuts/peanuts.c)

// ---------- A part of a block given again ----------
// Under g_omu: the part changed per slot since the image last took it, and the g_ogen of the last whole set
static int g_opart[OVL_SLOTS][4], g_oparted[OVL_SLOTS]; static uint64_t g_ofullgen;
static void fs_whole(int slot) { g_oparted[slot] = 0; g_ofullgen = g_ogen; }
// x, y, w x h of a block set before, given again (px: those pixels, stride bytes a row). 0 when the block is not that size or the part is outside it: the caller sets
// the whole block then
int nxhost_overlay_patch(int slot, int bw, int bh, int x, int y, int w, int h, const void *px, int stride) {
    if (slot < 0 || slot >= OVL_SLOTS || !px || w <= 0 || h <= 0 || stride < w * 4 || x < 0 || y < 0) return 0;
    pthread_mutex_lock(&g_omu);
    int ok = g_oin[slot].w == bw && g_oin[slot].h == bh && x + w <= bw && y + h <= bh;
    if (ok) {
        for (int r = 0; r < h; r++) memcpy(g_oin[slot].px + ((size_t)(y + r) * bw + x) * 4, (const uint8_t *)px + (size_t)r * stride, (size_t)w * 4);
        int *q = g_opart[slot];
        if (!g_oparted[slot]) { q[0] = x; q[1] = y; q[2] = x + w; q[3] = y + h; g_oparted[slot] = 1; }
        else { if (x < q[0]) q[0] = x; if (y < q[1]) q[1] = y; if (x + w > q[2]) q[2] = x + w; if (y + h > q[3]) q[3] = y + h; }
        g_ogen++;
    }
    pthread_mutex_unlock(&g_omu);
    return ok;
}

// Frame k: only the parts patched since the image took the blocks, when no block was set whole meanwhile and the image holds each at its size. 1 = done (g_ovl.gen moved on)
static int ovl_patch_up(VkCommandBuffer cb, unsigned k) {
    if (!g_ovl.img || g_ovl.fresh) return 0;
    pthread_mutex_lock(&g_omu);
    int ok = g_ofullgen <= g_ovl.gen;   // no whole set the image has not taken
    for (int s = 0; s < OVL_SLOTS && ok; s++) ok = g_oin[s].w == g_ovl.w_[s] && g_oin[s].h == g_ovl.h_[s];
    VkBufferImageCopy rg[OVL_SLOTS]; uint32_t nrg = 0; VkDeviceSize off = 0;
    for (int s = 0; s < OVL_SLOTS && ok; s++) {
        if (!g_oparted[s]) continue;
        const int *q = g_opart[s]; int w = q[2] - q[0], h = q[3] - q[1], bw = g_oin[s].w;
        if (off + (VkDeviceSize)w * h * 4 > g_ovl.bcap) { ok = 0; break; }
        for (int r = 0; r < h; r++) memcpy((uint8_t *)g_ovl.map[k] + off + (size_t)r * w * 4, g_oin[s].px + ((size_t)(q[1] + r) * bw + q[0]) * 4, (size_t)w * 4);
        rg[nrg++] = (VkBufferImageCopy){off, (uint32_t)w, (uint32_t)h, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {q[0], g_ovl.y[s] + q[1], 0}, {(uint32_t)w, (uint32_t)h, 1}};
        off += (VkDeviceSize)w * h * 4;
    }
    if (ok) { for (int s = 0; s < OVL_SLOTS; s++) g_oparted[s] = 0; g_ovl.gen = g_ogen; }
    pthread_mutex_unlock(&g_omu);
    if (!ok) return 0;
    if (nrg) {
        vka_img_barrier(cb, g_ovl.img, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_GENERAL);   // earlier presents' reads
        vk.vkCmdCopyBufferToImage(cb, g_ovl.buf[k], g_ovl.img, VK_IMAGE_LAYOUT_GENERAL, nrg, rg);
        vka_barrier(cb);
    }
    return 1;
}

// ---------- The stats block in bands ----------
enum { FS_BANDS = 64 };   // the most bands (engine/peanuts/peanuts_graph.h PN_BANDS_MAX)
// The bands of slot 1 into d from d[*nd] on, the drawn area grown to hold them (x0, y0, x1, y1). How many bands the plan has, 0 = the block in its corner, -1 = the
// block not drawn at this present (a turn or a fold in progress: peanuts_ovl_bands). A band outside the block the image holds is left out
static int fs_bands(int ew, int eh, vko_draw *d, int *pnd, int *px0, int *py0, int *px1, int *py1) {
    int band[FS_BANDS * 8], nb = peanuts_ovl_bands && g_ovl.w_[1] > 0 ? peanuts_ovl_bands(1, ew, eh, band, FS_BANDS) : 0;
    int nd = *pnd, x0 = *px0, y0 = *py0, x1 = *px1, y1 = *py1;
    for (int i = 0; i < nb; i++) {
        const int *q = band + i * 8;   // dx, dy, dw, dh, sx, sy, sw, sh
        if (q[4] < 0 || q[5] < 0 || q[4] + q[6] > g_ovl.w_[1] || q[5] + q[7] > g_ovl.h_[1]) continue;
        if (!vko_place_rect((int)g_pre, (int)g_ext.width, (int)g_ext.height, ew, eh, q[0], q[1], q[2], q[3], q[4], g_ovl.y[1] + q[5], q[6], q[7], (int)g_ovl.w, (int)g_ovl.h, &d[nd])) continue;
        if (d[nd].x < x0) x0 = d[nd].x;
        if (d[nd].y < y0) y0 = d[nd].y;
        if (d[nd].x + d[nd].w > x1) x1 = d[nd].x + d[nd].w;
        if (d[nd].y + d[nd].h > y1) y1 = d[nd].y + d[nd].h;
        nd++;
    }
    *pnd = nd; *px0 = x0; *py0 = y0; *px1 = x1; *py1 = y1;
    return nb;
}

// ---------- The companion's page ----------
// The page has its own image, exactly its size (a new size makes it again), and NFRAME upload buffers. A present sends up only the rows the runtime changed since the
// last (peanuts_page_take: a moving marker costs its rectangle), and draws the image into its rectangle with the linear sampler (the page is scaled to the free space).
// The page is opaque: its bytes are premultiplied over black, as the second screen's view shows them, and the image's view reads its alpha as 1. The present never waits
// for the runtime: a take while the runtime is writing the page is skipped, and the next present takes it. The image and its buffers (about 21 MB for 1240 x 1080) are
// freed once the page has not been drawn for PG_KEEP presents (the companion hidden, the game folded to the outer screen). A resource that fails turns this off for the
// process, said once; the launcher's view still takes the touches
enum { PG_KEEP = 300 };   // presents: 5 s at 60 a second, far more than NFRAME (every command buffer that read the image has had its fence waited for)
static struct {
    VkImage img; VkDeviceMemory mem; VkImageView view; int w, h, fresh, failed, unused;
    VkBuffer buf[NFRAME]; VkDeviceMemory bmem[NFRAME]; void *map[NFRAME];
    VkDescriptorPool pool; VkDescriptorSet set;
} g_pg;
static void pg_free(void) {
    if (g_pg.view) vk.vkDestroyImageView(V.dev, g_pg.view, NULL);
    if (g_pg.img) vk.vkDestroyImage(V.dev, g_pg.img, NULL);
    if (g_pg.mem) vk.vkFreeMemory(V.dev, g_pg.mem, NULL);
    for (int k = 0; k < NFRAME; k++) {
        if (g_pg.buf[k]) vk.vkDestroyBuffer(V.dev, g_pg.buf[k], NULL);
        if (g_pg.bmem[k]) vk.vkFreeMemory(V.dev, g_pg.bmem[k], NULL);
        g_pg.buf[k] = VK_NULL_HANDLE; g_pg.bmem[k] = VK_NULL_HANDLE; g_pg.map[k] = NULL;
    }
    g_pg.view = VK_NULL_HANDLE; g_pg.img = VK_NULL_HANDLE; g_pg.mem = VK_NULL_HANDLE; g_pg.w = g_pg.h = 0;
}
static void pg_fail(const char *what, VkResult r) { VRED("companion page: %s: %d; not drawn in the free space", what, r); g_pg.failed = 1; }
static int pg_image(int w, int h) {
    if (g_pg.img && g_pg.w == w && g_pg.h == h) return 1;
    if (g_pg.img) vka_queue_idle();   // earlier presents still read the old image
    pg_free();
    VkImageCreateInfo ci = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = VK_FORMAT_R8G8B8A8_UNORM, .extent = {(uint32_t)w, (uint32_t)h, 1}, .mipLevels = 1,
        .arrayLayers = 1, .samples = VK_SAMPLE_COUNT_1_BIT, .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT};
    VkResult r = vk.vkCreateImage(V.dev, &ci, NULL, &g_pg.img);
    VkMemoryRequirements mr = {0}; if (!r) vk.vkGetImageMemoryRequirements(V.dev, g_pg.img, &mr);
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = mr.size, .memoryTypeIndex = vka_mem_type(mr.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, 0)};
    if (!r && ai.memoryTypeIndex == UINT32_MAX) r = VK_ERROR_OUT_OF_DEVICE_MEMORY;
    if (!r) r = vk.vkAllocateMemory(V.dev, &ai, NULL, &g_pg.mem);
    if (!r) r = vk.vkBindImageMemory(V.dev, g_pg.img, g_pg.mem, 0);
    VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = g_pg.img, .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = VK_FORMAT_R8G8B8A8_UNORM, .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1},
        .components = {VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_ONE}};   // opaque: the take copies rows as they are
    if (!r) r = vk.vkCreateImageView(V.dev, &vi, NULL, &g_pg.view);
    for (int k = 0; k < NFRAME && !r; k++) {
        VkBufferCreateInfo bi = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = (VkDeviceSize)w * h * 4, .usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT, .sharingMode = VK_SHARING_MODE_EXCLUSIVE};
        r = vk.vkCreateBuffer(V.dev, &bi, NULL, &g_pg.buf[k]);
        VkMemoryRequirements br = {0}; if (!r) vk.vkGetBufferMemoryRequirements(V.dev, g_pg.buf[k], &br);
        VkMemoryAllocateInfo ba = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = br.size,
            .memoryTypeIndex = vka_mem_type(br.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, 0)};
        if (!r && ba.memoryTypeIndex == UINT32_MAX) r = VK_ERROR_OUT_OF_DEVICE_MEMORY;
        if (!r) r = vk.vkAllocateMemory(V.dev, &ba, NULL, &g_pg.bmem[k]);
        if (!r) r = vk.vkBindBufferMemory(V.dev, g_pg.buf[k], g_pg.bmem[k], 0);
        if (!r) r = vk.vkMapMemory(V.dev, g_pg.bmem[k], 0, VK_WHOLE_SIZE, 0, &g_pg.map[k]);
    }
    if (!r && !g_pg.pool) {
        VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1};
        VkDescriptorPoolCreateInfo pi = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = 1, .poolSizeCount = 1, .pPoolSizes = &ps};
        r = vk.vkCreateDescriptorPool(V.dev, &pi, NULL, &g_pg.pool);
        VkDescriptorSetAllocateInfo sa = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = g_pg.pool, .descriptorSetCount = 1, .pSetLayouts = &g_rot.dsl};
        if (!r) r = vk.vkAllocateDescriptorSets(V.dev, &sa, &g_pg.set);
    }
    if (r) { pg_free(); pg_fail("image or upload buffer", r); return 0; }
    VkDescriptorImageInfo ii = {g_rot.samp[1], g_pg.view, VK_IMAGE_LAYOUT_GENERAL};   // linear: the page is scaled to its rectangle
    VkWriteDescriptorSet wr = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = g_pg.set, .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &ii};
    vk.vkUpdateDescriptorSets(V.dev, 1, &wr, 0, NULL);   // the queue is idle, or the set was never used
    g_pg.w = w; g_pg.h = h; g_pg.fresh = 1;
    return 1;
}
// Frame k: the page's changed rows into its image, then the image into its rectangle of the swapchain image idx. Nothing at all while the page is not in the free space
static void pg_draw(VkCommandBuffer cb, unsigned k, uint32_t idx) {
    if (g_pg.failed || !peanuts_page_rect || !peanuts_page_take || !nxhost_peanuts_frame_size_try) return;
    int ew = (int)(rot_quarter(g_pre) ? g_ext.height : g_ext.width), eh = (int)(rot_quarter(g_pre) ? g_ext.width : g_ext.height);   // the display, as the user sees it
    int rc[4];
    if (!peanuts_page_rect(ew, eh, rc)) {   // not shown: after a while its memory goes back
        if (g_pg.img && ++g_pg.unused >= PG_KEEP) { pg_free(); VLOG("companion page: not shown for %d presents, its image freed", PG_KEEP); }
        return;
    }
    g_pg.unused = 0;
    int w = 0, h = 0;
    if (!nxhost_peanuts_frame_size_try(&w, &h)) {   // the runtime holds the frame: the present does not wait; the page image drawn again as it is (the take skips the upload)
        if (!g_pg.img || g_pg.fresh) return;
        w = g_pg.w; h = g_pg.h;
    }   // asking also tells the runtime the page is seen
    if (w <= 0 || h <= 0 || w > 4096 || h > 4096) return;   // no page yet
    if (!g_sview[idx]) return;
    if (!rot_ready(g_swap_fmt)) { VRED_ONCE("companion page: the rotated copy's pipeline is not ready (format %#x): not drawn in the free space", g_swap_fmt); return; }   // it draws the page: no blend, opaque
    if (!pg_image(w, h)) return;
    int part[4];   // x, y, w, h of the page that changed: packed rows in frame k's buffer
    if (peanuts_page_take(g_pg.map[k], w, h, g_pg.fresh, part) > 0 && part[2] > 0 && part[3] > 0 && part[0] + part[2] <= w && part[1] + part[3] <= h) {
        VkBufferImageCopy rg = {0, (uint32_t)part[2], (uint32_t)part[3], {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {part[0], part[1], 0}, {(uint32_t)part[2], (uint32_t)part[3], 1}};
        vka_img_barrier(cb, g_pg.img, VK_IMAGE_ASPECT_COLOR_BIT, g_pg.fresh ? VK_IMAGE_LAYOUT_UNDEFINED : VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_GENERAL);   // earlier presents' reads
        vk.vkCmdCopyBufferToImage(cb, g_pg.buf[k], g_pg.img, VK_IMAGE_LAYOUT_GENERAL, 1, &rg);
        vka_barrier(cb);
        g_pg.fresh = 0;
    }
    if (g_pg.fresh) return;   // nothing in the image yet
    vko_draw d;
    if (!vko_place_rect((int)g_pre, (int)g_ext.width, (int)g_ext.height, ew, eh, rc[0], rc[1], rc[2], rc[3], 0, 0, w, h, w, h, &d)) return;
    vka_img_barrier(cb, g_simg[idx], VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    VkRenderingAttachmentInfo ca = {VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO, .imageView = g_sview[idx], .imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
        .loadOp = VK_ATTACHMENT_LOAD_OP_LOAD, .storeOp = VK_ATTACHMENT_STORE_OP_STORE};
    VkRenderingInfo ri = {VK_STRUCTURE_TYPE_RENDERING_INFO, .renderArea = {{d.x, d.y}, {(uint32_t)d.w, (uint32_t)d.h}}, .layerCount = 1, .colorAttachmentCount = 1, .pColorAttachments = &ca};
    vk.vkCmdBeginRendering(cb, &ri);
    rk.vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_rot.pipe);
    rk.vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_rot.lay, 0, 1, &g_pg.set, 0, NULL);
    VkViewport v = {(float)d.x, (float)d.y, (float)d.w, (float)d.h, 0, 1};
    VkRect2D sc = {{d.x, d.y}, {(uint32_t)d.w, (uint32_t)d.h}};
    rk.vkCmdPushConstants(cb, g_rot.lay, VK_SHADER_STAGE_VERTEX_BIT, 0, sizeof d.pc, d.pc);
    rk.vkCmdSetViewport(cb, 0, 1, &v);
    rk.vkCmdSetScissor(cb, 0, 1, &sc);
    rk.vkCmdDraw(cb, 3, 1, 0, 0);
    vk.vkCmdEndRendering(cb);
    vka_img_barrier(cb, g_simg[idx], VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR);
}
