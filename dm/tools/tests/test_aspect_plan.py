"""PEANUTS: aspect rows (dm/host/aspect_plan.h): the shape rule, each kind's word, and the all-or-nothing write."""
import pathlib
import re
import subprocess
import tempfile
import unittest
import os, shutil
CC=os.environ.get('CC') or shutil.which('cc') or 'cc'   # PEANUTS(fold12): a compiler named by CC (Windows: MinGW's gcc)
ROOT=pathlib.Path(__file__).resolve().parents[3]
FIVE=('word','tall_word','page_adrp','page_ldr_scale','page_ldr_tall','page_ldp_half','page_ldp_h360','page_ldr_h360','page_ldr_w640','page_ldp_half_hw','page_ldr_wide')   # PEANUTS(personal build fold12); fold29: page_ldp_half_hw
class AspectPlans(unittest.TestCase):
    def test_kinds_and_transaction(self):
        c=r'''
#include <assert.h>
#include "aspect_plan.h"
static unsigned char image[0x400];
static void put(unsigned o,uint32_t v) { memcpy(image+o,&v,4); }
static uint32_t get(unsigned o) { uint32_t v;memcpy(&v,image+o,4);return v; }
static float getf(unsigned o) { float f;memcpy(&f,image+o,4);return f; }
static void seed(void) { float r=16.0f/9.0f;memset(image,0,sizeof image);put(0x100,0xd280f008);put(0x104,0xf2c08708);memcpy(image+0x201,&r,4);put(0x300,1920); }
int main(void) {
 const char *bid="a6ce40dc3aedb1becacd2f1ff4515307";
 // Kirby and the Forgotten Land 1.1.0's row (mov x8,#1920), a float at an odd offset, a 32-bit width, and a row of another build
 const char *s="a6ce40dc3aedb1becacd2f1ff4515307,width_movz,m0x100,08f080d2;"
 "a6ce40dc3aedb1becacd2f1ff4515307,ratio_f32,m0x201,398ee33f;"
 "a6ce40dc3aedb1becacd2f1ff4515307,width_u32,m0x300,80070000;"
 "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb,width_u32,m0x300,80070000";
 struct asp_plan p;assert(asp_plan_parse(s,bid,&p)==3);
 // the shape: w:h, nothing for 16:9, junk or a shape outside 0.4..4
 assert(asp_shape("21:9")>2.33 && asp_shape("21:9")<2.34 && asp_shape("8:7")>1.14 && asp_shape("8:7")<1.15);
 assert(!asp_shape("16:9") && !asp_shape("1920:1080") && !asp_shape(NULL) && !asp_shape("") && !asp_shape("21:9x") && !asp_shape("0:9") && !asp_shape("9:1") && !asp_shape("1:9"));
 // 21:9: 1920 -> 2520, the MOVZ keeps its register and width; the half beside it is not touched
 seed();assert(asp_plan_apply(&p,image,sizeof image,asp_shape("21:9"))==3);
 assert(get(0x100)==(0xd2800008u|(2520u<<5)) && get(0x104)==0xf2c08708 && get(0x300)==2520);
 assert(getf(0x201)>2.3333f && getf(0x201)<2.3334f);
 // 8:7 (the second screen): 1920 -> 1234, even
 seed();assert(asp_plan_apply(&p,image,sizeof image,asp_shape("8:7"))==3);
 assert(get(0x100)==(0xd2800008u|(1234u<<5)) && get(0x300)==1234 && getf(0x201)>1.1428f && getf(0x201)<1.1429f);
 // one word that is not the expected one: nothing is written
 seed();put(0x300,1280);assert(asp_plan_apply(&p,image,sizeof image,asp_shape("21:9"))==-2);
 assert(get(0x100)==0xd280f008 && getf(0x201)>1.7777f && getf(0x201)<1.7778f);
 // a site outside the image
 seed();assert(asp_plan_apply(&p,image,0x300,asp_shape("21:9"))==-1 && get(0x100)==0xd280f008);
 // another build: no row; malformed specs
 assert(asp_plan_parse(s,"cccccccccccccccccccccccccccccccc",&p)==0 && p.n==0);
 assert(asp_plan_parse("",bid,&p)==0);
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,width_movz,m0x100",bid,&p)==-1);            // a field short
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,height_movz,m0x100,08f080d2",bid,&p)==-1);   // no such kind
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,width_movz,m0x102,08f080d2",bid,&p)==-1);    // code is word aligned
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,width_movz,m0x100,0887c0f2",bid,&p)==-1);    // a MOVK is not a MOVZ
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,ratio_f32,m0x200,0000803f",bid,&p)==-1);     // 1.0 is not 16/9
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,width_u32,m0x300,10000000",bid,&p)==-1);     // 16 is not a width
 assert(asp_plan_parse("A6CE40DC3AEDB1BECACD2F1FF4515307,width_u32,m0x300,80070000",bid,&p)==-1);     // build IDs are lower case
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,width_u32,c0x300,80070000",bid,&p)==-1);     // main only
 // Metroid Dread 2.1.0's pair (1600x900): the shape with about the same pixel count; Fire Emblem: Three Houses 1.2.0's two calls made NOPs
 const char *d="a6ce40dc3aedb1becacd2f1ff4515307,area_width_u32,m0x300,40060000;a6ce40dc3aedb1becacd2f1ff4515307,area_height_u32,m0x304,84030000;"
 "a6ce40dc3aedb1becacd2f1ff4515307,nop,m0x100,bb611394";
 assert(asp_plan_parse(d,bid,&p)==3);
 memset(image,0,sizeof image);put(0x300,1600);put(0x304,900);put(0x100,0x941361bb);
 assert(asp_plan_apply(&p,image,sizeof image,asp_shape("21:9"))==3 && get(0x300)==1834 && get(0x304)==786 && get(0x100)==0xd503201f);
 memset(image,0,sizeof image);put(0x300,1600);put(0x304,900);put(0x100,0x941361bb);
 assert(asp_plan_apply(&p,image,sizeof image,asp_shape("8:7"))==3 && get(0x300)==1282 && get(0x304)==1122);
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,nop,m0x100,08f080d2",bid,&p)==-1);           // only a BL becomes a NOP
 // PEANUTS: Super Mario Odyssey 1.4.1's 2D layer height (bl 0x74f1b0 at 0x6330e4): MOVZ W0,#h for a taller shape, the call kept for a wider one
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,layout_height_bl,m0x100,33700494",bid,&p)==1);
 memset(image,0,sizeof image);put(0x100,0x94047033);
 assert(asp_plan_apply(&p,image,sizeof image,asp_shape("2176:1968"))==1 && get(0x100)==(0x52800000u|(1158u<<5)));
 memset(image,0,sizeof image);put(0x100,0x94047033);
 assert(asp_plan_apply(&p,image,sizeof image,asp_shape("21:9"))==1 && get(0x100)==0x94047033);
 assert(asp_layout_height(asp_shape("10:9"))==1152 && asp_layout_height(asp_shape("21:9"))==720);
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,layout_height_bl,m0x100,08f080d2",bid,&p)==-1);   // only a BL
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,nop,m0x101,bb611394",bid,&p)==-1);           // code is word aligned
 // Breath of the Wild 1.6.0's sites: fdiv s0,s0,s1 and ldr s0,[x0,#0xb0] become fmov s0,#imm8. 4:3 gives the word of the community's 4:3 patch (1.3125)
 const char *b="a6ce40dc3aedb1becacd2f1ff4515307,ratio_fmov,m0x100,0018211e;a6ce40dc3aedb1becacd2f1ff4515307,ratio_fmov,m0x104,00b040bd";
 assert(asp_plan_parse(b,bid,&p)==2);
 memset(image,0,sizeof image);put(0x100,0x1e211800);put(0x104,0xbd40b000);
 assert(asp_plan_apply(&p,image,sizeof image,asp_shape("4:3"))==2 && get(0x100)==0x1e2eb000 && get(0x104)==0x1e2eb000);
 assert(asp_fmov_value(0x75)==1.3125 && asp_fmov_value(0x70)==1.0 && asp_fmov_value(0x00)==2.0 && asp_fmov_value(0x60)==0.5);
 for (double s=0.4;s<4.0;s+=0.01) { double v=asp_fmov_value(asp_fmov_imm8(s));assert(fabs(v/s-1)<0.032); }   // every shape has a value within 3.2 %
 assert(asp_fmov_value(asp_fmov_imm8(21.0/9))==2.375 && asp_fmov_value(asp_fmov_imm8(31.0/27))==1.125);
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,ratio_fmov,m0x100,08f080d2",bid,&p)==-1);    // a MOVZ leaves no ratio in a float register
 // the float 16/9 built in a register (mov w8,#0x8e39; movk w8,#0x3fe3,lsl #16): the two halves become the shape's, the register kept
 const char *m="a6ce40dc3aedb1becacd2f1ff4515307,ratio_movz,m0x100,28c79152;a6ce40dc3aedb1becacd2f1ff4515307,ratio_movk,m0x104,68fca772";
 assert(asp_plan_parse(m,bid,&p)==2);
 memset(image,0,sizeof image);put(0x100,0x5291c728);put(0x104,0x72a7fc68);
 assert(asp_plan_apply(&p,image,sizeof image,asp_shape("21:9"))==2);
 { float f=21.0f/9.0f;uint32_t b;memcpy(&b,&f,4);assert(get(0x100)==(0x52800008u|((b&0xffff)<<5)) && get(0x104)==(0x72a00008u|((b>>16)<<5))); }
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,ratio_movz,m0x100,08f080d2",bid,&p)==-1);    // a MOVZ of another number
 assert(asp_plan_parse("a6ce40dc3aedb1becacd2f1ff4515307,ratio_movk,m0x104,28c79152",bid,&p)==-1);    // the halves are not interchangeable
 return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    def test_screen_render(self):
        """PEANUTS(personal build fold13y): the screen mode's render size (asp_render_size) and screen_reg rows: parse and refusals, the stub's words
        for w / x / s / d, the MOVZ shortcut, the neutral 1280x720 with the mode off, and nothing written when a row fails."""
        c=r'''
