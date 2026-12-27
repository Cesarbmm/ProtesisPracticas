"""Cotejo de cifras impresas en tablas de informes, con precisión histórica."""
import re
from decimal import Decimal
from sources import *
def printed_equal(token,exact):
    token=token.replace(",",".")
    d=Decimal(token)
    tol=Decimal(1).scaleb(d.as_tuple().exponent)/2
    return abs(d-Decimal(str(exact)))<=tol+Decimal("1e-12")
def corroborate(run,L):
    findings=[]
    def match(i,files,pattern,refs):
        count=0
        for file in files:
            for n,line in enumerate((RUNS[i]/file).read_text(encoding="utf8").splitlines(),1):
                m=re.search(pattern,line)
                if m is None:continue
                count+=1
                for token,(key,factor) in zip(m.groups(),refs,strict=True):
                    value=L.value(key)*factor
                    check(printed_equal(token,value),f"Resultado impreso F{i}/{file}:{n} {key}")
                    findings.append(dict(fase=i,informe=file,linea=n,clave=key,impreso=token,valor_con_escala=value,estado="CONCILIA_A_PRECISION_IMPRESA"))
        check(count>0,pattern)
    metric=r"(\d+[,.]\d+)"
    f3=["PHASE3_REPORT.md","PHASE4_READINESS.md","GENERALIZATION_ASSESSMENT.md","STATISTICAL_EVIDENCE.md","LEAKAGE_AND_CONFOUNDERS.md"]
    f4=["PHASE4_REPORT.md","TRANSFER_AND_CALIBRATION.md","LONGITUDINAL_STABILITY.md","STATISTICAL_LIMITATIONS.md","NEXT_STAGE_READINESS.md"]
    tasks=["direction","opening_level","closing_level","eight"]
    def ba(s):return [(k+"."+s+".logistic.ba",100) for k in tasks]
    def four(prefix):return r"^\| "+re.escape(prefix)+r" \|.*?"+" % \\| ".join([metric]*4)+r" % \|"
    for lab,sc in [("Persona excluida","LOSO"),("Bloque excluido de una captura","BLOCK"),("Captura posterior","TRANSFER"),("Tres pares de la persona con tres capturas","TRIPLE")]:
        match(3,f3,four(lab),ba(sc+".reference"))
    for lab,var in [("MOVE inicial","reference"),("PREPARE","prepare0"),("MOVE pareado con PREPARE","move_prepare_matched"),("MOVE entero, WL acumulada","full_move"),("MOVE entero, WL por paso","full_move_mean_step"),("C estricto","strict_C")]:
        match(3,f3,four(lab),ba("LOSO."+var))
    for lab,sc in [("B · toda la posterior","baseline"),("A · interna","A_within"),("B · anterior completa","B_transfer"),("B · sólo bloque 1 anterior","B_first_block"),("C · un trial por condición","C_1"),("C · dos trials por condición","C_2")]:
        match(4,f4,four(lab),[("f4."+k+".reference."+sc,100) for k in tasks])
    for phase in ("MOVE","PREPARE","HOLD","RELEASE","REST"):
        match(2,["PHASE2_REPORT.md","SELECTION_BIAS_ASSESSMENT.md"],r"^\| "+phase+r" \| \d+ \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|",[(phase+"_strict_trials",1),(phase+"_selected_trials",1),(phase+"_selected_subjects",1),(phase+"_selected_captures",1)])
    for co in ("principal","secundaria"):
        match(1,["PHASE1_REPORT.md","TEMPORAL_ROOT_CAUSE_ASSESSMENT.md"],r"^\| "+co+r" \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| [\d.]+ \| (\d+) \| (\d+) \|",[(co+"_"+k,1) for k in ("attempts","before","inside","after","entirely_outside_completed","only_release_missing")])
    match(0,["09_PHASE0_REPORT.md","10_next_phase_readiness.md"],r"De (\d+) registros COMPLETED, (\d+) tienen todas sus muestras.*Otros (\d+) movimientos",[("COMPLETED",1),("fully_outside_before",1),("only_release_last_sample_before_onset",1)])
    table(run/"PRINTED_VALUE_CHECKS.csv",findings)
    return len(findings)
