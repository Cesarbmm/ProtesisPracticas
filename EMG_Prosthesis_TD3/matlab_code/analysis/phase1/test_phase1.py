import unittest
import numpy as np

from sources import HERE, read_json
from temporal import timing
from quality import channel_metrics, channel_mask, repeat_rate, select_c, welch, windows

CFG=read_json(HERE/"policy.json")


class TemporalTest(unittest.TestCase):
    def diagnostic(self, delta=0, short=False):
        t=np.arange(800 if not short else 600)/200+delta
        labels=np.searchsorted([1,2,3],t,side="right")+1
        labels[(t<0)|(t>4)]=6
        data=np.column_stack([t,t+20,20+np.arange(len(t))/200,labels])
        events=np.array([[i,20+i,min(i+1,4)] for i in range(5)])
        return timing(dict(start=20,duration=4,nominal=[1,1,1,1,4]),data,events,dict(condition="MOVEMENT",status="COMPLETED"),CFG)

    def test_full_phase_coverage(self):
        d,p,inside,nom=self.diagnostic()
        self.assertTrue(inside.all() and nom.all())
        self.assertTrue(all(abs(q["coverage"]-1)<1e-9 for q in p))
        self.assertEqual(d["missing_event_phases"],"")
        self.assertLess(d["source_anchor_error_s"],1e-12)

    def test_all_before_and_after(self):
        for offset,field in [(-5,"before"),(5,"after")]:
            d,_,_,_=self.diagnostic(offset)
            self.assertEqual(d[field],800)
            self.assertEqual(d["min_phase_coverage"],0)

    def test_partial_missing_phase(self):
        d,_,_,_=self.diagnostic(-1,True)
        self.assertEqual(d["before"],200)
        self.assertEqual(d["inside"],400)
        self.assertEqual(d["missing_phases"],"HOLD|RELEASE")
        self.assertEqual(d["missing_event_phases"],"")


class SignalTest(unittest.TestCase):
    def test_flat_clipping_and_channels(self):
        x=np.tile(np.sin(np.arange(300)[:,None])*.1,(1,8))
        x[:,0]=0
        x[:10,1]=127/128
        q=channel_metrics(x,CFG)
        self.assertTrue(q[0]["flat"])
        self.assertAlmostEqual(q[1]["clip_fraction"],10/300)
        self.assertEqual(channel_mask(q,CFG),list(range(3,9)))

    def test_irregular_and_incomplete_windows(self):
        t=np.arange(249)/200
        x=np.ones((len(t),8))
        w=windows(x,t,CFG)
        self.assertEqual(sum(r["full"] for r in w),8)
        self.assertEqual(w[-1]["last_sample"],249)
        t[100:]+=.01
        self.assertIsNone(welch(x,t,CFG))
        self.assertIsNone(welch(x[:180],t[:180],CFG))

    def test_welch_known_tone_and_scale(self):
        t=np.arange(1024)/200
        x=np.sin(2*np.pi*25*t)
        power=welch(x[:,None],t,CFG)[0]
        self.assertEqual(np.argmax(power)*200/128,25)
        self.assertAlmostEqual(sum(power)*200/128,.5,places=10)

    def test_policy_and_skipped_adjacency(self):
        x=np.array([[1],[1],[2]])
        self.assertEqual(repeat_rate(x,np.array([1,3,4])),0)
        d=dict(status="COMPLETED",min_phase_coverage=.75,irregular_steps=0)
        self.assertEqual(select_c(d,range(7),.05,100,CFG,.75,7),[])
        self.assertIn("phase_support",select_c(d,range(7),.05,100,CFG,.9,7))
