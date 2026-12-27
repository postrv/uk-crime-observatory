"""Five forward annual assessments with disjoint force calibration and assessment.

No evidence about offender linkage. No access to the locked prospective study.
"""
from __future__ import annotations

from collections import defaultdict
from itertools import product
import math

import numpy as np

from pipeline.nations_v6 import DISTRICT_ALIASES
from stats import temporal_benchmark as tb

METHODS = ('seasonal', 'pooled', 'adaptive')
YEARS = tuple(range(2022, 2027))
DRAWS = 512
SEED = 70627


def panel():
    original = tb.load_panel()
    names = {}
    for name, f in original.area_forces.items():
        key = DISTRICT_ALIASES.get(name, name)
        if names.setdefault(key, f) != f:
            raise ValueError('Conflicting primary forces after harmonisation')
    tables = {}
    for cat, source in original.by_category.items():
        table = source.rename(index=DISTRICT_ALIASES).groupby(level=0).sum(min_count=1)
        assert source.sum().sum() == table.sum().sum()
        tables[cat] = table
    assert len(names) == 317
    return tb.Panel(tables, original.forces, names)


def peers(train, donor):
    """Derive at most one neighbour per outside force from the training period."""
    delta = abs(np.log(train.train.sum(axis=1)[:, None]+.5)
                - np.log(donor.train.sum(axis=1)[None, :]+.5))
    out = []
    for i, ranked in enumerate(np.argsort(delta.round(11), kind='stable')):
        used = {train.providers[i]}
        picked = []
        for j in ranked:
            if donor.providers[j] in used:
                continue
            picked.append(j)
            used.add(donor.providers[j])
            if len(picked) == tb.N_PEERS:
                break
        if len(picked) != tb.N_PEERS:
            raise ValueError('Too few historical providers')
        out.append(picked)
    return np.array(out)


def dispersion(y, days):
    """Same-month pair differences with Poisson sampling noise removed."""
    a, b = y[:, 12:], y[:, :-12]
    adj = days[12:] / days[:-12]
    num = np.sum((a-b*adj)**2 - (a+b*adj**2), axis=1)
    den = np.sum(a**2-a + adj**2*(b**2-b), axis=1)
    return np.clip(num / np.maximum(den,1), 0, 1)


def predict(train, donor, exposure):
    # Only .train and .providers may affect the forecasts.
    if len(exposure)!=42 or train.train.shape[1]!=30 or donor.train.shape[1]!=30:
        raise ValueError('Invalid training calendar')
    phase = np.arange(-30,0) % 12
    def count(x):
        return np.stack([x[:,phase==i].sum(axis=1) for i in range(12)], axis=1)
    hist, other = train.train, donor.train
    totals = hist.sum(axis=1, keepdims=True)
    donor_totals = other.sum(axis=1, keepdims=True)
    if np.any(totals<=0) or np.any(donor_totals<=0):
        raise ValueError('Incomplete training history')
    index = peers(train,donor)
    other_mix = (count(other)/donor_totals)[index].mean(axis=1)
    calendar = exposure[30:]/count(exposure[None,:30])
    seasonal = count(hist)*calendar
    pooled = (count(hist)+tb.PRIOR*other_mix)*calendar*totals/(totals+tb.PRIOR)

    # Partially update the level to the last 12 months, retaining the seasonal shape.
    latest = (hist[:,-12:]*exposure[30:]/exposure[18:30]).sum(axis=1, keepdims=True)
    scale = latest/pooled.sum(axis=1, keepdims=True)
    adaptive = pooled * (.5+.5*scale)
    alpha = (.5*dispersion(hist, exposure[:30]) +
             .5*np.median(dispersion(other, exposure[:30])[index], axis=1))
    zero = np.zeros(len(hist))
    return {'seasonal':(seasonal, zero), 'pooled':(pooled, zero), 'adaptive':(adaptive, alpha)}


def roll(x):
    return x[...,2:] + x[...,1:-1] + x[...,:-2]


def quantile(x, p):
    values = np.sort(x.ravel())
    if len(values) < tb.MIN_CAL or not np.isfinite(values).all():
        raise ValueError('Insufficient calibration')
    return values[min(len(values),math.ceil((len(values)+1)*p))-1]


def scale(mu, alpha, window=False):
    variance = mu + alpha[:,None]*mu**2
    return np.sqrt((roll(variance) if window else variance)+.5)


