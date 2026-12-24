import unittest
from unittest.mock import patch

from pilots import crm_audit
from skynet_runtime import offer_rules, work_probe
from skynet_runtime.offer_samples import compile_sample


class OfferSamples(unittest.TestCase):
    def test_all_masks_both_topics_offline(self):
        with patch("socket.socket", side_effect=AssertionError), \
                patch.object(work_probe, "verify", wraps=work_probe.verify) as verify:
            for topic in ("CRM", "Таблицы"):
                program = offer_rules.synthesize(topic)
                for mask, label in offer_rules.cases(topic):
                    with self.subTest(topic=topic, mask=mask):
                        verify.reset_mock()
                        sample = compile_sample(topic, program, mask)
                        rows = sample["rows"]
                        self.assertEqual(sample, {"label": label, "rows": rows})
                        if label == "generic":
                            self.assertEqual(rows, [])
                            verify.assert_not_called()
                            continue
                        verify.assert_called_once_with(rows)
                        self.assertEqual((rows[0], rows[-1]), (label, label))
                        expected = {"ok"}
                        if mask & 2:
                            expected.add("email")
                        if mask & 3 == 3:
                            expected.add("duplicate")
                            self.assertEqual(rows.count("duplicate"), 2)
                        if mask & 8:
                            expected.add("amount")
                        if mask & 12 == 12:
                            expected.add("missing")
                        self.assertEqual(set(rows), expected)
                        self.assertEqual(compile_sample(topic, program, mask), sample)

    def test_wrong_runtime_report_rejected(self):
        for topic in ("CRM", "Таблицы"):
            with patch.object(crm_audit, "audit", return_value="record;checks\n1;ok\n") as audit:
                with self.assertRaisesRegex(RuntimeError, "Probe mismatch"):
                    compile_sample(topic, offer_rules.synthesize(topic), 15)
                data = audit.call_args.args[0].decode().splitlines()
                self.assertEqual(data[0], "email;amount")
                self.assertIn("bad@;100", data)
                self.assertTrue(any(row.endswith("@example.test;100") for row in data))
                self.assertTrue(any(row.endswith(";-1") for row in data))
                self.assertTrue(any(row.endswith(";") for row in data))

    def test_reject_bad_inputs_before_running(self):
        valid = offer_rules.synthesize("CRM")
        partial = [[15, 0, "amount"], *valid]
        self.assertEqual(offer_rules.evaluate("CRM", partial), 15)
        with patch.object(work_probe, "verify", side_effect=AssertionError):
            for program in (None, [], partial, [[2, 0, "exec"]], offer_rules.synthesize("Таблицы")):
                with self.subTest(program=program), self.assertRaises(ValueError):
                    compile_sample("CRM", program, 2)
            for mask in (True, False, -1, 16, 3.0, "2", None):
                with self.subTest(mask=mask), self.assertRaises(ValueError):
                    compile_sample("CRM", valid, mask)
            with self.assertRaises(ValueError):
                compile_sample("API", valid, 2)
