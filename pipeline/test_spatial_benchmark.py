"""Workload, chronology, competition and integrity checks for the spatial replay."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stats import spatial_benchmark as sb


class SpatialBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(sb.INPUT.read_text())
        cls.result = sb.build()

    def test_design_input_and_output_match(self):
        result = self.result
        self.assertEqual(result, json.loads(sb.OUTPUT.read_text()))
        self.assertEqual((result['areas'], result['panels'], result['background_reports']), (6, 12, 8855))
        self.assertEqual((result['overall']['trials'], result['overall']['series']), (720, 1440))
        self.assertEqual(result['support']['eligible_points'], 2436)
        self.assertEqual(result['support']['excluded_panels'], 0)
        self.assertEqual(self.data['months'][0], '2023-11')
        self.assertEqual(self.data['months'][-1], '2026-10')
        self.assertEqual(len({p['force'] for p in self.data['panels']}), 6)

    def test_graph_reciprocity_and_identifiers(self):
        self.assertEqual(self.data['ring_limits_m'], [150,400,450])
        for panel in self.data['panels']:
            rows = panel['counts_by_month']
            self.assertEqual(len(rows), 36)
            graph = panel['rings']
            self.assertEqual(set(sum(rows, [])), set(range(len(graph))))
            for i, rings in enumerate(graph):
                self.assertEqual(len(rings), 3)
                others = sum(rings, [])
                self.assertNotIn(i, others)
                self.assertEqual(len(set(others)), len(others))
                for band, ring in enumerate(rings):
                    for j in ring:
                        self.assertIn(i, graph[j][band])

    def test_no_future_anchor_or_empty_future_neighbour_effect(self):
        graph = [[[8]+[n for n in range(8) if n!=i and n//4==i//4], [], []] for i in range(8)]
        graph.append([list(range(8)), [], []])
        months = [list(range(8))]*24 + [[8]]*12
        groups, support = sb.anchors(months, graph)
        self.assertEqual(support['historical_points'], 8)
        self.assertEqual(len(groups),8)
        self.assertTrue(all(8 not in group for group in groups))
        h = Counter({0:3, 1:1})
        a = sb.candidates(h, [0], [1], graph, ('fixture',))
        graph[1][0].remove(8)
        b = sb.candidates(h, [0], [1], graph, ('fixture',))
        self.assertEqual(a,b)

    def test_both_series_share_timing_across_arms(self):
        p = self.data['panels'][0]
        groups, _ = sb.anchors(p['counts_by_month'], p['rings'])
        draws = sb.components(groups, ('test',))
        at_one = sb.plant(draws, 1)
        spread = sb.plant(draws, 4)
        self.assertEqual([[j for _,j in row] for row in at_one],
                         [[j for _,j in row] for row in spread])
        for arm in [at_one, spread]:
            a, b = [{p for row in arm for p,j in row if j==who} for who in (0,1)]
            self.assertTrue(a.isdisjoint(b))
        self.assertTrue(all(count<=2 for count in Counter(sum(spread, [])).values()))

    def test_ordering_and_fixed_margin_expectation(self):
        graph = [[[1], [2], []], [[0], [2], []], [[], [0,1], []]]
        # Three previous reports at 0, one at 2. Two current at 0 plus one at 1.
        history = Counter({0:5,1:1,2:4})
        ranked, mask = sb.candidates(history, [0,0,0,2], [0,0,1], graph, ('x',))
        self.assertEqual(mask, 0b1110000)
        # One eligible point packet. 7 reports at this point over the full window.
        packet, = [p for p in ranked if p.radius==0]
        self.assertEqual(packet.mask, 0b0110111)
        # 7 observed pairs, 15 panel pairs involving this month out of 78.
        self.assertEqual(packet.order[1], 7*78 - 21*15)
        self.assertEqual(packet.order[0], (7*78 - 21*15)/5)
        self.assertTrue(all(p.mask.bit_count()==7 for p in ranked if p.radius==400))
        self.assertEqual([p.order for p in ranked],sorted((p.order for p in ranked), reverse=True))

    def test_incremental_cost_and_oversize_skip(self):
        packets = [sb.Packet(0,mask,()) for mask in (3, 3, 31, 6)]
        used, opened, skipped = sb.allocate(packets, 3)
        self.assertEqual([p.mask for p in used], [3,6])
        self.assertEqual(opened,7)
        self.assertEqual(skipped,1)
        _,work = sb.evaluate(used, opened, 1, 6, [])
        self.assertEqual(work['opened'], 3)
        self.assertEqual(work['overlaps'], 1)
        self.assertEqual(work['older_openings'], 1)

    def test_only_current_within_packet_same_series_pair_counts(self):
        packets = [sb.Packet(0,3,()),sb.Packet(0,12,())]
        # Previous reports 0 and 1 form an old pair, current reports 2 and 3 a new one.
        self.assertEqual(sb.evaluate(packets,15,2,12,[3,12])[0], 2)
        # Two spatially split series have no within-packet pair.
        self.assertEqual(sb.evaluate(packets,15,2,12,[5,10])[0], 0)
        # A sufficiently broad packet contains both pairs.
        self.assertEqual(sb.evaluate([sb.Packet(150,15,())],15,2,12,[5,10])[0], 3)

    def test_time_lock_and_reread(self):
        p = dict(force='A', category='B', counts_by_month=[[] for _ in range(36)],
                 rings=[[[],[],[]]])
        added = [[(0,0),(0,0)],[(0,0)]]
        run = sb.replay(p,24,added,1)
        p['counts_by_month'][26].extend([0]*100)
        self.assertEqual(run, sb.replay(p,24,added,1))
        for result in run.values():
            self.assertEqual(result['hits'], [1,1])
            self.assertEqual(result['work']['opened'], 5)
            self.assertEqual(result['work']['older_openings'], 2)

    def test_capacity_pairing_and_controls(self):
        for budget, group in self.result['by_budget'].items():
            n = group['series']
            for method, stats in group['methods'].items():
                self.assertLessEqual(stats['opened'], int(budget)*3*group['trials'])
                self.assertEqual(stats['packets'], sum(stats['selected_radii'].values()))
                self.assertEqual(stats['cumulative'], sorted(stats['cumulative']))
                self.assertEqual(stats['recovered'], stats['cumulative'][-1])
                self.assertLessEqual(stats['recovered'], n)
                self.assertEqual(stats['recovered']-group['methods']['point']['recovered'],
                                 stats['gains_vs_point']-stats['losses_vs_point'])
                self.assertEqual(stats['recovered'],sum(v[budget]['methods'][method]['recovered']
                                 for v in self.result['by_dispersion_and_budget'].values()))
                control = self.result['unaltered_workload'][budget][method]
                self.assertNotIn('recovery',control)
                self.assertLessEqual(control['opened'],int(budget)*12*12)
        self.assertEqual(self.result['overall'],self.result['by_budget']['16'])
        self.assertEqual(self.result['by_dispersion']['1']['retained_reports'],
                         self.result['by_dispersion']['4']['retained_reports'])


if __name__ == '__main__':
    unittest.main()
