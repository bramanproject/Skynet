import unittest
from pilots.drift_detector import inspect_markers


class FractionalDrift(unittest.TestCase):
    def test_independent_series(self):
        for fps in (24000/1001, 30000/1001, 60000/1001, 120):
            for sign in (-1, 1):
                for size in (11, 19, 31):
                    speech = [250*i for i in range(1, size+1)]
                    for gradual in (True, False):
                        motion = [round(t + (1.2 + sign * i/(size-1)*gradual) * 1000/fps)
                                  for i, t in enumerate(speech)]
                        motion[1] += 1.1 * 1000/fps
                        result = inspect_markers(speech, motion, fps)
                        self.assertEqual(result["progressive"], gradual)
                        self.assertAlmostEqual(result["drift_frames"], sign*gradual, delta=.2)
