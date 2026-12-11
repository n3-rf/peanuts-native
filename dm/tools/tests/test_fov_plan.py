"""PEANUTS(personal build fold12): field of view rows (dm/host/fov_plan.h): each kind's word, the page's values, the all-or-nothing write, the profile rows."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
FOV_SLOT_KEEP=28
ROOT=pathlib.Path(__file__).resolve().parents[3]
CC=os.environ.get('CC') or shutil.which('cc') or shutil.which('gcc')
def le(w): return w.to_bytes(4,'little').hex()
class FovPlans(unittest.TestCase):
    @unittest.skipUnless(CC,'no C compiler')
    def test_kinds_and_transaction(self):
        c=r'''
#include <assert.h>
#include "fov_plan.h"
static unsigned char image[0x2000];
static void put(unsigned o,uint32_t v) { memcpy(image+o,&v,4); }
static uint32_t get(unsigned o) { uint32_t v;memcpy(&v,image+o,4);return v; }
static uint32_t adrp_imm(uint32_t w) { return ((w>>29)&3)|(((w>>5)&0x7ffff)<<2); }
static void seed(void) { memset(image,0,sizeof image);put(0x100,0xb00047e8);put(0x104,0xbd4afd02);put(0x200,0x39006276);put(0x204,0xbd00ca60);put(0x208,0xbd407680); }
int main(void) {
 const char *bid="b424be150a8e7d78701cbe7a439d9ebf";
 // Super Mario Odyssey's pair (adrp x8 ; ldr s2,[x8,#0xafc]), Breath of the Wild's three words, and a row of another build
 const char *s="b424be150a8e7d78701cbe7a439d9ebf,adrp,m0x100,e84700b0,08000090;"
 "b424be150a8e7d78701cbe7a439d9ebf,ldr_rad,m0x104,02fd4abd,020140bd;"
 "b424be150a8e7d78701cbe7a439d9ebf,adrp,m0x200,76620039,08000090;"
 "b424be150a8e7d78701cbe7a439d9ebf,ldr_k,m0x204,60ca00bd,010140bd;"
 "b424be150a8e7d78701cbe7a439d9ebf,word,m0x208,807640bd,0008211e;"
 "cccccccccccccccccccccccccccccccc,word,m0x208,807640bd,0008211e";
 struct fov_plan p;assert(fov_plan_parse(s,bid,&p)==5);
 // the image at 0x10000000, the page 3 MiB + 16 KiB further: adrp keeps x8, ldr_rad reads slot 4, ldr_k slot 0, word as given
 uint64_t base=0x10000000,page=0x10304000;
 seed();assert(fov_plan_apply(&p,image,sizeof image,base,page,0,NULL)==5);
 assert((get(0x100)&0x9f00001f)==0x90000008 && adrp_imm(get(0x100))==0x304);
 assert(get(0x104)==0xbd400502 && get(0x204)==0xbd400101 && get(0x208)==0x1e210800);
 // one word that is not the expected one: nothing is written
 seed();put(0x208,0x1e210800);assert(fov_plan_apply(&p,image,sizeof image,base,page,0,NULL)==-2 && get(0x100)==0xb00047e8 && get(0x204)==0xbd00ca60);
 // a site outside the image
 seed();assert(fov_plan_apply(&p,image,0x200,base,page,0,NULL)==-1 && get(0x100)==0xb00047e8);
 // a page beyond an ADRP's 4 GiB
 seed();assert(fov_plan_apply(&p,image,sizeof image,base,base+0x200000000ull,0,NULL)==-3 && get(0x100)==0xb00047e8);
 // a page before the image, at an offset in its 4 KiB (the slots' immediates follow it)
 seed();assert(fov_plan_apply(&p,image,sizeof image,0x40000000,0x3fff0800,0,NULL)==5);
 assert(adrp_imm(get(0x100))==0x1ffff0 && get(0x104)==(0xbd400102u|(((0x800+4)/4)<<10)) && get(0x204)==(0xbd400101u|((0x800/4)<<10)));
 // the page's values: 100 % is neutral (exactly the game's pi / 180), anything outside 50..200 is 100
 float k,rad;uint32_t bits;
 fov_values(100,&k,&rad);memcpy(&bits,&rad,4);assert(k==1.0f && bits==0x3c8efa35);
 fov_values(200,&k,&rad);assert(k==2.0f && rad>0.0349065f && rad<0.0349067f);
 fov_values(20,&k,&rad);assert(k==1.0f);fov_values(500,&k,&rad);assert(k==1.0f);fov_values(300,&k,&rad);assert(k==3.0f);
 assert(fov_pct(99)==100 && fov_pct(300)==300 && fov_pct(301)==100 && fov_pct(400)==100);   // fold13: 100 % to x3
 assert(fov_shift(-50)==-50 && fov_shift(50)==50 && fov_shift(51)==0 && fov_shift_value(25)==0.25f);
 // clamp_fmul: a BL to row i's stub (code + 4 * FOV_STUB_WORDS * i), the stub FMUL ; STR D31,[SP,#-16]! ; LDR S31,=170 degrees ; FMIN ; LDR D31,[SP],#16 ; RET
 { const char *c="b424be150a8e7d78701cbe7a439d9ebf,word,m0x300,00000000,1f2003d5;b424be150a8e7d78701cbe7a439d9ebf,clamp_fmul,m0x304,2208221e,2208221e";
   assert(fov_plan_parse(c,bid,&p)==2 && fov_plan_needs_code(&p));uint32_t st[2*FOV_STUB_WORDS]={0};
   memset(image,0,sizeof image);put(0x304,0x1e220822);
   assert(fov_plan_apply(&p,image,sizeof image,base,page,0,NULL)==-3 && get(0x300)==0);   // no code page: nothing
   assert(fov_plan_apply(&p,image,sizeof image,base,page,base+0x8000000,st)==2);
   assert(get(0x304)==(0x94000000u|(((0x8000000u+4*FOV_STUB_WORDS)-0x304)/4)));
   float mx;memcpy(&mx,&st[FOV_STUB_WORDS+6],4);
   assert(st[FOV_STUB_WORDS]==0x1e220822 && st[FOV_STUB_WORDS+1]==0x3c9f0fff && st[FOV_STUB_WORDS+2]==0x1c00009f && st[FOV_STUB_WORDS+3]==0x1e3f5842
          && st[FOV_STUB_WORDS+4]==0x3cc107ff && st[FOV_STUB_WORDS+5]==0xd65f03c0 && mx>2.9670f && mx<2.9671f && st[0]==0);
   memset(image,0,sizeof image);put(0x304,0x1e220822);
   assert(fov_plan_apply(&p,image,sizeof image,base,page,base+0x10000000,st)==-3);   // a BL reaches 128 MiB
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,clamp_fmul,m0x304,2208221e,1f2003d5",bid,&p)==-1); }   // the new word is an FMUL
 // shift_add: a B to row i's stub: the load ; SUB SP ; STP X16,X17 ; STR Q31 ; LDR W16/W17 near, far of the projection (x0+0x98) ; not 1.0 / 10000.0
 // (a HUD's) ? ADRP X16 ; LDR S31,[X16,#8] ; FADD ; LDR Q31 ; LDP X16,X17 ; ADD SP ; B back
 { const char *c="b424be150a8e7d78701cbe7a439d9ebf,word,m0x400,48010034,1f2003d5;b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,0494562d,a5283f1e";
   assert(fov_plan_parse(c,bid,&p)==2 && fov_plan_needs_code(&p) && fov_plan_has_shift(&p) && !fov_plan_has_fov(&p));uint32_t st[2*FOV_STUB_WORDS]={0};
   memset(image,0,sizeof image);put(0x400,0x34000148);put(0x404,0x2d569404);
   uint64_t code=base+0x8000000;
   assert(fov_plan_apply(&p,image,sizeof image,base,page,code,st)==2);
   assert(get(0x400)==0xd503201f && get(0x404)==(0x14000000u|(((0x8000000u+4*FOV_STUB_WORDS)-0x404)/4)));
   const uint32_t *t=st+FOV_STUB_WORDS;uint64_t at=code+4*FOV_STUB_WORDS;
   assert(t[0]==0x2d569404 && t[1]==0xd10083ff && t[2]==0xa90047f0 && t[3]==0x3d8007ff && t[4]==0xb9409810 && t[5]==0xb9409c11);
   assert(t[6]==0x52091a10 && t[7]==0x350000b0 && t[8]==0x52a8c390 && t[9]==0x72880010 && t[10]==0x4a100231 && t[11]==0x34000091);
   assert((t[12]&0x9f00001f)==0x90000010 && adrp_imm(t[12])==(uint32_t)(((page>>12)-((at+48)>>12))&0x1fffff) && t[13]==(0xbd40021fu|((FOV_SLOT_SHIFT/4)<<10)));
   assert(t[14]==0x1e3f28a5 && t[15]==0x3dc007ff && t[16]==0xa94047f0 && t[17]==0x910083ff);
   int32_t bd=(int32_t)(t[18]<<6)>>6;assert((t[18]&0xfc000000u)==0x14000000u && (int64_t)at+72+4*(int64_t)bd==(int64_t)(base+0x404+4));
   // LDR S3,[X0,#0xb8] (screen-to-world): near at 0x98 too; LDP with the FADD on the first register: near = imm - 0x20
   assert(fov_shift_near(0xbd40b803,0x1e3f2863)==0x98 && fov_shift_near(0x2d569404,0x1e3f2884)==0x94 && fov_shift_near(0x3dc007ff,0x1e3f2863)==-1);
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,0494562d,a5282f1e",bid,&p)==-1);   // the FADD adds S15, not S31
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,0494562d,a5243f1e",bid,&p)==-1);   // not FADD Sd,Sd (n differs)
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,05000094,a5283f1e",bid,&p)==-1);   // a BL cannot move
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,08000090,a5283f1e",bid,&p)==-1);   // nor an ADRP
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,48000036,a5283f1e",bid,&p)==-1);   // nor a TBZ
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,a5283f1e,a5283f1e",bid,&p)==-1); } // a FADD is not a load // nor an ADRP
 // shift_set: the same stub, the STR S31,[Xn,#imm] in place of the FADD (the projection's offset y written, not added to)
 { const char *c="b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,6bca01bd,7fba00bd";
   assert(fov_plan_parse(c,bid,&p)==1 && fov_plan_needs_code(&p) && fov_plan_has_shift(&p) && !fov_plan_has_fov(&p));uint32_t st[FOV_STUB_WORDS]={0};
   memset(image,0,sizeof image);put(0x404,0xbd01ca6b);uint64_t code=base+0x8000000;
   assert(fov_plan_apply(&p,image,sizeof image,base,page,code,st)==1 && get(0x404)==(0x14000000u|((0x8000000u-0x404)/4)));
   assert(st[0]==0xbd01ca6b && st[4]==0xd503201f && st[11]==0xd503201f && st[13]==(0xbd40021fu|((FOV_SLOT_SHIFT/4)<<10)) && st[14]==0xbd00ba7f && st[15]==0x3dc007ff);   // no HUD test: NOPs
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,6bca01bd,7eba00bd",bid,&p)==-1);   // S30: the stub loads S31
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,6bca01bd,1fba00bd",bid,&p)==-1);   // X16 is the stub's page register
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,6bca01bd,ffbb00bd",bid,&p)==-1);   // SP moves in the stub
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,6bca01bd,a5283f1e",bid,&p)==-1);   // a FADD is shift_add's
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,05000094,7fba00bd",bid,&p)==-1);   // a BL cannot move
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,081d41f9,1fb800bd",bid,&p)==1);    // LDR X8,[X8] then STR S31,[X0]: fine
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,081d41f9,1fb900bd",bid,&p)==-1);   // LDR X8 would change the store's base X8
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,101d41f9,1fb800bd",bid,&p)==-1);   // LDR X16: the stub restores X16
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,1f0040bd,1fb800bd",bid,&p)==-1);   // LDR S31: the stub restores Q31
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,03b840bd,a5283f1e",bid,&p)==-1);   // LDR S3 then FADD S5: another register
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,0494562d,84283f1e",bid,&p)==1);    // LDP S4,S5: FADD S4 is fine too
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_add,m0x404,23ba40bd,63283f1e",bid,&p)==-1);   // LDR S3,[X17]: the stub's X17
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_set,m0x404,6bca01bd,3fba00bd",bid,&p)==-1); }  // STR S31,[X17]: the stub's X17
 // hor_plus (fold13i): a BL to a stub that calls the game's tanf / atanf (fn_tanf / fn_atanf rows, nothing written there); without them the plan is refused
 { const char *c="b424be150a8e7d78701cbe7a439d9ebf,hor_plus,m0x500,28008052,00000094;b424be150a8e7d78701cbe7a439d9ebf,fn_tanf,m0x600,70f400b0,70f400b0;b424be150a8e7d78701cbe7a439d9ebf,fn_atanf,m0x610,70f400b0,70f400b0";
   assert(fov_plan_parse(c,bid,&p)==3 && fov_plan_needs_code(&p) && fov_plan_has_fov(&p) && !fov_plan_has_shift(&p));uint32_t st[3*FOV_STUB_WORDS]={0};
   memset(image,0,sizeof image);put(0x500,0x52800028);put(0x600,0xb000f470);put(0x610,0xb000f470);uint64_t code=base+0x8000000;
   assert(fov_plan_apply(&p,image,sizeof image,base,page,code,st)==3);
   assert(get(0x500)==(0x94000000u|((0x8000000u-0x500)/4)) && get(0x600)==0xb000f470 && get(0x610)==0xb000f470);
   // fold22: the factor is the page's FOV_SLOT_KEEP (the screen's shape), s1 (the camera's own) is not read
   const uint32_t *t=st;assert(t[0]==0xa9bb7bfd && (t[5]&0x9f00001f)==0x90000010 && adrp_imm(t[5])==(uint32_t)(((page>>12)-((code+20)>>12))&0x1fffff) && t[6]==(0xbd400205u|((FOV_SLOT_KEEP/4)<<10)));
   assert(t[10]==(0x54000000u|(9u<<5)) && t[20]==0x1e265800 && t[26]==0xd65f03c0 && t[27]==0x3c0efa35 && t[28]==0x42e52ee1 && t[29]==0x432a0000 && t[30]==0);   // b.eq to the 170 cap; s1 not read: test_hor_plus_runs
   int32_t d1=(int32_t)(t[13]<<6)>>6, d2=(int32_t)(t[16]<<6)>>6;
   assert((t[13]&0xfc000000u)==0x94000000u && (t[16]&0xfc000000u)==0x94000000u && (int64_t)code+52+4*(int64_t)d1==(int64_t)(base+0x600) && (int64_t)code+64+4*(int64_t)d2==(int64_t)(base+0x610));
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,hor_plus,m0x500,28008052,00000094",bid,&p)==-1);   // no tanf / atanf rows
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,hor_plus,m0x500,28008052,1f2003d5;b424be150a8e7d78701cbe7a439d9ebf,fn_tanf,m0x600,70f400b0,70f400b0;b424be150a8e7d78701cbe7a439d9ebf,fn_atanf,m0x610,70f400b0,70f400b0",bid,&p)==-1);   // the new word is the BL
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,fn_tanf,m0x600,70f400b0,1f2003d5",bid,&p)==-1);   // nothing written at a function
   // fold20: a word row at an fn_atanf row's address (Xenoblade: atanf as FMOV S1,#1.0 ; B atan2f over a dead function) is kept, before or after it
   { const char *o="b424be150a8e7d78701cbe7a439d9ebf,word,m0x610,70f400b0,01102e1e;b424be150a8e7d78701cbe7a439d9ebf,hor_plus,m0x500,28008052,00000094;b424be150a8e7d78701cbe7a439d9ebf,fn_tanf,m0x600,70f400b0,70f400b0;b424be150a8e7d78701cbe7a439d9ebf,fn_atanf,m0x610,70f400b0,70f400b0";
     assert(fov_plan_parse(o,bid,&p)==4);memset(image,0,sizeof image);put(0x500,0x52800028);put(0x600,0xb000f470);put(0x610,0xb000f470);
     assert(fov_plan_apply(&p,image,sizeof image,base,page,base+0x8000000,st)==4 && get(0x610)==0x1e2e1001 && get(0x600)==0xb000f470); } }
 // shift_op (fold13j): shift_add's stub without the HUD test (NOPs), FADD or FSUB, a store may move
 { const char *c="b424be150a8e7d78701cbe7a439d9ebf,shift_op,m0x404,004003bd,21383f1e";
   assert(fov_plan_parse(c,bid,&p)==1 && fov_plan_has_shift(&p) && fov_plan_needs_code(&p));uint32_t st[FOV_STUB_WORDS]={0};
   memset(image,0,sizeof image);put(0x404,0xbd034000);uint64_t code=base+0x8000000;
   assert(fov_plan_apply(&p,image,sizeof image,base,page,code,st)==1 && st[0]==0xbd034000 && st[4]==0xd503201f && st[11]==0xd503201f && st[14]==0x1e3f3821);
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_op,m0x404,03a840bd,e72b3f1e",bid,&p)==1);    // FADD S7,S31,S31
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_op,m0x404,004003bd,ff2b3f1e",bid,&p)==-1);   // into S31
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,shift_op,m0x404,004003bd,2108211e",bid,&p)==-1); } // not with S31
 // another build: no row; malformed specs
 assert(fov_plan_parse(s,"dddddddddddddddddddddddddddddddd",&p)==0 && p.n==0);
 assert(fov_plan_parse("",bid,&p)==0);
 assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,word,m0x208,807640bd",bid,&p)==-1);            // the new word is missing
 assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,fov,m0x208,807640bd,0008211e",bid,&p)==-1);    // no such kind
 assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,word,m0x20a,807640bd,0008211e",bid,&p)==-1);   // code is word aligned
 assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,adrp,m0x200,76620039,0008211e",bid,&p)==-1);   // an adrp row writes an ADRP
 assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,ldr_k,m0x204,60ca00bd,08000090",bid,&p)==-1);  // an ldr row writes an LDR S
 assert(fov_plan_parse("B424BE150A8E7D78701CBE7A439D9EBF,word,m0x208,807640bd,0008211e",bid,&p)==-1);   // build IDs are lower case
 assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,word,c0x208,807640bd,0008211e",bid,&p)==-1);   // main only
 return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    @unittest.skipUnless(CC,'no C compiler')
    def test_many_rows(self):
        """fold22: up to FOV_ROWS (128) rows of a build, a stub slot each: past 64 the code after the page is a second 16 KiB page; one more refuses the plan"""
        c=r"""
