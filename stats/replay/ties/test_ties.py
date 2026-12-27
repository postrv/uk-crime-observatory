import itertools
import unittest
from collections import Counter
from fractions import Fraction
from ties import m, orders, prob

class ExactTies(unittest.TestCase):
    def test_permutations(self):
        scores={'a':4, 'b':2, 'c':2, 'd':2,'e':1}
        for k in range(7):
            for t in list(scores)+['absent']:
                draws=[t in sorted(p,key=scores.get,reverse=True)[:k] for p in itertools.permutations(scores)]
                self.assertEqual(prob(scores,t,k),Fraction(sum(draws),len(draws)))

    def test_independent_releases(self):
        a={'a':2,'b':2,'c':2}
        b={'a':2,'b':2}
        draws=[('a' in x[:2] or 'a' in y[:1]) for x in itertools.permutations(a)
               for y in itertools.permutations(b)]
        self.assertEqual(1-(1-prob(a,'a',2))*(1-prob(b,'a',1)),Fraction(sum(draws),len(draws)))

    def test_order_and_active_points(self):
        h=[Counter() for _ in range(24)]
        h[-1].update({'x':1, 'y':2,'z':14})
        a,b,c,d=orders(h,Counter(x=2,y=1))
        self.assertEqual(set(a),{'x','y'})
        self.assertEqual(a['x'],a['y'])
        self.assertGreater(b['x'],b['y'])
        self.assertEqual(c,dict(x=(3,),y=(2,)))
        self.assertGreater(d['x'],d['y'])

    def test_base_matches_both_frozen_scores(self):
        h=[Counter(x=2,y=2,z=3) for _ in range(24)]
        current=Counter(x=1,y=1,z=3,b=2,d=1,e=3)
        name,mo=('test','burglary'),'2026-05'
        fixed=m.decide(h,current,name,mo)
        scores=orders(h,current)
        for x,j in [('count',0),('recurrence',3)]:
            k=lambda q:(scores[j][q],m.seed('tie',name,mo,q))
            self.assertEqual(fixed[x,1],set(sorted(current,key=k,reverse=True)[:3]))

if __name__=='__main__':
    unittest.main()