def fit_limits(sample, forecast, method):
    mu, alpha = forecast
    sparse = sample.train.mean(axis=1)<tb.LOW_VOLUME
    m = (sample.follow - mu)/scale(mu, alpha)
    t = roll(sample.follow - mu)/scale(mu, alpha, True)
    out = []
    for low in (False,True):
        use = (sparse==low) & sample.valid
        native = int(use.sum())
        if native < tb.MIN_CAL:
            use = sample.valid
        if method=='adaptive':
            q = [quantile(-m[use],.95), quantile(m[use],.95),
                 quantile(-t[use].min(axis=1),.95),quantile(t[use].max(axis=1),.95)]
        else:
            q = [quantile(abs(m[use]),.9)]*2 + [quantile(abs(t[use]).max(axis=1),.9)]*2
        if min(q)<=0:
            raise ValueError('Invalid interval or alert threshold')
        out.append([*q, native, int(use.sum())])
    return np.array(out)


def first(z):
    direction, position = tb.first(z, np.ones(len(z)))
    return direction.astype(int), position


def scaled_windows(y, mu, width, lo, hi):
    z = roll(y-mu) / width
    return z / np.where(z>=0, hi[:,None], lo[:,None])


def evaluate(sample, forecast, limits, calibration=False):
    take = sample.valid
    y = sample.follow[take]
    mu, alpha = (v[take] for v in forecast)
    sparse = sample.train[take].mean(axis=1)<tb.LOW_VOLUME
    mp, mm, lo, hi, _, _ = limits[sparse.astype(int)].T
    width = scale(mu, alpha, True)
    base = scaled_windows(y,mu,width,lo,hi)
    maximum = np.max(np.abs(base),axis=1)
    if calibration:
        return maximum
    sigma = scale(mu,alpha)
    lower = np.maximum(0,np.ceil(mu-mp[:,None]*sigma-1e-10))
    upper = np.floor(mu+mm[:,None]*sigma+1e-10)
    score = upper-lower + 20*(np.maximum(lower-y,0) + np.maximum(y-upper,0))
    coverage = ((y>=lower)&(y<=upper)).mean(axis=1)
    out = dict(mae=np.mean(abs(y-mu),axis=1), coverage=coverage, interval_score=score.mean(axis=1),
               width=(upper-lower).mean(axis=1), flags=maximum>1+1e-10)
    out["peak_base"] = strongest(base)
    for scenario, label, sign in (('persistent_up','rise',1), ('persistent_down','fall',-1),
                                  ('reporting_delay','delayed',0)):
        altered = scaled_windows(tb.inject(y,scenario), mu,width,lo,hi)
        window = slice(1,10) if sign else slice(1,5)
        before, _ = first(base[:,window])
        after, j = first(altered[:,window])
        if sign:
            out['peak_'+label] = strongest(altered)
            out[label+'_correct'] = after==sign
            out[label+'_opposite'] = after==-sign
            out[label+'_additional'] = (after==sign) & (before!=sign)
            out[label+'_delay'] = np.where(after==sign,j,-1)
        else:
            out['delay_extra'] = (before==0) & (after!=0)
    return out, maximum, dict(train=sample.train[take], mu=mu, width=width, lo=lo, hi=hi)


def aligned_draws(length, year):
    """Same source dates for the whole panel. Enumerate all 3/6-month paths."""
    phase = (np.arange(0,12,length)+30)%12
    pools = [np.arange(p,30,12) for p in phase]
    if length == 1:
        random = np.random.default_rng(SEED+year)
        indices = np.stack([random.choice(v, DRAWS) for v in pools], axis=1)
    elif length in (3,6):
        indices = np.asarray(list(product(*pools)))
    else:
        raise ValueError('Only 1, 3 or 6 months supported')
    expanded = (indices[:,:,None]+np.arange(length)).reshape(len(indices),12)
    assert expanded.max()<30 and (expanded%12==(30+np.arange(12))%12).all()
    return expanded


def simultaneous(test, districts, cutoffs, days, year):
    """Conditional stress test with fixed forecasts and common calendar blocks."""
    data = {k:np.concatenate([s[k] for s in test]) for k in test[0]}
    _, group = np.unique(districts, return_inverse=True)
    by_group = np.argsort(group,kind='stable')
    starts = np.r_[0,1+np.nonzero(np.diff(group[by_group]))[0]]
    train = data['train']/days[None,:30]
    means = {}
    for length in (1,3,6):
        paths = aligned_draws(length,year)
        values = []
        for i in range(0, len(paths),16):
            index = paths[i:i+16]
            y = np.floor(train[:,index].transpose(1,0,2)*days[None,None,30:]+.5)
            z = scaled_windows(y,data['mu'],data['width'],data['lo'],data['hi'])
            top = np.max(abs(z),axis=2)
            any_hit = np.maximum.reduceat(top[:,by_group],starts,axis=1)
            scan_hit = np.maximum.reduceat((top/cutoffs)[...,by_group],starts,axis=1)
            values.append(np.column_stack([(v>1+1e-10).mean(axis=1) for v in (top,any_hit,scan_hit)]))
        values = np.vstack(values)
        means[str(length)] = dict(draws=len(paths), enumerated=length!=1,
            **{label:dict(pct=round(float(v.mean()*100),4),
                          mc_se_pp=round(float(v.std(ddof=1)*100/math.sqrt(len(v))),4)
                          if length==1 else 0)
               for label,v in zip(('single','any','scan'), values.T)})
    return means



