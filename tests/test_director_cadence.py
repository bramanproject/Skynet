import unittest
from skynet_runtime.media_sync import measure


class CadenceRegression(unittest.TestCase):
    def test_subframe_drift_crossing_half_a_frame(self):
        for fps in (24000/1001,30000/1001,60000/1001):
            with self.subTest(fps=fps):
                step=1000/fps
                frames=[round(i*step,3) for i in range(240)]
                speech=frames[10:220:20]
                aligned=measure(frames,speech,speech,fps)
                self.assertFalse(aligned["wrong_rate"] or aligned["gaps"] or aligned["shifted"])
                motion=[s+i*step*.06 for i,s in enumerate(speech)]
                self.assertFalse(measure(frames,speech[:9],motion[:9],fps)["shifted"])
                drift=measure(frames,speech,motion,fps)
                self.assertTrue(drift["shifted"])
                self.assertLess(drift["offset_ms"],step/2)
                self.assertEqual(measure(frames[:90]+frames[91:],speech,motion,fps)["gaps"],[90])
