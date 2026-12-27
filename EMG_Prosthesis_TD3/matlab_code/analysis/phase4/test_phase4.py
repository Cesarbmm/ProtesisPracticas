import unittest
import numpy as np
from cohort import stats,pipeline
from stability import similarity,distances
from transfer import calibration,validate

class LongitudinalTests(unittest.TestCase):
    def setUp(self):
        self.p={"subject":"S","earlier":"A","later":"B"}
        self.meta={str(i):dict(subject="S",session="A" if i<2 else "B",block=1 if i<6 else 2,
                  trial=i,condition="OPEN" if i%2 else "CLOSE") for i in range(8)}

    def test_budget_is_earliest_and_nested(self):
        ids=["5","4","3","2"]
        one=calibration(self.meta,ids,1);two=calibration(self.meta,ids,2)
        self.assertEqual(set(one),{"2","3"})
        self.assertLess(set(one),set(two))
        self.assertFalse(calibration(self.meta,ids,3))

    def test_no_test_capture_in_transfer(self):
        validate(["0","1"],["6","7"],[],self.meta,self.p,"B_transfer")
        with self.assertRaises(AssertionError):validate(["1","2"],["6"],[],self.meta,self.p,"B_transfer")

    def test_no_calibration_leak(self):
        validate(["0","2"],["6"],["2"],self.meta,self.p,"C_1")
        with self.assertRaises(AssertionError):validate(["0","2"],["2"],["2"],self.meta,self.p,"C_1")
        with self.assertRaises(AssertionError):validate(["0","6"],["7"],["6"],self.meta,self.p,"C_1")

    def test_same_person_and_block(self):
        self.meta["6"]["subject"]="OTHER"
        with self.assertRaises(AssertionError):validate(["2"],["6"],[],self.meta,self.p,"A_within")

    def test_shape_vs_scale_and_flat(self):
        x=np.array([1.,2.,3.])
        r,c,d=similarity(x,x*2)
        self.assertAlmostEqual(r,1);self.assertAlmostEqual(c,1);self.assertGreater(d,0)
        r,c,d=similarity(x,x*0)
        self.assertIsNone(r);self.assertIsNone(c)

    def test_distances_are_matched_vectors(self):
        a=np.array([[1.,2.],[3.,4.]])
        self.assertEqual(distances(a),[2.])
        self.assertEqual(distances(a,a),[0.,2.,2.,0.])

    def test_person_weight_and_seed(self):
        s=stats([.2,.8,.5])
        self.assertAlmostEqual(s["mean"],.5);self.assertAlmostEqual(s["omit_min"],.35)
        self.assertEqual(s,stats([.2,.8,.5]))

    def test_scaler_sees_only_prior(self):
        m=pipeline("logistic").fit([[1],[3],[5],[7]],["A","A","B","B"])
        m.predict([[1000]])
        self.assertEqual(m.steps[0][1].mean_[0],4)

if __name__=="__main__":unittest.main()
