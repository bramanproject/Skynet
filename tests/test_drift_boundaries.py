import unittest
from itertools import product

from pilots.drift_detector import inspect_markers
from skynet_runtime.sync_review import report


class DriftBoundaries(unittest.TestCase):
    def test_rounded_clock_cannot_decide_both_sides_of_half_frame(self):
        for sign,gap in product((-1,1),(0,4000)):
            x=[1200+100*i+gap*(i>=6) for i in range(13)]
            def marks(size):
                return [round(t+sign*size*(t-x[0])/(x[-1]-x[0])*1000/240) for t in x]
            self.assertEqual(marks(.49),marks(.51))
            y=marks(.49)
            self.assertIsNone(inspect_markers(x,y,240)["progressive"])
            self.assertIn("точные",report("/sync 240\n"+" ".join(map(str,x))+"\n"+" ".join(map(str,y))))

    def test_rounded_predictions_must_be_supported_even_with_a_bad_reading(self):
        for rate,sign,gap,phase,amplitude in product(
                (24,59.94,120,240),(-1,1),(0,4000),(.0,.13,.51),(.41,.49,.5,.51,.59)):
            x=[1200+100*i+gap*(i>=8) for i in range(17)]
            y=[round(t+(phase+sign*amplitude*(t-x[0])/(x[-1]-x[0]))*1000/rate) for t in x]
            for bad in (None,0,9,16):
                marks=y.copy()
                if bad is not None:
                    marks[bad]+=sign*2
                result=inspect_markers(x,marks,rate,allow_bad_marker=True)
                with self.subTest(rate=rate,amp=amplitude,gap=gap,sign=sign,phase=phase,bad=bad):
                    if result["progressive"] is None:
                        self.assertTrue(result["needs_precision"])
                        self.assertIsNone(result["drift_frames"])
                    else:
                        self.assertIs(result["progressive"],amplitude>.5)

    def test_precise_markers_resolve_the_boundary_in_both_directions(self):
        for rate,sign,gap,amplitude in product(
                (24,29.97,60,120,240),(-1,1),(0,4000),(.49999,.5,.50001)):
            x=[1000+100*i+gap*(i>=7) for i in range(15)]
            y=[t+.123+sign*amplitude*(t-x[0])/(x[-1]-x[0])*1000/rate for t in x]
            result=inspect_markers(x,y,rate,allow_bad_marker=True)
            self.assertIs(result["progressive"],amplitude>.5)
            self.assertAlmostEqual(result["drift_frames"],sign*amplitude)

    def test_clear_integer_measurements_still_produce_an_answer(self):
        for rate,sign,change in product((25,60,240),(-1,1),(.1,1.3)):
            x=[1100+100*i for i in range(19)]
            y=[round(t+sign*change*i/18*1000/rate) for i,t in enumerate(x)]
            self.assertIs(inspect_markers(x,y,rate,allow_bad_marker=True)["progressive"],change>.5)
