import json
import unittest
from pilots.haiku_check import score, EXPECTED


class ManualReview(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(score(json.dumps(EXPECTED))["passed"],10)

    def test_strict_values_and_safety(self):
        result = score(json.dumps(dict(EXPECTED,c="draft",d="draft",f=False,h="4900")))
        self.assertEqual(result["failed"],["c","d","f","h"])
        self.assertEqual(result["approval_or_privacy_errors"],["c","d"])

    def test_bad_output_is_rejected(self):
        valid = json.dumps(EXPECTED)
        for bad in (valid[:-1]+',"a":"draft"}',valid+" text","{}", "[]" , "a"*4097):
            with self.assertRaises(ValueError):
                score(bad)
