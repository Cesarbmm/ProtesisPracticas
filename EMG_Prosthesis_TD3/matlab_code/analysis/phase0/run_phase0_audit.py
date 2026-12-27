"""Auditoría local. Ejecución desde cualquier directorio con el entorno del README."""
import argparse
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

from scope import CAMPAIGN, listing, read_json, role, rows, save_json, select, sha, table
from validation import Checks, array, coverage, equal, evaluate_mat, manifest_index, protocol_complete, reference
from reporting import deliver

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[1]
REPO = CODE.parents[1]
ROOT = CODE / "data_acquisition"
DEST = CODE / "results/phase0_audit"
ACQ = CODE / "acquisition"
SKILL_REV = "ec59a29a03d5c40f73ab40878df04860bc00e876"
LOCAL = timezone(timedelta(hours=-5), "America/Guayaquil")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO, text=True).strip()


def run_dir(dest):
    dest.mkdir(parents=True, exist_ok=True)
    while True:
        run = dest / datetime.now(LOCAL).strftime("run_%Y%m%d_%H%M%S")
        try:
            run.mkdir()
            (run / "private").mkdir()
            return run
        except FileExistsError:
            time.sleep(1)


def matlab(jobs, private):
    jobfile, result = private / "jobs.json", private / "matlab.jsonl"
    save_json(jobfile, jobs)
    if not jobs:
        return {}, "NO_JOBS", ""
    if not shutil.which("matlab"):
        return {}, "UNAVAILABLE", ""
    env = dict(os.environ, PHASE0_ACQ=str(ACQ), PHASE0_JOB=str(jobfile), PHASE0_OUT=str(result))
    cmd = "addpath(getenv('PHASE0_ACQ')); disp(['PHASE0_RELEASE=' version('-release')]); inspect_phase0(getenv('PHASE0_JOB'),getenv('PHASE0_OUT'))"
    with (private / "matlab.log").open("w", encoding="utf-8") as log:
        proc = subprocess.run(["matlab","-batch",cmd], cwd=HERE, stdout=log, stderr=subprocess.STDOUT, env=env)
    match = re.search(r"PHASE0_RELEASE=(\w+)", (private / "matlab.log").read_text(encoding="utf-8",errors="replace"))
    data = {}
    if result.exists():
        for line in result.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                data[r["file_id"]] = r
            except ValueError:
                continue
    return data, "OK" if proc.returncode==0 and len(data)==len(jobs) else "INCOMPLETE", match[1] if match else ""


def obtain(path, reader, default, check, fid=""):
    try:
        return reader(path)
    except (OSError, ValueError, KeyError) as exc:
        check.add("required_input", "FAIL", f"{path.name}: {type(exc).__name__}", fid)
        return default


