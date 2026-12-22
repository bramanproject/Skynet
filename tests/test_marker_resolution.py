from itertools import product
import unittest

from pilots.drift_detector import inspect_markers


class MotionClocks(unittest.TestCase):
    def test_fractional_clock_limits_with_and_without_edits(self):
        decisions=set()
        for digits,rate,sign,gap,strength in product(
                (1,2,3,4,5,6),(24,59.94,240),(-1,1),(0,4000),(-.32,-.01,0,.01,.32)):
            x=[1200+100*i+gap*(i>=8) for i in range(17)]
            delta=.5+strength/10**digits
            markers=[round(t+(.13+sign*delta*(t-x[0])/(x[-1]-x[0]))*1000/rate,digits) for t in x]
            for bad in (False,True):
                motion=markers.copy()
                if bad:
                    motion[6]+=1.31/(10**digits)
                result=inspect_markers(x,motion,rate,allow_bad_marker=True)
                value=result["progressive"]
                decisions.add(value)
                if value is not None:
                    self.assertIs(value,delta>.5)
                else:
                    self.assertTrue(result["needs_precision"])
        self.assertEqual(decisions,{False,True,None})

    def test_jump_without_silence_is_not_a_progressive_change(self):
        for origin,rate,sign,digits in product((1200,60357178),(25,90,240),(-1,1),(0,1,3,4)):
            x=[origin+104.5*i for i in range(15)]
            y=[round(t+(.673+sign*.565*(i>=7))*1000/rate,digits) for i,t in enumerate(x)]
            for bad in (0,5,9,14):
                motion=y.copy()
                motion[bad]+=.93/(10**digits)
                result=inspect_markers(x,motion,rate,allow_bad_marker=True)
                self.assertIsNot(result["progressive"],True)

    def test_regular_motion_on_a_decimal_clock_is_still_measurable(self):
        for rate in (23.976,59.94,240):
            x=[1050+100*i for i in range(21)]
            y=[round(t+1000*i/20/rate,2) for i,t in enumerate(x)]
            result=inspect_markers(x,y,rate,allow_bad_marker=True)
            self.assertIs(result["progressive"],True)
            self.assertAlmostEqual(result["drift_frames"],1,delta=.003)
