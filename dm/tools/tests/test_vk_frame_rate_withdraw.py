# DM_VK_FRAME_RATE=0 set live withdraws the window's frame rate (vka_present.c frame_rate_withdraw), run without Android.
"""The window's frame rate vote: given once a rate, withdrawn once when the switch goes off live, given again when it comes back, never withdrawn when it was
off from the start (and then the library is not even looked up)."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]


class FrameRateWithdraw(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'C compiler required')
    def test_withdraw_once_and_vote_again(self):
        source = (ROOT / 'dm/gfx/vk_android/vka_present.c').read_text()
        start = source.index('// ANativeWindow_setFrameRate, looked up once')
        fr = source.index('static void frame_rate(double period) {', start)
        block = source[start:source.index('\n}\n', fr) + 3]
        preamble = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
typedef struct ANativeWindow ANativeWindow;
enum { ANATIVEWINDOW_FRAME_RATE_COMPATIBILITY_DEFAULT = 0, ANATIVEWINDOW_FRAME_RATE_COMPATIBILITY_FIXED_SOURCE = 1, RTLD_NOW = 2 };
static ANativeWindow *g_win; static int g_fps_set, g_refresh_n, env_on = 1, hold_ms, opens, calls; static float last_rate; static int8_t last_compat; static uint64_t t;
static int fake_set(ANativeWindow *w, float r, int8_t c) { (void)w; calls++; last_rate = r; last_compat = c; return 0; }
static void *dlopen(const char *n, int f) { (void)n; (void)f; opens++; return &opens; }
static void *dlsym(void *h, const char *n) { (void)h; return strcmp(n, "ANativeWindow_setFrameRate") ? 0 : (void *)fake_set; }
static uint64_t now_ns(void) { return t; }
#define VKA_ENV(k, fallback) (!strcmp(k, "DM_VK_FRAME_RATE") ? env_on : !strcmp(k, "DM_VK_FRAME_RATE_HOLD") ? hold_ms : (fallback))
static void vlog(const char *f, ...) { (void)f; }
#define VLOG(...) vlog(__VA_ARGS__)
'''
        cases = r'''
int main(void) {
    static int w; g_win = (ANativeWindow *)&w;
    // off from the start: nothing given, nothing withdrawn, the library not looked up
    env_on = 0; for (int i = 0; i < 5; i++) frame_rate(1. / 60);
    assert(!calls && !opens && !g_fps_set);
    // on: one vote of 60, then nothing while the rate holds
    env_on = 1; frame_rate(1. / 60); frame_rate(1. / 60);
    assert(calls == 1 && last_rate == 60.0f && last_compat == ANATIVEWINDOW_FRAME_RATE_COMPATIBILITY_FIXED_SOURCE && g_fps_set == 60 && g_refresh_n == 1);
    // off live: withdrawn once (rate 0, DEFAULT), at the next present, and not again
    g_refresh_n = 0; env_on = 0; frame_rate(1. / 60); frame_rate(1. / 60); frame_rate(1. / 30);
    assert(calls == 2 && last_rate == 0.0f && last_compat == ANATIVEWINDOW_FRAME_RATE_COMPATIBILITY_DEFAULT && !g_fps_set && g_refresh_n == 1);
    // on again: given again at the next present
    env_on = 1; frame_rate(1. / 60);
    assert(calls == 3 && last_rate == 60.0f && g_fps_set == 60);
    // off live while the game presents outside 10-240 fps (a loading screen, a stall): withdrawn all the same
    env_on = 0; frame_rate(0); frame_rate(1. / 5);
    assert(calls == 4 && last_rate == 0.0f && !g_fps_set);
    // on again within the hold (5 s, the clock still): the rate the game runs at now, not the old peak of 60
    hold_ms = 5000; env_on = 1; frame_rate(1. / 60); env_on = 0; frame_rate(1. / 60); env_on = 1; frame_rate(1. / 30);
    assert(calls == 7 && last_rate == 30.0f && g_fps_set == 30);
    assert(opens == 1);   // looked up once for both calls
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            src, exe = Path(td) / 'withdraw.c', Path(td) / 'withdraw'
            src.write_text(preamble + block + cases)
            built = subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', str(src), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)


if __name__ == '__main__':
    unittest.main()
