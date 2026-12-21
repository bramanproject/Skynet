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

    def test_repeated_drops_cannot_mask_a_rate_error(self):
        for actual, nominal, stride in ((125, 120, 5), (120, 125, 5), (100, 95, 4),
                                        (50, 48, 4), (120000 / 1001, 125, 4)):
            with self.subTest(actual=actual, nominal=nominal):
                frames = [round(i * 1000 / actual) for i in range(60 * stride)
                          if (i + 1) % stride]
                expected = list(range(stride - 1, len(frames), stride - 1))
                for rate in (actual, nominal):
                    result = measure(frames, [10], [10], rate)
                    self.assertEqual(result["gaps"], expected)
                    self.assertEqual(result["wrong_rate"], rate != actual)

    def test_rounded_clock_with_bursts_and_discontinuity(self):
        for rate in (60, 120000 / 1001, 180, 240):
            with self.subTest(rate=rate):
                frames = [round(0.7 + i * 1000 / rate) for i in range(300) if i % 7 < 5]
                frames[100:] = [t + 12345 for t in frames[100:]]
                result = measure(frames, [100], [140], rate)
                self.assertFalse(result["wrong_rate"])
                self.assertIn(100, result["gaps"])
                self.assertTrue(result["shifted"])

    def test_missing_frame_count_must_be_unambiguous(self):
        # A long cut must not reset evidence within the following segment.
        for actual, nominal, stride, lost in ((240, 230, 4, 1), (200, 192, 6, 2),
                                              (80, 77, 4, 1), (32, 31, 4, 1)):
            with self.subTest(actual=actual):
                segment = [round(i * 1000 / actual) for i in range(240)
                           if i % stride < stride - lost]
                frames = segment[:3] + [100000 + t for t in segment]
                self.assertFalse(measure(frames, [0], [0], actual)["wrong_rate"])
                self.assertTrue(measure(frames, [0], [0], nominal)["wrong_rate"])

    def test_isolated_cut_is_not_evidence_of_a_wrong_rate(self):
        for rate, length, gap in ((240, 10, 40), (120, 5, 112), (60, 3, 308)):
            with self.subTest(rate=rate):
                clip = [round(i * 1000 / rate) for i in range(length)]
                frames = clip + [clip[-1] + gap + t for t in clip]
                result = measure(frames, [0], [0], rate)
                self.assertEqual(result["gaps"], [length])
                self.assertFalse(result["wrong_rate"])
                self.assertTrue(measure(frames, [0], [0], rate / 2)["wrong_rate"])

    def test_isolated_edit_among_real_drops(self):
        for rate in (120, 240):
            clip = [round(i * 1000 / rate) for i in range(10)]
            for gap in range(20, 150):
                start = clip[-1] + gap
                tail = [start + round(i * 1000 / rate) for i in range(80) if i % 5 != 4]
                self.assertFalse(measure(clip + tail, [0], [0], rate)["wrong_rate"],
                                 (rate, gap))

    def test_cuts_separate_independently_rounded_clocks(self):
        for rate in (120, 144, 180, 240):
            for cut in (40, 41, 90, 1000):
                for left, right in ((5,10), (10,5), (9,17), (20,13)):
                    a = [round(i * 1000 / rate) for i in range(left)]
                    b = [round(i * 1000 / rate) for i in range(right)]
                    frames = a + [t + a[-1] + cut for t in b]
                    with self.subTest(rate=rate, cut=cut, lengths=(left,right)):
                        result = measure(frames,[1],[1],rate)
                        self.assertFalse(result["wrong_rate"])
                        self.assertEqual(result["gaps"],[left])

    def test_edit_with_repeated_single_and_double_losses(self):
        for rate in (120, 144, 180, 240, 24000/1001, 60000/1001):
            for phase in (0, .3, .7):
                for stride, count in ((3, 1), (4, 2)):
                    for offset in range(stride):
                        clip = [round(phase+i*1000/rate) for i in range(120)
                                if (i+offset)%stride >= count]
                        frames = clip + [x+clip[-1]+max(40,round(6000/rate)) for x in clip]
                        with self.subTest(rate=rate,phase=phase,loss=count,offset=offset):
                            self.assertFalse(measure(frames,[0],[0],rate)["wrong_rate"])
                            self.assertTrue(measure(frames,[0],[0],rate*.95)["wrong_rate"])
