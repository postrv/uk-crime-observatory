from collections import Counter
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import capacity as c

class CapacityChecks(unittest.TestCase):
    def test_width_is_fixed_from_training(self):
        self.assertEqual(c.choose_width([Counter({str(i):2 for i in range(8)})]*24,2),1)
        self.assertEqual(c.choose_width([Counter()]*24,2),12)
        with self.assertRaises(ValueError):
            c.choose_width([Counter()]*25,2)

    def test_count_calendar_months(self):
        panels,data=c.m.load(c.SOURCE)
        settings={a['footprint_id']:a['setting'] for a in data['footprints']}
        for adaptive in (True,False):
            out=c.pooling(panels,settings,2,adaptive)
            self.assertEqual(out['all']['months'],144)
            self.assertEqual(out['all']['reports'],3420)
            for k in ('eligible_months','months','reports_in_eligible_periods'):
                self.assertEqual(out['all'][k],sum(out[g][k] for g in ['city','suburban','rural']))
            self.assertEqual(out['all']['eligible_months'],89 if adaptive else 8)

    def test_exact_null(self):
        self.assertEqual(c.discordant_p(0,0),1)
        self.assertEqual(c.discordant_p(4,0),.125)
        self.assertEqual(c.discordant_p(0,6),.03125)
        self.assertEqual(c.discordant_p(2,4),c.discordant_p(4,2))

    def test_arms_preserve_core_draws(self):
        two,three=(c.simulate(k,'higher_yield','complete',50) for k in (2,3))
        for key in ('positive_flags','negative_flags','median_discordances'):
            self.assertEqual(two[key],three[key])
        self.assertEqual(three['packets']-two['packets'],40)
        self.assertGreater(three['median_hours'],two['median_hours'])

    def test_missing_packet_propagates(self):
        a=c.simulate(2,'equal','independent',100)
        b=c.simulate(3,'equal','clustered',100)
        self.assertLess(a['complete'],b['complete'])
        self.assertLess(b['complete'],100)
        self.assertLessEqual(a['positive_flags']+a['negative_flags'],a['complete'])
