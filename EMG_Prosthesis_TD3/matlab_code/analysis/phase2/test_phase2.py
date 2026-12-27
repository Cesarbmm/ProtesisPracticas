import unittest
import numpy as np

from characterize import allowed, cut, fixed_bins, ratio, QC, welch
from aggregate import desc, hierarchical


class EligibilityTests(unittest.TestCase):
    def test_move_without_release(self):
        common=dict(technical=True,channels=list(range(1,8)))
        self.assertTrue(allowed(dict(common,coverage=.75),.75,7))
        self.assertFalse(allowed(dict(common,coverage=0),.75,7))
        self.assertFalse(allowed(dict(common,coverage=.75),.75,8))
        self.assertFalse(allowed(dict(common,coverage=.74),.75,7))

    def test_observed_labels_and_nominal_edges(self):
        t=np.arange(200)/200
        ph=np.full(200,2);ph[23]=6
        idx=cut(t,ph,"MOVE",0,.5)
        self.assertEqual(len(idx),99)
        self.assertNotIn(23,idx)
        self.assertFalse(fixed_bins(t,idx,0,100))
        self.assertEqual(set(fixed_bins(t,idx,0,50)),{1})

    def test_equal_window_has_exactly_100(self):
        for seconds in (1,2,3,4):
            t=np.arange(seconds*200)/200+.001
            w=fixed_bins(t,np.arange(len(t)),0,100)[0]
            self.assertEqual(len(w),100)
            self.assertLess(t[w[-1]],.5)
            self.assertTrue(np.all(np.diff(w)==1))

    def test_hierarchy_and_repeated_channel_rows(self):
        r=[dict(subject="a",session="a1",file_id=f"a{i}",rms=0.) for i in range(21)]
        r += [dict(subject="a",session="a2",file_id="b",rms=10.),dict(subject="b",session="b1",file_id="c",rms=15.)]
        self.assertEqual(desc(r)["median"],10.)
        self.assertEqual(desc(r)["trial_weighted"],0.)
        self.assertEqual(len(hierarchical(r+r,"rms")[0]),23)

    def test_welch_does_not_create_targeted_notches(self):
        gen=np.random.default_rng(7250)
        x=gen.normal(size=(120000,1))
        t=np.arange(len(x))/200
        for n in (128,200):
            p=welch(x,t,{**QC,"welch_segment_samples":n,"welch_hop_samples":n//2})[0]
            for c in (50,60):
                self.assertLess(abs(float(ratio(np.arange(len(p))*200/n,p,c))),1.5)
