import tempfile
import unittest
from pathlib import Path
import numpy as np
from audit import same_ids,interval
from ledger import Ledger
from editorial import render
from sources import sha,digest_dict
from printed import printed_equal

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.ledger=Ledger()
        self.ledger.add("r",.547,3,"metrics.csv","direction LOSO","12 participantes, 1104 trials","BA","media de persona",.491,.612,"IC 95 %")
    def test_scoped_figure_and_precision(self):
        trace=[]
        self.assertEqual(render("BA {{r|ci}}",self.ledger,trace,"draft"),"BA 54,7 [49,1 a 61,2] %")
        self.assertIn("12 participantes",trace[0]["denominador"])
    def test_missing_source(self):
        with self.assertRaises(KeyError):render("{{unknown|n}}",self.ledger)
    def test_different_denominator_cannot_overwrite(self):
        with self.assertRaises(ValueError):self.ledger.add("r",.7,4,"x","x","9 pares","BA","media")
    def test_interval_required(self):
        self.ledger.add("count",5,0,"x","x","carpetas","intentos","conteo")
        with self.assertRaises(ValueError):render("{{count|ci}}",self.ledger)
    def test_id_equality_rejects_duplicate_trials(self):
        self.assertTrue(same_ids(["1","2"],["2","1"]))
        self.assertFalse(same_ids(["1","2"],["1","1","2"]))
        self.assertFalse(same_ids(["1"],["2"]))
    def test_bootstrap_repeats_by_person(self):
        plan={"seed":2,"bootstrap":1000}
        np.testing.assert_array_equal(interval([.2,.8],plan),[.2,.8])
    def test_report_rounding_does_not_hide_different_denominator(self):
        self.assertTrue(printed_equal("69,9",69.907))
        self.assertFalse(printed_equal("69,9",67.7))
    def test_hash_detects_changed_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"fixture";f.write_bytes(b"A");a=sha(f);f.write_bytes(b"B")
            self.assertNotEqual(a,sha(f))
        self.assertEqual(digest_dict({"b":2,"a":1}),digest_dict({"a":1,"b":2}))

if __name__=="__main__":unittest.main()
