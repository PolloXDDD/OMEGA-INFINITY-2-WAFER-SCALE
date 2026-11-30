import unittest
from physical_reference import build, LAYERS

class PhysicalReferenceTests(unittest.TestCase):
    def test_geometry(self):
        p=build(); g=p['graph']
        self.assertEqual(len(p['instances']),15)
        self.assertEqual(len(p['edge_routes']),g['edges'])
        self.assertEqual(len({r['track_y'] for r in p['edge_routes']}),g['edges'])
        self.assertFalse(p['direct_grid_gnd'])
        self.assertEqual({x['layer'] for x in p['boxes']},set(LAYERS))
        for b in p['boxes']:
            x,y,u,v=b['box']; self.assertLess(x,u);self.assertLess(y,v)
    def test_no_distinct_net_rectangle_overlap(self):
        boxes=build()['boxes']
        for i,a in enumerate(boxes):
            x,y,u,v=a['box']
            for b in boxes[i+1:]:
                if a['layer']!=b['layer'] or a['net']==b['net']:continue
                xx,yy,uu,vv=b['box']
                self.assertFalse(max(x,xx)<=min(u,uu) and max(y,yy)<=min(v,vv),(a,b))
    def test_m2_spacing(self):
        boxes=[b for b in build()['boxes'] if b['layer']=='M2']
        for i,a in enumerate(boxes):
            x,y,u,v=a['box']
            for b in boxes[i+1:]:
                if a['net']==b['net']: continue
                xx,yy,uu,vv=b['box']
                dx=max(x-uu,xx-u,0); dy=max(y-vv,yy-v,0)
                self.assertGreaterEqual(dx*dx+dy*dy,210**2,(a,b))
if __name__=='__main__':unittest.main()