#include <assert.h>
#include "aspect_plan.h"
static unsigned char image[0x200];
static void put(unsigned o,uint32_t v) { memcpy(image+o,&v,4); }
static uint32_t get(unsigned o) { uint32_t v;memcpy(&v,image+o,4);return v; }
static void seed(void) { memset(image,0,sizeof image);put(0x100,0xb9401268);put(0x104,0x1e220820);put(0x108,0x8b030041);put(0x10c,0xd2805a05); }
#define B "a6ce40dc3aedb1becacd2f1ff4515307"
static int parses(const char *row) { struct asp_plan p;return asp_plan_parse(row,B,&p)==1; }
int main(void) {
 int w,h;
 // the table: the unfolded Fold, 21:9, 4:5, 16:9
 assert(asp_render_size(2184.0/1968.0,ASP_RENDER_BUDGET,ASP_RENDER_ALIGN,&w,&h) && w==1008 && h==912);
 assert(asp_render_size(21.0/9.0,ASP_RENDER_BUDGET,ASP_RENDER_ALIGN,&w,&h) && w==1464 && h==624);
 assert(asp_render_size(0.8,ASP_RENDER_BUDGET,ASP_RENDER_ALIGN,&w,&h) && w==856 && h==1072);
 assert(asp_render_size(16.0/9.0,ASP_RENDER_BUDGET,ASP_RENDER_ALIGN,&w,&h) && w==1280 && h==720);
 for (double s=0.45;s<3.9;s+=0.013) { assert(asp_render_size(s,ASP_RENDER_BUDGET,8,&w,&h) && w%8==0 && h%8==0 && (long)w*h<=921600 && (long)w*h>880000 && fabs((double)w/h-s)/s<0.01); }
 assert(!asp_render_size(0,ASP_RENDER_BUDGET,8,&w,&h) && !asp_render_size(1.5,10,8,&w,&h));
 // the switch's decision: DM_SCREEN_RENDER=1, a shape, no hud_fill/ overlay
 assert(asp_screen_render("1","2184:1968","/a/mods",&w,&h) && w==1008 && h==912);
 assert(!asp_screen_render("0","2184:1968",NULL,&w,&h) && !asp_screen_render("1",NULL,NULL,&w,&h) && !asp_screen_render("1","9:1",NULL,&w,&h) && !asp_screen_render("1","4:5","/p/hud_fill/1280x1600",&w,&h));
 // parse: <w|h>:<w|x|s|d><n>, n 0..30 (31 for s and d), a word the stub can run
 assert(parses(B",screen_reg,m0x100,681240b9,w:w8") && parses(B",screen_reg,m0x100,681240b9,h:s31") && parses(B",screen_reg,m0x100,681240b9,w:d0"));
 const char *bad[]={B",screen_reg,m0x100,681240b9",B",screen_reg,m0x100,681240b9,q:w1",B",screen_reg,m0x100,681240b9,w:w32",B",screen_reg,m0x100,681240b9,w:w01",
   B",screen_reg,m0x100,681240b9,w:w",B",screen_reg,m0x100,681240b9,w:v1",B",screen_reg,m0x100,681240b9,w:w31",B",screen_reg,m0x100,681240b9,w:x1x",
   B",screen_reg,m0x102,681240b9,w:w8",B",screen_reg,m0x100,10000094,w:w8",B",screen_reg,m0x100,00000090,w:w8",B",screen_reg,m0x100,40000018,w:w8",
   B",screen_reg,m0x100,c0035fd6,w:w8",B",screen_reg,m0x100,1f2003d5,w:w8",B",screen_reg,m0x100,00000000,w:w8",B",screen_reg,m0x100,05000054,w:w8"};
 for (unsigned i=0;i<sizeof bad/sizeof *bad;i++) { struct asp_plan p;assert(asp_plan_parse(bad[i],B,&p)==-1); }
 const char *s=B",screen_reg,m0x100,681240b9,w:w8;"B",screen_reg,m0x104,2008221e,h:s0;"B",screen_reg,m0x108,4100038b,w:d3;"B",screen_reg,m0x10c,055a80d2,h:x5";
 struct asp_plan p;assert(asp_plan_parse(s,B,&p)==4 && !asp_plan_needs_code(&p) && !asp_plan_needs_page(&p) && !asp_live_kind('G'));   // (review) the mode off: no code page
 assert(asp_plan_screen_rows(&p)==4);
 p.screen_w=1008;p.screen_h=912;assert(asp_plan_needs_code(&p));
 static uint32_t stubs[4*ASP_STUB_WORDS];
 // the mode on, 1008x912: image at 0x10000, stubs at 0x20000 (64 bytes a row)
 p.screen_w=1008;p.screen_h=912;seed();
 assert(asp_plan_apply_full(&p,image,sizeof image,21.0/9.0,0x10000,0,0x20000,stubs)==4);
 assert(get(0x100)==0x14003fc0 && stubs[0]==0xb9401268 && stubs[1]==0x52807e08 && stubs[2]==0x17ffc03f);           // ldr w8 ; movz w8,#1008 ; b back
 assert(get(0x104)==0x14003fcf && stubs[16]==0x1e220820 && stubs[17]==0x1c000060 && stubs[18]==0x17ffc030 && stubs[20]==0x44640000);   // fmul ; ldr s0,=912.0f
 assert(get(0x108)==0x14003fde && stubs[32]==0x8b030041 && stubs[33]==0x5c000063 && stubs[36]==0 && stubs[37]==0x408f8000);   // add ; ldr d3,=1008.0
 assert(get(0x10c)==0xd2807205);                                                                                  // movz x5,#720 -> #912, no stub
 // Fit at the start (no shape): the size is still the start's
 seed();assert(asp_plan_apply_full(&p,image,sizeof image,0,0x10000,0,0x20000,stubs)==4 && get(0x10c)==0xd2807205 && stubs[1]==0x52807e08);
 // the mode off: the game's own words, as shipped (a docked 1920x1080 stays)
 p.screen_w=p.screen_h=0;seed();
 assert(asp_plan_apply_full(&p,image,sizeof image,21.0/9.0,0x10000,0,0x20000,stubs)==4 && get(0x100)==0xb9401268 && get(0x104)==0x1e220820 && get(0x108)==0x8b030041 && get(0x10c)==0xd2805a05);
 // all or nothing: a stub row without a code page, or a word that is not the expected one, writes no row
 p.screen_w=1008;p.screen_h=912;seed();
 assert(asp_plan_apply_full(&p,image,sizeof image,21.0/9.0,0x10000,0,0,NULL)==-4 && get(0x100)==0xb9401268 && get(0x10c)==0xd2805a05);
 seed();put(0x108,0);assert(asp_plan_apply_full(&p,image,sizeof image,21.0/9.0,0x10000,0,0x20000,stubs)==-2 && get(0x100)==0xb9401268 && get(0x10c)==0xd2805a05);
 // personal build fold16: W / H, the largest 16:9 within the render with the mode on (a stub, or the MOVZ shortcut), the game's word with it off
 int tab[][4]={{1008,912,1008,567},{1464,624,1109,624},{856,1072,856,482},{1280,720,1280,720},{2000,400,711,400},{8,1600,8,5}};
 for (unsigned i=0;i<sizeof tab/sizeof *tab;i++) { int a,b;asp_screen_169(tab[i][0],tab[i][1],&a,&b);assert(a==tab[i][2] && b==tab[i][3]); }
 assert(parses(B",screen_reg,m0x100,681240b9,W:w8") && parses(B",screen_reg,m0x100,681240b9,H:s0") && !parses(B",screen_reg,m0x100,681240b9,X:w8"));
 assert(asp_plan_parse(B",screen_reg,m0x100,681240b9,W:w8;"B",screen_reg,m0x104,2008221e,H:s0;"B",screen_reg,m0x10c,055a80d2,H:x5",B,&p)==3);
 p.screen_w=1008;p.screen_h=912;seed();
 assert(asp_plan_apply_full(&p,image,sizeof image,21.0/9.0,0x10000,0,0x20000,stubs)==3);
 assert(get(0x100)==0x14003fc0 && stubs[0]==0xb9401268 && stubs[1]==0x52807e08 && stubs[2]==0x17ffc03f);           // ldr w8 ; movz w8,#1008 ; b back
 assert(get(0x104)==0x14003fcf && stubs[17]==0x1c000060 && stubs[20]==0x440dc000);                                  // ldr s0,=567.0f
 assert(get(0x10c)==0xd28046e5);                                                                                  // movz x5,#720 -> #567, no stub
 p.screen_w=p.screen_h=0;seed();
 assert(asp_plan_apply_full(&p,image,sizeof image,21.0/9.0,0x10000,0,0x20000,stubs)==3 && get(0x100)==0xb9401268 && get(0x104)==0x1e220820);
 // a MOVZ alone needs no code page
 assert(asp_plan_parse(B",screen_reg,m0x10c,055a80d2,h:x5",B,&p)==1 && !asp_plan_needs_code(&p));
 p.screen_w=1008;p.screen_h=912;seed();assert(asp_plan_apply(&p,image,sizeof image,21.0/9.0)==1 && get(0x10c)==0xd2807205);
 return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    def test_screen_review(self):
        """PEANUTS(personal build fold13y, review): the MOVZ shortcut only for the dimension's own 1280 (w) or 720 (h), else a stub; the exclusives
        (LDXR, STXR, LDAXR, STLXR) refused as stub words (LDAR still taken); asp_spec_has_screen: the mode only for a build with a screen_reg row."""
        c=r'''
#include <assert.h>
#include "aspect_plan.h"
#define B "a6ce40dc3aedb1becacd2f1ff4515307"
#define O "00000000000000000000000000000001"
static int parses(const char *row) { struct asp_plan p;return asp_plan_parse(row,B,&p)==1; }
int main(void) {
 struct asp_plan p;
 // movz x5,#720 (055a80d2): h takes it as its immediate; w would not (a stub runs it, then sets x5)
 assert(asp_plan_parse(B",screen_reg,m0x10c,055a80d2,h:x5",B,&p)==1 && asp_screen_movz(&p.row[0]));
 assert(asp_plan_parse(B",screen_reg,m0x10c,055a80d2,w:x5",B,&p)==1 && !asp_screen_movz(&p.row[0]));
 p.screen_w=1008;p.screen_h=912;assert(asp_plan_needs_code(&p));
 // movz w8,#1280 (08a08052): w only
 assert(asp_plan_parse(B",screen_reg,m0x10c,08a08052,w:w8",B,&p)==1 && asp_screen_movz(&p.row[0]));
 assert(asp_plan_parse(B",screen_reg,m0x10c,08a08052,h:w8",B,&p)==1 && !asp_screen_movz(&p.row[0]));
 // the exclusives: ldxr w0,[x0] ; stxr w1,w0,[x2] ; ldaxr w0,[x0] ; stlxr w1,w0,[x2] ; ldxp w0,w1,[x2]
 const char *ex[]={B",screen_reg,m0x100,007c5f88,w:w8",B",screen_reg,m0x100,407c0188,w:w8",B",screen_reg,m0x100,00fc5f88,w:w8",B",screen_reg,m0x100,40fc0188,w:w8",
   B",screen_reg,m0x100,40047f88,w:w8"};
 for (unsigned i=0;i<sizeof ex/sizeof *ex;i++) assert(!parses(ex[i]));
 assert(!asp_movable(0x885f7c00u) && !asp_movable(0xc85ffc00u) && asp_movable(0x88dffc00u) && asp_movable(0xb9401268u));   // ldaxr x0 refused; ldar w0, ldr w8 taken
 assert(parses(B",screen_reg,m0x100,00fcdf88,w:w8"));   // ldar w0,[x0]
 // the mode's decision needs a screen_reg row for the main build
 const char *spec=B",ratio_f32,m0x100,398ee33f;"O",screen_reg,m0x10c,08a08052,w:w8";
 assert(!asp_spec_has_screen(spec,B) && asp_spec_has_screen(spec,O) && !asp_spec_has_screen(NULL,O) && !asp_spec_has_screen(spec,"") && !asp_spec_has_screen(spec,NULL));
 assert(!asp_spec_has_screen("junk",O));   // a malformed plan: off
 return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    def test_render_size_matches_java(self):
        """PEANUTS(personal build fold13y, review): the launcher's ScreenShape.renderSize (its touch mapping's size) and the host's asp_render_size (the
        game's image) give the same size for every shape from 0.4 to 4 (0.001 apart) and for real screens' shapes; skipped without javac."""
        javac,java=shutil.which('javac'),shutil.which('java')
        if not javac or not java: self.skipTest('no javac / java')
        real=[(2184,1968),(1968,2184),(2352,2172),(2172,2352),(2400,1080),(2448,1080),(2340,1080),(2160,1080),(1080,2400),(2560,1600),(1920,1080),(1280,720),
              (2208,1768),(2316,904),(2520,1080),(2800,1260),(1812,2176),(2076,2152),(4,5),(399,100),(273,246),(34,15),(13,6),(196,181)]
        args=[f'{w}:{h}' for w,h in real]
        c=r'''
#include <stdio.h>
#include <stdlib.h>
#include "aspect_plan.h"
static void one(double s) { int w=0,h=0; if (!asp_render_size(s,ASP_RENDER_BUDGET,ASP_RENDER_ALIGN,&w,&h)) w=h=0; printf("%d %d\n",w,h); }
int main(int argc,char **argv) {
 for (int i=400;i<=4000;i++) one(i/1000.0);
 for (int i=1;i<argc;i++) { int a,b; sscanf(argv[i],"%d:%d",&a,&b); one((double)a/b); }
 return 0;
}'''
        j=r'''
package dev.nxnative.android;
public final class RenderSizeDump {
    static void one(double s) { int[] r = ScreenShape.renderSize(s, ScreenShape.RENDER_BUDGET, ScreenShape.RENDER_ALIGN); System.out.println(r == null ? "0 0" : r[0] + " " + r[1]); }
    public static void main(String[] a) {
        for (int i = 400; i <= 4000; i++) one(i / 1000.0);
        for (String x : a) { String[] p = x.split(":"); one((double) Integer.parseInt(p[0]) / Integer.parseInt(p[1])); }
    }
}'''
        with tempfile.TemporaryDirectory() as d:
            d=pathlib.Path(d)
            src=d/'t.c';src.write_text(c);exe=d/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            got_c=subprocess.run([str(exe)]+args,check=True,capture_output=True,text=True).stdout.splitlines()
            jd=d/'j';jd.mkdir();(jd/'RenderSizeDump.java').write_text(j)
            cls=d/'cls'
            r=subprocess.run([javac,'-nowarn','-d',str(cls),str(ROOT/'android/app/src/main/java/dev/nxnative/android/ScreenShape.java'),str(jd/'RenderSizeDump.java')],capture_output=True,text=True)
            if r.returncode: self.skipTest('ScreenShape.java does not compile alone: '+r.stderr[:200])
            got_j=subprocess.run([java,'-cp',str(cls),'dev.nxnative.android.RenderSizeDump']+args,check=True,capture_output=True,text=True).stdout.splitlines()
        self.assertEqual(len(got_c),3601+len(real));self.assertEqual(len(got_j),len(got_c))
        shapes=[f'{i/1000:.3f}' for i in range(400,4001)]+args
        bad=[(s,a,b) for s,a,b in zip(shapes,got_c,got_j) if a!=b]
        self.assertEqual(bad[:10],[],f'{len(bad)} shapes differ (shape, C, Java)')
    def test_stray_screen_rows(self):
        """PEANUTS(personal build fold13y): Stray 1.0.0's screen_reg rows (its window's default 1280x720, r.SetRes's receiver): read from its profile, written on
        an image holding the expected words: the two MOVZ get 1008 and 912, the three loads a stub that sets w20 / w21; personal build fold16: the UMG DPI
        scale's two reads of the size a stub that sets the largest 16:9 within the render (w20 / w8: 1008x567 for 1008x912)."""
        tsv=(ROOT/'dm/games/010075101EF84000/game.tsv').read_text(encoding='utf-8')
        rows=[l.split('\t') for l in tsv.splitlines() if l.startswith('aspect_plan\t') and l.split('\t')[2]=='screen_reg']
        self.assertEqual([(r[3],r[5]) for r in rows],[('m0xb730c4','w:w8'),('m0xb730d0','h:w8'),('m0x2f3fc50','w:w20'),('m0x2f3fc78','h:w21'),('m0x2f3fca0','h:w21'),
                                                       ('m0x2f8e854','W:w20'),('m0x2f8e858','H:w8')])
        c=r"""
#include <assert.h>
#include <stdlib.h>
#include "aspect_plan.h"
int main(int argc,char **argv) {
 struct asp_plan p;assert(asp_plan_parse(argv[2],argv[1],&p)==7);
 uint64_t size=0x2f90000,base=0x80000000ull,code=base+size;uint8_t *image=calloc(1,size);static uint32_t stubs[7*ASP_STUB_WORDS];
 for (unsigned i=0;i<p.n;i++) memcpy(image+p.row[i].off,&p.row[i].expected,4);
 p.screen_w=1008;p.screen_h=912;assert(asp_plan_apply_full(&p,image,size,2184.0/1968.0,base,0,code,stubs)==7);
 uint32_t w;
 memcpy(&w,image+0xb730c4,4);assert(w==0x52807e08);memcpy(&w,image+0xb730d0,4);assert(w==0x52807208);
 unsigned regs[7]={0,0,20,21,21,20,8},vals[7]={0,0,1008,912,912,1008,567};
 for (unsigned i=2;i<7;i++) { memcpy(&w,image+p.row[i].off,4);assert((w>>26)==5 && stubs[16*i]==p.row[i].expected && stubs[16*i+1]==(0x52800000u|(vals[i]<<5)|regs[i]) && (stubs[16*i+2]>>26)==5); }
 return 0;
}"""
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe),rows[0][1],';'.join(','.join(r[1:]) for r in rows)],check=True)
    def test_xenoblade_rows(self):
        """Xenoblade Chronicles: Definitive Edition 1.1.2's 206 aspect rows (more than the old ASP_ROWS 64) parse and apply on an image holding their
        expected words: in the screen mode (1008x912) the four render-size MOVZ take 1008 / 912 and the word rows (menu markers, layout getters,
        the rect-linked objects' factor, the 9-slice windows' cave) are written; no layer UCVTF is touched any more (no 16:9 band: the HUD is placed by hud_anchor rows); in
        Fit with the mode off the screen_reg words stay the game's."""
        tsv=(ROOT/'dm/games/0100FF500E34A000/game.tsv').read_text(encoding='utf-8')
        rows=[l.split('\t') for l in tsv.splitlines() if l.startswith('aspect_plan\t')]
        self.assertEqual(len(rows),206)
        c=r"""
#include <assert.h>
#include <stdlib.h>
#include "aspect_plan.h"
int main(int argc,char **argv) {
 struct asp_plan p;assert(asp_plan_parse(argv[2],argv[1],&p)==206);
 uint64_t size=0xb40000,base=0x80000000ull,code=base+size;uint8_t *image=calloc(1,size);static uint32_t stubs[ASP_ROWS*ASP_STUB_WORDS];
 for (unsigned i=0;i<p.n;i++) if (p.row[i].kind=='W') memcpy(image+p.row[i].off,&p.row[i].expected,4);
 for (unsigned i=0;i<p.n;i++) if (p.row[i].kind=='G') memcpy(image+p.row[i].off,&p.row[i].expected,4);
 uint8_t *fresh=malloc(size);memcpy(fresh,image,size);
 p.screen_w=1008;p.screen_h=912;assert(asp_plan_apply_full(&p,image,size,1008.0/912.0,base,0,code,stubs)==206);
 unsigned seen=0;
 for (unsigned i=0;i<p.n;i++) {
  uint32_t w;memcpy(&w,image+p.row[i].off,4);
  if (p.row[i].kind=='W') assert(w==p.row[i].word);
  if (p.row[i].kind=='G') { assert(p.row[i].off!=0x8c78b4 && p.row[i].off!=0x8c78c0); assert((w&0xffe00000u)==0x52800000u && ((w>>5)&0xffff)==(((p.row[i].expected>>5)&0xffff)==1280?1008u:912u)); seen++; }
 }
 assert(seen==4);
 memcpy(image,fresh,size);p.screen_w=p.screen_h=0;assert(asp_plan_apply_full(&p,image,size,0,base,0,code,stubs)==206);
 for (unsigned i=0;i<p.n;i++) if (p.row[i].kind=='G') { uint32_t w;memcpy(&w,image+p.row[i].off,4);assert(w==p.row[i].expected); }
 return 0;
}"""
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe),rows[0][1],';'.join(','.join(r[1:]) for r in rows)],check=True)
    def test_profile_rows_are_well_formed(self):
        """Every aspect_plan row in dm/games: five fields, a known kind, and a main build of the same profile (build.gradle aspectPlanOf's rule)."""
        seen=0
        for tsv in sorted((ROOT/'dm/games').glob('*/game.tsv')):
            rows=[l.split('\t') for l in tsv.read_text(encoding='utf-8').splitlines() if l.startswith('aspect_plan\t')]
            if not rows: continue
            seen+=len(rows)
            text=tsv.read_text(encoding='utf-8')
            for r in rows:
                five=r[2] in FIVE+('screen_reg',)   # PEANUTS(personal build fold12): the kinds with a new word (fold13y: screen_reg its register)
                self.assertEqual(len(r),6 if five else 5,f'{tsv}: {r}')
                self.assertRegex(r[1],r'^[0-9a-f]{32}$');self.assertIn(r[2],('ratio_f32','width_movz','width_u32','area_width_u32','area_height_u32','nop','ratio_fmov','ratio_movz','ratio_movk','layout_height_bl','tall_f32_movz','call_ratio','tail_ratio','call_layer_h','call_layer_w','wide_f32_movz','screen_reg')+FIVE)
                self.assertRegex(r[3],r'^m0x[0-9a-f]+$');self.assertRegex(r[4],r'^[0-9a-f]{8}$')
                if five: self.assertRegex(r[5],r'^[whWH]:[wxsd]([0-9]|[12][0-9]|3[01])$' if r[2]=='screen_reg' else r'^[0-9a-f]{8}$')
                self.assertIn(f'main={r[1]}',text,f'{tsv}: {r[1]} is not one of the profile\'s main builds')
        self.assertGreater(seen,0)
    def test_every_profile_plan_passes_the_loader_parser(self):
        """Each profile's rows as the launcher passes them (DM_ASPECT_PLAN): the loader's parser takes every row, and every row has a word for a wide and a narrow shape."""
        c=r'''
#include <assert.h>
#include "aspect_plan.h"
int main(int argc,char **argv) {
 struct asp_plan p;int n=asp_plan_parse(argv[2],argv[1],&p);
 if (n!=atoi(argv[3])) { printf("parse %d, want %s\n",n,argv[3]);return 1; }
 const char *shapes[]={"21:9","8:7","31:27","4:3","20:9"};
 for (int s=0;s<5;s++) for (unsigned i=0;i<p.n;i++) { uint32_t w;if (!asp_word(&p.row[i],asp_shape(shapes[s]),&w)) { printf("row %u has no word for %s\n",i,shapes[s]);return 1; } }
 return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            games=0
            for tsv in sorted((ROOT/'dm/games').glob('*/game.tsv')):
                rows=[l.split('\t') for l in tsv.read_text(encoding='utf-8').splitlines() if l.startswith('aspect_plan\t')]
                builds=sorted({r[1] for r in rows})
                for b in builds:
                    mine=[r for r in rows if r[1]==b]
                    spec=';'.join(','.join(r[1:]) for r in rows)   # PEANUTS(fold12): every field (a fifth for the kinds with a new word)
                    out=subprocess.run([str(exe),b,spec,str(len(mine))],capture_output=True,text=True)
                    self.assertEqual(out.returncode,0,f'{tsv}: {out.stdout}')
                games+=bool(rows)
            self.assertGreater(games,0)
if __name__=='__main__':
    unittest.main()
