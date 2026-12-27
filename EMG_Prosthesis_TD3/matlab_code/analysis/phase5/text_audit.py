"""Indexa resultados publicados en MD sin equiparar frases de diseño distinto."""
from collections import defaultdict
import re
from sources import *
NUMBER=re.compile(r"(?<![\w])[-−+]?\d+(?:[.,]\d+)*(?:\s*%)?")
def prose(run):
    groups=defaultdict(list)
    for i,root in enumerate(RUNS):
        for p in sorted(root.glob("*.md")):
            for n,line in enumerate(p.read_text(encoding="utf8").splitlines(),1):
                if line.startswith(("|","#","!","[")):continue
                for sentence in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚ])",line.strip()):
                    nums=NUMBER.findall(sentence)
                    skeleton=NUMBER.sub("<n>",sentence.casefold())
                    if nums and len(skeleton)>22:groups[skeleton].append((f"F{i}/{p.name}#L{n}",sentence,nums))
    result=[]
    for items in groups.values():
        if len({a.split("#")[0] for a,_,_ in items})<2:continue
        for a,b,nums in items[1:]:
            result.append(dict(primera=items[0][0],repeticion=a,texto=b,estado="COINCIDE" if nums==items[0][2] else "DIFERENCIA_DE_CONTEXTO"))
    table(run/"REPEATED_REPORT_PROSE.csv",result)
    return result
def methods():
    phase=records(1,"phase_coverage.csv")
    tr={r["file_id"]:r for r in records(3,"trials.csv")}
    pairs={(int(tr[r["file_id"]]["level"]),float(r["nominal_s"])) for r in phase if r["phase"]=="MOVE" and r["file_id"] in tr}
    check(pairs=={(25,1.),(50,2.),(75,3.),(100,4.)},"Duración y nivel")
    starts={(r["direction"],float(r["target_start"])) for r in records(0,"03_trials.csv") if r["file_id"] in tr}
    check(starts=={("opening",0.),("closing",1.)},"Postura inicial")
    major=records(0,"02_sessions.csv")
    check(all(float(r["nominal_emg_hz"])==200 for r in major),"Hz nominal")
    check(all((int(r["movement_valid"]),int(r["rest_valid"]),int(r["block_breaks_completed"]))==(48,49,3) for r in major if r["verified_complete"]=="True"),"Protocolo completo")
    check(all(int(r["n"])==int(r["last"])-int(r["first"])+1==100 for r in records(3,"features.csv") if r["window"]=="move0"),"Ventana común")
    plan=obj(RUNS[3]/"evaluation_plan.json")
    check((plan["bootstrap"],plan["permutations"],obj(RUNS[4]/"plan.json")["bootstrap"])==(2000,99,5000),"Plan")
    check((obj(RUNS[1]/"summary.json")["policy"]["phase_coverage_min"],obj(RUNS[1]/"summary.json")["policy"]["usable_channels_min"])==(.75,7),"QC")
    sizes={r["scenario"]:(int(r["n_train"]),int(r["n_cal"]),int(r["n"])) for r in records(4,"transfer_metrics.csv") if r["variant"]=="reference" and r["task"]=="direction" and r["cohort"]=="principal"}
    for r in records(4,"transfer_metrics.csv"):
        if r["variant"]!="reference" or r["task"]!="direction" or r["cohort"]!="principal":continue
        target={"A_within":(16,0,32),"B_transfer":(48,0,32),"B_first_block":(16,0,32),"C_1":(56,8,32),"C_2":(64,16,32)}.get(r["scenario"])
        if target:check(tuple(int(r[k]) for k in ("n_train","n_cal","n"))==target,"Presupuesto por fold")
