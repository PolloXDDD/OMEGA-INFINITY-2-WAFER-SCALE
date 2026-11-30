import unittest
from gt2n_global_metal import *
from diamond_slab import inverse,neighbors
class GlobalMetalTests(unittest.TestCase):
    def test_counts_and_interval_coloring(self):
        specs=specifications()
        self.assertEqual(sum(s["instances"] for s in specs if s["axis"]=="H"),499990000000)
        self.assertEqual(sum(s["instances"] for s in specs if s["axis"]=="V"),499990000000)
        for s in specs:
            self.assertGreater(2*s["period"],s["distance_sites"])
    def test_endpoints(self):
        # Check every lane, both row parities, endpoints at start/end of arrays.
        for s in specifications():
            for i in (0,s["along_count"]-1):
                for j in (0,s["perpendicular_count"]-1):
                    k=s["first_pair"]+i*s["period"]
                    q=s["parity"]
                    a=(2*k+q,2*j+q) if s["axis"]=="H" else (2*j+q,2*k+q)
                    b=(a[0]-s["distance_sites"],a[1]) if s["axis"]=="H" else (a[0]+1-2*q,a[1]-20)
                    n=inverse(*a,20)
                    self.assertEqual(n[3],0)
                    self.assertIn(inverse(*b,20),neighbors(n,20))
    def test_local_chain_count(self):
        self.assertEqual((M*M-1)*N*N,997500000000)
if __name__=="__main__":unittest.main()
