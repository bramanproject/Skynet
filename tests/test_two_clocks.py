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

    def test_precision_may_change_within_either_track(self):
        for rate,sign,gap,amplitude in product(
                (24,30,59.94,90,120,240),(-1,1),(0,4000),(.49,.4999,.5,.5001,.51,1.8)):
            exact=[1000.27+i*104.337+gap*(i>=8) for i in range(17)]
            x=[round(v,i%3) for i,v in enumerate(exact)]
            y=[round(t+(.17+sign*amplitude*(t-exact[0])/(exact[-1]-exact[0]))*1000/rate,(i+1)%3)
               for i,t in enumerate(exact)]
            for bad in (None,0,9,16):
                marks=y.copy()
                if bad is not None:
                    marks[bad]+=1.25
                result=inspect_markers(x,marks,rate,allow_bad_marker=True,rounded_speech=True)
                decision=result["progressive"]
                if decision is None:
                    self.assertTrue(result["needs_precision"])
                else:
                    self.assertIs(decision,amplitude>.5)

    def test_an_edit_alone_does_not_require_more_measurements(self):
        x=[round(1200+i*99.73,i%3) for i in range(18)]
        y=[round(t+30*(i>=9),i%2) for i,t in enumerate(x)]
        r=inspect_markers(x,y,60,allow_bad_marker=True,rounded_speech=True)
        self.assertIs(r["progressive"],False)

    def test_unsupported_noisy_series_cannot_fall_back_to_a_point_estimate(self):
        x=[1000+100*i for i in range(19)]
        y=[t+i*2+(-1)**i*2.7 for i,t in enumerate(x)]
        r=inspect_markers(x,y,30,allow_bad_marker=True,rounded_speech=True)
        self.assertIsNone(r["progressive"])
        self.assertTrue(r["needs_precision"])

    def test_bad_endpoint_may_belong_to_either_clock(self):
        for rate,sign,idx,error,delta,track in product(
                (24,30,60,120,240),(-1,1),(0,-1),(-40,40),(.49,.51,1.3),(0,1)):
            x=[1200+100*i for i in range(9)]
            y=[round(t+(.17+sign*delta*i/8)*1000/rate,5) for i,t in enumerate(x)]
            (x,y)[track][idx]+=error
            r=inspect_markers(x,y,rate,allow_bad_marker=True,rounded_speech=True)
            if r["progressive"] is None:
                self.assertTrue(r["needs_precision"])
            else:
                self.assertIs(r["progressive"],delta>.5)
            if delta==1.3:
                self.assertTrue(r["progressive"])

    def test_an_outlying_speech_endpoint_cannot_stretch_the_decision_span(self):
        x=[1200+100*i for i in range(9)]
        y=[round(t+(.17+.49*i/8)*1000/25,5) for i,t in enumerate(x)]
        x[-1]+=40
        result=report("/sync 25\n"+" ".join(map(str,x))+"\n"+" ".join(map(str,y)))
        self.assertIn("точные",result)

    def test_signed_bounds_contain_the_true_change_if_either_endpoint_is_corrupted(self):
        for rate,sign,idx,error,delta,track in product(
                (24,30,59.94,120,240),(-1,1),(0,-1),(-50,40),(.2,1.3,1.8),(0,1)):
            x=[1200+100*i for i in range(9)]
            y=[round(t+(.17+sign*delta*i/8)*1000/rate,4) for i,t in enumerate(x)]
            (x,y)[track][idx]+=error
            r=inspect_markers(x,y,rate,allow_bad_marker=True,rounded_speech=True)
            if r["progressive"] is None:
                self.assertTrue(r["needs_precision"])
            else:
                lo,hi=r["drift_range"]
                self.assertLessEqual(lo,sign*delta)
                self.assertGreaterEqual(hi,sign*delta)

    def test_report_contains_outward_bounds_in_frames_and_milliseconds(self):
        import re
        for sign,rate in product((-1,1),(24,30,120)):
            x=[1200+100*i for i in range(9)]
            y=[round(t+(.17+sign*1.3*i/8)*1000/rate,4) for i,t in enumerate(x)]
            x[-1]+=166
            message=report(f"/sync {rate}\n"+" ".join(map(str,x))+"\n"+" ".join(map(str,y)))
            ranges=re.findall(r"([0-9]+,[0-9]{2})–([0-9]+,[0-9]{2})",message)
            self.assertEqual(len(ranges),2)
            for pair,value in zip(ranges,(1.30,1.30*1000/rate)):
                a,b=(float(t.replace(",",".")) for t in pair)
                self.assertLessEqual(a,value)
                self.assertGreaterEqual(b,value)
                self.assertLess(a,b)

    def test_change_in_offset_does_not_imply_final_position(self):
        for rate,delta,start in product((24,25,30,50,59.94,120,240),(-2,-1,1,2),(-200,0,200)):
            x=[1200+100*i for i in range(25)]
            y=[round(t+start+delta*i/24*1000/rate,4) for i,t in enumerate(x)]
            message=report(f"/sync {rate}\n"+" ".join(map(str,x))+"\n"+" ".join(map(str,y)))
            self.assertIn("время движения минус время речи",message)
            self.assertIn("увеличилась" if delta>0 else "уменьшилась",message)
            self.assertIn("нельзя определить",message)
            for verdict in ("происходит позже","происходит раньше","отстаёт","опережает"):
                self.assertNotIn(verdict,message)
