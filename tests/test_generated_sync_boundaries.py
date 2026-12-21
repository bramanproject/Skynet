import unittest
from skynet_runtime.media_sync import measure


class SyncBoundary(unittest.TestCase):
    def test_signed_offsets_one_microsecond_apart(self):
        cases = [
            (24, -20833, -20834),
            (24, 20833, 20834),
            (25, -20000, -20001),
            (25, 20000, 20001),
            (30, -16666, -16667),
            (30, 16666, 16667),
            (50, -10000, -10001),
            (50, 10000, 10001),
            (60, -8333, -8334),
            (60, 8333, 8334),
            (120, -4166, -4167),
            (120, 4166, 4167),
            (23.976023976023978, -20854, -20855),
            (23.976023976023978, 20854, 20855),
            (29.97002997002997, -16683, -16684),
            (29.97002997002997, 16683, 16684),
            (59.94005994005994, -8341, -8342),
            (59.94005994005994, 8341, 8342),
        ]
        for fps, inside, outside in cases:
            with self.subTest(fps=fps, offset=inside):
                frames = [round(i * (1000 / fps), 6) for i in range(80)]
                self.assertEqual(abs(outside - inside), 1)
                for us, shifted in ((inside, False), (outside, True)):
                    result = measure(frames, [500], [500 + us / 1000], fps)
                    self.assertEqual(result["shifted"], shifted)
                    self.assertFalse(result["gaps"] or result["wrong_rate"])
