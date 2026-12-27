import unittest
from collections import defaultdict
import numpy as np
from features3 import CHANNELS,STATS,dataset,feature_vector,mask
from modeling import clustered,confusion,metrics,pipeline,scramble,split,strata,validate_fold


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.caps={"SyntheticTriple":["A","B","C"],"S2":["D","E"],"S3":["F"]}
        self.rr=[dict(subject=s,session=c,block=b,file_id=f"{c}/{b}/{i}")
                 for s,caps in self.caps.items() for c in caps for b in (1,2) for i in (0,1)]

    def test_loso_groups_and_unique_test(self):
        ids=[]
        for _,a,b in split(self.rr,"LOSO",self.caps):
            validate_fold(self.rr,a,b,"LOSO")
            ids.extend(b)
        self.assertEqual(sorted(ids),list(range(len(self.rr))))

    def test_duplicate_trial_rejected(self):
        rr=[dict(subject="A",file_id="same"),dict(subject="B",file_id="same")]
        with self.assertRaises(AssertionError):validate_fold(rr,[0],[1],"LOSO")

    def test_block_and_capture(self):
        for _,a,b in split(self.rr,"BLOCK",self.caps):validate_fold(self.rr,a,b,"BLOCK")
        for scheme,expected in (("TRANSFER",["D__E"]),("TRIPLE",["A__B","A__C","B__C"])):
            folds=list(split(self.rr,scheme,self.caps))
            self.assertEqual([f for f,a,b in folds],expected)
            for _,a,b in folds:validate_fold(self.rr,a,b,scheme)

    def test_standardization_training_only(self):
        p=pipeline("logistic").fit([[0],[2],[4],[6]],["a","a","b","b"])
        p.predict([[1000]])
        self.assertEqual(p.steps[0][1].mean_[0],3)

    def test_permutation_preserves_local_counts(self):
        y=np.array(["A","B"]*(len(self.rr)//2))
        groups=strata(self.rr)
        def draw():return scramble(y,groups,np.random.default_rng(42))
        self.assertTrue(np.array_equal(draw(),draw()))
        self.assertFalse(np.array_equal(draw(),y))
        for g in groups:self.assertEqual(sorted(draw()[g]),sorted(y[g]))

    def test_raw_and_mask(self):
        x=np.array([[0.,1.],[2.,1.],[4.,1.]])
        np.testing.assert_allclose(feature_vector(x),[[np.sqrt(20/3),2,np.sqrt(8/3),4],[1,1,0,0]])
        np.testing.assert_array_equal(mask("1-2|5-6"),[0,1,4,5])

    def test_emg_whitelist_and_channel_mask(self):
        w=dict(file_id="x",window="move0",allowed=list(CHANNELS),strict_channels=[])
        for c in CHANNELS:
            for k in STATS:w[f"ch{c}_{k}"]=float(c)
        r=dict(file_id="x",direction="opening",target_aperture=0,block=1,position_third=2)
        X,y,_,names=dataset([r],[w],"reference","direction")
        r.update(target_aperture=1,block=3,direction="closing")
        Z,new_y,*_=dataset([r],[w],"reference","direction")
        np.testing.assert_array_equal(X,Z)
        self.assertNotEqual(y[0],new_y[0])
        self.assertEqual(len(names),32)
        self.assertEqual(len(dataset([r],[w],"strict_C","direction")[0]),0)
        w["allowed"].remove(2)
        self.assertEqual(len(dataset([r],[w],"reference","direction")[0]),0)

    def test_balanced_and_ordinal(self):
        cm=confusion(["025","025","100"],["025","050","050"],["025","050","075","100"])
        out=metrics(cm,True)
        self.assertEqual(out["ba"],.25)
        self.assertEqual(out["ordinal_mae"],1.)
        self.assertEqual(out["supported_classes"],2)
        self.assertEqual(clustered([.25,.75])[0],.5)
        self.assertEqual(clustered([1.]),(1.,None,None))

if __name__=="__main__":unittest.main()
