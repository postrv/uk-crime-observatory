"""A descriptive workload check on unlabelled reports. Aggregate output only."""
import argparse
from collections import Counter
from collections import deque
from pathlib import Path
import json
import sys
from unittest.mock import patch
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import monthly_replay as m

def queues(h, now, name, month, minimum, sign):
    prev = h[-1]
    tot, X = sum(map(lambda c:sum(c.values()),h)), sum(now.values())
    denom, numer = m.pairs(tot+X), m.pairs(X)+X*sum(prev.values())
    history, _, share, dispersion = m.historical(h)
    scores = {}
    for p,x in now.items():
        if x <= 0 or x+prev[p] < minimum:
            continue
        obs = m.pairs(x)+x*prev[p]
        excess = obs*denom-m.pairs(history[p]+x)*numer
        s = m.seasonal_score(x,history[p],h[0][p]+h[12][p],share,dispersion)
        scores[p] = ((x+prev[p],),(excess,obs),(s,x),sign*m.seed("tie",name,month,p))
    sets=[set(sorted(scores,key=lambda p:(scores[p][i],scores[p][3]),reverse=True)[:2]) for i in range(3)]
    return len(scores), sets

def stats(rows):
    valid = [r for r in rows if r[0]>=8]
    n = len(valid)
    def distribution(vals):
        return dict(sorted(Counter(vals).items()))
    d = dict(steps=len(rows), at_least_eight=n, fewer_than_two=sum(x<2 for x,_ in rows))
    if not n:
        return d
    union = [len(c|r|s) for _,(c,r,s) in valid]
    shared = [len(c&r) for _,(c,r,s) in valid]
    d.update(shared_primary_slots=sum(shared),primary_slots_per_method=n*2,
             identical_primary=shared.count(2),union_distribution=distribution(union),
             union=sum(union),audit=n*2,total_with_audit=sum(union)+n*2,
             mean_with_audit=round(2+sum(union)/n,3),
             recurrence_additions_vs_count=n*2-sum(shared),
             seasonal_extra=sum(len(s-(c|r)) for _,(c,r,s) in valid))
    return d

def make():
    m.lock()
    src=HERE.parents[2]/'data/historical/validation_fresh.json'
    if m.digest(src)!='a823398fd9bad53f97599a2109e7f09e85360ab180102f8a8fc63bbea9355259' or m.digest(Path(m.__file__))!='565c61a8be90ed4dde39c1aa08d0db826593fe01ea22a48e6ca0d0f5e43ba70f':
        raise ValueError('Unexpected public data or scorer')
    panels,doc=m.load(src)
    contexts={x['footprint_id']:x['setting'] for x in doc['footprints']}
    sections={}
    for minimum,sign,tag in [(1,1,'all_active'),(1,-1,'reversed_ties'),(2,1,'two_reports')]:
        rows=[]
        for p in panels:
            h=deque(p.observations[:24],maxlen=24)
            for t in range(24,36):
                now=p.observations[t]
                n,q=queues(h,now,p.name,p.calendar[t],minimum,sign)
                if minimum==1:
                    with patch.object(m,'BUDGET',2):
                        ref=m.decide(h,now,p.name,p.calendar[t])
                    if any(a!=ref[method,sign] for a,method in zip(q,['count','recurrence','seasonal'])):
                        raise ValueError('Queue mismatch')
                rows.append((p.category,contexts[p.area],n,q))
                h.append(now)
        sections[tag]={g:stats([(n,q) for c,s,n,q in rows if g in ('overall',c,s)]) for g in
                       ['overall','burglary','vehicle-crime','city','suburban','rural']}
    return dict(views=sections,sha256=m.digest(Path(__file__)),source=m.digest(src),scorer=m.digest(Path(m.__file__)))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    x=make()
    dst=HERE/'aggregate.json'
    content=json.dumps(x,sort_keys=True,indent=2)+'\n'
    if parser.parse_args().check:
        if content!=dst.read_text():
            raise SystemExit('Unexpected results')
    else:
        dst.write_text(content)
    for k,v in x['views'].items():
        print(k,v['overall'])
        print({g:[r['at_least_eight'],r['steps'],r.get('identical_primary'),r.get('mean_with_audit')] for g,r in v.items()})
    print(x['views']['all_active']['burglary'])
