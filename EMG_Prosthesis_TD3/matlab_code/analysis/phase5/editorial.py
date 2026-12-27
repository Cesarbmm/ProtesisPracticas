import re
from sources import HERE,check,table

TOKEN=re.compile(r"\{\{([^|{}]+)\|([^{}]+)\}\}")
def render(text,L,trace=None,doc=""):
    def substitute(m):
        key,fmt=m.groups();row=L.data[key];value=row["valor"]
        def fmtval(x):
            if fmt=="n":return f"{float(x):,.0f}".replace(",",".")
            if fmt in ("pct","ci","pp","ppci"):return f"{100*float(x):.1f}".replace(".",",")
            return f"{float(x):.{int(fmt)}f}".replace(".",",")
        out=fmtval(value)
        if fmt in ("ci","ppci"):
            check(row["inferior"] not in ("",None) and row["superior"] not in ("",None),key+" carece de intervalo")
            out+=" ["+fmtval(row["inferior"])+" a "+fmtval(row["superior"])+"]"
        if fmt in ("pct","ci"):out+=" %"
        if trace is not None:trace.append(dict(documento=doc,linea=text.count("\n",0,m.start())+1,resultado=key,valor_impreso=out,fase=row["fase"],fuente=row["archivo"],selector=row["definicion"],denominador=row["denominador"]))
        return out
    text_out=TOKEN.sub(substitute,text)
    check("{{" not in text_out and "}}" not in text_out,doc)
    return text_out

def claims(L):
    data=[]
    for row in (HERE/"claims.tsv").read_text(encoding="utf8").splitlines()[1:]:
        if not row.strip():continue
        ident,question,obs,ids,unit,unc,threat,alternative,kind,allowed,unsupported=row.split("\t")
        keys=ids.split(";")
        values=[L.data[k] for k in keys]
        data.append(dict(id=ident,pregunta=question,resultado=render(obs,L),indicadores=ids,
            fuentes="; ".join(dict.fromkeys(f"F{r['fase']}/{r['archivo']}" for r in values)),unidad=unit,incertidumbre=unc,
            amenaza=threat,explicacion_alternativa=alternative,nivel_evidencia=kind,conclusion_permitida=allowed,conclusion_sin_respaldo=unsupported))
    return data

def documents(run,L):
    trace=[]
    for src in sorted((HERE/"templates").glob("*.md")):
        (run/src.name).write_text(render(src.read_text(encoding="utf8"),L,trace,src.name),encoding="utf8")
    table(run/"MANUSCRIPT_NUMBER_SOURCES.csv",[r for r in trace if r["documento"]=="MANUSCRIPT_DRAFT.md"])
    table(run/"EVIDENCE_AND_CLAIMS.csv",claims(L))
