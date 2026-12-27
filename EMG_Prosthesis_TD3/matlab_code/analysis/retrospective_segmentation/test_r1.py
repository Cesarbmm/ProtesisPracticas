import unittest
import numpy as np
from pilot_detection import detect,groups,hysteresis,intervals,row_sources
from run_r1 import layout_for


def sample(episodes=(),amplitude=.12):
    rng=np.random.default_rng(23)
    raw=rng.normal(0,.008,(800,8))
    for start,end in episodes:
        raw[start:end]+=rng.normal(0,amplitude,(end-start,8))
    return raw


class DetectorTests(unittest.TestCase):
    def test_one_multiple_and_boundaries(self):
        for eps in [[(200,330)],[(140,240),(500,630)]]:
            a,b,_=detect(sample(eps))
            for method in 'AB':
                found=[(i,j) for m,i,j in intervals(a,b) if m==method]
                self.assertEqual(len(found),len(eps))
                for (i,j),(k,l) in zip(found,eps):
                    self.assertLessEqual(max(abs(i-k),abs(j-l)),24)

    def test_low_and_small_noise(self):
        a,b,_=detect(sample([(320,520)],.035))
        self.assertTrue(all(any(m==method and i<=420<=j for m,i,j in intervals(a,b)) for method in 'AB'))
        a,b,_=detect(sample())
        self.assertEqual(intervals(a,b),[])

    def test_flat_and_clipped_channels(self):
        x=sample([(200,400)])
        x[:,0]=0
        x[:40,1]=127/128
        a,b,mask=detect(x)
        self.assertEqual(mask.tolist(),[False,False]+[True]*6)
        self.assertTrue(intervals(a,b))
        self.assertEqual(intervals(*detect(np.zeros((800,8)))[:2]),[])

    def test_impulse(self):
        x=sample()
        x[350]=.98
        self.assertEqual(intervals(*detect(x)[:2]),[])

    def test_interruption_exact_limit(self):
        for gap,num in [(10,1),(11,2)]:
            s=np.r_[np.ones(45)*6,np.zeros(gap),np.ones(45)*6]
            self.assertEqual(len(hysteresis(s,4,2)),num)

    def test_compatible_boundary_and_exact_source_rows(self):
        x=sample([(170,250)])
        copy=x.copy()
        groups_out=groups(intervals(*detect(x)[:2]))
        self.assertTrue(any(g['start']<200<g['end'] for g in groups_out))
        g=groups_out[0]
        layout=[('left',-199,0,1),('anchor',1,600,1)]
        seg=row_sources(layout,g['start']-199,g['end']-199)
        raw={'left':x[:200],'anchor':x[200:]}
        joined=np.vstack([raw[r['file_id']][r['first_row']-1:r['last_row']] for r in seg])
        self.assertEqual(joined.tobytes(),copy[g['start']:g['end']+1].tobytes())
        self.assertEqual(x.tobytes(),copy.tobytes())

    def test_gap_not_available_to_detector(self):
        edge=dict(left='X',right='Y',compatible='False')
        rec={'Y':dict(samples=100)}
        layout=layout_for('Y',rec,{'Y':dict(sequence=2)}, {('Y','left'):edge})
        self.assertEqual(layout,[('Y',1,100,1)])
        with self.assertRaises(ValueError):
            row_sources(layout,0,30)

    def test_sensitivity_and_strict_agreement(self):
        a=np.r_[np.zeros(100),np.ones(80)*4.5,np.zeros(100)]
        self.assertEqual(len(groups(intervals(a,a,1.2))),0)
        self.assertTrue(groups(intervals(a,a,1))[0]['agreement'])
        self.assertFalse(groups([('A',0,100),('B',55,110)])[0]['agreement'])

    def test_review_index_correction(self):
        layout=[('f',1,50,1),('g',51,75,11)]
        adjusted=row_sources(layout,47,53)
        self.assertEqual([(r['first_row'],r['last_row']) for r in adjusted],[(47,50),(11,13)])
        with self.assertRaises(ValueError):
            row_sources(layout,21,20)
