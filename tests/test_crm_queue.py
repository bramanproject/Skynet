import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilots import crm_queue as queue
from pilots.browser_desk import driver

DATA = b'email;amount\nSecret@example.test;8901\nsecret@example.test;\n=untrusted;0\n;2\nX@example.test;2'


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inbox = self.root/"inbox"
        self.inbox.mkdir()
        (self.inbox/"a.csv").write_bytes(DATA)

    def test_mask_and_exact_actions(self):
        masked, report = queue.prepare(DATA)
        self.assertEqual(masked, b"email;amount\nrow1@example.test;1\nrow1@example.test;\ninvalid;0\n;1\nrow5@example.test;1")
        text = report.decode("utf-8-sig")
        self.assertIn("2;Нет суммы | Повтор почты;Сверить сумму | Сверить с № 1",text)
        self.assertIn("3;Формат почты | Неверная сумма;Сверить адрес | Сверить сумму",text)
        for token in (b"secret",b"8901",b"untrusted"):
            self.assertNotIn(token,(masked+report).lower())

    def test_bad_output_then_recovery_and_conflict(self):
        masked, report = queue.prepare(DATA)
        with patch.object(queue,"_session",side_effect=[report[:-1],RuntimeError(),report]) as launch:
            self.assertEqual(queue.run(self.root),{"mismatch":1})
            self.assertEqual(queue.run(self.root),{"unavailable":1})
            self.assertFalse(list((self.root/"reports").iterdir()))
            self.assertEqual(queue.run(self.root),{"verified":1})
            launch.assert_called_with("crm-batch",batch_data=masked)
            target, = (self.root/"reports").glob("*.csv")
            target.write_bytes(b"changed")
            self.assertEqual(queue.run(self.root),{"conflict":1})
            self.assertEqual(target.read_bytes(),b"changed")
            self.assertEqual(launch.call_count,3)

    def test_reject_links_and_invalid_data(self):
        (self.inbox/"b.csv").symlink_to(self.inbox/"a.csv")
        (self.inbox/"c.csv").write_bytes(b"bad")
        with patch.object(queue,"_session",return_value=queue.prepare(DATA)[1]) as launch:
            self.assertEqual(queue.run(self.root),{"verified":1,"invalid":1,"unavailable":1})
            self.assertEqual(launch.call_count,1)

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS")=="Linux","ChromeDriver required")
    def test_chrome_batch_duplicate_and_restart(self):
        (self.inbox/"b.csv").write_bytes(DATA)
        (self.inbox/"c.csv").write_bytes(b"email;amount\nnew@example.test;10")
        (self.inbox/"bad.csv").write_bytes(b"broken")
        self.assertEqual(queue.run(self.root),{"verified":2,"reused":1,"invalid":1})
        self.assertEqual(len(list((self.root/"reports").glob("*.csv"))),2)
        with patch.object(queue,"_session",side_effect=AssertionError):
            self.assertEqual(queue.run(self.root),{"reused":3,"invalid":1})
