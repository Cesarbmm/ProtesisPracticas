import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from run_phase0_audit import ACQ, audit
from scope import CAMPAIGN, read_json, rows, save_json, select, sha, table
from validation import Checks, coverage, manifest_index, protocol_complete, reference


class Fixture:
    def __init__(self, root):
        self.root=root
        root.mkdir()
        self.people=[]
        self.reservations=[]
        self.approved=[]

    def person(self,pid,alias,sids,approve=True):
        folder=self.root/pid
        folder.mkdir()
        info=dict(participant_id=pid,optional_alias=alias)
        self.people.append(info)
        save_json(folder/"participant.json",info)
        if approve:
            self.approved.append(dict(subject=f"SUBJ_{len(self.approved)+1:03d}",participant_id=pid,alias=alias))
        for sid in sids:
            d=folder/sid
            d.mkdir()
            uuid=f"00000007-0000-0000-{len(self.reservations):04d}-000000000000"
            res=dict(participant_id=pid,session_id=sid,session_uuid=uuid,campaign_id=CAMPAIGN)
            self.reservations.append(res)
            m=dict(**res,participant_confirmed=True,source_info=dict(source="MYOMEX",scientific_data=True),arm="right",placement_id="P1",
                   protocol_version="OPEN_CLOSE_OFFICIAL_V1",arm_posture_id="P0_SEATED_ARMREST",random_seed=7,
                   acquisition_code_hashes=[dict(file="makeMyoTrial.m",sha256=sha(ACQ/"makeMyoTrial.m"))])
            save_json(d/"metadata.json",m)
        table(self.root/"participants_registry.csv",self.people)
        table(self.root/"session_reservations.csv",self.reservations)
        return folder


class TestLogic(unittest.TestCase):
    def test_nominal_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx=Fixture(Path(tmp)/"src")
            fx.person("P001","Fictiva Primera",["S1","S2"])
            fx.person("P002","Fictiva Segunda",["S1"])
            fx.person("P003","",["S1"],False)
            fx.person("P004","Fictiva Pendiente",["S1"],False)
            fx.person("mock_test","Fictiva Ensayo",["S1"])
            f=fx.person("P006","Fictiva Tercera",["S1","S2","S3","stress"])
            chosen,dec,_=select(fx.root,fx.approved)
            self.assertEqual(sorted(Counter(x[0] for x in chosen).values()),[1,2,3])
            self.assertEqual(Counter(d["decision"] for d in dec),Counter(ELIGIBLE=6,EXCLUDED_NO_NOMINAL_ASSOCIATION=1,PENDING_IDENTITY_REVIEW=1,EXCLUDED_TEST_OR_AUXILIARY=2))
            m=read_json(f/"S1/metadata.json");m["source_info"]["source"]="MOCK";save_json(f/"S1/metadata.json",m)
            self.assertEqual(len(select(fx.root,fx.approved)[0]),5)

    def test_missing_manifest_and_digest(self):
        check=Checks("A","B")
        manifest_index([dict(file="trials/trial_0001.mat")],{},check,"F1")
        self.assertEqual(check.rows[0]["status"],"FAIL")
        self.assertEqual(reference(check,"hash","a","b","F1"),"FAIL")
        self.assertEqual(reference(check,"hash","","b","F1"),"NOT_AVAILABLE")
        self.assertEqual(check.rows[-1]["status"],"NOT_EVALUATED")

    def test_manual_finish_partial_and_repeated(self):
        self.assertFalse(protocol_complete({"status":"FINISHED","protocol_complete":False},1,1))
        p=[dict(protocol_index="1",condition="REST",direction="rest",block_id="1")]
        t=dict(protocol_index=1,status="COMPLETED",structural="PASS")
        check=Checks("A","B")
        c=coverage(p,[t,dict(t,status="REPEATED_PARTIAL")],check)[0]
        self.assertEqual((c["attempts"],c["completed_indices"],c["valid_indices"]),(2,1,1))
        self.assertEqual(coverage(p,[t,t],check)[0]["valid_indices"],0)

    def test_outside_samples_preserve_structural_denominator(self):
        plan=[dict(protocol_index="1",condition="REST",direction="rest",block_id="1")]
        trial=dict(protocol_index=1,status="COMPLETED",structural="PASS",sample_count=50,n_REST=0,n_OUTSIDE_STIMULUS_CLOCK=50)
        result=coverage(plan,[trial],Checks("A","B"))[0]
        self.assertEqual((result["valid_indices"],result["all_phases_observed_indices"],result["entirely_outside_indices"]),(1,0,1))


class TestLocalEndToEnd(unittest.TestCase):
    @unittest.skipUnless(shutil.which("matlab"),"MATLAB indisponible")
    def test_mat_reader_and_two_immutable_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fx=Fixture(root/"src")
            s=fx.person("P001","Zzpersona Zzapellido",["S001"])/"S001"
            (s/"fixture_only.flag").touch()
            save_json(s/"session_status.json",{"status":"FINISHED","protocol_complete":False,"protocol_index":1})
            approved=root/"approved.csv"
            table(approved,fx.approved)
            cmd="addpath(getenv('PHASE0_ACQ')); make_fixture"
            proc=subprocess.run(["matlab","-batch",cmd],cwd=HERE/"tests",env=dict(os.environ,PHASE0_ACQ=str(ACQ),PHASE0_FIXTURE=str(s)),capture_output=True)
            self.assertEqual(proc.returncode,0,proc.stdout.decode(errors="replace"))
            before={p:sha(p) for p in fx.root.rglob("*") if p.is_file()}
            outputs=[]
            for _ in range(2):
                run,verdict=audit(fx.root,root/"outputs",approved)
                outputs.append(run)
                self.assertEqual(verdict,"PHASE0_COMPLETE")  # auditoría cerrada con incidencias conocidas
                checks=rows(run/"04_integrity_checks.csv")
                self.assertTrue(any(x["rule"]=="mat_readable" and x["status"]=="FAIL" for x in checks))
                self.assertTrue(any(x["rule"]=="canonical_trial" and x["evidence"]=="MyoTrial:Fields" for x in checks))
                self.assertTrue(any(x["rule"]=="manifest_mat_sha" and x["status"]=="FAIL" for x in checks))
                self.assertTrue(any(x["rule"]=="manifest_file_exists" and x["status"]=="FAIL" for x in checks))
                self.assertEqual(read_json(run/"08_summary.json")["technical_complete"],0)
                self.assertEqual(len(rows(run/"03_trials.csv")),4)
                good=next(t for t in rows(run/"03_trials.csv") if t.get("trial_id")=="2")
                self.assertEqual(good["structural"],"PASS",[x for x in checks if x["file_id"]==good["file_id"] and x["status"]!="PASS"])
                self.assertTrue(read_json(run/"00_environment.json")["source_unchanged"])
            self.assertNotEqual(outputs[0],outputs[1])
            self.assertEqual(sha(outputs[0]/"08_summary.json"),sha(outputs[1]/"08_summary.json"))
            self.assertEqual(before,{p:sha(p) for p in fx.root.rglob("*") if p.is_file()})


if __name__=="__main__":
    unittest.main()
