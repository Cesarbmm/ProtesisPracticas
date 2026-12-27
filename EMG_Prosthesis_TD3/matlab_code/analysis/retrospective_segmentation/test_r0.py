import unittest

import numpy as np

from chronology import boundary, feasibility, local_spans, shared_windows, suffix_prefix
from run_r0 import inspect_capture, labels_from_history


def packet(i=1, shift=0., status='COMPLETED'):
    n=20
    raw=np.arange(n*8,dtype='double').reshape(n,8)+i*1000
    source=(np.arange(n)+(i-1)*n)*0.005+shift
    arrival=np.repeat(source[4::5]+2,5)
    row=dict(file_id=f'F{i}',subject='S',session='S1',trial_id=i,protocol_index=i,status=status,samples=n,
             host_start=(i-1)*0.1+2,duration=0.1,source_first=source[0],source_last=source[-1],
             source_min=source.min(),source_max=source.max(),arrival_first=arrival[0],arrival_last=arrival[-1])
    return row,raw,local_spans(source,arrival,raw)


class ChronologyTests(unittest.TestCase):
    def test_nominal_offset_preserves_rows_and_sequence(self):
        a,b=packet(1,-150),packet(2,-150)
        original=[x[1].tobytes() for x in (a,b)]
        edges,parts,_=inspect_capture([a,b],set())
        self.assertTrue(edges[0]['compatible'])
        self.assertEqual([x['sequence'] for x in parts],[1,1])
        for part,rec,data in zip(parts,[a,b],original):
            self.assertEqual(rec[1][part['first_row']-1:part['last_row']].tobytes(),data)
            self.assertEqual(rec[0]['feasibility'],1)

    def test_gap_and_inversion_split_local_rows(self):
        x=np.arange(48).reshape(6,8)
        self.assertEqual(local_spans(np.array([0,.005,.020,.025,.030,.035]),
                                     np.array([4,4,5,5,2,2]),x),[(1,2),(3,4),(5,6)])

    def test_overlap_and_origin_regression_cut(self):
        a,b=packet(1),packet(2,-10)
        e,p,_=inspect_capture([a,b],set())
        self.assertIn('SOURCE_OVERLAP_OR_RESET',e[0]['reasons'])
        self.assertNotEqual(p[0]['sequence'],p[1]['sequence'])

    def test_block_and_partial_override_nominal_step(self):
        a,b=packet(1,status='PAUSED_PARTIAL'),packet(2)
        b[0]['protocol_index']=3
        edge=boundary(a[0],b[0],{2},set())
        self.assertEqual(set(edge['reasons'].split('|')),{'PROTOCOL_STEP','PARTIAL_ATTEMPT','BLOCK_BREAK'})

    def test_interior_copy_across_nonadjacent_files(self):
        a,b,c=packet(1),packet(2),packet(3)
        c[1][4:13]=a[1][2:11]
        e,_,matches=inspect_capture([a,b,c],set())
        self.assertEqual(len(matches),1)
        hit=matches[0]
        self.assertEqual((hit['left'],hit['right'],hit['distinct_windows']),('F1','F3',2))
        self.assertFalse(any(row['compatible'] for row in e))

    def test_short_boundary_copy_and_single_match(self):
        for n in (1,3):
            a,b=packet(1),packet(2)
            b[1][:n]=a[1][-n:]
            e,_,_=inspect_capture([a,b],set())
            self.assertEqual(suffix_prefix(a[1],b[1]),n)
            self.assertEqual(e[0]['compatible'],n==1)

    def test_repeated_windows_within_file_are_not_cross_file_copies(self):
        a,b=packet(1),packet(2)
        a[1][8:16]=a[1][:8]
        self.assertEqual(shared_windows([a[1],b[1]]),{})

    def test_invalid_clock_and_flat_signal(self):
        x=packet()[1]
        t=np.full(len(x),np.nan)
        self.assertEqual(feasibility(x,local_spans(t,t,x),False),3)
        self.assertEqual(feasibility(np.zeros_like(x),[(1,len(x))],False),4)
        self.assertEqual(feasibility(x,[(1,len(x))],False),2)

    def test_flags_overlap_without_confusing_administrative_status(self):
        trial=dict(before='2',after='0',samples='10',status='COMPLETED')
        phases=[dict(phase='MOVE',label_samples='8',observed_support_s='1',nominal_s='1'),
                dict(phase='RELEASE',label_samples='0',observed_support_s='0',nominal_s='1')]
        flags=labels_from_history(trial,dict(C='False',min_phase_coverage='0'),phases)
        self.assertTrue(all(flags[k] for k in ('partial_phase_coverage','any_outside','completed_only_missing_release')))
        self.assertFalse(flags['all_before'] or flags['partial_attempt'])

    def test_nonadjacent_clock_overlap(self):
        a,b,c=packet(1),packet(2),packet(3,-.18)
        e,_,m=inspect_capture([a,b,c],set())
        self.assertTrue(any(row['kind']=='NONADJACENT_TIME_OVERLAP' for row in m))
        self.assertFalse(any(row['compatible'] for row in e))