def summarise(frame, idx):
    n = int(idx.sum())
    out = dict(evaluated=n, districts=len(set(frame['district'][idx])),
               forces=len(set(frame['force'][idx])), sparse=int(frame['low'][idx].sum()),
               methods={})
    for name in METHODS:
        d = frame[name]
        result = {}
        for metric, values in d.items():
            if metric.startswith('peak_'):
                continue
            sample = values[idx]
            if metric.endswith('_delay'):
                v = sample[sample>=0]
                result[metric] = float(np.median(v)) if len(v) else None
            elif metric=='coverage' or sample.dtype==bool:
                result[metric+'_pct'] = round(float(sample.mean()*100),4) if n else None
            else:
                result[metric] = round(float(sample.mean()),4) if n else None
        out['methods'][name] = result
    return out


def paired_bootstrap(frame):
    """Keep each force's complete time series together for descriptive resampling."""
    ids, blocks = np.unique(frame['force'],return_inverse=True)
    n = len(ids)
    counts = np.bincount(blocks)
    draws = np.random.default_rng(SEED).integers(0,n,(2000,n))
    denominators = counts[draws].sum(axis=1)
    out = dict(forces=n, draws=len(draws), comparisons={})
    for a,b in (('adaptive','pooled'),('pooled','seasonal')):
        methods = {}
        for metric in ('interval_score','mae','fall_correct','rise_correct','flags'):
            diff = frame[a][metric].astype(float)-frame[b][metric]
            if metric in ('fall_correct','rise_correct','flags'):
                diff *= 100
            totals = np.bincount(blocks,weights=diff)
            estimates = totals[draws].sum(axis=1)/denominators
            lo,hi = np.quantile(estimates,[.025,.975])
            methods[metric] = dict(average=round(float(diff.mean()),5),
                                   low=round(float(lo),5), high=round(float(hi),5))
        out['comparisons'][a+'_minus_'+b] = methods
    return out



def strongest(z):
    """Signed peak ending in months 4 to 12. First ending month breaks a time tie."""
    scores = z[:,1:].round(10)
    return scores[np.arange(len(z)), np.abs(scores).argmax(axis=1)]


