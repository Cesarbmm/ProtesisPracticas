"""Unión por file_id del manifiesto cerrado con su correspondencia privada local."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[1]
F0 = CODE / "results/phase0_audit/run_20261122_000655"
ROOT = CODE / "data_acquisition"
sys.path.insert(0, str(HERE.parent / "phase0"))
from scope import listing, read_json, rows, save_json, sha, table


def sources():
    summary = read_json(F0 / "08_summary.json")
    assert summary["verdict"] == "PHASE0_COMPLETE"
    provenance = rows(F0 / "11_provenance_manifest.csv")
    lookup = {r["file_id"]: r["source"] for r in rows(F0 / "private/files.csv")}
    trials = {r["file_id"]: r for r in rows(F0 / "03_trials.csv")}
    ready = set(summary["phase1_sessions"])
    jobs, inputs = [], {}
    for p in provenance:
        if p["role"] not in ("trial", "precheck"):
            continue
        fid = p["file_id"]
        path = (ROOT / lookup[fid]).resolve()
        assert path.is_relative_to(ROOT) and sha(path) == p["sha256"], fid
        jobs.append(dict(id=fid, role=p["role"], path=str(path)))
        inputs[fid] = {**p, **trials.get(fid, {}), "cohort": "principal" if p["session"] in ready else "secundaria"}
    assert set(trials) == {j["id"] for j in jobs if j["role"] == "trial"}
    return jobs, inputs


def extract(work, jobs):
    save_json(work / "jobs.json", jobs)
    proc = subprocess.run(["matlab", "-batch", "read_phase1"], cwd=HERE,
                          env=dict(os.environ, MYO_F1_WORK=str(work)),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode:
        (work / "matlab.log").write_bytes(proc.stdout)
        raise RuntimeError("Fallo de lectura MATLAB")
    index = [json.loads(l) for l in (work / "index.jsonl").read_text().splitlines()]
    assert [h["id"] for h in index] == [j["id"] for j in jobs]
    return index


def matrices(stream, h):
    stream.seek(int(h["offset"]))
    def take(n, cols):
        return np.fromfile(stream, dtype="<f8", count=n*cols).reshape(n,cols)
    return take(h["n"],12), take(h["k"],12), take(h["events"],3)
