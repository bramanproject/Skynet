import unittest

from pilots.drift_detector import inspect_markers


class MultipleEdits(unittest.TestCase):
    def test_staircase_and_ramp_with_identical_endpoints(self):
        for rate in (25, 60, 120, 240):
            for sign in (-1, 1):
                for clips in (3, 4):
                    times = [1000 + 5000 * k + 100 * i
                             for k in range(clips) for i in range(5)]
                    delta = sign * 1000 / rate
                    steps = [x + delta * (i // 5) for i, x in enumerate(times)]
                    ramp = [x + delta * (clips - 1) * (x - times[0]) / (times[-1] - times[0])
                            for x in times]
                    with self.subTest(rate=rate, sign=sign, clips=clips):
                        self.assertEqual(steps[0], ramp[0])
                        self.assertAlmostEqual(steps[-1], ramp[-1])
                        self.assertFalse(inspect_markers(times, steps, rate)["progressive"])
                        self.assertIs(inspect_markers(times, ramp, rate)["progressive"], True)

    def test_rounded_staircase_with_displaced_marker(self):
        # Integer rounding makes the ramp and the staircase indistinguishable.
        times = [5000 * k + 50 * i for k in range(3) for i in range(5)]
        steps = [round(x + (i // 5) * 1000 / 240) for i, x in enumerate(times)]
        ramp = [round(x + 2000 * x / (240 * times[-1])) for x in times]
        self.assertEqual(steps, ramp)
        for bad in (None, 0, 4, 5, 9, 10, 14):
            markers = steps.copy()
            if bad is not None:
                markers[bad] += 5
            with self.subTest(bad=bad):
                result = inspect_markers(times, markers, 240)
                self.assertIsNone(result["progressive"])
                self.assertTrue(result["needs_precision"])

    def test_fractional_outlier_on_a_rounded_clock(self):
        for rate in (60,120,240):
            for sign in (-1,1):
                times=[1000+1900*k+100*i for k in range(3) for i in range(7)]
                for ramp in (True,False):
                    for j in range(len(times)):
                        motion=[round(x+1000/rate*(.32+sign*2*((x-times[0])/(times[-1]-times[0])
                                 if ramp else (i//7)/2))) for i,x in enumerate(times)]
                        motion[j]+=1.1*1000/rate
                        result=inspect_markers(times,motion,rate)
                        with self.subTest(rate=rate,sign=sign,ramp=ramp,position=j):
                            self.assertIs(result["progressive"],ramp)

    def test_one_fractional_error_cannot_turn_three_flat_clips_into_drift(self):
        times=[5000*k+50*i for k in range(3) for i in range(5)]
        for j in range(len(times)):
            motion=[round(x+(i//5)*1000/240) for i,x in enumerate(times)]
            motion[j]+=1000/240
            result=inspect_markers(times,motion,240)
            self.assertTrue(result["needs_precision"])
            self.assertIsNone(result["progressive"])
