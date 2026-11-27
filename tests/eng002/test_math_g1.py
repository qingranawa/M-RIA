"""Independent RP-001 Rev.3 §§3.5,4,7,11.2 arithmetic and G1 checks."""
import importlib.util
import itertools
from fractions import Fraction as Q
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
p = ROOT / 'proposals/RP-001/Rev.3/M-RIA-RP-001_Rev.3_G1_validation.py'
s = importlib.util.spec_from_file_location('eng002_m1', p)
m = importlib.util.module_from_spec(s)
import sys
sys.modules[s.name] = m
s.loader.exec_module(m)

class IndependentMath(unittest.TestCase):
    def test_g1_all_162_states(self):
        # Literal mutually-exclusive DR01/02/03/04/06/07/08/09 predicates.
        for h,k,i,f,v in itertools.product((-1,0,1),(-1,0,1),(-1,0,1),(-1,0,1),(0,1)):
            rules = [(h==0 or k==0,'E'),(h==-1 and k!=0,'C'),
                     (h==1 and k==-1 and i!=0 and v==1,'D'),
                     (h==1 and k==-1 and i!=0 and v==0,'C'),
                     (h==1 and k!=0 and i==0,'E'),
                     (h==1 and k==1 and i==-1,'C'),
                     (h==1 and k==1 and i==1 and f!=1,'B'),
                     (h==1 and k==1 and i==1 and f==1,'A')]
            expected=[out for match,out in rules if match]
            self.assertEqual(len(expected),1,(h,k,i,f,v))
            self.assertEqual(m.decide(h,k,i,f,v),expected[0],(h,k,i,f,v))
    def test_quant_equality(self):
        for lo,hi,t,want in [('70','70','70',1),('60','70','70',-1),('70','85','70',1),('0','69.999999999999999999','70',0),('0','0','0',1),('99','100','100',-1)]:
            self.assertEqual(m.quant(lo,hi,t),want)
    def test_exhaustive_interval_corners(self):
        # For each missing score enumerate the two endpoints, with exact arithmetic.
        weights=(25,15,20,10,10)
        for missing in itertools.product((False,True),repeat=5):
            scores=[None if x else Q(i,1) for i,x in enumerate(missing)]
            possible=[]
            for endpoints in itertools.product((0,4),repeat=sum(missing)):
                it=iter(endpoints)
                filled=[next(it) if x is None else x for x in scores]
                possible.append(sum(Q(w)*z*25 for w,z in zip(weights,filled))/80)
            self.assertEqual(m.interval([[x] for x in scores],weights),(min(possible),max(possible)))
    def test_iri7_and_iri5(self):
        # Inputs are normalized 0..4.  E/F affect seven-item but not five-item.
        values=[Q(1),Q(2),Q(3),Q(4),Q(0),Q(4),Q(0)]
        seven=Q(25,100)*25+Q(15,100)*50+Q(20,100)*75+Q(10,100)*100+Q(10,100)*0+Q(15,100)*100
        five=(25*25+15*50+20*75+10*100+10*0)/Q(80)
        self.assertEqual(m.interval([[x] for x in values],[25,15,20,10,10,15,5]),(seven,seven))
        self.assertEqual(m.interval([[x] for x in values[:5]],[25,15,20,10,10]),(five,five))
    def test_normalize_reviewer_aggregate_disagreement(self):
        self.assertEqual(m.normalize('0.3','0.1','0.9'),Q(1))
        self.assertEqual(m.joint([(Q(20),Q(80)),(Q(40),Q(60))]),(Q(30),Q(70)))
        self.assertEqual(m.spread([0,None,4]),(Q(4),2,1))
        for states in itertools.product((-1,0,1),repeat=3):
            expected=0 if 0 in states else (-1 if -1 in states else 1)
            self.assertEqual(m.aggregate(states),expected)
    def test_normalization_various_scales_and_invalid(self):
        for a,b in [(-10,10),(0,1),(1,5),(100,1100)]:
            for quarter in range(5):
                x=Q(a)+Q((b-a)*quarter,4)
                self.assertEqual(m.normalize(x,a,b),Q(quarter))
            with self.assertRaises(ValueError): m.normalize(a-1,a,b)
            with self.assertRaises(ValueError): m.normalize(b+1,a,b)
        with self.assertRaises(ValueError): m.normalize(1,1,1)
        with self.assertRaises(ValueError): m.normalize(1,2,1)
    def test_authorization_is_not_decision(self):
        self.assertEqual(m.decide(1,-1,-1,1,1),'D')
        self.assertFalse(m.may_start_preliminary('D',False,True,True,True))
        self.assertFalse(m.may_start_preliminary('D',True,False,True,True))
        self.assertFalse(m.may_start_preliminary('D',True,True,False,True))
        self.assertTrue(m.may_start_preliminary('D',True,True,True,True))

if __name__=='__main__': unittest.main(verbosity=2)
