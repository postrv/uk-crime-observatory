import unittest
from collections import Counter
import workload as w

class Checks(unittest.TestCase):
    def test_empty_and_thin(self):
        self.assertEqual(w.stats([(0,[]),(7,[])]),
                         dict(steps=2,at_least_eight=0,fewer_than_two=1))
    def test_limits(self):
        a=w.stats([(8, [{1,2}]*3),(8, [{1,2},{3,4},{5,6}])])
        self.assertEqual(a['total_with_audit'],12)
        self.assertEqual(a['union_distribution'],{2:1,6:1})
        self.assertEqual(a['seasonal_extra'],2)
        self.assertEqual(a['shared_primary_slots'],2)
    def test_minimum(self):
        h=[Counter() for _ in range(23)]+[Counter(a=1,f=4)]
        n,q=w.queues(h,Counter(a=1,b=1,c=2),'area','2026-10',2,1)
        self.assertEqual(n,2)
        self.assertEqual(q,[{'a','c'}]*3)
    def test_reconciliation(self):
        for section in w.make()['views'].values():
            for group in section.values():
                if group['at_least_eight']:
                    self.assertEqual(group['union'], group['primary_slots_per_method']+
                                     group['recurrence_additions_vs_count']+group['seasonal_extra'])
                    self.assertEqual(group['total_with_audit'],group['union']+2*group['at_least_eight'])
if __name__=='__main__':
    unittest.main()