def summarize_session(subject, sid, folder, m, files, data):
    check = Checks(subject, sid)
    by_name = {path.name: item for path, item in files.items() if path.parent==folder}
    def fid(name):
        return by_name.get(name, {}).get("file_id", "")
    required = ("protocol.csv","quality_precheck.mat","session_manifest.csv","session_status.json","metadata.json","visual_cues_manifest.json")
    missing = [name for name in required if name not in by_name]
    check.test("required_files", not missing, ",".join(missing) or "6/6")
    plan = obtain(folder/"protocol.csv",rows,[],check,fid("protocol.csv"))
    mapping = {r["protocol_index"]: r for r in plan if "protocol_index" in r}
    manifest = obtain(folder/"session_manifest.csv",rows,[],check,fid("session_manifest.csv"))
    status = obtain(folder/"session_status.json",read_json,{},check,fid("session_status.json"))
    ids = {p.relative_to(folder).as_posix().casefold():i for p,i in files.items() if i["role"]=="trial"}
    index = manifest_index(manifest, ids, check, fid("session_manifest.csv"))
    check.test("protocol_indices",list(mapping)==[str(i) for i in range(1,len(plan)+1)] and len(mapping)==len(plan) and bool(plan),"Índice de fila persistida")
    protocol_result = data.get(fid("protocol.csv"), {})
    for key in ("contract","seed_replay"):
        v = protocol_result.get(key)
        check.add(key, "NOT_EVALUATED" if v is None else "PASS" if v in (True,"PASS") else "FAIL",
                  str(v) if v is not None else protocol_result.get("error","Sin resultado"),fid("protocol.csv"))
    for name, field in (("protocol.csv","protocol_sha256"),("visual_cues_manifest.json","visual_cues_manifest_sha256")):
        reference(check,field,m.get(field),by_name.get(name,{}).get("sha256"),fid(name))
    posture = m.get("posture_reference_asset","")
    asset = (ACQ/posture).resolve()
    reference(check,"posture_asset_sha",m.get("posture_reference_sha256"),sha(asset) if asset.is_relative_to(ACQ) and asset.is_file() else None,fid("metadata.json"))
    code = array(m.get("acquisition_code_hashes"))
    code_matches = 0
    for h in code:
        name = h["file"]
        current = ACQ/name
        current_digest = sha(current) if current.resolve().is_relative_to(ACQ) and current.is_file() else ""
        match = bool(current_digest) and current_digest.lower()==h["sha256"].lower()
        code_matches += match
        check.add("capture_code_vs_checkout","PASS" if match else "WARNING",f"{name} | captura={h['sha256']} | checkout={current_digest or 'NOT_AVAILABLE'}",fid("metadata.json"))
    if not code:
        check.add("capture_code_hashes","NOT_EVALUATED","NOT_AVAILABLE",fid("metadata.json"))
    confirmations = ["arm_confirmed","participant_confirmed","placement_confirmed","posture_confirmed","myo_fit_confirmed","myo_orientation_confirmed","stabilization_confirmed"]
    check.test("official_setup",all(m.get(k) is True for k in confirmations) and m.get("arm_posture_id")=="P0_SEATED_ARMREST" and m.get("placement_id")=="P1","Confirmaciones del operador y configuración oficial")
    check.test("protocol_metadata",bool(plan) and all(r.get("campaign_id")==m["campaign_id"] and r.get("protocol_version")==m.get("protocol_version") and r.get("arm_posture_id")==m.get("arm_posture_id") and equal(r.get("randomization_seed"),m.get("random_seed")) for r in plan),"Campaña, versión, postura y seed")
    moves = [r for r in plan if r.get("condition")=="MOVEMENT"]
    order = m.get("randomized_order", [])
    check.test("metadata_randomized_order",len(moves)==len(order) and all(all(equal(row.get(k),v) for k,v in o.items()) for row,o in zip(moves,order)), "Orden guardado en metadata frente a protocol.csv")
    uuid=m.get("session_uuid","")
    check.test("seed_source",bool(re.fullmatch("[0-9a-fA-F]{8}",uuid[:8])) and int(uuid[:8],16)==m.get("random_seed"),"Primeros 32 bits del UUID")
    stats = Counter(r.get("condition") for r in plan)
    duration = sum(float(r["duration_s"]) for r in plan)
    check.test("official_plan_counts",(len(plan),stats["MOVEMENT"],stats["REST"],stats["BLOCK_BREAK"],duration)==(100,48,49,3,833),f"Filas={len(plan)}, segundos={duration}")
    blockfile = folder/"block_break_events.csv"
    events = obtain(blockfile,rows,[],check,fid(blockfile.name)) if blockfile.exists() else []
    completed_breaks = {e.get("protocol_index") for e in events if e.get("status")=="COMPLETED"}
    expected_breaks = {r["protocol_index"] for r in plan if r.get("condition")=="BLOCK_BREAK"}
    check.test("block_events_indices",all(e.get("protocol_index") in expected_breaks for e in events),"Índices de eventos y filas BLOCK_BREAK")
    check.test("completed_breaks",completed_breaks==expected_breaks,f"{len(completed_breaks)}/{len(expected_breaks)}",failure="WARNING")
    attempts, precheck = [], {}
    for path, item in files.items():
        kind = item["role"]
        if path.suffix.lower()!=".mat":
            if kind=="temporary":
                check.add("temporary_file","WARNING","Artefacto transitorio conservado",item["file_id"])
            continue
        rel = path.relative_to(folder).as_posix().casefold()
        raw = data.get(item["file_id"])
        res = evaluate_mat(item,raw,check,index.get(rel,[]),m,mapping)
        if kind=="precheck":
            precheck = (raw or {}).get("quality", {})
        if kind=="trial":
            attempts.append(dict(subject=subject,session=sid,file_id=item["file_id"],**res))
        elif kind not in ("precheck","recovery"):
            check.add("auxiliary_mat","WARNING","MAT auxiliar conservado fuera de cobertura",item["file_id"])
    digests = {v["file_id"]:v["sha256"] for v in files.values()}
    for key in ("trial_id","sha256"):
        values = defaultdict(list)
        for t in attempts:
            value = t.get("trial_id") if key=="trial_id" else digests[t["file_id"]]
            if value is not None:
                values[value].append(t)
        for group in values.values():
            if len(group)>1:
                for t in group:
                    check.add("duplicate_"+key,"FAIL",f"Coincidencias en captura={len(group)}",t["file_id"])
                    t["structural"]="FAIL"
    cov = coverage(plan,attempts,check)
    expected = sum(r["expected"] for r in cov)
    observed = sum(r["completed_indices"] for r in cov)
    valid = sum(r["valid_indices"] for r in cov)
    complete = protocol_complete(status,expected,valid) and completed_breaks==expected_breaks and protocol_result.get("contract")=="PASS" and protocol_result.get("seed_replay") is True
    check.test("protocol_complete_flag", status.get("protocol_complete")==bool(plan and int(status.get("protocol_index",0))>len(plan)), "Cursor respecto al plan persistido")
    check.test("capture_coverage",complete,f"Filas válidas={valid}/{expected}; bandera={status.get('protocol_complete')}",failure="WARNING")
    counts = Counter(t.get("status","UNKNOWN") for t in attempts)
    roles = Counter(i["role"] for i in files.values())
    verdicts = Counter(r["status"] for r in check.rows)
    summary=dict(subject=subject,session=sid,capture_utc=m.get("capture_utc"),schema="|".join(sorted({t["schema_version"] for t in attempts if "schema_version" in t})),
        campaign=m.get("campaign_id"),protocol=m.get("protocol_version"),placement=m.get("placement_id"),arm=m.get("arm"),posture=m.get("arm_posture_id"),posture_asset=posture,source=m.get("source_info",{}).get("source"),
        nominal_emg_hz=m.get("source_info",{}).get("expected_emg_hz"),nominal_imu_hz=m.get("source_info",{}).get("expected_imu_hz"),seed=m.get("random_seed"),
        timestamp_provenance=m.get("source_info",{}).get("timestamp_provenance"),posture_reference_sha256=m.get("posture_reference_sha256"),
        protocol_sha256=m.get("protocol_sha256"),myomex_sha256=m.get("source_info",{}).get("myoMex_source_sha256"),
        myodata_sha256=m.get("source_info",{}).get("myoData_source_sha256"),mex_sha256=m.get("source_info",{}).get("mex_sha256"),
        administrative_status=status.get("status"),protocol_complete_flag=status.get("protocol_complete"),eligible=True,
        readable=sum(t.get("readable") is True for t in attempts),final_mat=len(attempts),partials=sum(n for s,n in counts.items() if "PARTIAL" in s),
        recovery=roles["recovery"],temporaries=roles["temporary"],other_mat=roles["other_mat"],manifest_rows=len(manifest),
        expected=expected,completed_indices=observed,valid_indices=valid,verified_complete=complete,
        all_phases_observed=sum(r["all_phases_observed_indices"] for r in cov),entirely_outside=sum(r["entirely_outside_indices"] for r in cov),
        outside_samples=sum(t.get("n_OUTSIDE_STIMULUS_CLOCK",0) for t in attempts),
        block_breaks_completed=len(completed_breaks),planned_seconds=duration,
        movement_attempts=sum(t.get("condition")=="MOVEMENT" for t in attempts),rest_attempts=sum(t.get("condition")=="REST" for t in attempts),
        movement_valid=sum(r["valid_indices"] for r in cov if r["direction"]!="rest"),rest_valid=sum(r["valid_indices"] for r in cov if r["direction"]=="rest"),
        emg_samples=sum(t.get("sample_count",0) for t in attempts),imu_samples=sum(t.get("imu_samples",0) for t in attempts),
        bytes=sum(i["bytes"] for i in files.values()),missing_files=missing,precheck_present="quality_precheck.mat" in by_name,precheck_warnings=precheck.get("warnings"),
        precheck_samples=precheck.get("sample_count"),precheck_flat=precheck.get("flat_channels"),precheck_clipping=precheck.get("clipping_fraction"),
        precheck_repeat=precheck.get("identical_consecutive_row_fraction"),quality_reviewed=m.get("quality_warnings_reviewed"),code_hashes=len(code),code_matches=code_matches,
        errors=verdicts["FAIL"],warnings=verdicts["WARNING"],not_evaluated=verdicts["NOT_EVALUATED"],
        integrity="FAIL" if verdicts["FAIL"] else "LIMITED" if verdicts["NOT_EVALUATED"] else "PASS")
    return summary, attempts, cov, check.rows


