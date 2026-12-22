import unittest
from itertools import product
from random import Random

from pilots.drift_detector import inspect_markers
from skynet_runtime.sync_review import report


class TwoClocks(unittest.TestCase):
    def test_owner_has_two_independent_measurements_even_on_a_regular_grid(self):
        for rate,sign in product((25,60,120,240),(-1,1)):
            speech=[1200+100*i for i in range(13)]
            motion=[round(x+sign*.4999*i/12*1000/rate) for i,x in enumerate(speech)]
            message=f"/sync {rate}\n"+" ".join(map(str,speech))+"\n"+" ".join(map(str,motion))
            self.assertIn("точные",report(message))
            self.assertIn("обеих дорожек",report(message))

    def test_rounding_both_tracks_can_never_prove_the_other_side(self):
        rng=Random(311776)
        observed=set()
        for rate,sign,gap,amplitude,clocks in product(
                (23.976,60,120,240),(-1,1),(0,4000),(.1,.4999,.5,.5001,1.4),
                ((0,0),(1,1),(2,0),(0,2),(3,3))):
            a,b=clocks
            exact=[1500+110*i+gap*(i>=8)+rng.uniform(-1,1) for i in range(17)]
            x=[round(v,a) for v in exact]
            y=[round(t+(.17+sign*amplitude*(t-exact[0])/(exact[-1]-exact[0]))*1000/rate,b)
               for t in exact]
            for bad in (None,7):
                marks=y.copy()
                if bad is not None:
                    marks[bad]+=2.375
                result=inspect_markers(x,marks,rate,allow_bad_marker=True,rounded_speech=True)
                decision=result["progressive"]
                observed.add(decision)
                if decision is None:
                    self.assertTrue(result["needs_precision"])
                else:
                    self.assertIs(decision,amplitude>.5)
        self.assertEqual(observed,{True,False,None})

    def test_flat_rounded_clips_with_one_bad_measurement_are_not_drift(self):
        for rate,delay in product((30,90,120,240),(0,4000)):
            exact=[1300+i*103.74+delay*(i>=10) for i in range(19)]
            x=[round(v) for v in exact]
            y=[round(t+(.37-.61*(i>=10))*1000/rate,2) for i,t in enumerate(exact)]
            for pos in (0,8,9,10,18):
                motion=y.copy()
                motion[pos]+=3
                r=inspect_markers(x,motion,rate,allow_bad_marker=True,rounded_speech=True)
                self.assertIsNot(r["progressive"],True)

    def test_clear_owner_measurements_remain_actionable(self):
        for n,rate,amp in product((19,37),(24,120,240),(0,2)):
            x=[1400+i*101 for i in range(n)]
            y=[round(v+amp*i/(n-1)*1000/rate,3) for i,v in enumerate(x)]
            r=inspect_markers(x,y,rate,allow_bad_marker=True,rounded_speech=True)
            if (n,rate,amp)==(19,240,0):
                # If an endpoint is bad, two 1 ms clocks leave up to
                # 2 * 18 / 17 ms unresolved, more than half a frame.
                self.assertIsNone(r["progressive"])
                self.assertTrue(r["needs_precision"])
            else:
                self.assertIs(r["progressive"],bool(amp))
