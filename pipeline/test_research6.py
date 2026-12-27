"""Small invariants complement the offline exact regeneration in stats.research6."""
from __future__ import annotations
import json
import unittest
import numpy as np

from stats import query6, rolling6, research6
from stats.temporal_benchmark import Slice, days, months


class ResearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads(research6.OUT.read_bytes())

    def test_tied_order_and_anchor_exclusion(self):
        query6.tests()
        # Own row and a rival at the identical point, plus a later member.
        panel={'counts_by_month':[[] for _ in range(36)]}
        events=[[(1,0,True), (2,1,True), (0,0,True)],[(1,0,True)]]
        rows,truth,*_=query6.query_rows(panel,24,events,0,0,0,8)
        self.assertEqual(rows,[(0,0),(1,0)])
        self.assertEqual(truth,[False,True])
        self.assertEqual(query6.query_rows(panel,24,events,0,0,1,8)[1],[True])
        self.assertEqual(query6.query_rows(panel,24,events,0,0,2,8)[1],[])
        self.assertEqual(query6.query_rows(panel,24,events,0,0,0,1)[1],[False])

    def test_detection_is_bounded(self):
        q=self.result['query']
        for key in ('primary','thin'):
            for size,lags in q[key]['immediate'].items():
                last = -1
                for lag in ('2','1','0'):
                    row=lags[lag]
                    self.assertGreaterEqual(row['visible'],last)
                    last=row['visible']
                    if size=='1':
                        self.assertEqual(row['visible'],0)
                    for rule in row['by_budget']['3']['pct']:
                        values=[row['by_budget'][k]['pct'][rule] for k in ('1','3','5')]
                        self.assertEqual(sorted(values),values)
                        self.assertLessEqual(max(values),100*row['visible']/row['attempts']+1e-5)
                    for b in row['by_budget'].values():
                        self.assertLessEqual(b['restricted_opened'],b['opened'])
            self.assertGreater(q[key]['immediate']['1']['0']['restricted_issued'],0)
        self.assertEqual(q['revisit']['totals']['withheld']+q['revisit']['totals']['panels'],132)

    def test_history_and_cross_force_partitions(self):
        hist=rolling6.panel()
        table=hist.by_category
        self.assertEqual(sum(x.loc['Vale of Glamorgan','2023-05'] for x in table.values()),863)
        self.assertNotIn('The Vale of Glamorgan',hist.area_forces)
        summary=self.result['rolling']
        counts=0
        for year, groups in summary['years'].items():
            counts+=groups['evaluated']
            self.assertEqual(groups['start'],f'{int(year)-1}-11')
            self.assertEqual(groups['end'],year+'-10')
            self.assertLessEqual(groups['any_scan_flags'],groups['any_flags'])
            self.assertLessEqual(groups['eligible'],groups['candidates'])
            self.assertLessEqual(groups['evaluated'],groups['eligible'])
            self.assertEqual(groups['evaluated'],sum(x['evaluated'] for x in groups['categories'].values()))
            for fold in groups['diagnostics']:
                self.assertFalse(set(fold['trained_in']) & set(fold['assessed_in']))
                self.assertEqual(len(fold['trained_in'])+len(fold['assessed_in']),43)
            for sim in groups['simultaneous'].values():
                self.assertLessEqual(sim['scan']['pct'],sim['any']['pct'])
        self.assertEqual(counts,summary['overall']['evaluated'])
        for rule in summary['fixed_workload']['methods'].values():
            self.assertAlmostEqual(rule['correct_pct']+rule['wrong_pct']+rule['unchanged_pct'],100,places=3)

    def test_calendar_blocks(self):
        for block,n in ((1,512),(3,36),(6,6)):
            seq=rolling6.aligned_draws(block,2026)
            self.assertEqual(seq.shape,(n,12))
            self.assertLess(seq.max(),30)
            self.assertTrue((seq%12==np.arange(30,42)%12).all())
            self.assertTrue((np.diff(seq.reshape(-1,block),axis=1)==1).all())
        with self.assertRaises(ValueError):
            rolling6.aligned_draws(5,2026)

    def test_peers_and_future_invariance(self):
        providers = [f'p{i//2}' for i in range(20)]
        names = [str(i) for i in range(20)]
        train = np.arange(600).reshape(20,30)+1
        x = Slice(names, providers, train, np.ones((20,12)), np.ones(20,bool))
        y = Slice(names, providers, train, np.full((20,12),9999.), np.zeros(20,bool))
        for i, peers in enumerate(rolling6.peers(x,x)):
            self.assertEqual(len({providers[j] for j in peers} | {providers[i]}),9)
        calendar=days(months(2026,10,42))
        a=rolling6.predict(x,x,calendar)
        b=rolling6.predict(y,y,calendar)
        for method in a:
            for left,right in zip(a[method],b[method]):
                np.testing.assert_array_equal(left,right)

    def test_archive_ambiguity(self):
        f=self.result['fields']['by_category']['Excluding ASB']
        self.assertLessEqual(f['sharing_fields_with_distinct_id'],f['tied_rows'])
        self.assertLessEqual(f['tied_rows'],f['geocoded'])
        self.assertEqual(f['nonempty_context'],0)


if __name__=='__main__':
    unittest.main()
