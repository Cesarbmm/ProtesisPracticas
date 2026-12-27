"""Compare one reviewer's saved intervals with frozen A/B, without using protocol metadata."""
from collections import defaultdict


def compare(current, closed, candidates):
    pairs=[]
    for case in sorted(closed):
        human=[r for r in current if r['case']==case and r['interval_id']]
        for method in ('A','B'):
            auto=[r for r in candidates if r['case']==case and r['method']==method and r['anchor_overlap']=='True']
            links=defaultdict(list)
            for h in human:
                for a in auto:
                    i,j=int(a['start']),int(a['end'])
                    lo,hi=h['first_row'],h['last_row']
                    intersection=min(j,hi)-max(i,lo)+1
                    if intersection>0:
                        links[h['interval_id']].append((a,intersection/(max(j,hi)-min(i,lo)+1)))
            degrees=defaultdict(int)
            covered=set()
            for h in human:
                for a,_ in links[h['interval_id']]:
                    covered.add(a['candidate_id'])
                    if h['decision'] not in ('UNCERTAIN','REJECT'):
                        degrees[a['candidate_id']]+=1
            for h in human:
                key=h['interval_id']
                flags=set(h['flags'].split('|'))-{''}
                prefix=dict(case=case,method=method,interval_id=key,human_status=h['status'],
                            decision=h['decision'],flags=h['flags'],exposed=h.get('exposed',h.get('proposals_visible',False)))
                disposition=h['decision'] if h['decision'] in ('UNCERTAIN','REJECT') else None
                neighbors=links[key]
                if not neighbors:
                    label=disposition or ('HUMAN_ONLY' if h['status']=='HUMAN_CONFIRMED' else 'UNCONFIRMED')
                    pairs.append(dict(**prefix,outcome=label,adjudicate=True))
                for a,iou in neighbors:
                    ds=h['first_row']-int(a['start'])
                    de=h['last_row']-int(a['end'])
                    if disposition:
                        label=disposition
                    elif len(neighbors)>1 or degrees[a['candidate_id']]>1:
                        label='SPLIT_OR_MERGE'
                    elif h['status']!='HUMAN_CONFIRMED':
                        label='UNCONFIRMED'
                    elif flags:
                        label='FLAGGED'
                    elif iou>=.5 and max(abs(ds),abs(de))<=30:
                        label='AGREE'
                    else:
                        label='BOUNDARY_DISAGREEMENT'
                    pair=dict(**prefix,candidate_id=a['candidate_id'],iou=iou,outcome=label,
                              adjudicate=label!='AGREE')
                    if not disposition and h['status']=='HUMAN_CONFIRMED' and label!='SPLIT_OR_MERGE':
                        if 'CENSORED_LEFT' not in flags:
                            pair.update(onset_rows=ds,onset_ms=5*ds)
                        if 'CENSORED_RIGHT' not in flags:
                            pair.update(offset_rows=de,offset_ms=5*de)
                    pairs.append(pair)
            for a in auto:
                if a['candidate_id'] not in covered:
                    pairs.append(dict(case=case,method=method,candidate_id=a['candidate_id'],outcome='AUTO_ONLY',adjudicate=True))
            if not human and not auto:
                pairs.append(dict(case=case,method=method,outcome='BOTH_EMPTY',adjudicate=False))
    return pairs
