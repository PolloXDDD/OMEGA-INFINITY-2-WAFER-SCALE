import random,unittest
from diamond_slab import *
from omega_architecture import summary

class SlabTests(unittest.TestCase):
    def test_local_chain(self):
        for m in SIZES:
            a,b,c=dimensions(m)
            sites={local(x,s,m) for x in range(a) for s in (0,1)}
            self.assertEqual(len(sites),m*m)
            for x in range(a):
                u,v=local(x,0,m)
                for k in (x,x-1):
                    if k>=0:
                        p,q=local(k,1,m)
                        self.assertEqual(abs(u-p)+abs(v-q),1)
    def test_inverse_and_edges(self):
        r=random.Random(2026)
        for m in SIZES:
            a,b,c=dimensions(m)
            for _ in range(10000):
                n=(r.randrange(a),r.randrange(b),r.randrange(c),r.randrange(2))
                p=project(n,m)
                self.assertEqual(inverse(*p,m),n)
                self.assertTrue(all(0<=v<SIDE for v in p))
                for e in neighbors(n,m):
                    self.assertIn(n,neighbors(e,m))
                    self.assertLessEqual(sum(abs(u-v) for u,v in zip(p,project(e,m))),m+1)
    def test_counts_and_cuts(self):
        cap={"HORIZONTAL":29826348,"VERTICAL":27297374}
        for m in SIZES:
            result=measure(m,cap)
            self.assertEqual(result["vertices"],10**12)
            self.assertEqual(result["edges"],summary(dimensions(m))["edges"])
        x=measure(20,cap)
        self.assertEqual(x["edges"],1997480000000)
        self.assertEqual(x["peak_cut_edges"],[11999980,10050000])
        self.assertEqual(x["histogram"],{1:997500000000,19:249995000000,21:749985000000})
        self.assertLess(max(x["idealized_cut_utilization"]),.5)
if __name__=="__main__":unittest.main()
