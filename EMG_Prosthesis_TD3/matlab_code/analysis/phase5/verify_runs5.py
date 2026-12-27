"""Compara dos síntesis completas sin leer señales ni cambiar entradas."""
import argparse
from pathlib import Path
import subprocess
from sources import check,dump,obj,sha

def compare(primary,replica):
    check(primary.resolve()!=replica.resolve(),"Se requieren dos ejecuciones")
    paths=[]
    for run in (primary,replica):
        check(obj(run/"summary.json")["status"]=="PHASE5_COMPLETE","Corrida incompleta")
        m=obj(run/"provenance_manifest.json")
        for name,expected in m["outputs"].items():check(sha(run/name)==expected,"Producto alterado "+name)
        paths.append(m)
    for k in ("historical_digest","original_mat_digest","input_files","runs"):
        check(paths[0][k]==paths[1][k],k)
    fixed=set(paths[0]["outputs"])-{"tests.txt"}
    check(fixed==set(paths[1]["outputs"])-{"tests.txt"},"Inventarios diferentes")
    hashes={}
    for name in sorted(fixed|{"summary.json"}):
        hashes[name]=sha(primary/name)
        check(hashes[name]==sha(replica/name),name)
    pdf=next((primary/"figures").glob("*.pdf"))
    info=subprocess.check_output(["pdfinfo",str(pdf)],encoding="utf8",errors="replace")
    check(any(line.startswith("Pages:") and line.split()[-1]=="1" for line in info.splitlines()),"Exportación PDF")
    dump(primary/"reproducibility.json",dict(replica=replica.name,identical_outputs=hashes,
        test_logs="verificados contra la huella propia; el tiempo de ejecución puede variar",
        raw_and_historical_digests_match=True,diagram_pdf_pages=1,verifier_sha256=sha(Path(__file__))))
    print(primary.name,len(hashes),"productos reproducidos")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("principal",type=Path);parser.add_argument("replica",type=Path)
    args=parser.parse_args();compare(args.principal,args.replica)
