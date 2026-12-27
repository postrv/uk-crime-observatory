"""Condition on each injection and average over all independent tie orders."""
from collections import Counter, deque
from fractions import Fraction
import argparse
import itertools
import json
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import monthly_replay as m

DESIGN = '1d08b37255ce5e49d71caff592a749e4bbfaad4ad675d94e3775fa71e44b210d'
ENGINE = '565c61a8be90ed4dde39c1aa08d0db826593fe01ea22a48e6ca0d0f5e43ba70f'
INPUT = 'a823398fd9bad53f97599a2109e7f09e85360ab180102f8a8fc63bbea9355259'
RULES = ['count', 'recent_tie', 'raw_pairs', 'pair_excess']

def prob(scores, target, budget):
    if target not in scores:
        return Fraction(0)
    t = scores[target]
    above = sum(s > t for s in scores.values())
    equal = sum(s == t for s in scores.values())
    return Fraction(max(0, min(budget - above, equal)), equal)

def orders(history, current):
    old = sum(history, Counter())
    prev = history[-1]
    X = sum(current.values())
    D = m.pairs(sum(old.values()) + X)
    N = m.pairs(X) + X * sum(prev.values())
    out = [{} for _ in RULES]
    for point, x in current.items():
        if x <= 0:
            continue
        y = prev[point]
        raw = m.pairs(x+y) - m.pairs(y)
        excess = D * raw - m.pairs(old[point]+x) * N if D else 0
        for rule, val in zip(out, [(x+y,), (x+y, x), (raw,), (excess, raw)]):
            rule[point] = val
    return out

def pool(panel):
    for start, site, size, load in itertools.product(range(10), ('warm','cold'), (4,8), (1,3)):
        added = m.plant(panel, site, size, start, load)
        history = deque(panel.observations[start:start+24], maxlen=24)
        miss = {p: [Fraction(1)] * len(RULES) for p in added}
        cumulative = {p: [] for p in added}
        fixed = {p: [False, False] for p in added}
        for t in range(start, start+3):
            current = panel.observations[t+24].copy()
            current.update({p: row[t] for p, row in added.items() if row[t]})
            scores = orders(history, current)
            def key(p):
                return m.seed('tie', panel.name, panel.calendar[t+24], p)
            for p, row in added.items():
                if m.eligible(row, t):
                    for i, s in enumerate(scores):
                        miss[p][i] *= 1 - prob(s, p, m.BUDGET)
                    for k, s in enumerate((scores[0], scores[-1])):
                        fixed[p][k] |= p in sorted(s, key=lambda q: (s[q],key(q)), reverse=True)[:m.BUDGET]
                cumulative[p].append(tuple(1-v for v in miss[p]))
            history.append(current)
        for p in added:
            yield (panel.area, panel.category, site, cumulative[p], fixed[p])

def group(rows):
    n = len(rows)
    hits = {name: [sum(row[3][month][k] for row in rows) for month in range(3)]
            for k, name in enumerate(RULES)}
    def delta(a,b):
        return round(float(100 * (hits[a][-1] - hits[b][-1]) / n), 6)
    return dict(series=n, by_release={key:[round(float(v),6) for v in vals] for key, vals in hits.items()},
                original_fixed_hits=[sum(row[4][k] for row in rows) for k in range(2)],
                excess_over_recent_pp=delta('pair_excess','recent_tie'),
                excess_over_count_pp=delta('pair_excess','count'),
                successive_pp=[delta(a,b) for a,b in zip(RULES[1:],RULES)])

def run():
    m.lock()
    file = HERE.parents[2]/'data/historical/validation_fresh.json'
    if (m.digest(HERE/'PROTOCOL.md') != DESIGN or m.digest(Path(m.__file__)) != ENGINE
            or m.digest(file) != INPUT or m.BUDGET != 3):
        raise ValueError('Unexpected protocol, engine, input or budget')
    rows = [row for p in m.load(file)[0] for row in pool(p)]
    overall = group(rows)
    if len(rows) != 1920 or overall['original_fixed_hits'] != [1690,1746]:
        raise ValueError('Original monthly replay differs')
    out = dict(design=DESIGN, monthly_engine=ENGINE, source=INPUT, script=m.digest(Path(__file__)),
               overall=overall, order=RULES)
    for i, name in enumerate(('area','category','placement','leave_out')):
        index = i % 3
        out[name] = {v:group([r for r in rows if (r[index]==v) != (i==3)])
                     for v in sorted(set(r[index] for r in rows))}
    return out

if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true')
    args = ap.parse_args()
    out = run()
    path = HERE / 'aggregate.json'
    content = json.dumps(out, indent=2, sort_keys=True) + '\n'
    if args.check:
        if path.read_text() != content:
            raise SystemExit('Unexpected output')
    else:
        path.write_text(content)
    print(out['overall'])
    for col in ('area','category','placement','leave_out'):
        print(col, {v:g['excess_over_recent_pp'] for v,g in out[col].items()})
