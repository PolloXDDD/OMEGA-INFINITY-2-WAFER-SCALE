import math
import unittest
from wafer_floorplan import plan, svg


class TestFloorplan(unittest.TestCase):
    def test_default(self):
        p = plan()
        self.assertEqual((p['columns'], p['rows']), (8, 7))
        self.assertEqual(len(p['fields']), 56)
        self.assertAlmostEqual(sum(f['width_mm'] * f['height_mm'] for f in p['fields']), 207**2)
        self.assertFalse(p['foundry_qualified'])
        self.assertIn('<svg', svg(p))

    def test_invalid(self):
        for kw in ({'side': 215}, {'side': -1}, {'field_x': 0}, {'edge': 150}, {'side': math.nan}):
            with self.assertRaises(ValueError):
                plan(**kw)


if __name__ == '__main__':
    unittest.main()
