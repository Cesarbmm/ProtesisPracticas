"""Conciliación por captura, intento y fila científica."""
import math
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from scope import CAMPAIGN, sha


def equal(a, b):
    if a == b:
        return True
    missing = (None, "", "NaN", "nan")
    if a in missing or b in missing:
        return a in missing and b in missing
    try:
        return math.isclose(float(a), float(b), rel_tol=1e-11, abs_tol=1e-10)
    except (TypeError, ValueError):
        return str(a) == str(b)


def array(value):
    return value if isinstance(value, list) else [] if value is None else [value]


class Checks:
    def __init__(self, subject, session):
        self.subject = subject
        self.session = session
        self.rows = []

    def add(self, rule, status, evidence, file_id=""):
        self.rows.append(dict(subject=self.subject, session=self.session, file_id=file_id,
                              rule=rule, status=status, evidence=evidence))

    def test(self, rule, passed, evidence, file_id="", failure="FAIL"):
        self.add(rule, "PASS" if passed else failure, evidence, file_id)


def reference(check, rule, expected, actual, file_id):
    if not expected:
        check.add(rule, "NOT_EVALUATED", "NOT_AVAILABLE", file_id)
        return "NOT_AVAILABLE"
    if not actual:
        check.add(rule, "NOT_EVALUATED", "Referencia presente; objeto no disponible", file_id)
        return "NOT_EVALUATED"
    match = expected.lower() == actual.lower()
    check.test(rule, match, "SHA256 de referencia " + ("coincide" if match else "difiere"), file_id)
    return "PASS" if match else "FAIL"


def manifest_index(manifest, existing, checks, manifest_id):
    result = defaultdict(list)
    for idx, entry in enumerate(manifest, 2):
        rel = entry.get("file", "").replace("\\", "/")
        valid = bool(re.fullmatch(r"trials/trial_\d+\.mat", rel, re.I))
        found = valid and rel.casefold() in existing
        checks.test("manifest_file_exists", found, f"Fila CSV {idx}", manifest_id)
        if valid:
            result[rel.casefold()].append(entry)
    return result


