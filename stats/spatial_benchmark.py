"""Replay synthetic dispersed series on new public neighbourhood graphs.

Only aggregates leave this module. Ranking uses a two-month report window, a
24-month history and report counts. Insertion labels are held back for scoring.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / 'data/historical/validation_spatial.json'
OUTPUT = ROOT / 'results/spatial_benchmark.json'
DESIGN = ROOT / 'docs/SPATIAL_BENCHMARK.md'
DESIGN_SHA = 'a9339ab42efa72024ef9c7f69f995b21131d25d8f8ed4a192b7823bc806e3aec'
INPUT_SHA = '637c0480c48e61ccac9973781add34e2f8b3526908f33b1a0108c59dd60c4e05'
RADII = (0, 150, 400)
METHODS = ('point', 'm150', 'm400', 'multi')
BUDGETS = (8, 16, 32)
PRIMARY = 16
SETTINGS = ('city', 'suburban', 'rural')
SEED = 20261227


def digest(data: bytes):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=50000)
def seed(*items):
    return int(digest(json.dumps([SEED, *items], separators=(',', ':')).encode())[:16], 16)


def anchors(months, rings):
    """First 24 months only, with a disjoint second four-point group required."""
    historical = {p for row in months[:24] for p in row}
    eligible = {}
    for p in sorted(historical):
        nearest = [q for ring in rings[p] for q in ring if q in historical]
        if len(nearest) >= 3:
            eligible[p] = (p, *nearest[:3])
    groups = [group for group in eligible.values()
              if any(set(group).isdisjoint(other) for other in eligible.values())]
    return groups, dict(historical_points=len(historical), neighbour_support=len(eligible),
                        eligible_points=len(groups))


def components(groups, key):
    """Share coordinates, planned times and thinning across dispersion arms."""
    rng = random.Random(seed('plants', *key))
    order = groups.copy()
    rng.shuffle(order)
    first = order[0]
    second = next(g for g in order[1:] if set(first).isdisjoint(g))
    draws = []
    for group in (first, second):
        places = list(group) * 2
        rng.shuffle(places)
        retained = []
        for point in places:
            month = rng.randrange(3)
            if rng.random() < .8:
                retained.append((month, point))
        draws.append((group[0], retained))
    return draws


def plant(draws, dispersion):
    months = [[], [], []]
    for i, (anchor, events) in enumerate(draws):
        for t, p in events:
            months[t].append((anchor if dispersion == 1 else p, i))
    return months


def pairs(n):
    return n * (n - 1) // 2


@dataclass(frozen=True)
class Packet:
    radius: int
    mask: int
    order: tuple


def candidates(history, previous, current, rings, identity):
    """Report i in previous + current owns bit i. No synthetic labels enter here."""
    prev = len(previous)
    current_mask = ((1 << len(current)) - 1) << prev
    pool = {}
    for i, p in enumerate(previous + current):
        pool[p] = pool.get(p, 0) | (1 << i)
    total = sum(history.values()) + len(current)
    denom = pairs(total)
    numer = pairs(len(current)) + len(current) * prev
    packets = []
    for p in sorted(set(current)):
        mask = 0
        historical = 0
        # A future-only point in the graph has zero volume and no report bits.
        for radius, extra in zip(RADII, ([p], *rings[p][:2])):
            for q in extra:
                mask |= pool.get(q, 0)
                historical += history.get(q, 0)
            cost = mask.bit_count()
            if cost < 2:
                continue
            x = (mask & current_mask).bit_count()
            observed = pairs(cost) - pairs(cost - x)
            # All scores share the same positive denominator within this step.
            excess = denom * observed - numer * pairs(historical + x)
            order = (excess / cost, excess, x, -radius, seed('spatial-tie', *identity, p))
            packets.append(Packet(radius, mask, order))
    return sorted(packets, key=lambda q: q.order, reverse=True), current_mask


def allocate(packets, budget):
    """Fixed ranking and incremental charges for overlapping packets."""
    opened = 0
    used, skipped = [], 0
    for packet in packets:
        extra = packet.mask & ~opened
        if not extra:
            continue
        if (opened | extra).bit_count() > budget:
            skipped += 1
            continue
        opened |= extra
        used.append(packet)
        if opened.bit_count() == budget:
            break
    return used, opened, skipped


def evaluate(selected, opened, previous_n, actual, labels):
    """Credit one packet containing a same-series pair with a current event."""
    credit = 0
    for q in selected:
        for j, truth in enumerate(labels):
            relevant = q.mask & truth
            if relevant.bit_count() >= 2 and (relevant & actual):
                credit |= 1 << j
    work = Counter(opened=opened.bit_count(), packets=len(selected),
                   overlaps=sum(q.mask.bit_count() for q in selected) - opened.bit_count(),
                   older_openings=(opened & ((1 << previous_n) - 1)).bit_count())
    work.update(str(q.radius) for q in selected)
    return credit, work


def replay(p, start, additions, series):
    """Only the incremental three-month span carries workload for planted trials."""
    rows = p['counts_by_month']
    history = Counter(x for month in rows[start-24:start] for x in month)
    previous = rows[start-1]
    prev_labels = [0] * series
    trials = {(budget, method): {'work': Counter(), 'hits': []}
              for budget in BUDGETS for method in METHODS}
    for k, added in enumerate(additions):
        t = start + k
        current = rows[t] + [point for point, _ in added]
        labels = [0] * series
        for i, (_, j) in enumerate(added):
            labels[j] |= 1 << (len(rows[t]) + i)
        all_labels = [prev | (cur << len(previous)) for prev, cur in zip(prev_labels, labels)]
        packets, now = candidates(history, previous, current, p['rings'], (p['force'], p['category'], t))
        plans = {name: [q for q in packets if q.radius == r] for name, r in zip(METHODS, RADII)}
        plans['multi'] = packets
        for key, trial in trials.items():
            budget, method = key
            selected, opened, skipped = allocate(plans[method], budget)
            hits, work = evaluate(selected, opened, len(previous), now, all_labels)
            work['skipped'] = skipped
            trial['work'].update(work)
            trial['hits'].append(hits)
        # Within the 12-step follow-up, the expiring pre-period row is unmodified.
        history.subtract(rows[t-24])
        history.update(current)
        previous, prev_labels = current, labels
    return trials


def aggregate(work, steps, budget):
    return dict(opened=work['opened'], packets=work['packets'], slots=steps*budget,
                candidates_skipped_for_cost=work['skipped'],
                older_openings=work['older_openings'], overlap_openings_avoided=work['overlaps'],
                selected_radii={str(r): work[str(r)] for r in RADII},
                capacity_used=round(work['opened'] / (steps * budget), 6) if steps else None)


def summary(trials, budget):
    n = len(trials) * 2
    methods = {}
    for method in METHODS:
        work = Counter()
        cumulative = [0, 0, 0]
        gains = losses = recover_both = 0
        for s in trials:
            result = s['runs'][budget, method]
            work.update(result['work'])
            base = 0
            for bits in s['runs'][budget, 'point']['hits']:
                base |= bits
            found = 0
            for i, bits in enumerate(result['hits']):
                found |= bits
                cumulative[i] += found.bit_count()
            recover_both += int(found == 3)
            gains += (found & ~base).bit_count()
            losses += (base & ~found).bit_count()
        recovered = cumulative[-1]
        cost = work['opened']
        methods[method] = dict(**aggregate(work, len(trials)*3, budget), recovered=recovered,
                               cumulative=cumulative, both_series_trials=recover_both,
                               gains_vs_point=gains, losses_vs_point=losses,
                               recovery=round(recovered/n, 6) if n else None,
                               delta_pp=round(100*(gains-losses)/n, 5) if n else None,
                               per_100_reports=round(100*recovered/cost, 5) if cost else None,
                               hours_at_5min=round(cost/12, 2), hours_at_15min=round(cost/4, 2))
    return dict(trials=len(trials), series=n, retained_reports=sum(x['retained'] for x in trials), methods=methods)


def support(rows):
    summed = Counter()
    for r in rows:
        summed.update(r['support'])
    return dict(summed, share=round(summed['eligible_points']/summed['historical_points'], 6),
                excluded_panels=sum(r['support']['eligible_points']==0 for r in rows))


def analyse(data):
    trials, supports, controls = [], [], []
    for p in data['panels']:
        groups, eligible = anchors(p['counts_by_month'], p['rings'])
        supports.append(dict(label=p['label'], setting=p['setting'], category=p['category'], support=eligible))
        controls.append(replay(p, 24, [[]]*12, 0))
        if not groups:
            continue
        for start in range(24,34):
            for rep in range(3):
                draws = components(groups, (p['force'],p['category'],start,rep))
                for d in (1,4):
                    added = plant(draws,d)
                    trials.append(dict(area=p['label'],category=p['category'],setting=p['setting'],
                                       dispersion=d,retained=sum(map(len,added)),
                                       runs=replay(p,start,added,2)))
    baselines = {}
    for b in BUDGETS:
        baselines[str(b)] = {method: aggregate(
            sum((row[b,method]['work'] for row in controls), Counter()), 12*len(controls), b)
            for method in METHODS}
    areas = sorted({p['label'] for p in data['panels']})
    groups = {}
    for field, values in [('category',('burglary','vehicle-crime')), ('setting',SETTINGS),
                          ('area',areas),('dispersion',(1,4))]:
        groups['by_'+field] = {str(v): summary([s for s in trials if s[field] == v], PRIMARY) for v in values}
    leave_out = {a:summary([s for s in trials if s['area'] != a], PRIMARY)['methods']['multi']['delta_pp']
                 for a in areas}
    by_budget = {str(b):summary(trials,b) for b in BUDGETS}
    dispersion_curves = {str(d): {str(b): summary([s for s in trials if s['dispersion']==d], b)
                                  for b in BUDGETS} for d in (1, 4)}
    return dict(schema_version='1.0.0', source=data['source'], archive_sha256=data['archive_sha256'],
                input_sha256=INPUT_SHA, design_sha256=DESIGN_SHA, scorer_sha256=digest(Path(__file__).read_bytes()),
                seed=SEED, first_month=data['months'][0], last_month=data['months'][-1],
                areas=len(areas), panels=len(controls), settings=list(SETTINGS),
                background_reports=sum(len(r) for p in data['panels'] for r in p['counts_by_month']),
                radii_m=list(RADII), budgets=list(BUDGETS), primary_budget=PRIMARY,
                support=support(supports), support_by_setting={s:support(
                    [p for p in supports if p['setting']==s]) for s in SETTINGS},
                support_panels=supports, by_budget=by_budget, overall=by_budget[str(PRIMARY)],
                unaltered_workload=baselines, leave_one_area_out_pp=leave_out,
                by_dispersion_and_budget=dispersion_curves,
                notes=['Each trial plants two competing synthetic series. Unaltered reports have no link labels.',
                       'Caps apply to report openings per area, offence and month. A later reread is charged again.',
                       'Single archive vintage. No estimate of real case accuracy, time saved or police performance.'],
                **groups)


def build():
    design = DESIGN.read_bytes().partition(b'## Results')[0]
    if digest(design) != DESIGN_SHA or digest(INPUT.read_bytes()) != INPUT_SHA:
        raise ValueError('Expected the frozen design and pinned public extract')
    return analyse(json.loads(INPUT.read_bytes()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    result = build()
    content = (json.dumps(result, indent=2, sort_keys=True)+'\n').encode()
    if args.check:
        if content != OUTPUT.read_bytes():
            raise SystemExit('Spatial benchmark did not reproduce')
    else:
        OUTPUT.write_bytes(content)
    print('Spatial benchmark', result['overall']['series'], 'planned series,',
          result['overall']['methods']['multi']['delta_pp'], 'percentage points versus point packets')
