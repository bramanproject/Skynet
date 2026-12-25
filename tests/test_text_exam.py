from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pilots.text_exam import TRAIN, PRIOR, HOLD, execute, learn, candidate
from pilots.review_bridge import exchange


class TextExam(unittest.TestCase):
    def test_hidden_and_replay(self):
        self.assertNotEqual(candidate(), PRIOR)
        self.assertEqual(candidate(), learn(TRAIN))
        self.assertFalse(set(dict(TRAIN)) & set(dict(HOLD)))
        for text, expected in HOLD:
            self.assertEqual(execute(candidate(), text), expected)
        self.assertEqual(execute(candidate(),"Dir.path: A:B.V2.AIF"), "a:b.v2")

    def test_ambiguity_and_invalid(self):
        with self.assertRaises(ValueError):
            learn(TRAIN[:4]+TRAIN[-1:])
        with self.assertRaises(ValueError):
            learn(TRAIN+(TRAIN[0],))
        with self.assertRaises(ValueError):
            execute(("code",), "abc")

    def test_restart(self):
        with TemporaryDirectory() as d:
            sha = "a"*40
            args = Path(d), sha, sha, "fixture"
            first = exchange(*args)
            self.assertEqual(first["status"],"pending")
            self.assertEqual(first,exchange(*args))
            self.assertNotIn("TAKE",str(first))
            with self.assertRaises(ValueError):
                exchange(Path(d),sha,"b"*40,"fixture")
