import unittest

from skynet_runtime.media_sync import measure


class MillisecondCadence(unittest.TestCase):
    def test_integer_timestamps_recover_the_rate_and_keep_frame_losses(self):
        for rate in (120, 120000 / 1001, 144, 240):
            for phase in (0, 0.4, 0.8):
                with self.subTest(rate=rate, phase=phase):
                    frames = [round(phase + i * 1000 / rate) for i in range(300)]
                    for track, gaps in ((frames, []), (frames[:80] + frames[81:], [80])):
                        result = measure(track, [100], [100], rate)
                        self.assertFalse(result["wrong_rate"])
                        self.assertEqual(result["gaps"], gaps)
                        self.assertFalse(result["shifted"])

    def test_short_runs_allow_only_endpoint_rounding_uncertainty(self):
        for rate in (120, 144, 180, 240):
            with self.subTest(rate=rate):
                frames = [round(i * 1000 / rate) for i in range(10)]
                for track in (frames[:4], frames[:5] + frames[6:]):
                    self.assertFalse(measure(track, [1], [1], rate)["wrong_rate"])
                    self.assertTrue(measure(track, [1], [1], rate / 2)["wrong_rate"])

    def test_integer_timestamps_do_not_hide_an_actual_rate_error(self):
        for actual, nominal in ((125, 120), (116, 120), (230, 240), (120, 125)):
            with self.subTest(actual=actual, nominal=nominal):
                frames = [round(i * 1000 / actual) for i in range(300)]
                self.assertTrue(measure(frames, [100], [100], nominal)["wrong_rate"])

    def test_single_short_interval_does_not_change_robust_rate(self):
        frames = [0, 10, 20, 23, 33, 43, 53]
        self.assertFalse(measure(frames, [10], [10], 100)["wrong_rate"])
