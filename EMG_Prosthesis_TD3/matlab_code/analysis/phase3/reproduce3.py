"""Verificación independiente de las salidas persistidas de dos ejecuciones locales."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
from features3 import F0,rows,save_json,sha,read_json
from outputs import publish
from verify3 import verify


def check(run,replica):
    assert run.resolve()!=replica.resolve()
    for p in (run,replica):assert read_json(p/"summary.json")["status"]=="PHASE3_COMPLETE"
    # Las tablas de entrada, diseño, eventos de prueba y estimaciones deben coincidir byte a byte.
    names=sorted(p.name for p in run.glob("*.csv"))+["inputs.json","fold_membership.json","evaluation_plan.json","summary.json","validation.json"]
    hashes={n:sha(run/n) for n in names}
    assert all(sha(replica/n)==h for n,h in hashes.items())
    # Renderizar otra vez a partir de CSV sin entrenar ni leer señales.
    with tempfile.TemporaryDirectory(prefix="myo_f3_plot_") as temp:
        copy=Path(temp)
        for n in names:shutil.copyfile(run/n,copy/n)
        result=publish(copy)
        assert result["primary"]==read_json(run/"summary.json")["primary"]
        grants=[p.relative_to(copy) for p in (copy/"figures").glob("*")]+[p.relative_to(copy) for p in copy.glob("*.md")]
        assert len(grants)==24 and all(sha(copy/p)==sha(run/p) for p in grants)
    pdfpages=[]
    for p in sorted((run/"figures").glob("*.pdf")):
        parsed=subprocess.check_output(["pdfinfo",str(p)],text=True,encoding="utf8",errors="replace")
        assert any(l.startswith("Pages:") and l.split()[-1]=="1" for l in parsed.splitlines())
        pdfpages.append(p.name)
    aliases=[r["alias"].strip().casefold() for r in rows(F0/"private/approved.csv")]
    public=[p for p in run.rglob("*") if p.is_file() and "private" not in p.relative_to(run).parts and p.suffix in (".md",".csv",".txt",".json")]
    for p in public:
        text=p.read_text(encoding="utf8").casefold()
        assert not any(s in text for s in aliases if len(s)>3) and ":\\users\\" not in text and ":/users/" not in text,p.name
    save_json(run/"reproducibility.json",dict(replica=replica.name,identical_quantitative_files=hashes,
        regenerated_reports_and_figure_files=[p.as_posix() for p in sorted(grants)],
        single_page_vector_pdfs=pdfpages,public_texts_screened=len(public),independent_checks=verify(run)))


if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("run",type=Path)
    args.add_argument("replica",type=Path)
    a=args.parse_args()
    check(a.run,a.replica)
