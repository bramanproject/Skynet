import unittest
from skynet_runtime.media_sync import measure


class ClockEditControls(unittest.TestCase):
    def test_independent_segments_and_negative_control(self):
        cases = [
            (24, 4, 417),
            (25, 4, 400),
            (30, 4, 333),
            (60, 4, 167),
            (120, 4, 83),
            (144, 4, 69),
            (180, 4, 56),
            (240, 6, 42),
            (23.976023976023978, 4, 417),
            (29.97002997002997, 4, 334),
            (59.94005994005994, 4, 167),
        ]
        for rate, size, gap in cases:
            left = [round(.25 + i*1000/rate) for i in range(size)]
            right = [round(.75 + i*1000/rate) for i in range(size+3)]
            track = left + [left[-1] + gap + t for t in right]
            for fps, wrong in ((rate, False), (rate*.96, True)):
                with self.subTest(rate=rate, nominal=fps):
                    result = measure(track, [1], [1], fps)
                    self.assertEqual(result["gaps"], [size])
                    self.assertEqual(result["wrong_rate"], wrong)