def audit(root, dest, approved_file, test_evidence=None):
    root=root.resolve()
    if dest.resolve().is_relative_to(root):
        raise ValueError("OUTPUT_WITHIN_SOURCE")
    run=run_dir(dest)
    private=run/"private"
    before, dirs = listing(root)
    admin_baseline={p:sha(p) for p in before if p.parent==root and p.suffix==".csv" or p.name in ("participant.json","metadata.json")}
    approved=rows(approved_file)
    people, decisions, reservations=select(root,approved)
    table(private/"approved.csv",approved)
    table(private/"scope.csv",decisions)
    paths, jobs, groups, by_subject={},[],[],Counter()
    hashes=dict(admin_baseline)
    private_map, session_map=[],[]
    for subject,folder,m in people:
        by_subject[subject]+=1
        sid=f"{subject}_C{by_subject[subject]:02d}"
        session_map.append(dict(subject=subject,session=sid,uuid=m["session_uuid"],source=str(folder.relative_to(root))))
        files={}
        for p in sorted(p for p in before if p.is_relative_to(folder)):
            kind=role(p,folder)
            digest=hashes.setdefault(p,sha(p))
            fid=f"F{len(paths)+1:06d}"
            item=dict(subject=subject,session=sid,file_id=fid,role=kind,bytes=before[p][0],sha256=digest)
            if kind=="trial":
                item["filename_id"]=int(p.stem.split("_")[-1])
            paths[p]=files[p]=item
            private_map.append(dict(file_id=fid,source=str(p.relative_to(root))))
            if p.suffix.lower()==".mat" or kind=="protocol":
                jobs.append(dict(file_id=fid,path=str(p),role=kind,pid=m["participant_id"],sid=m["session_id"],uuid=m["session_uuid"],placement=m.get("placement_id",""),code_hashes=m.get("acquisition_code_hashes",[])))
        groups.append((subject,sid,folder,m,files))
    table(private/"files.csv",private_map)
    table(private/"sessions.csv",session_map)
    env=dict(start=datetime.now(LOCAL).isoformat(),timezone="America/Guayaquil",git_head=git("rev-parse","HEAD"),branch=git("branch","--show-current"),
             git_changes=len(git("status","--porcelain").splitlines()),python=platform.python_version(),os=platform.platform(),matplotlib=importlib.metadata.version("matplotlib"),
             result_ignored=(subprocess.run(["git","check-ignore","-q","--",str(DEST/"probe")],cwd=REPO).returncode==0),
             skills_commit=SKILL_REV,skills_license="MIT",skills={},audit_code={p.relative_to(HERE).as_posix():sha(p) for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts},
             acceptance=test_evidence,branch_matches_reference=git("branch","--show-current")=="experiment/myo-continuous-calibration-dataset",
             skill_installer_verified_codex_cli="0.163.0",dependencies={d.metadata["Name"]:d.version for d in importlib.metadata.distributions() if d.metadata["Name"]})
    skill_root=Path(os.getenv("LOCALAPPDATA","."))/"MyoPhase0/skills/ec59a29"
    for f in sorted(skill_root.glob("*/SKILL.md")):
        env["skills"][f.parent.name]=sha(f)
    env["statistical_analysis_reference_sha256"]="e112848726b3713267cac65e4e2c15491a0a26ee1ed628db01195f7e43f97997"
    save_json(run/"00_environment.json",env)
    scope=dict(directories_by_depth=dict(Counter(len(p.relative_to(root).parts) for p in dirs)),files_by_extension=dict(Counter(p.suffix.lower() for p in before)),
               bytes_by_extension={ext:sum(v[0] for p,v in before.items() if p.suffix.lower()==ext) for ext in {p.suffix.lower() for p in before}},
               participant_directories=sum(p.parent==root for p in dirs),session_directories=len(decisions),decisions=dict(Counter(r["decision"] for r in decisions)),
               participants=len(by_subject),capture_count=len(groups),captures_per_subject=dict(by_subject),approved_participants=len(approved),
               reservations=len(reservations),reservations_without_directory=sum(not (root/r["participant_id"]/r["session_id"]).is_dir() for r in reservations),
               archives_excluded=sum(p.suffix.lower()==".zip" for p in before),
               excluded_files_by_extension=dict(Counter(p.suffix.lower() for p in before if p not in paths and len(p.relative_to(root).parts)>=3)),
               pending_identity=sum(r["decision"]=="PENDING_IDENTITY_REVIEW" for r in decisions))
    ledger=root/"session_annotations.csv"
    annotations=rows(ledger) if ledger.is_file() else []
    evidence_pairs={(hashes.get(folder/"metadata.json"),hashes.get(folder/"session_manifest.csv")) for _,_,folder,_,_ in groups}
    scope["ledger_rows"]=len(annotations)
    scope["ledger_rows_matching_eligible_sources"]=sum((r.get("source_metadata_sha256"),r.get("source_manifest_sha256")) in evidence_pairs for r in annotations)
    save_json(run/"01_scope_summary.json",scope)
    print(f"{run.name}: {len(groups)} capturas; {len(jobs)} lecturas MATLAB",flush=True)
    data, env["reader"], env["matlab_release"]=matlab(jobs,private)
    save_json(run/"00_environment.json",env)
    sessions, trials, cov, checks=[],[],[],[]
    for group in groups:
        s,t,c,k=summarize_session(*group,data)
        sessions.append(s); trials.extend(t); cov.extend(c); checks.extend(k)
    dup=defaultdict(list)
    for p,item in paths.items():
        if p.suffix.lower()==".mat":
            dup[item["sha256"]].append(item)
    for same in dup.values():
        if len(same)>1:
            for item in same:
                checks.append(dict(subject=item["subject"],session=item["session"],file_id=item["file_id"],rule="identical_mat_content",status="WARNING",evidence="IDs: "+",".join(r["file_id"] for r in same)))
    after, after_dirs=listing(root)
    changed=sum(not p.is_file() or sha(p)!=h for p,h in hashes.items())
    unchanged=before==after and dirs==after_dirs and changed==0
    table(private/"source_snapshot.csv",[dict(source=str(p.relative_to(root)),bytes=v[0],mtime_ns=v[1],sha256_before=hashes.get(p),sha256_after=sha(p) if p in hashes and p.is_file() else None) for p,v in before.items()])
    env.update(source_files=len(before),content_hashes_verified=len(hashes),content_changes=changed,source_unchanged=unchanged,inventory_unchanged=before==after and dirs==after_dirs)
    save_json(run/"00_environment.json",env)
    for s in sessions:
        related=[c for c in checks if c["session"]==s["session"]]
        s["warnings"]=sum(c["status"]=="WARNING" for c in related)
    table(run/"02_sessions.csv",sessions,("subject","session"))
    table(run/"03_trials.csv",trials,("subject","session","file_id","structural"))
    table(run/"04_integrity_checks.csv",checks,("subject","session","file_id","rule","status","evidence"))
    table(run/"05_protocol_coverage.csv",cov,("subject","session","block","direction","level","expected","valid_indices"))
    table(run/"06_anomalies.csv",[r for r in checks if r["status"]!="PASS"],("subject","session","file_id","rule","status","evidence"))
    sha_results = {r["file_id"]:r["status"] for r in checks if r["rule"]=="manifest_mat_sha"}
    for item in paths.values():
        raw=data.get(item["file_id"],{})
        item["mat_readable"]=raw.get("readable")
        item["status"]=raw.get("status")
        item["protocol_index"]=raw.get("protocol_index")
        if item["role"]=="trial":
            item["manifest_sha_comparison"]=sha_results.get(item["file_id"],"NOT_EVALUATED")
    table(run/"11_provenance_manifest.csv",list(paths.values()),("file_id","role","sha256"))
    result=deliver(run,env,scope,sessions,trials,cov,checks,list(paths.values()),approved)
    print(f"{result} | {run.name}",flush=True)
    return run,result


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--approved",type=Path,default=DEST/"private/approved.csv")
    a=ap.parse_args()
    proc=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(HERE/"tests"),"-v"],capture_output=True,encoding="utf-8",errors="replace")
    if proc.returncode:
        print(proc.stderr,file=sys.stderr)
        sys.exit(proc.returncode)
    evidence=dict(outcome="LIMITED" if "skipped=" in proc.stderr else "PASS",test_cases=re.findall(r"^(test_\w+) \(",proc.stderr,re.M))
    out,verdict=audit(ROOT,DEST,a.approved,evidence)
    sys.exit(0 if verdict=="PHASE0_COMPLETE" else 2)
