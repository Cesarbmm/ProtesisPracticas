import platform
import subprocess
import sys
from datetime import datetime,timedelta,timezone
from urllib.parse import urlparse
import re
from sources import *
from ledger import compile_ledger
from editorial import documents
from figures5 import make
from audit import reconcile,repeated_tables
from text_audit import methods,prose
from printed import corroborate

DEST=RESULT/"phase5_scientific_synthesis"

def validate_links(run):
    for p in run.glob("*.md"):
        for target in re.findall(r"\]\(([^)]+)\)",p.read_text(encoding="utf8")):
            if not urlparse(target).scheme:check((p.parent/target.split("#")[0]).is_file(),p.name+" "+target)

def run_all():
    run=DEST/datetime.now(timezone(timedelta(hours=-5))).strftime("run_%Y%m%d_%H%M%S")
    run.mkdir(parents=True,exist_ok=False)
    dump(run/"summary.json",dict(status="PHASE5_PARTIAL"))
    print(run.name,flush=True)
    before,raw=snapshot()
    test=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(HERE),"-p","test_phase5.py","-v"],capture_output=True,text=True)
    check(test.returncode==0 and "Ran 0 tests" not in test.stderr,test.stderr)
    (run/"tests.txt").write_text(test.stderr,encoding="utf8")
    L=compile_ledger()
    table(run/"MASTER_RESULTS_TABLE.csv",list(L.data.values()))
    count=reconcile(run,L);methods();printed=corroborate(run,L)
    repeats=repeated_tables(run);sentences=prose(run)
    review=[r for r in repeats if r["estado"]!="IDENTICA"]+[r for r in sentences if r["estado"]!="COINCIDE"]
    check(not review,"Revisión contextual requerida: "+str(review)[:160])
    documents(run,L);catalog=make(run,L);validate_links(run)
    for k,row in L.data.items():check((RUNS[row["fase"]]/row["archivo"]).is_file(),k)
    aliases=[r["alias"].strip().casefold() for r in records(0,"private/approved.csv")]
    for p in run.iterdir():
        if p.suffix in (".md",".json",".csv",".txt"):
            text=p.read_text(encoding="utf8").casefold()
            check(":\\users\\" not in text and ":/users/" not in text and not any(a in text for a in aliases if len(a)>3),p.name+" privacidad")
    after,raw2=snapshot()
    check(after==before and raw2==raw,"Integridad de fuentes")
    summary=dict(status="PHASE5_COMPLETE",publication_methodological="BORRADOR_PARA_REVISION_INTERNA",
        dataset_descriptor="PENDIENTE_ETICA_CONSENTIMIENTO_Y_GOBERNANZA",proportional_control="REQUIERE_NUEVAS_MEDICIONES",
        phases=[p.name for p in RUNS],registry_rows=len(L.data),claims=len(list(stream(run/"EVIDENCE_AND_CLAIMS.csv"))),
        cross_checks=count,printed_value_checks=printed,repeated_table_pairs=len(repeats),repeated_sentence_pairs=len(sentences),
        source_figures=len(catalog),selected_panels=sum(r["panel"]!="RESERVA" for r in catalog),new_diagrams=1,
        manuscript_numeric_occurrences=len(list(stream(run/"MANUSCRIPT_NUMBER_SOURCES.csv"))),
        original_mat_hashed=len(raw),historical_files_hashed=len(before),trained_models=0,
        principal_results={k:L.data[k] for k in ("captures","sha_mat","out_pct","MOVE_selected_trials","direction.LOSO.reference.logistic.ba","rms.overall.all.pearson","f4.direction.reference.baseline","direction.C_1 − B_transfer")})
    repo=BASE.parents[1]
    protocol=repo/"docs/data_acquisition/OFFICIAL_MYO_ACQUISITION_PROTOCOL.md"
    methods_source=[BASE/"analysis"/folder/n for folder,n in (("phase3","modeling.py"),("phase4","transfer.py"),("phase4","cohort.py"),("phase4","summarize4.py"))]
    dump(run/"provenance_manifest.json",dict(
        runs={f"F{i}":p.relative_to(RESULT).as_posix() for i,p in enumerate(RUNS)},
        input_files={k:v for k,v in before.items() if "/private/" not in k},historical_digest=digest_dict(before),
        original_mat_digest=digest_dict(raw),integrity="SHA256 antes y después; cada MAT del manifest F0 además coincide con su referencia",
        analysis_code={str(p.relative_to(repo).as_posix()):sha(p) for p in [protocol,*methods_source,*[p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts]]},
        public_sources_date="2026-11-25",public_sources=sorted(set(re.findall(r"\]\((https?://[^)]+)\)","\n".join(p.read_text(encoding="utf8") for p in run.glob("*.md"))))),
        figure_01_inputs=["MASTER_RESULTS_TABLE.csv","docs/data_acquisition/OFFICIAL_MYO_ACQUISITION_PROTOCOL.md","F0/09_PHASE0_REPORT.md"],
        git_head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),python=platform.python_version(),
        outputs={p.relative_to(run).as_posix():sha(p) for p in run.rglob("*") if p.is_file() and p.name!="summary.json"}))
    dump(run/"summary.json",summary)
    print("PHASE5_COMPLETE",flush=True)

if __name__=="__main__":run_all()
