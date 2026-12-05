"""PEANUTS(personal build fold12): the aspect rows with a new word and a page (dm/host/aspect_plan.h): word, tall_word, page_adrp, page_ldr_scale,
page_ldr_tall, page_ldp_half and tall_f32_movz, with Breath of the Wild 1.9.0's 2D projection and Mario Kart 8 Deluxe 4.0.1's words."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[3]
CC=os.environ.get('CC') or shutil.which('cc') or shutil.which('gcc')
class AspectPagePlans(unittest.TestCase):
    @unittest.skipUnless(CC,'no C compiler')
    def test_kinds_page_and_transaction(self):
        c=r'''
#include <assert.h>
#include "aspect_plan.h"
static unsigned char image[0x1000];
static void put(unsigned o,uint32_t v) { memcpy(image+o,&v,4); }
static uint32_t get(unsigned o) { uint32_t v;memcpy(&v,image+o,4);return v; }
static uint32_t adrp_imm(uint32_t w) { return ((w>>29)&3)|(((w>>5)&0x7ffff)<<2); }
static float hi_float(uint32_t movz) { uint32_t b=((movz>>5)&0xffff)<<16;float f;memcpy(&f,&b,4);return f; }
// Breath of the Wild 1.9.0's 0xf72d50 words at 0x100.., Mario Kart 8 Deluxe 4.0.1's half heights at 0x200..
static void seed(void) {
 memset(image,0,sizeof image);
 put(0x100,0xf900b3fc);put(0x104,0x1e2c1000);put(0x108,0x1e200862);put(0x10c,0x1e208863);put(0x110,0xf940b3fc);
 put(0x200,0x52b8768a);put(0x204,0x52b8730a);put(0x208,0x7290000a);put(0x20c,0x52a8768b);
}
int main(void) {
 const char *bid="cd57b23fa4bbad65803d9788c01821ee";
 const char *s="cd57b23fa4bbad65803d9788c01821ee,page_adrp,m0x100,fcb300f9,09000090;"
 "cd57b23fa4bbad65803d9788c01821ee,page_ldp_half,m0x104,00102c1e,2019402d;"
 "cd57b23fa4bbad65803d9788c01821ee,word,m0x108,6208201e,6208261e;"
 "cd57b23fa4bbad65803d9788c01821ee,word,m0x10c,6388201e,4340211e;"
 "cd57b23fa4bbad65803d9788c01821ee,word,m0x110,fcb340f9,1f2003d5;"
 "cd57b23fa4bbad65803d9788c01821ee,tall_f32_movz,m0x200,8a76b852;"
 "cd57b23fa4bbad65803d9788c01821ee,tall_f32_movz,m0x204,0a73b852;"
 "cd57b23fa4bbad65803d9788c01821ee,tall_word,m0x208,0a009072,1f2003d5;"
 "cd57b23fa4bbad65803d9788c01821ee,tall_f32_movz,m0x20c,8b76a852";
 struct asp_plan p;assert(asp_plan_parse(s,bid,&p)==9 && asp_plan_needs_page(&p));
 // the Fold (2176x1968, about 1.106): tall 1.607, the page's floats
 double fold=asp_shape("2176:1968");float v[ASP_PAGE_FLOATS];asp_page_values(fold,v);
 assert(v[0]>0.6218f && v[0]<0.6222f && v[1]>1.607f && v[1]<1.608f && v[2]==0.5f && v[3]>0.8036f && v[3]<0.8040f);
 // without a page, page rows do not go in: nothing written
 seed();assert(asp_plan_apply(&p,image,sizeof image,fold)==-4 && get(0x100)==0xf900b3fc && get(0x200)==0x52b8768a);
 // with the page 1 MiB further: adrp x9 to it, ldp s0,s6,[x9,#8], the three words, the half heights times tall (-360 -> -579, -304 -> -488 its MOVK gone, 360 -> 579)
 uint64_t base=0x20000000,page=0x20104000;
 seed();assert(asp_plan_apply_page(&p,image,sizeof image,fold,base,page)==9);
 assert((get(0x100)&0x9f00001f)==0x90000009 && adrp_imm(get(0x100))==0x104);
 assert(get(0x104)==(0x2d400000u|(2u<<15)|(6u<<10)|(9u<<5)));   // ldp s0,s6,[x9,#8]
 assert(get(0x108)==0x1e260862 && get(0x10c)==0x1e214043 && get(0x110)==0xd503201f);
 assert(hi_float(get(0x200))==-580.0f && hi_float(get(0x204))==-488.0f && get(0x208)==0xd503201f && hi_float(get(0x20c))==580.0f);
 assert((get(0x200)&0xffe0001f)==(0x52a0000a&0xffe0001f) && (get(0x20c)&0x1f)==11);   // the registers kept
 // 16:9 or wider: tall 1, the half heights and their MOVK kept; scale follows the shape
 seed();assert(asp_plan_apply_page(&p,image,sizeof image,asp_shape("21:9"),base,page)==9);
 assert(get(0x200)==0x52b8768a && get(0x204)==0x52b8730a && get(0x208)==0x7290000a && get(0x20c)==0x52a8768b);
 asp_page_values(asp_shape("21:9"),v);assert(v[1]==1.0f && v[3]==0.5f && v[0]>1.312f && v[0]<1.313f);
 // fold12: page_ldp_h360 / page_ldr_h360 read 0.5 then 360 * tall at 16, 360 * tall at 20 (Breath of the Wild 1.9.0's 0xf72d68 and 0xf72e4c)
 { const char *t="cd57b23fa4bbad65803d9788c01821ee,page_ldp_h360,m0x0,00102c1e,2009402d;cd57b23fa4bbad65803d9788c01821ee,page_ldr_h360,m0x4,4a08201e,2a0140bd";
   struct asp_plan q;assert(asp_plan_parse(t,bid,&q)==2);memset(image,0,sizeof image);put(0,0x1e2c1000);put(4,0x1e20084a);
   assert(asp_plan_apply_page(&q,image,sizeof image,fold,base,page)==2);
   assert(get(0)==(0x2d400000u|(4u<<15)|(2u<<10)|(9u<<5)) && get(4)==(0xbd40012au|(5u<<10)));
   float w[ASP_PAGE_FLOATS];asp_page_values(fold,w);assert(w[4]==0.5f && w[5]>578.0f && w[5]<580.0f);
   asp_page_values(asp_shape("21:9"),w);assert(w[5]==360.0f); }
 // fold29: page_ldp_half_hw reads 0.5 * tall, then 0.5 * wide at 48 (Mario Kart 8 Deluxe 4.0.1's 0x727cd4, ldp s6,s7,[x9]); a malformed one writes no LDP
 { const char *t="158c0c7399aabd7bf83795c2ef3484c7,page_ldp_half_hw,m0x0,6208201e,261d402d";
   struct asp_plan q;assert(asp_plan_parse(t,"158c0c7399aabd7bf83795c2ef3484c7",&q)==1 && asp_plan_needs_page(&q) && asp_live_kind('Q'));
   memset(image,0,sizeof image);put(0,0x1e200862);
   assert(asp_plan_apply_page(&q,image,sizeof image,fold,base,page)==1 && get(0)==(0x2d400000u|(12u<<15)|(7u<<10)|(9u<<5)|6u));
   uint32_t pw[ASP_PAGE_WORDS];float f[2];asp_page_words(fold,pw);memcpy(f,&pw[12],8);assert(f[0]>0.8036f && f[0]<0.8040f && f[1]==0.5f);
   asp_page_words(asp_shape("21:9"),pw);memcpy(f,&pw[12],8);assert(f[0]==0.5f && f[1]>0.656f && f[1]<0.657f);
   asp_page_words(0,pw);memcpy(f,&pw[12],8);assert(f[0]==0.5f && f[1]==0.5f);
   assert(asp_plan_parse("158c0c7399aabd7bf83795c2ef3484c7,page_ldp_half_hw,m0x0,6208201e,610140bd","158c0c7399aabd7bf83795c2ef3484c7",&q)==-1); }
 // fold30: page_ldr_wide reads wide at 44 (Mario Kart 8 Deluxe 4.0.1's 0x3cad5c, ldr s1,[x8]): 1.3125 on 2520x1080, 1 on the Fold's inner screen
 { const char *t="158c0c7399aabd7bf83795c2ef3484c7,page_ldr_wide,m0x0,c1392e1e,010140bd";
   struct asp_plan q;assert(asp_plan_parse(t,"158c0c7399aabd7bf83795c2ef3484c7",&q)==1 && asp_plan_needs_page(&q) && asp_live_kind('Y'));
   memset(image,0,sizeof image);put(0,0x1e2e39c1);
   assert(asp_plan_apply_page(&q,image,sizeof image,fold,base,page)==1 && get(0)==(0xbd400101u|(11u<<10)));
   uint32_t pw[ASP_PAGE_WORDS];float f;asp_page_words(asp_shape("2520:1080"),pw);memcpy(&f,&pw[11],4);assert(f>1.3124f && f<1.3126f);
   asp_page_words(fold,pw);memcpy(&f,&pw[11],4);assert(f==1.0f);
   assert(asp_plan_parse("158c0c7399aabd7bf83795c2ef3484c7,page_ldr_wide,m0x0,c1392e1e,1f2003d5","158c0c7399aabd7bf83795c2ef3484c7",&q)==-1); }
 // a page beyond an ADRP's 4 GiB: nothing written
 seed();assert(asp_plan_apply_page(&p,image,sizeof image,fold,base,base+0x200000000ull)==-4 && get(0x100)==0xf900b3fc);
 // a page at an offset in its 4 KiB: the slots follow it
 { const char *t="cd57b23fa4bbad65803d9788c01821ee,page_ldr_scale,m0x0,00000000,610140bd;cd57b23fa4bbad65803d9788c01821ee,page_ldr_tall,m0x4,00000000,030140bd";
   assert(asp_plan_parse(t,bid,&p)==2);memset(image,0,sizeof image);
   assert(asp_plan_apply_page(&p,image,sizeof image,fold,base,page+0x40)==2);
   assert(get(0)==(0xbd400161u|((0x40/4)<<10)) && get(4)==(0xbd400103u|(((0x40+4)/4)<<10))); }
 // malformed: a fifth field on a four-field kind and none on a five-field kind, the wrong form of new word, a MOVZ not of a top half
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,ratio_fmov,m0x100,0018211e,0018211e",bid,&p)==-1);
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,word,m0x100,0018211e",bid,&p)==-1);
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,page_adrp,m0x100,fcb300f9,1f2003d5",bid,&p)==-1);
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,page_ldr_tall,m0x100,fcb300f9,2019402d",bid,&p)==-1);
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,page_ldp_half,m0x100,fcb300f9,030140bd",bid,&p)==-1);
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,tall_f32_movz,m0x200,08f080d2",bid,&p)==-1);   // mov x8,#1920: no top half
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,word,m0x102,0018211e,0018211e",bid,&p)==-1);    // word aligned
 assert(asp_plan_parse("cd57b23fa4bbad65803d9788c01821ee,word,m0x100,0018211e,0018211e,00000000",bid,&p)==-1);   // six fields
 return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    def test_fold_rows_match_the_env_lines_seen_right(self):
        """The profiles' 1.9.0 and 4.0.1 rows, applied for the Fold's shape, give the words of the env lines Théo's Z Fold showed right, but where the Fold's
        constants were rounded (the page holds the exact factor; the half heights round to 580 and 488 where the env line had 576 and 488)."""
        botw=[l.split('\t') for l in (ROOT/'dm/games/01007EF00011E000/game.tsv').read_text(encoding='utf-8').splitlines() if l.startswith('aspect_plan\tcd57b23f')]
        mk8=[l.split('\t') for l in (ROOT/'dm/games/0100152000022000/game.tsv').read_text(encoding='utf-8').splitlines() if l.startswith('aspect_plan\t158c0c73')]
        self.assertEqual((len(botw),len(mk8)),(44,93))   # fold13t: 29 rows for the ScissorOn panes (sub_f66f0c)
        kinds=lambda rows:{k:sum(r[2]==k for r in rows) for k in {r[2] for r in rows}}
        self.assertEqual(kinds(botw),{'call_ratio':2,'tail_ratio':1,'page_adrp':3,'page_ldp_h360':1,'page_ldr_h360':3,'page_ldr_w640':3,'word':31})
        self.assertEqual(kinds(mk8),{'word':56,'page_adrp':10,'page_ldp_half_hw':1,'page_ldr_wide':7,'page_ldr_scale':2,'page_ldr_tall':7,'tall_f32_movz':4,'tall_word':2,'wide_f32_movz':4})
        # the hud-init blocks: adrp x8 / ldr s3,[x8] / fmul s0,s0,s3 at the seven places the Fold's env line used
        for off in ('3caae4','3cad40','3caf98','3cb1f0','3cb444','3cb698','3cb8dc'):
            self.assertIn(('page_adrp','m0x'+off,'830741bd','08000090'),[tuple(r[2:6]) for r in mk8])
if __name__=='__main__':
    unittest.main()
