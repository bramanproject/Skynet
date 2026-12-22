import unittest

from pilots.marker_precision import _cases, _classify, compare_precision


class MarkerPrecisionTests(unittest.TestCase):
    def test_paired_examples_need_different_retry_budgets(self):
        # Same speech, same pause. A cut can be resolved with two readings,
        # but the gradual slide still admits a cut until the full retry.
        edit, slide = list(_cases(739972))[4:6]
        self.assertEqual(edit[:3], slide[:3])
        for case, truth, partial in ((edit, False, False), (slide, True, None)):
            fps, cut, speech, motion, expected = case
            self.assertIs(expected, truth)
            self.assertIsNone(_classify(fps, speech, motion, ()))
            self.assertIs(_classify(fps, speech, motion, (cut - 2, cut + 1)), partial)
            self.assertIs(_classify(fps, speech, motion, range(len(speech))), truth)

    def test_holdout_counts_ambiguous_answers_and_reuses_pairs(self):
        result = compare_precision(739973)
        for row in result.values():
            self.assertEqual(row["correct"] + row["unknown"] + row["wrong"], 128)
            self.assertEqual(row["wrong"], 0)
        base, two = result["rounded"], result["selective"]
        full, staged = result["full"], result["staged"]
        self.assertEqual(base["pairs"], 0)
        self.assertEqual(two["pairs"], 2 * base["unknown"])
        self.assertGreater(two["unknown"], 0)
        self.assertLess(two["unknown"], base["unknown"])
        self.assertEqual(full["correct"], 128)
        self.assertEqual(staged["correct"], full["correct"])
        self.assertLess(staged["pairs"], full["pairs"])
        self.assertGreater(staged["pairs"], two["pairs"])

        expected = 0
        for fps, cut, speech, motion, _ in _cases(739973):
            if _classify(fps, speech, motion, ()) is None:
                selected = (cut - 2, cut + 1)
                need_more = _classify(fps, speech, motion, selected) is None
                expected += len(speech) if need_more else 2
        self.assertEqual(staged["pairs"], expected)