def evaluate_mat(item, raw, check, entry, meta, protocol):
    fid, role = item["file_id"], item["role"]
    before = len(check.rows)
    if raw is None:
        check.add("mat_reader", "NOT_EVALUATED", "Sin resultado del lector MATLAB", fid)
        return {"readable": None, "structural": "NOT_EVALUATED"}
    check.test("mat_readable", raw.get("readable", False), "load MATLAB", fid)
    if raw.get("error"):
        check.add("mat_structure", "FAIL", raw["error"], fid)
    if role == "precheck":
        check.test("precheck_packet_report", raw.get("packet_agrees", False), "N×8 y sample_count", fid)
    else:
        code = raw.get("canonical")
        check.add("canonical_trial", "NOT_EVALUATED" if not code else "PASS" if code == "PASS" else "FAIL", code or "Estructura no disponible", fid)
        for field in ("identity","source","emg_layout","numeric","count_agrees","clocks","arrival","clock_anchor","rate_emg","rate_imu","outside_agrees","measured_empty","code_sha_agrees"):
            if field in raw:
                check.test(field, raw[field], f"inspect_phase0/{field}", fid)
            else:
                check.add(field, "NOT_EVALUATED", "Campos no disponibles", fid)
        if raw.get("schema_version") not in ("myo-continuous-v1", "myo-continuous-v2"):
            check.add("supported_schema", "NOT_EVALUATED", "Versión ausente o desconocida", fid)
        if "protocol" in raw:
            idx = str(raw.get("protocol_index"))
            row = protocol.get(idx)
            frozen = raw["protocol"]
            mismatch = [] if row is None else [k for k in row if k not in frozen or not equal(row[k], frozen[k])]
            check.test("frozen_protocol_row", row is not None and not mismatch and row.get("condition") != "BLOCK_BREAK",
                       ",".join(mismatch) or f"protocol_index={idx}", fid)
            if row:
                fields = ("direction","condition","condition_id","movement_level","block_id","repetition","randomized_order","arm_posture_id","target_start","target_end")
                mismatch = [k for k in fields if not equal(row.get(k), raw.get(k))]
                check.test("trial_protocol_labels", not mismatch, ",".join(mismatch) or f"protocol_index={idx}", fid)
            reference(check, "trial_protocol_sha", raw.get("protocol_sha256"), meta.get("protocol_sha256"), fid)
        if role == "trial":
            check.test("manifest_unique_reference", len(entry) == 1, f"Filas={len(entry)}", fid)
            if len(entry) == 1:
                mr = entry[0]
                reference(check, "manifest_mat_sha", mr.get("sha256"), item["sha256"], fid)
                match = {**raw, "participant_id":meta.get("participant_id"), "session_id":meta.get("session_id"),
                         "placement_id":meta.get("placement_id"), "quality_warning_count":raw.get("quality", {}).get("warning_count")}
                fields = [k for k in mr if k not in ("file","sha256")]
                mismatch = [k for k in fields if k not in match or not equal(match[k], mr[k])]
                check.test("manifest_fields", not mismatch, ",".join(mismatch) or "MAT y CSV concuerdan", fid)
            check.test("trial_filename_id", raw.get("trial_id")==item.get("filename_id"), "ID numérico del nombre frente a trial_id", fid)
            check.test("trial_status", raw.get("status") in ("COMPLETED","PAUSED_PARTIAL","REPEATED_PARTIAL","ABORTED_PARTIAL","FINISHED_PARTIAL","ERROR_PARTIAL","RECOVERED_PARTIAL"), "Estado de persistencia", fid)
            if raw.get("status") == "COMPLETED":
                expected_phases = ["REST"] if raw.get("condition") == "REST" else ["PREPARE","MOVE","HOLD","RELEASE"]
                missing = [p for p in expected_phases if not raw.get("n_"+p, 0)]
                check.test("phase_observation", not missing, ",".join(missing) or "Fases esperadas observadas", fid, "WARNING")
    q = raw.get("quality", {})
    for warning in array(q.get("warnings")):
        check.add("stored_quality", "WARNING", warning, fid)
    statuses = {r["status"] for r in check.rows[before:]}
    result = {k: v for k, v in raw.items() if k in (
        "readable","trial_id","protocol_index","schema_version","condition","direction","movement_level","block_id","repetition","status","sample_count","imu_samples","emg_type","duration","actual_emg_fs","actual_imu_fs","outside_stimulus_clock_samples","target_start","target_end") or k.startswith("n_")}
    result.update({k:v for k,v in q.items() if k not in ("actual_emg_fs","sample_count")})
    result["structural"] = "FAIL" if "FAIL" in statuses else "NOT_EVALUATED" if any(r["status"]=="NOT_EVALUATED" and r["evidence"]!="NOT_AVAILABLE" for r in check.rows[before:]) else "PASS"
    return result


def coverage(plan, attempts, check):
    by_index = defaultdict(list)
    for t in attempts:
        by_index[str(t.get("protocol_index"))].append(t)
    groups = defaultdict(Counter)
    for p in plan:
        if p["condition"] == "BLOCK_BREAK":
            continue
        idx = p["protocol_index"]
        level = p.get("movement_level") if p["condition"]=="MOVEMENT" else ""
        group = groups[p["block_id"], p["direction"], level]
        trials = by_index[idx]
        done = [t for t in trials if t.get("status") == "COMPLETED"]
        group["expected"] += 1
        group["attempts"] += len(trials)
        group["completed_indices"] += bool(done)
        group["valid_indices"] += len(done)==1 and done[0]["structural"]=="PASS"
        phases = ("REST",) if p["condition"]=="REST" else ("PREPARE","MOVE","HOLD","RELEASE")
        valid_done = len(done)==1 and done[0]["structural"]=="PASS"
        group["all_phases_observed_indices"] += valid_done and all(done[0].get("n_"+ph,0)>0 for ph in phases)
        group["entirely_outside_indices"] += valid_done and done[0].get("sample_count",0)>0 and done[0].get("n_OUTSIDE_STIMULUS_CLOCK")==done[0].get("sample_count")
        group["not_evaluable_indices"] += any(t["structural"]=="NOT_EVALUATED" for t in trials)
        if len(done)>1:
            check.add("competing_completions","FAIL",f"protocol_index={idx}; COMPLETED={len(done)}")
    return [dict(subject=check.subject,session=check.session,block=block,direction=d,level=l,**counts)
            for (block,d,l), counts in groups.items()]


def protocol_complete(status, expected, valid):
    return bool(expected and status.get("protocol_complete") is True and valid == expected)
