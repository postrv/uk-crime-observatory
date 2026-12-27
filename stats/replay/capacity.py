"""How much representation and workload do different review designs buy?"""
import argparse
from collections import Counter
from functools import lru_cache
import json
from math import comb
from pathlib import Path
import random
from statistics import median

import monthly_replay as m

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "data/historical/validation_fresh.json"
WIDTHS = (1, 2, 3, 6, 12)
SEED = 93551
DRAWS = 1000
BLOCKS = 40
SCENARIOS = {
    # probability of an underlying signal in the count-only and pair-only slots,
    # probability of corroboration if present, and cost per packet in minutes.
    "equal": (.10, .10, .80, .80, 30),
    "higher_yield": (.10, .16, .80, .80, 30),
    "recording_gap": (.10, .10, .60, .95, 30),
    "long_reviews": (.10, .16, .80, .80, 60),
}


def windows(rows, width, minimum):
    if len(rows) % width:
        raise ValueError("Need complete disjoint windows")
    return [sum(n >= minimum for n in sum(rows[i:i+width], Counter()).values())
            for i in range(0, len(rows), width)]


def choose_width(train, minimum):
    if len(train) != 24:
        raise ValueError("Training must be the first 24 months")
    for w in WIDTHS:
        if median(windows(train, w, minimum)) >= 8:
            return w
    return 12


def pooling(panels, settings, minimum, adapt):
    out = {}
    for group in ['all','city','suburban','rural','burglary','vehicle-crime']:
        counts = Counter()
        periods = decisions = covered = reports = available = 0
        for p in panels:
            if group not in ('all', settings[p.area], p.category):
                continue
            w = choose_width(p.observations[:24], minimum) if adapt else 1
            counts[str(w)] += 1
            rows = p.observations[24:]
            for i,n in enumerate(windows(rows,w,minimum)):
                volume = sum(sum(row.values()) for row in rows[i*w:(i+1)*w])
                periods += 1
                reports += volume
                if n >= 8:
                    decisions += 1
                    covered += w
                    available += volume
        out[group] = dict(widths=dict(counts), periods=periods, eligible_periods=decisions, eligible_months=covered,
                          months=sum(counts.values())*12, reports=reports,
                          reports_in_eligible_periods=available)
    return out


@lru_cache(None)
def discordant_p(left,right):
    # Exact two-sided sign test conditional on unequal outcomes in independent blocks.
    n = left+right
    return min(1.,2*sum(comb(n,i) for i in range(min(left,right)+1))/2**n)


def design(n_methods, rng, prob, loss):
    if n_methods not in (2,3):
        raise ValueError('Compare two or three queues')
    pc, pr, ec, er, minutes = prob
    won = lost = missing = unresolved = total_time = positives = 0
    for _ in range(BLOCKS):
        # One common rank, one unique rank per method. Eight residual candidates.
        # A third-method choice re-enters the audit population in the two-queue design.
        u = rng.random()
        keys = [rng.random() for _ in range(9)]
        draws = [(rng.random(),rng.random(),rng.random(),rng.random()) for _ in range(12)]
        first = n_methods+1
        audits = sorted(range(first,12),key=lambda i:keys[i-3])[:2]
        selected = [*range(first), *audits]
        signal = {}
        for i in selected:
            a,b,c,d = draws[i]
            present = a < (pr if i==2 else pc if i < 4 else .02)
            visible = b < (er if i==2 else ec if i==1 else .80)
            # Missingness with identical marginal probability, clustered or independent.
            if (u if loss=="clustered" else c) < (.005 if loss!="complete" else 0):
                missing += 1
                continue
            unresolved += int(present and not visible)
            signal[i] = present and visible
            total_time += round(minutes*(.6+.8*d)) + 15*present
            if i in audits:
                positives += int(signal[i])
        if 1 in signal and 2 in signal:
            won += int(signal[2] and not signal[1])
            lost += int(signal[1] and not signal[2])
    # Missing work withholds the comparison. Uncorroborated signals remain
    # unresolved and receive no confirmation in this evidence-yield estimand.
    return total_time, missing, unresolved, positives, won, lost


def simulate(n_methods, scenario, loss, draws=DRAWS):
    rng=random.Random(SEED)
    records=[design(n_methods,rng,SCENARIOS[scenario],loss) for _ in range(draws)]
    done=[r for r in records if not r[1]]
    hours=[r[0] for r in done]
    return dict(draws=draws, complete=len(done), packets=BLOCKS*(n_methods+3),
                median_hours=round(median(hours)/60,2) if hours else None,
                median_unresolved=median(r[2] for r in done) if done else None,
                mean_audit_confirmations=round(sum(r[3] for r in done)/len(done),3) if done else None,
                median_discordances=median(r[4]+r[5] for r in done) if done else None,
                positive_flags=sum(a>b and discordant_p(a,b)<=.05 for *_,a,b in done),
                negative_flags=sum(a<b and discordant_p(a,b)<=.05 for *_,a,b in done))


def build():
    panels,doc=m.load(SOURCE)
    settings={v["footprint_id"]:v["setting"] for v in doc["footprints"]}
    groups={str(minimum):{mode:pooling(panels,settings,minimum,mode=="adaptive")
                         for mode in ("fixed","adaptive")} for minimum in (1,2)}
    sim={scenario:{loss:{str(n):simulate(n,scenario,loss) for n in (2,3)}
                   for loss in ('complete','independent','clustered')} for scenario in SCENARIOS}
    return dict(source_sha256=m.digest(SOURCE),engine_sha256=m.digest(Path(__file__)),
                pooling=groups,simulations=sim,assumptions=SCENARIOS,
                seed=SEED,blocks=BLOCKS,draws=DRAWS)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    dest=HERE/'capacity.json'
    payload=json.dumps(build(),sort_keys=True,indent=2,allow_nan=False)+'\n'
    check=parser.parse_args().check
    if check:
        if payload!=dest.read_text():
            raise SystemExit("Capacity study changed")
    else:
        dest.write_text(payload)
    print('Capacity study verified' if check else 'Capacity study saved')
