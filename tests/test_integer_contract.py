import unittest
from skynet_runtime.store import Store


class Contract(unittest.TestCase):
    def test_boolean_never_identifies_a_record(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        calls = [
            ("recurrence_count", lambda v: store.propose_capability("cap","Title","Issue",recurrence_count=v)),
            ("job_id", lambda v: store.create_human_handoff(v,1,"test","https://example.org")),
            ("owner_telegram_user_id", lambda v: store.create_human_handoff(1,v,"test","https://example.org")),
        ]
        for field, call in calls:
            for value in (True, False, 0, -1, 1.0, "1"):
                with self.subTest(field=field,value=value):
                    with self.assertRaisesRegex(ValueError, field):
                        call(value)


# Frozen before writing the detector. Last positive is deliberately multiline.
CASES = [
    ("not isinstance(n, int) or n <= 0", True),
    ("not isinstance(n, int) or not 1 <= n <= 20", True),
    ("not isinstance(n, int) or n < 1", True),
    ("not isinstance(\n        n, int) or n <= 0", True),
    ("not isinstance(n, int) or n <= 1", False),
    ("not isinstance(n, int) or n < 2", False),
    ("not isinstance(n, int) or other <= 0", False),
    ("not isinstance(n, str) or n <= 0", False),
    ("not isinstance(n, int) or isinstance(n, bool) or n <= 0", False),
    ("type(n) is not int or n <= 0", False),
    ("not isinstance(n, int) or not 2 <= n <= 5", False),
    ("not isinstance(n, int) and n <= 0", False),
]


class Detector(unittest.TestCase):
    def setUp(self):
        self.path = "pilots/example.py"
        self.template = ('def check(n):\n    if %s:\n'
                         '        raise ValueError("n must be a positive integer.")\n')

    def test_oracle(self):
        from pilots.integer_repair import propose, verify
        for expression, expected in CASES:
            with self.subTest(expression=expression):
                source = self.template % expression
                result = propose(self.path, source)
                self.assertEqual(len(result.findings), int(expected))
                self.assertEqual(bool(verify(result, source)), expected)
                if expected:
                    fixed = source.replace("if ", "if isinstance(n, bool) or ")
                    self.assertIn("+" + fixed.splitlines()[1] + "\n", result.diff)
                    self.assertFalse(propose(self.path, fixed).diff)

    def test_explicit_contract_only_and_replay(self):
        from concurrent.futures import CancelledError
        from dataclasses import replace
        from pilots.integer_repair import propose, verify
        source = self.template % CASES[0][0]
        self.assertFalse(propose(self.path, source.replace("positive integer", "valid")).diff)
        with self.assertRaises(ValueError):
            propose(self.path, "bool = str\n" + source)
        with self.assertRaises(CancelledError):
            propose(self.path, source, cancelled=lambda: True)
        report = propose(self.path, source)
        self.assertEqual(report, propose(self.path, source))
        with self.assertRaises(ValueError):
            verify(report, source + "\n")
        with self.assertRaises(ValueError):
            verify(replace(report, diff="altered"), source)

    def test_project_contracts(self):
        from pathlib import Path
        from pilots.integer_repair import scan
        root = Path(__file__).resolve().parents[1]
        findings = [(r.path, r.findings) for r in scan(root)]
        if findings:
            from pilots.repair_tree import on_failure
            staged = on_failure(root)
            self.fail(f"Review {findings} with python -B -m pilots.integer_repair. {staged}")

    def test_offline_scan_never_imports_or_writes(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from pilots.integer_repair import scan
        with TemporaryDirectory() as root:
            for module in ("skynet_runtime", "pilots"):
                (Path(root) / module).mkdir()
            path = Path(root) / self.path
            data = ("raise RuntimeError()\n" + self.template % CASES[0][0]).encode()
            path.write_bytes(data)
            report, = scan(root)
            self.assertEqual(report.path, self.path)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(scan(root)), [report])
