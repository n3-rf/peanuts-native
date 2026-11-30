"""PEANUTS(personal build fold13): find_sead_projection.py finds the View height sites of Super Mario Odyssey 1.4.1, Breath of the Wild 1.9.0 and
Mario Kart 8 Deluxe 4.0.1 in made-up images of their words, and exactly the hand-checked rows in the real main images when they are on this PC."""
import os
import pathlib
import struct
import sys
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'dm/tools'))
try:
    import capstone  # noqa: F401
    import find_sead_projection as f
except ImportError:
    f = None
# Super Mario Odyssey 1.4.1: Projection::getProjectionMatrix's start (0x967cbc), PerspectiveProjection::doUpdateMatrix's (0x9683c0), a screen-to-world helper (0x968510)
GETTER = [0x39402008, 0xaa0003f3, 0x34000148, 0xf9400268, 0xf9402d08, 0x91003274, 0xaa1303e0, 0xaa1403e1, 0xd63f0100, 0x321803e8, 0x79001268, 0x14000004]
UPDATE = [0xbd409801, 0x1e212821, 0x1e2c1000, 0x2d558c02, 0x1e220822, 0x2d569404, 0xb900043f]
HELPER = [0xbd409800, 0x1e202800, 0xbd40ac01, 0x1e210800, 0xbd40b801, 0x1e2c1002, 0x1e200821, 0x1e220800]
# Breath of the Wild 1.9.0: doUpdateMatrix (0xeb4a44, the FADD 4 words after the near load) and a screen-to-world helper (0xeb4b10, offset y loaded
# before the FADD, after a first near load that is negated, not doubled)
BOTW_UPDATE = [0xbd409800, 0x1e2c1003, 0x52b7f008, 0x2d558801, 0x1e202800, 0x2d569404, 0xb900043f, 0xf800c03f, 0x1e210801]
BOTW_HELPER = [0xbd409800, 0xf900003f, 0x1e201004, 0x1e214000, 0xbd000820, 0xbd409800, 0xbd40ac01, 0xbd400442, 0xbd40b803, 0x1e202800,
               0x1f040862, 0x1e210800]
# Mario Kart 8 Deluxe 4.0.1: a getter whose base is a copy of x0 made before (mov x22,x0 at 0x61b9b8)
MK8_GETTER = [0xa9bd57f6, 0xa9014ff4, 0xa9027bfd, 0x910083fd, 0xaa0003f6, 0x394022c8, 0xaa0203f5, 0xaa0103f3, 0x34000148, 0xf94002c8,
              0xf9402d08, 0x910032d4, 0xaa1603e0, 0xaa1403e1, 0xd63f0100, 0x321803e8, 0x790012c8, 0x14000004]
# Super Mario Odyssey 1.4.1, 0x336e20: a dirty byte +0x8 that is not sead::Projection's (a call before the virtual one, a strb to clear it)
SMO_OTHER = [0xf81d0ff5, 0xa9014ff4, 0xa9027bfd, 0x910083fd, 0x39402008, 0x340001c8, 0xb9400c15, 0xaa0003f3, 0xaa0103e0, 0xaa0103f4,
             0x97fc88ea, 0x6b0002bf, 0x540000ea, 0xf9400268, 0xf9401108, 0xaa1303e0, 0xaa1403e1, 0xd63f0100, 0x3900227f, 0xa9427bfd,
             0xa9414ff4, 0xf84307f5, 0xd65f03c0]
# A 3 x 4 matrix's first float doubled (Breath of the Wild 0x928794): near +0x1c/+0x20 loads, but no tan multiplied by the doubled near
MATRIX = [0xbd43a100, 0xbd43b101, 0xbd43c102, 0x91004129, 0xbd43a503, 0x1e202800, 0xbd43b504, 0xd65f03c0]
GAMES = (  # (main image, the rows it must give exactly)
    ('tmp-botw-fill2/main.bin', [('word', 0xeb447c, 0x34000268, 0xd503201f), ('shift_add', 0xeb4a58, 0x2d569404, 0x1e3f28a5),
                                 ('shift_add', 0xeb4b30, 0xbd40b803, 0x1e3f2863)]),
    ('tmp-mk8-fill2/upd/main.bin', [('word', 0x61b8b8, 0x34000148, 0xd503201f), ('word', 0x61b934, 0x34000148, 0xd503201f),
                                    ('word', 0x61b9c8, 0x34000148, 0xd503201f), ('shift_add', 0x61bfb8, 0x2d569404, 0x1e3f28a5),
                                    ('shift_add', 0x61c088, 0xbd40b803, 0x1e3f2863), ('shift_add', 0x61c0f0, 0xbd40b801, 0x1e3f2821)]),
    ('tmp-smo-fill/pack/main.patched.bin', [('word', 0x967cc4, 0x34000148, 0xd503201f), ('word', 0x967d48, 0x34000148, 0xd503201f),
                                            ('word', 0x967de0, 0x34000148, 0xd503201f), ('shift_add', 0x9683d4, 0x2d569404, 0x1e3f28a5),
                                            ('shift_add', 0x9684ac, 0xbd40b803, 0x1e3f2863), ('shift_add', 0x968520, 0xbd40b801, 0x1e3f2821),
                                            ('shift_add', 0x968550, 0xbd40b801, 0x1e3f2821)]),
)
# the images are kept beside the repo (C:/Users/theor/Documents/peanuts-adb), or where DM_SEAD_IMAGES says
IMAGES = pathlib.Path(os.environ.get('DM_SEAD_IMAGES', ROOT.parent))


def made_up(*parts):
    img = bytearray(0x100 * (len(parts) + 1))
    for k, ws in enumerate(parts):
        struct.pack_into('<%dI' % len(ws), img, 0x100 * (k + 1), *ws)
    return [(k, o, n) for k, o, _, n, _ in f.scan(bytes(img), len(img))]


@unittest.skipUnless(f, 'no capstone')
class FindSead(unittest.TestCase):
    def test_sites(self):
        img = bytearray(0x400)
        for base, ws in ((0x100, GETTER), (0x200, UPDATE), (0x300, HELPER)):
            struct.pack_into('<%dI' % len(ws), img, base, *ws)
        rows = [(k, o, n) for k, o, _, n, _ in f.scan(bytes(img), len(img))]
        self.assertEqual(rows, [('word', 0x108, 0xd503201f), ('shift_add', 0x214, 0x1e3f28a5), ('shift_add', 0x310, 0x1e3f2821)])

    def test_botw_mk8_shapes(self):
        self.assertEqual(made_up(BOTW_UPDATE, BOTW_HELPER), [('shift_add', 0x114, 0x1e3f28a5), ('shift_add', 0x220, 0x1e3f2863)])
        self.assertEqual(made_up(MK8_GETTER), [('word', 0x120, 0xd503201f)])

    def test_not_sead(self):
        self.assertEqual(made_up(SMO_OTHER, MATRIX), [])

    def test_real_images(self):
        for rel, want in GAMES:
            path = IMAGES / rel
            with self.subTest(image=rel):
                if not path.is_file():
                    self.skipTest('%s not on this PC' % path)
                got = [(k, o, old, n) for k, o, old, n, _ in f.scan(path.read_bytes(), path.stat().st_size)]
                self.assertEqual(got, want)


if __name__ == '__main__':
    unittest.main()
