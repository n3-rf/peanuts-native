"""PEANUTS(personal build fold13): Fill live (dm/host/aspect_plan.h): the page's words for a shape and for Fit, the stub kinds (call_ratio, tail_ratio,
call_layer_h, call_layer_w) and their stubs, page_ldr_w640, wide_f32_movz, and a start in Fit (the live kinds written, every other row as shipped)."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[3]
CC=os.environ.get('CC') or shutil.which('cc') or shutil.which('gcc')
class AspectLive(unittest.TestCase):
    @unittest.skipUnless(CC,'no C compiler')
    def test_live_kinds(self):
        c=r'''
#include <assert.h>
#include "aspect_plan.h"
static unsigned char image[0x1000];
static void put(unsigned o,uint32_t v) { memcpy(image+o,&v,4); }
static uint32_t get(unsigned o) { uint32_t v;memcpy(&v,image+o,4);return v; }
static float fl(uint32_t w) { float f;memcpy(&f,&w,4);return f; }
static float hi_float(uint32_t movz) { return fl(((movz>>5)&0xffff)<<16); }
static uint32_t adrp_imm(uint32_t w) { return ((w>>29)&3)|(((w>>5)&0x7ffff)<<2); }
int main(void) {
 const char *bid="b424be150a8e7d78701cbe7a439d9ebf";
 // Super Mario Odyssey's fdiv before a ret, its layers' 1280 and 720 calls, Breath of the Wild's fdiv in a function, its 2D half width,
 // Mario Kart 8 Deluxe's half width 640 and a ratio_fmov (a row that keeps the start's shape)
 const char *s="b424be150a8e7d78701cbe7a439d9ebf,tail_ratio,m0x0f8,0018211e;"
 "b424be150a8e7d78701cbe7a439d9ebf,call_layer_w,m0x104,28700494;"
 "b424be150a8e7d78701cbe7a439d9ebf,call_layer_h,m0x108,33700494;"
 "b424be150a8e7d78701cbe7a439d9ebf,call_ratio,m0x10c,0018211e;"
 "b424be150a8e7d78701cbe7a439d9ebf,page_adrp,m0x110,fcb300f9,09000090;"
 "b424be150a8e7d78701cbe7a439d9ebf,page_ldr_w640,m0x114,2508201e,250140bd;"
 "b424be150a8e7d78701cbe7a439d9ebf,wide_f32_movz,m0x118,0884b852;"
 "b424be150a8e7d78701cbe7a439d9ebf,ratio_fmov,m0x11c,0018211e";
 struct asp_plan p;assert(asp_plan_parse(s,bid,&p)==8 && asp_plan_needs_page(&p) && asp_plan_needs_code(&p));
 #define SEED memset(image,0,sizeof image);put(0xf8,0x1e211800);put(0xfc,0xd65f03c0);put(0x104,0x94047028);put(0x108,0x94047033);put(0x10c,0x1e211800);put(0x110,0xf900b3fc);put(0x114,0x1e200825);put(0x118,0x52b88408);put(0x11c,0x1e211800)
 uint64_t base=0x20000000,page=0x22000000,code=0x22004000;uint32_t st[8*ASP_STUB_WORDS];
 // the page: Fit neutral, a taller and a wider shape
 uint32_t w[ASP_PAGE_WORDS];
 asp_page_words(0,w);assert(fl(w[0])==1.0f && fl(w[1])==1.0f && fl(w[5])==360.0f && fl(w[6])==1.0f && fl(w[7])==0.0f && fl(w[8])==640.0f && w[9]==720 && w[10]==1280 && fl(w[11])==1.0f);
 asp_page_words(asp_shape("2176:1968"),w);assert(fl(w[6])==0.0f && fl(w[7])>1.105f && fl(w[7])<1.106f && w[9]==1158 && w[10]==1280 && fl(w[8])==640.0f);
 asp_page_words(asp_shape("20:9"),w);assert(w[9]==720 && w[10]==1600 && fl(w[8])==800.0f && fl(w[11])==1.25f && fl(w[1])==1.0f);
 // a start in Fill (20:9): every row written; the stubs at code + 64 * i
 SEED;assert(asp_plan_apply_full(&p,image,sizeof image,asp_shape("20:9"),base,page,code,st)==8);
 assert(get(0xf8)==(0x14000000u|(uint32_t)((code+0*64-(base+0xf8))/4)));          // tail_ratio: a B
 assert(get(0x10c)==(0x94000000u|(uint32_t)((code+3*64-(base+0x10c))/4)));          // call_ratio: a BL
 { uint32_t *z=st+3*ASP_STUB_WORDS;   // fdiv s0,s0,s1 ; stp d30,d31 ; str x16 ; adrp x16 ; ldp s30,s31,[x16,#24] ; fmadd s0,s0,s30,s31 ; ldr x16 ; ldp d30,d31 ; ret
   assert(z[0]==0x1e211800 && z[1]==0xadbefffe && z[2]==0xf90013f0 && (z[3]&0x9f00001f)==0x90000010 && z[4]==0x2d437e1e && z[5]==0x1f1e7c00
          && z[6]==0xf94013f0 && z[7]==0xacc1fffe && z[8]==0xd65f03c0);
   assert(adrp_imm(z[3])==(((uint32_t)((page>>12)-((code+3*64+12)>>12)))&0x1fffff)); }
 { uint32_t *z=st+2*ASP_STUB_WORDS;assert((z[0]&0x9f00001f)==0x90000000 && z[1]==0xb9402400 && z[2]==0xd65f03c0); }   // adrp x0 ; ldr w0,[x0,#36] ; ret
 { uint32_t *z=st+1*ASP_STUB_WORDS;assert(z[1]==0xb9402800); }                                                        // ldr w0,[x0,#40]
 assert(get(0x114)==0xbd402125 && hi_float(get(0x118))==-800.0f && (get(0x11c)&0xffe01fe0)==0x1e201000);   // ldr s5,[x9,#32] ; -640 * 1.25 ; fmov
 // a start in Fit: the live kinds written (they read the page, neutral now), the others as shipped
 SEED;assert(asp_plan_apply_full(&p,image,sizeof image,0,base,page,code,st)==8);
 assert((get(0xf8)>>26)==0x05 && (get(0x10c)>>26)==0x25 && get(0x114)==0xbd402125 && get(0x118)==0x52b88408 && get(0x11c)==0x1e211800);
 // without a code page, or a stub beyond a branch's 128 MiB: nothing written
 SEED;assert(asp_plan_apply_full(&p,image,sizeof image,asp_shape("20:9"),base,page,0,NULL)==-4 && get(0xf8)==0x1e211800);
 SEED;assert(asp_plan_apply_full(&p,image,sizeof image,asp_shape("20:9"),base,page,base+0x10000000,st)==-4 && get(0xf8)==0x1e211800);
 // malformed: call_ratio on a word that is not an FDIV or LDR S, call_layer on a word that is not a BL, page_ldr_w640 writing no LDR S
 assert(asp_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,call_ratio,m0x100,28700494",bid,&p)==-1);
 assert(asp_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,call_layer_h,m0x100,0018211e",bid,&p)==-1);
 assert(asp_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,page_ldr_w640,m0x100,2508201e,1f2003d5",bid,&p)==-1);
 assert(asp_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,tail_ratio,m0x100,0018211e,0018211e",bid,&p)==-1);   // four fields
 SEED;put(0xfc,0);assert(asp_plan_parse(s,bid,&p)==8 && asp_plan_apply_full(&p,image,sizeof image,asp_shape("20:9"),base,page,code,st)==-2 && get(0xf8)==0x1e211800);   // tail_ratio without its RET
 { int k=asp_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,call_ratio,m0x100,1f18211e",bid,&p);uint32_t o;assert(k==-1 || (k==1 && !asp_word(&p.row[0],2.0,&o))); }   // call_ratio into s31: refused
 return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    def test_launcher_and_host_wiring(self):
        """The host follows the launcher's shape (nxhost_aspect_set, the present's live shape), the launcher calls it on Fill and on a fold or a turn,
        and only the personal build turns it on (FoldBuild DM_FILL_LIVE=1)."""
        loader=(ROOT/'dm/host/loader.c').read_text(encoding='utf-8')
        self.assertIn('nxhost_aspect_set(int w, int h)',loader);self.assertIn('getenv("DM_FILL_LIVE")',loader)
        present=(ROOT/'dm/gfx/vk_android/vka_present.c').read_text(encoding='utf-8')
        self.assertIn('g_vk_picture_live_w',present)
        ga=(ROOT/'android/app/src/main/java/dev/nxnative/android/GameActivity.java').read_text(encoding='utf-8')
        self.assertIn('fillLiveUpdate(); ui.postDelayed(this::shapeWatch, 400); }',ga);self.assertIn('Native.aspectSet(w, h)',ga)
        self.assertIn('"DM_FILL_LIVE=1"',(ROOT/'android/app/src/main/java/dev/peanuts/FoldBuild.java').read_text(encoding='utf-8'))
        self.assertIn('Java_dev_nxnative_android_Native_aspectSet',(ROOT/'android/app/src/main/cpp/nxlaunch.c').read_text(encoding='utf-8'))
    def test_screen_render_wiring(self):
        """PEANUTS(personal build fold13y): screen render (DM_SCREEN_RENDER=1): the loader gives the aspect rows and the cameras the image's exact shape and follows
        nothing live (a fold shows bars until the next start), the present shows the image at its own shape (filled within 1 %), the touch panel is the image's,
        and the launcher passes the switch with Display's screen-shaped image, without a HUD overlay, its touch mapping at the image's shape."""
        loader=(ROOT/'dm/host/loader.c').read_text(encoding='utf-8')
        self.assertIn('extern int g_screen_render_w, g_screen_render_h;',loader)
        self.assertIn('screen render keeps its %dx%d image until the next start',loader)   # nxhost_aspect_set: not followed
        self.assertIn('shape=sr>0.4 && sr<4.0 && fabs(sr-ASP_K169)>=0.02?sr:0; live=0;',loader)   # aspect_apply_plan: exact shape, nothing live
        self.assertIn('if (screen_render_shape() > 0) { shape = screen_render_shape(); fill_live = 0; }',loader)   # fov_apply_plan: no g_cam_live
        self.assertIn('fov_cam_screen(shape, g_cam_keepw && !g_keep_v && !g_cam_hfov, v)',loader)
        self.assertIn('int g_screen_render_w, g_screen_render_h;\nvoid dm_screen_render_init(const char *main_build) {',loader)   # defined once, in loader.c
        # (review) on only with a screen_reg row for main's build, decided once main's build is read (before the mapping), and again at aspect_apply_plan's head
        self.assertIn('if (!asp_spec_has_screen(getenv("DM_ASPECT_PLAN"), main_build))',loader)
        lm=loader.index('void load_modules(');rl=loader.index('read_layout(m, mdir[i]);',lm);ini=loader.index('dm_screen_render_init(g_mod[i].build_id);',lm);mp=loader.index('map_image(m, mdir[i]);',lm)
        self.assertTrue(rl<ini<mp)
        ap=loader.index('static void aspect_apply_plan(module_t *m) {')
        self.assertLess(loader.index('dm_screen_render_init(m->build_id);',ap),loader.index('getenv("DM_ASPECT_PLAN")',ap))
        self.assertIn('if (!shape && !live && !screen) return;',loader)   # a ~16:9 render still gets its screen_reg rows
        self.assertIn('screen_render_off("no code page for the screen_reg stubs")',loader)
        self.assertIn('if (g_cam_fill && !g_cam_screen) { fov_cam_keep(',loader)   # fov_cam_screen's matrices stay
        present=(ROOT/'dm/gfx/vk_android/vka_present.c').read_text(encoding='utf-8')
        self.assertIn('screen ? vka_fit_near(ew, eh, fw, ch) : stretch_wanted()',present)   # (review) never stretched in the screen mode
        self.assertIn('llabs((long long)cw * g_screen_render_h - (long long)ch * g_screen_render_w) * 100 < (long long)ch * g_screen_render_w',present)   # only the render's shape
        self.assertIn('int fw = cw; if (!screen)',present)
        self.assertIn('panel_w() - 1',(ROOT/'dm/host/hle_touch.c').read_text(encoding='utf-8'))
        ga=(ROOT/'android/app/src/main/java/dev/nxnative/android/GameActivity.java').read_text(encoding='utf-8')
        self.assertIn('env.add("DM_SCREEN_RENDER=1"); runScreenRender = ScreenShape.renderSize(shape);',ga)
        self.assertIn('boolean keepsStart = screenRender ||',ga)
        self.assertIn('if (runScreenRender != null) return false;',ga)   # fillLiveUpdate leaves the touch mapping's shape
        self.assertIn('controls.setFillNear(runScreenRender != null);',ga)
        gs=(ROOT/'android/app/src/main/java/dev/nxnative/android/GameSettings.java').read_text(encoding='utf-8')
        self.assertIn('Prefs.screenRender(a, id, false);',gs)   # fold18: one Fill (screenRendering reads the profile's rows, not the pref)
if __name__=='__main__':
    unittest.main()