#include <assert.h>
#include <stdlib.h>
#include "fov_plan.h"
int main(void){
  static char spec[FOV_TEXT];static uint8_t image[0x10000];size_t n=0;
  const char *bid="b424be150a8e7d78701cbe7a439d9ebf";
  assert(FOV_ROWS==128 && FOV_CODE_BYTES(1)==0x4000 && FOV_CODE_BYTES(64)==0x4000 && FOV_CODE_BYTES(65)==0x8000 && FOV_CODE_BYTES(128)==0x8000);
  for (unsigned i=0;i<127;i++) { n+=snprintf(spec+n,sizeof spec-n,"%s,clamp_fmul,m0x%x,2008211e,2008211e;",bid,0x1000+4*i); uint32_t w=0x1e210820; memcpy(image+0x1000+4*i,&w,4); }
  n+=snprintf(spec+n,sizeof spec-n,"%s,word,m0x2000,1f2003d5,1f2003d5",bid); uint32_t nop=0xd503201f; memcpy(image+0x2000,&nop,4);
  struct fov_plan p; assert(fov_plan_parse(spec,bid,&p)==128 && fov_plan_needs_code(&p));
  uint64_t base=0x10000000,page=base+0x100000,code=page+0x4000;
  uint32_t *st=calloc(FOV_CODE_BYTES(p.n)/4,4);
  assert(fov_plan_apply(&p,image,sizeof image,base,page,code,st)==128);
  uint32_t last; memcpy(&last,image+0x1000+4*126,4);   // row 126: its stub at slot 126, in the second page
  int32_t d=(int32_t)(last<<6)>>6; assert((last&0xfc000000u)==0x94000000u && (int64_t)(base+0x1000+4*126)+4*(int64_t)d==(int64_t)(code+4*FOV_STUB_WORDS*126));
  assert(4*FOV_STUB_WORDS*126+4*FOV_STUB_WORDS<=FOV_CODE_BYTES(p.n) && st[FOV_STUB_WORDS*126]!=0);
  n+=snprintf(spec+n,sizeof spec-n,";%s,word,m0x2004,d503201f,1f2003d5",bid);
  assert(fov_plan_parse(spec,bid,&p)==-1);   // 129 rows
  // hfov (fold22): a cam_matrix field, once
  assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,cam_matrix,m0x404,e923466d,B,x19,0x50,hfov",bid,&p)==1 && p.row[0].hfov && !p.row[0].fill);
  assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,cam_matrix,m0x404,e923466d,B,x19,0x50,hfov,hfov",bid,&p)==-1);
  assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,cam_matrix,m0x404,e923466d,B,x19,0x50",bid,&p)==1 && !p.row[0].hfov);
  // hor_plus counts as a keep width row (FOV_SLOT_KEEP)
  assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,hor_plus,m0x500,28008052,00000094;b424be150a8e7d78701cbe7a439d9ebf,fn_tanf,m0x600,70f400b0,70f400b0;b424be150a8e7d78701cbe7a439d9ebf,fn_atanf,m0x610,70f400b0,70f400b0",bid,&p)==3 && fov_plan_has_keep(&p));
  free(st); return 0;
}"""
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    @unittest.skipUnless(CC,'no C compiler')
    def test_hor_plus_runs(self):
        """fold22: hor_plus's stub run (Unicorn): 2 atan(f tan(a / 2)) with f the page's FOV_SLOT_KEEP whatever s1 holds (the camera's own shape), at most
        170 degrees; f 1 leaves the angle bit for bit (no tanf / atanf call); x1-x3, s1-s4, sp, x29 and x30 kept"""
        try:
            import unicorn as U, unicorn.arm64_const as A
        except ImportError:
            self.skipTest('pip install unicorn')
        import math,struct
        c=r"""
#include <stdio.h>
#include "fov_plan.h"
int main(void){ uint32_t st[FOV_STUB_WORDS];
  if (!fov_hor_stub(st,0x20004000ull,0x20000000ull,0x1f000000ull,0x1f000100ull)) return 1;
  fwrite(st,4,FOV_STUB_WORDS,stdout); return 0; }"""
        with tempfile.TemporaryDirectory() as d:
            src=pathlib.Path(d)/'t.c';src.write_text(c)
            exe=pathlib.Path(d)/'t'
            subprocess.run([CC,'-std=c11','-D_GNU_SOURCE','-Wall','-Werror','-I',str(ROOT/'dm/host'),str(src),'-lm','-o',str(exe)],check=True)
            stub=subprocess.run([str(exe)],check=True,capture_output=True).stdout
        f32=lambda x: struct.unpack('<I',struct.pack('<f',x))[0]
        b2f=lambda b: struct.unpack('<f',struct.pack('<I',b&0xffffffff))[0]
        RET=0xd65f03c0
        def run(angle,f,s1):
            mu=U.Uc(U.UC_ARCH_ARM64,U.UC_MODE_ARM)
            mu.mem_map(0x1f000000,0x1000); mu.mem_map(0x20000000,0x8000); mu.mem_map(0x30000000,0x10000)
            mu.mem_write(0x1f000000,struct.pack('<I',RET)); mu.mem_write(0x1f000100,struct.pack('<I',RET))   # tanf, atanf: hooked
            mu.mem_write(0x20004000,stub); mu.mem_write(0x20000000+FOV_SLOT_KEEP,struct.pack('<f',f))
            mu.mem_write(0x30000000,struct.pack('<I',RET))
            mu.reg_write(A.UC_ARM64_REG_CPACR_EL1,0x300000)
            calls=[]
            def hook(mu,addr,size,ud):
                x=b2f(mu.reg_read(A.UC_ARM64_REG_S0))
                if addr==0x1f000000: calls.append('tanf'); r=math.tan(x)
                else: calls.append('atanf'); r=math.atan(x)
                mu.reg_write(A.UC_ARM64_REG_S0,f32(r))
                for reg in (A.UC_ARM64_REG_X1,A.UC_ARM64_REG_X2,A.UC_ARM64_REG_X3,A.UC_ARM64_REG_X5,A.UC_ARM64_REG_X16): mu.reg_write(reg,0xdead)   # a callee may change them
                for reg in (A.UC_ARM64_REG_S1,A.UC_ARM64_REG_S2,A.UC_ARM64_REG_S3,A.UC_ARM64_REG_S4,A.UC_ARM64_REG_S5,A.UC_ARM64_REG_S6): mu.reg_write(reg,f32(-7.0))
            mu.hook_add(U.UC_HOOK_CODE,hook,begin=0x1f000000,end=0x1f000000); mu.hook_add(U.UC_HOOK_CODE,hook,begin=0x1f000100,end=0x1f000100)
            mu.reg_write(A.UC_ARM64_REG_SP,0x30008000); mu.reg_write(A.UC_ARM64_REG_X29,0x1234); mu.reg_write(A.UC_ARM64_REG_X30,0x30000000)
            for i,reg in enumerate((A.UC_ARM64_REG_X1,A.UC_ARM64_REG_X2,A.UC_ARM64_REG_X3)): mu.reg_write(reg,0x111*(i+1))
            mu.reg_write(A.UC_ARM64_REG_S0,f32(angle)); mu.reg_write(A.UC_ARM64_REG_S1,f32(s1))
            for i,reg in enumerate((A.UC_ARM64_REG_S2,A.UC_ARM64_REG_S3,A.UC_ARM64_REG_S4)): mu.reg_write(reg,f32(2.5+i))
            mu.emu_start(0x20004000,0x30000000,count=200)
            self.assertEqual(mu.reg_read(A.UC_ARM64_REG_SP),0x30008000); self.assertEqual(mu.reg_read(A.UC_ARM64_REG_X29),0x1234)
            self.assertEqual([mu.reg_read(r) for r in (A.UC_ARM64_REG_X1,A.UC_ARM64_REG_X2,A.UC_ARM64_REG_X3)],[0x111,0x222,0x333])
            self.assertEqual([b2f(mu.reg_read(r)) for r in (A.UC_ARM64_REG_S1,A.UC_ARM64_REG_S2,A.UC_ARM64_REG_S3,A.UC_ARM64_REG_S4)],[b2f(f32(s1)),2.5,3.5,4.5])
            return mu.reg_read(A.UC_ARM64_REG_S0)&0xffffffff,calls
        for angle in (30.0,45.0,60.0,80.0,169.0):
            for s1 in (16/9,0.8,1008/912,2.35):   # the camera's own shape: never read
                g,c=run(angle,1.0,s1); self.assertEqual(g,f32(angle)); self.assertEqual(c,[])   # Fit, a wider screen, keep width off: bit for bit
                for shape in (1008/912,856/1072,0.5):
                    f=(16/9)/shape; g,c=run(angle,f,s1)
                    want=min(170.0,math.degrees(2*math.atan(f*math.tan(math.radians(angle)/2))))
                    self.assertAlmostEqual(b2f(g),want,places=3); self.assertEqual(c,['tanf','atanf'])
        g,c=run(175.0,1.0,1.0); self.assertEqual(b2f(g),170.0)   # held under 170 degrees
    def test_profile_rows_are_well_formed(self):
        """Every fov_plan row in dm/games: six fields, a known kind, a main build of the same profile (build.gradle fovPlanOf's rule), and the new word's form."""
        seen=0
        for tsv in sorted((ROOT/'dm/games').glob('*/game.tsv')):
            text=tsv.read_text(encoding='utf-8')
            rows=[l.split('\t') for l in text.splitlines() if l.startswith('fov_plan\t')]
            seen+=len(rows)
            for r in rows:
                if r[2]=='cam_matrix': continue   # its own fields: test_cam_matrix.py
                self.assertEqual(len(r),6,f'{tsv}: {r}')
                self.assertRegex(r[1],r'^[0-9a-f]{32}$');self.assertIn(r[2],('word','adrp','ldr_k','ldr_rad','clamp_fmul','shift_add','shift_set','shift_op','hor_plus','fn_tanf','fn_atanf','fovy_keep'))
                self.assertRegex(r[3],r'^m0x[0-9a-f]+$');self.assertEqual(int(r[3][3:],16)%4,0)
                self.assertRegex(r[4],r'^[0-9a-f]{8}$')
                if r[2]=='fovy_keep':   # fold13x: the site a BL or a B, the angle's register
                    self.assertRegex(r[5],r'^s[0-7]$');self.assertEqual(int.from_bytes(bytes.fromhex(r[4]),'little')&0x7c000000,0x14000000,r)
                    self.assertTrue(any(x[2]=='fn_tanf' and x[1]==r[1] for x in rows) and any(x[2]=='fn_atanf' and x[1]==r[1] for x in rows),r); continue
                self.assertRegex(r[5],r'^[0-9a-f]{8}$')
                w=int.from_bytes(bytes.fromhex(r[5]),'little')
                if r[2]=='adrp': self.assertEqual(w&0x9f000000,0x90000000,r)
                if r[2] in ('ldr_k','ldr_rad'): self.assertEqual(w&0xffc00000,0xbd400000,r)
                if r[2]=='clamp_fmul': self.assertEqual(w&0xffe0fc00,0x1e200800,r)
                if r[2]=='shift_add': self.assertEqual(w&0xfffffc00,0x1e3f2800,r);self.assertEqual(w&31,(w>>5)&31,r)
                if r[2]=='shift_set': self.assertEqual(w&0xffc0001f,0xbd00001f,r);self.assertNotIn((w>>5)&31,(16,17,31),r)
                if r[2]=='hor_plus': self.assertEqual(w,0x94000000,r)
                if r[2]=='shift_op': self.assertEqual(w&0xffffec00,0x1e3f2800,r);self.assertNotEqual(w&31,31,r)
                if r[2] in ('fn_tanf','fn_atanf'): self.assertEqual(r[4],r[5],r)
                self.assertIn(f'main={r[1]}',text,f'{tsv}: {r[1]} is not one of the profile\'s main builds')
        self.assertEqual(seen,90)   # Burnout Paradise Remastered 1.0.0 12 (two field of view stubs on its projection builders, chained after its Fill stubs); fold20: Xenoblade Chronicles: Definitive Edition 1.1.2 30 (code over a dead debug function, hor_plus, ldr_k); fold14: Stray's bConstrainAspectRatio word row taken out (its cinematics keep their bars); fold13x: the 7 cam_matrix fill rows become 5 fovy_keep rows and their 6 fn_tanf / fn_atanf rows; fold13v: + Stray 2 (cam_matrix, bConstrainAspectRatio word); + 7 cam_matrix fill rows (Super Mario Odyssey 3, Breath of the Wild 1, Mario Kart 8 Deluxe 3); Super Mario Odyssey 16 (9 + View height 7), Breath of the Wild 1.9.0 9 (6 + View height 3), Mario Kart 8 Deluxe 4.0.1 11 (5 + View height 6); fold13u: The Witcher 3's rows taken out (its profile as shipped)
    def test_launcher_and_loader_wiring(self):
        """The launcher passes the rows (GameActivity), the loader applies them with DM_FOV_LIVE=1 only, and the personal build turns that on (FoldBuild)."""
        ga=(ROOT/'android/app/src/main/java/dev/nxnative/android/GameActivity.java').read_text(encoding='utf-8')
        self.assertIn('env.add("DM_FOV_PLAN=" + prof.fovPlan)',ga)
        loader=(ROOT/'dm/host/loader.c').read_text(encoding='utf-8')
        self.assertIn('getenv("DM_FOV_LIVE")',loader);self.assertIn('fov_apply_plan(m);',loader)
        fold=(ROOT/'android/app/src/main/java/dev/peanuts/FoldBuild.java').read_text(encoding='utf-8')
        self.assertIn('"DM_FOV_LIVE=1"',fold)
        self.assertIn('static int fill_keep_width(void)',loader);self.assertIn('g_cam_keepw = fill_keep_width();',loader)   # fold22: keep width on with screen render
        jni=(ROOT/'android/app/src/main/cpp/nxlaunch.c').read_text(encoding='utf-8')
        self.assertIn('Java_dev_nxnative_android_Native_fovSet',jni);self.assertIn('Java_dev_nxnative_android_Native_shiftSet',jni);self.assertIn('Java_dev_nxnative_android_Native_fovActive',jni)
if __name__=='__main__':
    unittest.main()
