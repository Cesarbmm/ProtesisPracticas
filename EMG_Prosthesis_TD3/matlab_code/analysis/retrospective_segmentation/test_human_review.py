"""R1-H regression tests; every annotation lives in a temporary synthetic workspace."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from human_review import EMPTY,REPORT,latest,read_json,report,rows,save,save_json,sha,table
from human_comparison import compare


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        (self.root/'blind').mkdir()
        (self.root/'versions').mkdir()
        path=self.root/'blind/T09.bin'
        self.x=np.tile(np.arange(65,dtype='<f8')[:,None],(1,11))/128
        self.x.tofile(path)
        self.case=dict(code='T09',first=-4,last=60,anchor_rows=50,layout=[['F1',-4,0,1],['F2',1,50,1],['F3',51,60,1]],sha256=sha(path))
        self.all=[dict(case='T09',candidate_id='A1',method='A',start=10,end=40,anchor_overlap='True'),
                  dict(case='T09',candidate_id='B1',method='B',start=12,end=39,anchor_overlap='True')]
        p=self.root/'blind/candidates.csv'
        table(p,self.all)
        save_json(self.root/'bundle.json',dict(cases=[self.case],candidates_sha256=sha(p)))

    def write(self,op,**kwargs):
        q=dict(op=op,case_code='T09',reviewer='R_test',reason='Solo prueba sintética',
               version=latest(self.root)['version'],first=10,last=40,ids=[],flags=[],shown=False)
        return save(self.root,{**q,**kwargs})

    def test_pending_and_confirmation(self):
        self.assertIn('HUMAN_REVIEW_PENDING',report(EMPTY,[]))
        s=self.write('ADD',flags=['TONIC'])
        h=s['annotations'][0]['interval_id']
        with self.assertRaises(ValueError):
            self.write('CONFIRM',ids=[h])
        self.assertEqual(latest(self.root)['version'],1)
        self.write('CONFIRM',ids=[h],explicit=True)
        self.assertEqual(latest(self.root)['annotations'][0]['status'],'HUMAN_CONFIRMED')
        s=self.write('ADJUST',ids=[h],first=9,last=41)
        self.assertEqual(s['annotations'][0]['status'],'HUMAN_REVIEWED')
        self.assertIn('HUMAN_CONFIRMED',(self.root/'versions/v000002/human_review_form.csv').read_text())

    def test_split_merge_provenance_reject(self):
        h=self.write('ADD',first=-1,last=52)['annotations'][0]
        self.assertEqual(len(h['sources']),3)
        children=self.write('SPLIT',ids=[h['interval_id']],cut=20)['annotations']
        self.assertEqual([(r['first_row'],r['last_row']) for r in children],[(-1,20),(21,52)])
        ids=[r['interval_id'] for r in children]
        merged=self.write('MERGE',ids=ids)['annotations'][0]
        self.assertEqual(merged['previous_annotation'],'|'.join(ids))
        self.write('REJECT',ids=[merged['interval_id']],first=-1,last=52,flags=['POSSIBLE_ARTIFACT'])
        self.write('CLOSE',explicit=True)
        c=rows(self.root/'versions/v000005/comparison.csv')
        self.assertEqual([r['outcome'] for r in c],['REJECT','REJECT'])

    def test_empty_close_and_reopen(self):
        self.write('CLOSE',explicit=True)
        self.assertEqual(latest(self.root)['annotations'][0]['decision'],'NO_CANDIDATE')
        self.assertEqual(len(rows(self.root/'versions/v000001/comparison.csv')),2)
        state=self.write('UNCERTAIN')
        self.assertFalse(state['closed'])
        self.assertEqual(len(state['annotations']),1)
        self.assertEqual(rows(self.root/'versions/v000002/comparison.csv'),[])

    def test_boundaries_and_stale_writes(self):
        for lo,hi in [(-5,5),(40,62),(-4,0),(52,60),(41,40)]:
            with self.assertRaises(ValueError):
                self.write('ADD',first=lo,last=hi)
        self.write('ADD')
        with self.assertRaises(ValueError):
            self.write('ADD',version=0)
        with self.assertRaises(ValueError):
            self.write('ADD',reviewer='Otro')
        self.assertEqual(latest(self.root)['version'],1)

    def test_pairing_and_deltas(self):
        s=self.write('ADD',first=11,last=40)
        h=s['annotations'][0]['interval_id']
        s=self.write('CONFIRM',ids=[h],explicit=True)
        pairs=compare(s['annotations'],['T09'],self.all)
        self.assertTrue(all(r['outcome']=='AGREE' and not r['adjudicate'] for r in pairs))
        self.assertEqual((pairs[0]['onset_ms'],pairs[0]['offset_ms']),(5,0))
        s=self.write('SPLIT',ids=[h],cut=25)
        pairs=compare(s['annotations'],['T09'],self.all)
        self.assertTrue(all(r['outcome']=='SPLIT_OR_MERGE' for r in pairs))

    def test_drafts_do_not_score_and_confirmed_intervals_do_not_overlap(self):
        h=self.write('ADD')['annotations'][0]
        pairs=compare([h],['T09'],self.all)
        self.assertTrue(all(p['outcome']=='UNCONFIRMED' and 'onset_rows' not in p for p in pairs))
        with self.assertRaises(ValueError):
            self.write('CLOSE',explicit=True)
        self.write('CONFIRM',ids=[h['interval_id']],explicit=True)
        second=self.write('ADD',first=40,last=45)['annotations'][-1]
        with self.assertRaises(ValueError):
            self.write('CONFIRM',ids=[second['interval_id']],explicit=True)

    def test_censored_and_ambiguous(self):
        h=self.write('ADD',flags=['CENSORED_LEFT'])['annotations'][0]
        self.write('CONFIRM',ids=[h['interval_id']],explicit=True)
        self.write('UNCERTAIN',first=15,last=20)
        self.write('REJECT',first=42,last=48)
        s=self.write('CLOSE',explicit=True)
        pairs=compare(s['annotations'],s['closed'],self.all)
        self.assertEqual({p['outcome'] for p in pairs},{'FLAGGED','UNCERTAIN','REJECT'})
        self.assertTrue(all(p['adjudicate'] and 'onset_rows' not in p for p in pairs))
        self.assertEqual([p['offset_rows'] for p in pairs if p['outcome']=='FLAGGED'],[0,1])

    def test_integrity_and_resume(self):
        self.write('ADD')
        saved=self.root/'versions/v000001/state.json'
        saved.write_bytes(saved.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'alterada'):
            latest(self.root)

    def test_context_and_closed_empty(self):
        candidate={**self.all[0],'anchor_overlap':'False','start':-4,'end':0}
        pairs=compare([],['T09'],[candidate])
        self.assertEqual([p['outcome'] for p in pairs],['BOTH_EMPTY','BOTH_EMPTY'])
        self.assertEqual(compare([],[],self.all),[])

    def test_censored_split_merge(self):
        h=self.write('ADD',flags=['CENSORED_RIGHT','CENSORED_LEFT'])['annotations'][0]
        parts=self.write('SPLIT',ids=[h['interval_id']],cut=20,flags=h['flags'].split('|'))['annotations']
        self.assertEqual([p['flags'] for p in parts],['CENSORED_LEFT','CENSORED_RIGHT'])
        joined=self.write('MERGE',ids=[p['interval_id'] for p in parts])['annotations'][0]
        self.assertEqual(joined['flags'],'CENSORED_LEFT|CENSORED_RIGHT')

    def test_all_anchors_with_unresolved_disagreement(self):
        codes=[f'T{i:02d}' for i in range(1,28)]
        state=dict(EMPTY,closed=codes,version=27)
        pairs=compare([],codes,self.all)
        self.assertIn('ADJUDICATION_REQUIRED',report(state,pairs))
        self.assertNotIn('HUMAN_REVIEW_COMPLETE',report(state,pairs))

    def test_adjudication_requires_closure_and_does_not_confirm(self):
        self.write('UNCERTAIN')
        with self.assertRaises(ValueError):
            self.write('ADJUDICATE',explicit=True)
        self.write('CLOSE',explicit=True)
        state=self.write('ADJUDICATE',explicit=True)
        self.assertEqual(state['adjudicated']['T09']['version'],3)
        self.assertEqual(state['annotations'][0]['status'],'HUMAN_REVIEWED')
        self.assertEqual(state['annotations'][0]['decision'],'UNCERTAIN')
        changed=self.write('REJECT',ids=[state['annotations'][0]['interval_id']])
        self.assertEqual(changed['adjudicated'],{})
        self.assertEqual(changed['closed'],[])

    def test_gui_interactions(self):
        from r1_human_viewer import Viewer
        top=tk.Tk()
        self.addCleanup(top.destroy)
        v=Viewer(top,self.root)
        top.withdraw()
        top.update()
        self.assertFalse(v.shown.get())
        self.assertEqual(v.entries,[])
        self.assertTrue(np.array_equal(v.data,self.x))
        v.click(SimpleNamespace(inaxes=v.axes[2],xdata=8.1,button=1))
        v.click(SimpleNamespace(inaxes=v.axes[2],xdata=33.7,button=1))
        self.assertEqual((v.first.get(),v.last.get()),('8','34'))
        v.zoom()
        self.assertEqual(v.limits,(7.5,34.5))
        v.shown.set(True)
        v.toggle()
        self.assertEqual(len(v.entries),2)
        v.shown.set(False)
        v.toggle()
        v.reviewer.set('R_test')
        v.reason.set('Prueba de la interfaz')
        v.perform('ADD')
        self.assertTrue(v.state['annotations'][0]['exposed'])
        v.list.selection_set(0)
        v.select()
        v.reason.set('Aceptación de prueba')
        v.last.set('33')
        with patch('tkinter.messagebox.showerror') as error:
            v.perform('CONFIRM')
            error.assert_called_once()
        v.last.set('34')
        with patch('tkinter.messagebox.askyesno',return_value=False):
            v.perform('CONFIRM')
        self.assertEqual(v.state['version'],1)
        with patch('tkinter.messagebox.askyesno',return_value=True):
            v.perform('CONFIRM')
        self.assertEqual(v.state['annotations'][0]['status'],'HUMAN_CONFIRMED')
        v.reload()
        self.assertEqual(v.state['version'],2)
        self.assertFalse(v.shown.get())
        self.assertTrue((self.root/REPORT).exists())


if __name__=='__main__':
    unittest.main()
