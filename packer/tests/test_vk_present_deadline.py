# exercise the production present scheduling block with controlled queue delays.
"""A present deadline must use readiness after GPU and queue waits."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which('cc'), 'C compiler required')
class PresentDeadline(unittest.TestCase):
    def test_gate_budget_includes_queue_unlock(self):
        present = (ROOT / 'engine/gfx/vk_android/vka_present.c').read_text()
        dev = (ROOT / 'engine/gfx/vk_android/vka_dev.c').read_text()
        loop = present.index('\n', present.index('uint64_t gw_ns ='))
        drain = dev.index('int vka_gate_drain')
        self.run_c(r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdint.h>
#include <time.h>
static int g_gate_up = 1, g_gate_in = 1, g_gate_out, g_gmu, waits;
static struct { int qmu; } V;
static uint64_t now, delay;
static uint64_t now_ns(void) { return now; }
static int vka_hung(void) { return 0; }
static int vka_gate_pending(void) { return g_gate_in - g_gate_out; }
static void pthread_mutex_lock(int *mu) { (void)mu; }
static void pthread_mutex_unlock(int *mu) { if (mu == &V.qmu) now += delay; }
#define pthread_cond_timedwait(cv, mu, dl) do { waits++; g_gate_out++; } while (0)
''' + dev[drain:dev.index('\n}', drain) + 2] + r'''
static int exercise(uint64_t unlock_delay) {
    uint64_t gw_ns = 30000000, gw_t0 = now_ns();
    int gw_had = 0, gw_left = 0;
    delay = unlock_delay; waits = g_gate_out = 0;
''' + present[loop:present.index('\n    }', loop) + 6] + r'''
    assert(gw_had);
    return waits;
}
int main(void) {
    assert(exercise(1) == 1);
    assert(exercise(30000000) == 0);
    assert(exercise(30000001) == 0);
    return 0;
}
''')

    def test_post_submit_deadline_and_error_paths(self):
        source = (ROOT / 'engine/gfx/vk_android/vka_present.c').read_text()
        timing_at = source.index('uint64_t want = 0, period =', source.index('static int present_one('))
        timing_end = source.index('// The frame done on the GPU', timing_at) if timing_at < source.index('// The frame done on the GPU') else 0
        submit_at = source.index('void vka_qhold_add(int k, uint64_t ns); uint64_t th0 = now_ns();')
        end = source.index('    g_fr[k].held = im;', submit_at)
        # Include an early scheduling block when testing the old ordering, so
        # the same harness reproduces its stale deadline rather than duplicating
        # the corrected algorithm in the test.
        early = source[timing_at:timing_end] if timing_at < submit_at else ''
        tail = source[submit_at:end]
        preamble = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
#include <string.h>   // PEANUTS: strcmp, for VKA_ENV below
#include <stdio.h>   // PEANUTS: printf, for VLOG below (never run)
#include "engine/gfx/vk_android/vka_panel.h"
#include "engine/gfx/vk_android/vka_leadauto.h"   // PEANUTS: DM_VK_FG_LEAD_AUTO
#include "engine/gfx/vk_android/vka_fgphase.h"   // PEANUTS: DM_VK_FG_PHASE
#include "engine/gfx/vk_android/vka_fgphase_auto.h"
typedef int VkResult;
enum { VK_ERROR_DEVICE_LOST = -4, VK_STRUCTURE_TYPE_PRESENT_TIMES_INFO_GOOGLE = 1,
       VK_STRUCTURE_TYPE_PRESENT_INFO_KHR = 2 };
typedef struct { uint32_t presentID; uint64_t desiredPresentTime; } VkPresentTimeGOOGLE;
typedef struct { int sType; const void *pNext; unsigned swapchainCount; const VkPresentTimeGOOGLE *pTimes; } VkPresentTimesInfoGOOGLE;
typedef struct { int sType; const VkPresentTimesInfoGOOGLE *pNext; unsigned waitSemaphoreCount;
    const int *pWaitSemaphores; unsigned swapchainCount; const int *pSwapchains; const uint32_t *pImageIndices; } VkPresentInfoKHR;
static struct { int q, qmu, display_timing; } V = {1, 1, 1};
static struct { int fence; } g_fr[1];
static int g_sdone[1], g_swap, g_fg_on;
static uint64_t g_refresh_ns = 8437500, g_last_desired;
static vkpanel g_panel;
static vkgrid g_grid;
static _Atomic uint32_t g_grid_timed, g_grid_late, g_grid_presents;
static _Atomic uint64_t g_presentation_deadline; // PEANUTS: current display metadata
_Atomic uint64_t dm_present_ns;   // hle_thread.c: DM_HITCH_DUMP's clock
static uint64_t test_now, queue_delay, wait_delay, deadline;
static int submit_error, hung, submitted, presented, unlocked;
int nxhost_fps_limit_get(void);
static uint64_t now_ns(void) { return test_now; }
static int vka_hung(void) { return hung; }
static int fg_grid_env, any_time;   // PEANUTS: DM_VK_FG_GRID in the cases below; any_time: the chain without a grid may ask for a time just past
static uint64_t fg_margin_ns = 3000000;
#define VKA_ENV(k, fallback) (!strcmp(k, "DM_VK_FG_GRID") ? fg_grid_env : (fallback))
static vkgrid g_fgrid; static _Atomic uint32_t g_fgrid_timed, g_fgrid_late, g_fg_images;   // PEANUTS: DM_VK_FG_GRID
static uint64_t fg_margin(void) { return fg_margin_ns; }
static vklead g_flead; static int g_flead_init, g_flead_floor; static uint32_t g_gen_id, g_timed[256];   // PEANUTS: DM_VK_FG_LEAD_AUTO, off here
static int fg_lead_auto(void) { return 0; }
static uint64_t vka_fg_gpu_ns(int *known) { *known = 0; return 0; }
static vkfgfrac g_fgfrac; static _Atomic uint32_t g_fgrid_uneven, g_fgrid_unrounded, g_fgrid_restart;   // PEANUTS: DM_VK_FG_GRID_FRAC, off here
static uint64_t vka_fg_gpu_max_ns(void) { return 0; }
static void frac_note(const vkfgpath *p, uint32_t n, uint64_t r) { (void)p; (void)n; (void)r; }
static int fg_reports(void) { return 0; }   // PEANUTS: DM_VK_FG_PHASE, off here
static vkfgphase g_fgph; static uint32_t g_fgph_burst, g_fgph_burst_last, g_fgph_logn; static _Atomic uint64_t g_fgph_pending, g_fgph_pending_at, g_fgph_taken;
static vkfgauto g_fgauto; static int g_fgauto_on; static uint32_t g_fgauto_ev; static int64_t g_fgpa_least, g_fgpa_would; static int g_fgpa_blate;
static void fgph_release(void) {}
#define VLOG(...) ((void)sizeof(printf(__VA_ARGS__))) /* PEANUTS: diagnostic sink absent from this clock fixture (its arguments still count as used: DM_VK_FG_PHASE). */
static void pthread_mutex_unlock(int *mu) { assert(mu == &V.qmu); unlocked++; }
void vka_qhold_add(int k, uint64_t ns) { (void)k; (void)ns; }
static VkResult submit(int q, int n, const void *si, int fence) {
    (void)q; (void)n; (void)si; (void)fence;
    assert(!unlocked); submitted++; test_now += queue_delay; return submit_error;
}
static VkResult present(int q, const VkPresentInfoKHR *pi) {
    (void)q; assert(submitted && !unlocked && pi->pNext);
    const VkPresentTimeGOOGLE *pt = pi->pNext->pTimes;
    assert(pt->presentID == 7); deadline = pt->desiredPresentTime;
    assert(any_time || deadline >= test_now); presented++; return 0;   // PEANUTS: any_time (DM_VK_FG_GRID)
}
static struct { VkResult (*vkQueueSubmit)(int, int, const void *, int);
    VkResult (*vkQueuePresentKHR)(int, const VkPresentInfoKHR *); } vk = {submit, present};
typedef struct { double period, hold; uint64_t ticket; double game_period; uint8_t nimg, rank; int src; } item;   // PEANUTS: game_period, nimg, rank (DM_VK_FG_GRID_FRAC); src (DM_VK_FG_PHASE)
static void exercise(void) {
    item value = {1. / 120, 0, 7, 1. / 120, 1, 1, 0}; const item *it = &value;   // PEANUTS: (game_period, nimg, rank: a game frame alone)
    uint32_t idx = 0; unsigned k = 0; int si = 0; VkResult r;
'''
        body = early + '\n    test_now += wait_delay;\n' + tail + '\n    (void)pr;\n}\n'
        cases = r'''
int nxhost_fps_limit_get(void) { return 30; }
static void reset(void) {
    const uint64_t anchor = 1000000000;
    g_panel.period = g_refresh_ns; g_panel.last = anchor;
    g_grid.last = anchor; g_last_desired = 0;
    g_grid_timed = g_grid_late = g_grid_presents = 0;
    g_fgrid_timed = g_fgrid_late = g_fg_images = 0;   // DM_VK_FG_GRID
    test_now = anchor + 2000000; queue_delay = wait_delay = deadline = 0; dm_present_ns = 0;
    submit_error = hung = submitted = presented = unlocked = 0;
}
int main(void) {
    // The next four-refresh target is 33.75 ms after the anchor. A wait
    // consumes its half-refresh submission margin; the old code gave the
    // compositor an already elapsed deadline and still counted zero late.
    for (int phase = 0; phase < 3; phase++) {
        reset();
        wait_delay = phase == 0 ? 30000000 : phase == 2 ? 20000000 : 0;
        queue_delay = phase == 1 ? 30000000 : phase == 2 ? 10000000 : 0;
        exercise();
        assert(submitted == 1 && presented == 1 && unlocked == 1);
        assert(g_grid_timed == 1 && g_grid_presents == 1 && g_grid_late == 1);
    }
    reset(); exercise();
    assert(g_grid_late == 0 && deadline == 1000000000 + 4 * g_refresh_ns - g_refresh_ns / 2);
    assert(dm_present_ns == test_now);   // the hitch dump counts from this present
    // PEANUTS: the API timestamp is still future, but Android's 11.333 ms queue deadline has elapsed for the old target.
    reset(); g_presentation_deadline = 11333333; test_now = 1000000000 + 27000000; exercise();
    assert(g_grid_late == 1 && g_grid.last >= test_now + g_presentation_deadline);
    g_presentation_deadline = 0;
    reset(); submit_error = -1; exercise();
    assert(submitted == 1 && !presented && unlocked == 1 && !g_grid_presents && !dm_present_ns);
    reset(); hung = 1; exercise();
    assert(!submitted && !presented && unlocked == 1 && !g_grid_presents);
    // PEANUTS: DM_VK_FG_GRID. With frame generation and the switch off, the chain as before: "now" minus half the driver's refresh, no grid time
    reset(); g_fg_on = 1; any_time = 1; fg_grid_env = 0; exercise();
    assert(presented == 1 && !g_fgrid_timed && !g_fg_images && deadline == test_now - g_refresh_ns / 2 && g_last_desired == test_now);
    // On: a point of the measured grid at least the compositor's deadline plus the margin from now, then later ones, never going back
    reset(); g_fg_on = 1; any_time = 0; fg_grid_env = 1; g_fgrid.last = 0; g_presentation_deadline = 11333333;
    exercise();
    uint64_t first = deadline + g_panel.period / 2;
    assert(g_fgrid_timed == 1 && g_fg_images == 1 && first >= test_now + g_presentation_deadline + fg_margin_ns && g_last_desired == first);
    assert((first - g_panel.last) % g_panel.period == 0);
    submitted = presented = unlocked = 0; exercise();
    assert(g_fgrid_timed == 2 && deadline + g_panel.period / 2 > first);
    // Back to the chain without a grid: it goes on from the grid's last point, not from "now"
    uint64_t last = deadline + g_panel.period / 2; submitted = presented = unlocked = 0; fg_grid_env = 0; any_time = 1; exercise();
    assert(g_fgrid_timed == 2 && g_last_desired > last);
    // Onto the grid from a chain ahead of it: its first point comes after that chain's last time
    reset(); g_fg_on = 1; any_time = 0; fg_grid_env = 1; g_fgrid.last = 0; g_last_desired = test_now + 50000000; uint64_t ahead = g_last_desired; exercise();
    assert(g_fgrid_timed == 1 && deadline + g_panel.period / 2 > ahead);
    g_fg_on = 0; fg_grid_env = 0; any_time = 0; g_presentation_deadline = 0;
    return 0;
}
'''
        self.run_c(preamble + body + cases)

    def run_c(self, code):
        with tempfile.TemporaryDirectory() as td:
            src, exe = Path(td) / 'present.c', Path(td) / 'present'
            src.write_text(code)
            compiled = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT), str(src), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    @unittest.skipUnless(shutil.which('cc'), 'C compiler required')
    def test_wait_and_acquire_errors_before_submit(self):
        src = (ROOT / 'engine/gfx/vk_android/vka_present.c').read_text(encoding='utf-8')
        wait = src.index('    int rb = atomic_load_explicit(&vka_rb_on', src.index('static int present_one('))
        acquire = src.index('\n', src.index('g_fg_acq_ns += acq_dt;'))
        code = r'''
#include <assert.h>
#include <stdatomic.h>
#include <vulkan/vulkan_core.h>
#include "engine/gfx/vk_android/vka_acqwait.h"
static struct { VkFence fence; } g_fr[1];
static int g_acq_to;
static _Atomic int vka_rb_on = 1;
static int lost, drops, polls, acquires, g_recreate;
static VkResult polled;
#define VRED(...) ((void)0)
#define vka_device_lost(what) (lost++)
#define vka_tex_drop(im) (drops++)
#define suboptimal() ((void)0)
static void vka_rb_poll(VkFence fence, VkResult r) { (void)fence; polled = r; polls++; }
static int present(VkResult rb_fw, VkResult r) {
    int k = 0;
''' + src[wait:src.index('    if (g_fr[k].held)', wait)] + r'''
    acquires++;
''' + src[acquire:src.index('    vk.vkResetFences', acquire)] + r'''
    return 1;
}
int main(void) {
    assert(!present(VK_ERROR_OUT_OF_HOST_MEMORY, VK_SUCCESS));
    assert(!polls && !acquires && !lost && drops == 1);
    assert(present(VK_SUCCESS, VK_SUCCESS));
    assert(polls == 1 && polled == VK_SUCCESS && acquires == 1);
    assert(!present(VK_SUCCESS, VK_ERROR_OUT_OF_DATE_KHR) && g_recreate && !lost);
    assert(!present(VK_ERROR_DEVICE_LOST, VK_SUCCESS));
    assert(polls == 3 && polled == VK_ERROR_DEVICE_LOST && acquires == 2 && lost == 1);
    assert(!present(VK_SUCCESS, VK_ERROR_DEVICE_LOST) && lost == 2);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / 'present'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Werror', '-I', str(ROOT), '-I', str(ROOT / 'third_party/vulkan-headers/include'),
                            '-x', 'c', '-', '-o', str(exe)], input=code, encoding='utf-8', check=True)
            subprocess.run([str(exe)], check=True)


    @unittest.skipUnless(shutil.which('cc'), 'C compiler required')
    def test_failed_submission_frees_its_slot(self):
        # A failed submission leaves frame k's fence reset: the next wait for slot k must not spin on it, and the acquired image and semaphore are rebuilt
        src = (ROOT / 'engine/gfx/vk_android/vka_present.c').read_text(encoding='utf-8')
        one = src.index('static int present_one(')
        wait = src.index('    VkResult rb_fw = VK_SUCCESS;', one)
        wait = src[wait:src.index('    if (vka_hung())', wait)]
        tail = src.index('    g_fr[k].held = im;', one)
        tail = src[tail:src.index('    if (pr == VK_ERROR_OUT_OF_DATE_KHR)', tail)]
        code = r'''
#include <assert.h>
#include <stdatomic.h>
#include <stdint.h>
#include <vulkan/vulkan_core.h>
static struct { VkFence fence; VkSemaphore acq; void *held; int submitted; } g_fr[1];
static struct { VkDevice dev; } V;
static int signalled = 1, waits, swaps = 1, lost, sems = 1, made = 1;
static int vka_hung(void) { return lost; }
static void swap_destroy(int surface_too) { (void)surface_too; swaps = 0; }
static VkResult wait_fences(VkDevice d, uint32_t n, const VkFence *f, VkBool32 all, uint64_t t) {
    (void)d; (void)n; (void)f; (void)all; (void)t; assert(++waits < 100); return signalled ? VK_SUCCESS : VK_TIMEOUT;
}
static void destroy_sem(VkDevice d, VkSemaphore s, const VkAllocationCallbacks *a) { (void)d; (void)a; assert(s == g_fr[0].acq); sems--; }
static VkResult create_sem(VkDevice d, const VkSemaphoreCreateInfo *ci, const VkAllocationCallbacks *a, VkSemaphore *s) {
    (void)d; (void)ci; (void)a; sems++; *s = (VkSemaphore)(uintptr_t)++made; return VK_SUCCESS;
}
static struct { PFN_vkWaitForFences vkWaitForFences; PFN_vkDestroySemaphore vkDestroySemaphore; PFN_vkCreateSemaphore vkCreateSemaphore; } vk = {wait_fences, destroy_sem, create_sem};
#define VRED(...) ((void)0)
#define vka_ctl_shot_done(f) ((void)0)
#define vka_rb_submitted(f, ok) ((void)0)
#define vka_device_lost(what) (lost = 1)
static int present(VkResult submit) {
    unsigned k = 0; int rb = 0; void *im = 0;
''' + wait + r'''
    (void)rb_fw;
    signalled = 0;   // vkResetFences
    VkResult r = submit, pr = r;
    if (!r) signalled = 1;   // the GPU finishes the submission
''' + tail + r'''
    return 1;
}
int main(void) {
    g_fr[0].acq = (VkSemaphore)(uintptr_t)1;
    assert(present(VK_SUCCESS) && swaps && sems == 1);
    assert(!present(VK_ERROR_OUT_OF_DEVICE_MEMORY));
    int swapped = !swaps; VkSemaphore acq = g_fr[0].acq; waits = 0; swaps = 1;
    assert(present(VK_SUCCESS) && !waits);   // the unsignalled fence is not waited for (before the fix: wait_fences' assert, the endless wait)
    assert(swapped && sems == 1 && acq == (VkSemaphore)(uintptr_t)2);   // the failed present gave its image back and replaced the semaphore
    assert(!present(VK_ERROR_DEVICE_LOST) && lost && swaps);       // a lost device keeps the swapchain: nothing more is presented
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / 'present'
            compiled = subprocess.run(['cc', '-std=c11', '-Wall', '-Werror', '-I', str(ROOT / 'third_party/vulkan-headers/include'),
                                       '-x', 'c', '-', '-o', str(exe)], input=code, capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(ran.returncode, 0, ran.stderr)


if __name__ == '__main__':
    unittest.main()
