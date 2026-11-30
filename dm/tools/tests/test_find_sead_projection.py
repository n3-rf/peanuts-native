"""PEANUTS(personal build fold13): find_sead_projection.py finds Super Mario Odyssey 1.4.1's View height sites in a made-up image of its words."""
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
@unittest.skipUnless(f, 'no capstone')
class FindSead(unittest.TestCase):
    def test_sites(self):
        img = bytearray(0x400)
        for base, ws in ((0x100, GETTER), (0x200, UPDATE), (0x300, HELPER)):
            struct.pack_into('<%dI' % len(ws), img, base, *ws)
        rows = [(k, o, n) for k, o, _, n, _ in f.scan(bytes(img), len(img))]
        self.assertEqual(rows, [('word', 0x108, 0xd503201f), ('shift_add', 0x214, 0x1e3f28a5), ('shift_add', 0x310, 0x1e3f2821)])
if __name__ == '__main__':
    unittest.main()
