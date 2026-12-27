"""Planted victim queries on the v0.5.0 spatial graphs, plus archive revisits.

Run python -B -m stats.research6 to regenerate with the temporal evaluation.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import itertools
import json
from math import comb
from pathlib import Path
import random
from statistics import median

from stats import spatial_benchmark as sb

BUDGETS = (1, 3, 5)
RULES = ('chronological', 'distance', 'displaced')
LAGS = (2, 1, 0)
ENGINE = json.loads((sb.ROOT / 'results/spatial_benchmark.json').read_bytes())['scorer_sha256']


def chances(scores, truth):
    """Probability of one or more sibling hits under uniform ordering of exact ties."""
    if len(scores) != len(truth):
        raise ValueError('Expected one hidden truth label per candidate')
    first = min((s for s, linked in zip(scores,truth) if linked), default=None)
    if first is None:
        return [Fraction()] * len(BUDGETS)
    better = sum(s < first for s in scores)
    tied = sum(s == first for s in scores)
    positives = sum(s == first and linked for s, linked in zip(scores, truth))
    result = []
    for budget in BUDGETS:
        slots = min(tied, max(0, budget-better))
        result.append(1 - Fraction(comb(tied-positives,slots), comb(tied,slots)))
    return result


def order(rows, query, rings):
    """Inputs only contain candidate age in months and a published point key."""
    bands = {q:i for i,ring in enumerate(rings[query], 1) for q in ring}
    bands[query] = 0
    return [(bands.get(point,4), age) for age,point in rows]


def last_query(panel, start, injected, series, key, history):
    """Select the last retained member and hide its row. Use every candidate in scope."""
    times = [i for i, rows in enumerate(injected) if any(x[1]==series for x in rows)]
    if not times:
        return dict(retained=0)
    t = max(times)
    latest = [j for j,(_,s) in enumerate(injected[t]) if s==series]
    choice = random.Random(sb.seed('query-anchor',*key,series)).choice(latest)
    point = injected[t][choice][0]
    graph = panel['rings']
    shifted = next((q for ring in graph[point] for q in ring if q in history),None)
    if shifted is None or shifted==point:
        raise ValueError('No distinct historical neighbour available for paired displacement')
    rows, truth = [], []
    for age in range(3):
        for p in panel['counts_by_month'][start+t-age]:
            rows.append((age,p))
            truth.append(False)
        if age<=t:
            for j,(p,s) in enumerate(injected[t-age]):
                if age==0 and j==choice:
                    continue
                rows.append((age,p))
                truth.append(s==series)
    # Candidate ordering never receives the labels, a roster of planted points or future counts.
    scores = {'chronological':[age for age,p in rows],
              'distance':order(rows,point,graph),
              'displaced':order(rows,shifted,graph)}
    return dict(retained=1+sum(truth), candidates=len(rows),
                methods={rule:chances(scores[rule],truth) for rule in RULES})


def summary(rows):
    issued = [r for r in rows if r['retained']]
    eligible = sum(r['retained']>=2 for r in rows)
    def pct(hits,n):
        return round(float(100*hits/n),5) if n else None
    out = dict(planned=len(rows), zero_retained=len(rows)-len(issued),
               one_retained=len(issued)-eligible, queries=len(issued),
               sibling_visible=eligible, retained=sum(r['retained'] for r in rows),
               median_candidates=median([r['candidates'] for r in issued]) if issued else None,
               by_budget={})
    for i,k in enumerate(BUDGETS):
        hits = {m:sum((r['methods'][m][i] for r in issued), Fraction()) for m in RULES}
        out['by_budget'][str(k)] = {
            'opened':sum(min(r['candidates'],k) for r in issued),
            'at_most_budget':sum(r['candidates']<=k for r in issued),
            'methods':{m:dict(expected_hits=round(float(h),6),
                              pct_of_all=pct(h,len(rows)),
                              pct_of_queries=pct(h,len(issued)),
                              pct_if_sibling_visible=pct(h,eligible),
                              difference_vs_time_pp=pct(h-hits['chronological'],len(rows)))
                       for m,h in hits.items()}}
    return out


def tests():
    # Average over all permutations independently on a tiny example.
    scores=[0,1,1,1,1,2]
    truth=[False,False,True,True,False,True]
    brute=[sum(any(truth[i] for i in sorted(order,key=scores.__getitem__)[:k])
               for order in itertools.permutations(range(6))) for k in BUDGETS]
    assert chances(scores,truth)==[Fraction(n,720) for n in brute]
    assert chances([],[])==[0,0,0]
    assert chances([0],[False])==[0,0,0]
    assert chances([0],[True])==[1,1,1]
    # Future reports and a report three months ago cannot enter this query.
    panel={'rings':[[[1],[],[]],[[0],[],[]]],'counts_by_month':[[] for _ in range(36)]}
    injected=[[(0,0),(1,1)],[],[]]
    q=last_query(panel,24,injected,0,('test',),{0,1})
    assert q['candidates']==1 and q['retained']==1 and not any(q['methods']['distance'])
    panel['counts_by_month'][25]=[1]*30
    panel['counts_by_month'][21]=[0]*50
    assert q==last_query(panel,24,injected,0,('test',),{0,1})
    assert last_query(panel,24,[[],[],[]],0,('test',),{0,1})=={'retained':0}


def planned(groups, key, thin):
    """Recover scheduled slots before thinning by repeating the v0.5 RNG calls.

    Each query is drawn from a separate random stream with no dependence on
    timing, visibility, point placement or any ranking error.
    """
    chosen = [random.Random(sb.seed('immediate-member', *key, j)).randrange(8)
              for j in range(2)]
    rng = random.Random(sb.seed('plants', *key))
    order = groups.copy()
    rng.shuffle(order)
    left = order[0]
    right = next(g for g in order[1:] if set(left).isdisjoint(g))
    thinning = random.Random(sb.seed('query-thinning', *key))
    slots = []
    for group in (left, right):
        points = list(group) * 2
        rng.shuffle(points)
        events = []
        for point in points:
            month = rng.randrange(3)
            retained = rng.random() < .8
            visible = retained and (not thin or thinning.random() < .25)
            events.append((month, point, visible))
        slots.append((group[0], events))
    # Check each individual surviving draw against both upstream scorers.
    draws = sb.components(groups,key)
    if thin:
        fresh = random.Random(sb.seed('query-thinning', *key))
        draws = [(a, [x for x in xs if fresh.random()<.25]) for a,xs in draws]
    assert [(a,[(m,p) for m,p,ok in xs if ok]) for a,xs in slots] == draws
    return slots, chosen


def schedule(slots, dispersion):
    return [[(month, anchor if dispersion==1 else point, visible)
             for month,point,visible in events] for anchor,events in slots]



def query_rows(panel, start, events, j, slot, lag, size):
    """Only visible rows in the three available months. Never include the query."""
    query_month, point, _ = events[j][slot]
    cutoff = query_month-lag
    rows, labels = [], []
    for age in range(3):
        month = cutoff-age
        idx = start + month
        if not 0 <= idx < 36:
            raise ValueError('Incomplete monthly background')
        for p in panel['counts_by_month'][idx]:
            rows.append((age, p))
            labels.append(False)
        for series, items in enumerate(events):
            for member,(t,p,ok) in enumerate(items):
                if series == j and (member-slot) % 8 >= size:
                    continue
                if t == month and ok and (series,member) != (j,slot):
                    rows.append((age,p))
                    labels.append(series==j)
    return rows, labels, point, start+cutoff


def compare(panel, start, events, j, slot, lag, size, history):
    rows, labels, point, end = query_rows(panel, start, events, j, slot, lag, size)
    prior = Counter(p for m in panel['counts_by_month'][end-20:end-2] for p in m)
    rings = panel['rings']
    shift = next((x for ring in rings[point] for x in ring if x in history), None)
    if shift is None or shift == point:
        raise ValueError('Missing historical neighbour')
    distance = order(rows, point, rings)
    # Resolve frequency penalties before looking at any truth labels.
    scores = {'chronological':[age for age,p in rows], 'distance':distance,
              'displaced':order(rows,shift,rings),
              'frequency':[(d, age, prior[p]) for (d,age),(_,p) in zip(distance,rows)]}
    restricted = [i for i,((d,_),(_,p)) in enumerate(zip(distance,rows)) if d<=1 and prior[p]<=2]
    restricted_scores = [distance[i] for i in restricted]
    restricted_truth = [labels[i] for i in restricted]
    probabilities = {m:chances(s, labels) for m,s in scores.items()}
    probabilities['restricted'] = chances(restricted_scores, restricted_truth)
    return dict(visible=any(labels), count=len(rows), restricted=len(restricted),
                probabilities=probabilities, area=panel['label'], setting=panel['setting'],
                category=panel['category'])


def snapshot(rows, budgets=BUDGETS):
    n = len(rows)
    ceiling = sum(r['visible'] for r in rows)
    out = dict(attempts=n, visible=ceiling, any_candidates=sum(bool(r['count']) for r in rows),
               restricted_issued=sum(bool(r['restricted']) for r in rows), by_budget={})
    for k in budgets:
        i = BUDGETS.index(k)
        hits = {m:sum(float(r['probabilities'][m][i]) for r in rows)
                for m in rows[0]['probabilities']}
        assert all(0 <= v <= ceiling + 1e-9 for v in hits.values())
        out['by_budget'][str(k)] = {
            'pct':{m:round(h*100/n, 5) for m,h in hits.items()},
            'opened':sum(min(k,r['count']) for r in rows),
            'restricted_opened':sum(min(k,r['restricted']) for r in rows)}
    return out


def by_area(rows):
    areas = sorted({r['area'] for r in rows})
    grouped = {a:snapshot([r for r in rows if r['area']==a], (3,)) for a in areas}
    omitted = [snapshot([r for r in rows if r['area']!=a], (3,)) for a in areas]
    estimates = [g['by_budget']['3']['pct']['distance'] for g in omitted]
    return dict(by_area=grouped, leave_one_area_out=[min(estimates),max(estimates)])


def replay(data, thin):
    retrospective = []
    buckets = {(size,lag):[] for size in (1,2,4,8) for lag in LAGS}
    support = []
    for panel in data['panels']:
        months = panel['counts_by_month']
        history = {point for row in months[:24] for point in row}
        groups, audit = sb.anchors(months, panel['rings'])
        support.append({'support':audit, 'setting':panel['setting']})
        if not groups:
            raise ValueError('Missing historical support')
        for start, rep in itertools.product(range(24,34),range(3)):
            key = (panel['force'],panel['category'],start,rep)
            slots, chosen = planned(groups, key, thin)
            for d in (1,4):
                events = schedule(slots, d)
                injected = [[(p,j) for j,items in enumerate(events) for month,p,visible in items
                             if visible and month==t] for t in range(3)]
                for j in range(2):
                    retrospective.append(last_query(panel,start,injected,j,key,history))
                    for (size, lag), rows in buckets.items():
                        rows.append(compare(panel,start,events,j,chosen[j],lag,size,history))
    out = dict(retrospective=summary(retrospective), support=sb.support(support),
               support_by_setting={s:sb.support([r for r in support if r['setting']==s])
                                   for s in sb.SETTINGS}, immediate={})
    for (size, lag), rows in buckets.items():
        roll = snapshot(rows)
        if size == 8:
            roll.update(by_area(rows))
            for field in ('setting', 'category'):
                roll['by_'+field] = {x:snapshot([r for r in rows if r[field]==x], (3,))
                                     for x in sorted(set(r[field] for r in rows))}
        out['immediate'].setdefault(str(size), {})[str(lag)] = roll
        if size == 1:
            assert roll['visible']==0
        assert roll['attempts']==1440
    # Same seeds and planted draws as the archived exploratory eight-member analysis.
    checks = [(194,13.03798),(528,35.00369),(874,58.16782)] if thin else [
        (462,31.51146),(912,62.14489),(1388,95.27604)]
    for lag, (n,p) in zip(LAGS, checks):
        row = out['immediate']['8'][str(lag)]
        assert row['visible']==n and row['by_budget']['3']['pct']['distance']==p
    return out


def archive_recheck():
    """Replay a prospective request to recheck known public places, without storing keys."""
    files = sorted((sb.ROOT/'data/historical/vintages').glob('*.json'))
    files = [p for p in files if '2025-11' <= p.stem <= '2026-10']
    if len(files)!=12:
        raise ValueError('Expected one vintage per month')
    captures = [json.loads(p.read_bytes()) for p in files]
    by_release = []
    for prev, curr in zip(captures, captures[1:]):
        a, b = prev['source']['month'], curr['source']['month']
        before, after = prev['providers'], curr['providers']
        totals = Counter(panels=0, withheld=0, places=0, new_at_place=0, prior_revised=0)
        for provider in before:
            old = before[provider].get(a)
            old_again = after[provider].get(a)
            new = after[provider].get(b)
            # Use only complete local files including the month being rechecked.
            baseline = median(row['rows'] for row in before[provider].values() if row)
            if any(not z or z.get('rows',0)<.35*baseline for z in (old, old_again, new)):
                totals['withheld'] += 2
                continue
            for category in ('burglary','vehicle-crime'):
                first = old['counts'][category]
                revised = old_again['counts'][category]
                fresh = new['counts'][category]
                totals['panels']+=1
                totals['places']+=len(first)
                totals['new_at_place']+=len(first.keys() & fresh.keys())
                totals['prior_revised']+=sum(first[k]!=revised.get(k,0) for k in first)
        by_release.append(dict(from_month=a, to_month=b, **totals))
    return dict(by_release=by_release,
                totals={k:sum(r[k] for r in by_release)
                        for k in ('panels','withheld','places','new_at_place','prior_revised')},
                sources={p.stem:sb.digest(p.read_bytes()) for p in files})


def build():
    tests()
    if sb.digest(sb.INPUT.read_bytes())!=sb.INPUT_SHA or sb.digest(Path(sb.__file__).read_bytes())!=ENGINE:
        raise ValueError('Expected v0.5.0 spatial inputs and scorer')
    data=json.loads(sb.INPUT.read_bytes())
    return dict(input_sha256=sb.INPUT_SHA, spatial_engine_sha256=ENGINE,
                seed=sb.SEED, areas=6, panels=12, background_reports=8855,
                budgets=list(BUDGETS), primary=replay(data, False), thin=replay(data, True),
                revisit=archive_recheck())
