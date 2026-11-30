import random,unittest
from diamond_projection import project,inverse,folded_histogram,old_histogram,cut_profile
from omega_architecture import TARGET,summary

class ProjectionTests(unittest.TestCase):
    def test_bijection(self):
        r=random.Random(2026)
        for _ in range(100000):
            n=tuple(r.randrange(v) for v in (*TARGET,2))
            c,d=project(n)
            self.assertTrue(0<=c<1000000 and 0<=d<1000000)
            self.assertEqual(n,inverse(c,d))
        for x in (0,49,50,4999):
            for y in (0,9999):
                for z in (0,9999):
                    for s in (0,1):
                        n=(x,y,z,s)
                        self.assertEqual(n,inverse(*project(n)))
    def test_counts_and_lengths(self):
        h=folded_histogram(0,[1,2],50,100,True)
        self.assertEqual(dict(h),{1:745000000000,2:9900000000,3:245000000000,
                                  99:499950000000,101:499950000000})
        self.assertEqual(sum(h.values()),summary(TARGET)["edges"])
        self.assertEqual(sum(old_histogram().values()),sum(h.values()))
    def test_cuts(self):
        self.assertEqual(max(max(cut_profile(0,m)) for m in (0,1,9999)),51999900)
        self.assertEqual(max(max(cut_profile(1,m)) for m in (0,1,9999)),50010000)
    def test_all_fold_candidates(self):
        for f in range(3):
            axes=[i for i in range(3) if i!=f]
            for u,v in (axes,axes[::-1]):
                for snake in (False,True):
                    h=folded_histogram(f,[u,v],1000000//(2*TARGET[u]),1000000//TARGET[v],snake)
                    self.assertEqual(sum(h.values()),summary(TARGET)["edges"])

if __name__=="__main__":unittest.main()