def fixed_workload(frame, draws=128):
    """Identical pseudo-event allocation and review slots across all methods."""
    rng = np.random.default_rng(SEED+532)
    totals = {m:dict(correct=0., wrong=0., unchanged=0., rises=0., falls=0.) for m in METHODS}
    slots = up = down = 0
    for year in YEARS:
        idx = frame['year']==year
        n = int(idx.sum())
        budget = n//10
        # Draw exactly floor(n/20) of each direction. All remaining rows stay unchanged.
        per_sign = n//20
        scenarios = {m:np.stack([frame[m]['peak_'+k][idx] for k in ('base','rise','fall')])
                     for m in METHODS}
        for _ in range(draws):
            chosen = rng.permutation(n)
            which = np.zeros(n,int)
            which[chosen[:per_sign]] = 1
            which[chosen[per_sign:2*per_sign]] = 2
            truth = np.array([0,1,-1])[which]
            up += per_sign
            down += per_sign
            slots += budget
            for method, scores in scenarios.items():
                signed = scores[which,np.arange(n)]
                threshold = np.partition(abs(signed),n-budget)[n-budget]
                above = abs(signed)>threshold
                tied = abs(signed)==threshold
                credit = above.astype(float)
                credit[tied] = (budget-above.sum())/tied.sum()
                x = totals[method]
                x['correct'] += credit[truth*signed>0].sum()
                x['wrong'] += credit[truth*signed<0].sum()
                x['unchanged'] += credit[truth==0].sum()
                x['rises'] += credit[(truth==1)&(signed>0)].sum()
                x['falls'] += credit[(truth==-1)&(signed<0)].sum()
                assert abs(credit.sum()-budget)<1e-8 and threshold>0
    out = {}
    for method,d in totals.items():
        out[method] = {k+'_pct':round(float(v*100/slots),4)
                       for k,v in d.items() if k not in ('rises','falls')}
        out[method].update(rise_recall_pct=round(float(d['rises']*100/up),4),
                           fall_recall_pct=round(float(d['falls']*100/down),4))
    return dict(methods=out, draws=draws, reviews_per_draw=slots//draws,
                additions_per_direction_per_draw=up//draws)



def build():
    p = panel()
    split = tb.force_split(p.area_forces.values())
    groups = [sorted(n for n,f in p.area_forces.items() if f in g) for g in split.values()]
    blocks, info = [], {}
    eligible = defaultdict(int)
    for year in YEARS:
        dates = tb.months(year,10,54)
        exposure = [tb.days(dates[:42]),tb.days(dates[12:])]
        audit, tests, districts, cutoffs = [], [], [], []
        for donors, targets in (groups, groups[::-1]):
            cal_max = defaultdict(float)
            prepared = []
            checks = {}
            for category in tb.OFFENCES:
                cal = tb.extract(p, donors, category, dates[:42])
                pool = tb.extract(p, donors, category, dates[12:])
                assessment = tb.extract(p, targets, category, dates[12:])
                assert not set(assessment.providers) & set(pool.providers)
                eligible[category,year] += len(assessment.names)
                historic = predict(cal,cal,exposure[0])
                forecasts = predict(assessment,pool,exposure[1])
                meta = dict(calibration_complete=int(cal.valid.sum()), training=len(assessment.names),
                            evaluated=int(assessment.valid.sum()), donor_training=len(pool.names))
                limits = {m:fit_limits(cal,historic[m],m) for m in METHODS}
                meta['volume_bins'] = limits['pooled'][:,4:].astype(int).tolist()
                checks[category] = meta
                maximum = evaluate(cal,historic['pooled'],limits['pooled'],True)
                for district,z in zip(np.array(cal.names)[cal.valid],maximum):
                    cal_max[district] = max(cal_max[district], float(z))
                prepared.append((assessment,forecasts,limits,category))

            cutoff = max(1.,float(quantile(np.array(list(cal_max.values())), .90)))
            audit.append(dict(calibration_districts=len(cal_max), scan_cutoff=round(cutoff,6),
                              trained_in=sorted(set(p.area_forces[n] for n in donors)),
                              assessed_in=sorted(set(p.area_forces[n] for n in targets)), by_category=checks))
            for assessment, forecasts, limits, category in prepared:
                keep = assessment.valid
                names = np.array(assessment.names)[keep]
                record = dict(year=np.repeat(year,len(names)), category=np.repeat(category,len(names)),
                              district=names, force=np.array(assessment.providers)[keep],
                              low=assessment.train[keep].mean(axis=1)<tb.LOW_VOLUME)
                for m in METHODS:
                    record[m], maximum, src = evaluate(assessment, forecasts[m], limits[m])
                    if m=='pooled':
                        tests.append(src)
                        districts.extend(names)
                        cutoffs.extend([cutoff]*len(names))
                        record[m]['scan_flags'] = maximum>cutoff+1e-10
                blocks.append(record)
        info[str(year)] = dict(start=dates[42], end=dates[-1], diagnostics=audit,
                               simultaneous=simultaneous(tests,districts,np.array(cutoffs),
                                                         exposure[1],year))

    frame = {k:np.concatenate([r[k] for r in blocks]) for k in
             ('year','category','district','force','low')}
    for m in METHODS:
        frame[m] = {k:np.concatenate([r[m][k] for r in blocks]) for k in blocks[0][m]}
    frame_size = len(p.area_forces)*len(tb.OFFENCES)
    def by_period(year=None):
        mask = frame['year']==year if year else np.ones(len(frame['year']),bool)
        total = summarise(frame,mask)
        total.update(candidates=frame_size*(1 if year else len(YEARS)),
                     eligible=sum(n for (_,y),n in eligible.items() if not year or year==y))
        keys = list(zip(frame['year'][mask],frame['district'][mask]))
        _, group = np.unique([str(y)+'_'+n for y,n in keys], return_inverse=True)
        total['district_years'] = int(group.max()+1)
        for k in ('flags','scan_flags'):
            triggered = np.bincount(group, weights=frame['pooled'][k][mask])>0
            total['any_'+k+'_pct'] = round(float(100*triggered.mean()),4)
            total['any_'+k] = int(triggered.sum())
        total['volumes'] = {key:summarise(frame,mask&(frame['low']==low))
                            for key,low in (('sparse',True),('regular',False))}
        total['categories'] = {cat:dict(summarise(frame,mask&(frame['category']==cat)),
                                      eligible=sum(n for (c,y),n in eligible.items()
                                                   if c==cat and (not year or year==y)),
                                      candidates=len(p.area_forces)*(1 if year else len(YEARS)))
                               for cat in tb.OFFENCES}
        if year:
            total.update(info[str(year)])
        return total

    return dict(years={str(y):by_period(y) for y in YEARS}, overall=by_period(),
                paired=paired_bootstrap(frame), fixed_workload=fixed_workload(frame), areas=len(p.area_forces),
                aliases=DISTRICT_ALIASES, seed=SEED, low_below=tb.LOW_VOLUME)
