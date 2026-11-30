import unittest
from collections import Counter
from omega_architecture import TARGET, summary, example, diagram

class ArchitectureTests(unittest.TestCase):
    def test_target(self):
        s=summary(TARGET)
        self.assertEqual(s['vertices'],10**12)
        self.assertEqual(s['cmos_gates'],10**12-1)
        self.assertFalse(s['direct_grid_gnd'])
    def test_sample(self):
        s=example((3,3,3)); nodes=set(s['nodes'])
        self.assertEqual(len(s['links']),s['edges'])
        self.assertEqual(len(set(s['links'])),s['edges'])
        degree=Counter(n for edge in s['links'] for n in edge)
        self.assertEqual(set(degree),nodes)
        self.assertEqual(max(degree.values()),4)
        self.assertEqual({g['vertex'] for g in s['gates']},nodes-{tuple(s['source'])})
        seen={tuple(s['source'])}
        while True:
            new=seen|{v for u,v in s['links'] if u in seen}|{u for u,v in s['links'] if v in seen}
            if new==seen: break
            seen=new
        self.assertEqual(seen,nodes)
        self.assertIn('AIN',diagram(s))
    def test_large_guard(self):
        with self.assertRaises(ValueError): example(TARGET)

if __name__=='__main__': unittest.main()
