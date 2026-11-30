"""PEANUTS(personal build fold12): field of view rows (dm/host/fov_plan.h): each kind's word, the page's values, the all-or-nothing write, the profile rows."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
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
 fov_values(20,&k,&rad);assert(k==1.0f);fov_values(500,&k,&rad);assert(k==1.0f);fov_values(400,&k,&rad);assert(k==4.0f);
 assert(fov_pct(25)==25 && fov_pct(24)==100 && fov_pct(401)==100);
 // clamp_fmul: a BL to row i's stub (code + 32 * i), the stub FMUL ; STR D31,[SP,#-16]! ; LDR S31,=170 degrees ; FMIN ; LDR D31,[SP],#16 ; RET
 { const char *c="b424be150a8e7d78701cbe7a439d9ebf,word,m0x300,00000000,1f2003d5;b424be150a8e7d78701cbe7a439d9ebf,clamp_fmul,m0x304,2208221e,2208221e";
   assert(fov_plan_parse(c,bid,&p)==2 && fov_plan_needs_code(&p));uint32_t st[2*FOV_STUB_WORDS]={0};
   memset(image,0,sizeof image);put(0x304,0x1e220822);
   assert(fov_plan_apply(&p,image,sizeof image,base,page,0,NULL)==-3 && get(0x300)==0);   // no code page: nothing
   assert(fov_plan_apply(&p,image,sizeof image,base,page,base+0x8000000,st)==2);
   assert(get(0x304)==(0x94000000u|(((0x8000000u+32)-0x304)/4)));
   float mx;memcpy(&mx,&st[FOV_STUB_WORDS+6],4);
   assert(st[FOV_STUB_WORDS]==0x1e220822 && st[FOV_STUB_WORDS+1]==0xfc1f0fff && st[FOV_STUB_WORDS+2]==0x1c00009f && st[FOV_STUB_WORDS+3]==0x1e3f5842
          && st[FOV_STUB_WORDS+4]==0xfc4107ff && st[FOV_STUB_WORDS+5]==0xd65f03c0 && mx>2.9670f && mx<2.9671f && st[0]==0);
   memset(image,0,sizeof image);put(0x304,0x1e220822);
   assert(fov_plan_apply(&p,image,sizeof image,base,page,base+0x10000000,st)==-3);   // a BL reaches 128 MiB
   assert(fov_plan_parse("b424be150a8e7d78701cbe7a439d9ebf,clamp_fmul,m0x304,2208221e,1f2003d5",bid,&p)==-1); }   // the new word is an FMUL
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
    def test_profile_rows_are_well_formed(self):
        """Every fov_plan row in dm/games: six fields, a known kind, a main build of the same profile (build.gradle fovPlanOf's rule), and the new word's form."""
        seen=0
        for tsv in sorted((ROOT/'dm/games').glob('*/game.tsv')):
            text=tsv.read_text(encoding='utf-8')
            rows=[l.split('\t') for l in text.splitlines() if l.startswith('fov_plan\t')]
            seen+=len(rows)
            for r in rows:
                self.assertEqual(len(r),6,f'{tsv}: {r}')
                self.assertRegex(r[1],r'^[0-9a-f]{32}$');self.assertIn(r[2],('word','adrp','ldr_k','ldr_rad','clamp_fmul'))
                self.assertRegex(r[3],r'^m0x[0-9a-f]+$');self.assertEqual(int(r[3][3:],16)%4,0)
                self.assertRegex(r[4],r'^[0-9a-f]{8}$');self.assertRegex(r[5],r'^[0-9a-f]{8}$')
                w=int.from_bytes(bytes.fromhex(r[5]),'little')
                if r[2]=='adrp': self.assertEqual(w&0x9f000000,0x90000000,r)
                if r[2] in ('ldr_k','ldr_rad'): self.assertEqual(w&0xffc00000,0xbd400000,r)
                if r[2]=='clamp_fmul': self.assertEqual(w&0xffe0fc00,0x1e200800,r)
                self.assertIn(f'main={r[1]}',text,f'{tsv}: {r[1]} is not one of the profile\'s main builds')
        self.assertEqual(seen,19)   # Super Mario Odyssey 9, Breath of the Wild 1.9.0 6, Mario Kart 8 Deluxe 4.0.1 4
    def test_launcher_and_loader_wiring(self):
        """The launcher passes the rows (GameActivity), the loader applies them with DM_FOV_LIVE=1 only, and the personal build turns that on (FoldBuild)."""
        ga=(ROOT/'android/app/src/main/java/dev/nxnative/android/GameActivity.java').read_text(encoding='utf-8')
        self.assertIn('env.add("DM_FOV_PLAN=" + prof.fovPlan)',ga)
        loader=(ROOT/'dm/host/loader.c').read_text(encoding='utf-8')
        self.assertIn('getenv("DM_FOV_LIVE")',loader);self.assertIn('fov_apply_plan(m);',loader)
        fold=(ROOT/'android/app/src/main/java/dev/peanuts/FoldBuild.java').read_text(encoding='utf-8')
        self.assertIn('"DM_FOV_LIVE=1"',fold)
        jni=(ROOT/'android/app/src/main/cpp/nxlaunch.c').read_text(encoding='utf-8')
        self.assertIn('Java_dev_nxnative_android_Native_fovSet',jni);self.assertIn('Java_dev_nxnative_android_Native_fovActive',jni)
if __name__=='__main__':
    unittest.main()
