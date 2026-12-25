import unittest

from pilots.csv_mapping import audit_mapped
from skynet_runtime.acceptance_cases import UNKNOWN, examples
from skynet_runtime.crm_worker import select_columns


APPROVED = dict(headers=("Статья", "Выручка", "Адрес клиента"),
                email="Адрес клиента", amount="Выручка")


class ApprovedMapping(unittest.TestCase):
    def test_unfamiliar_export_against_independent_reference(self):
        for raw, expected in examples(UNKNOWN):
            if expected is None:
                with self.assertRaises(ValueError):
                    audit_mapped(raw, **APPROVED)
            else:
                with self.assertRaises(ValueError):
                    select_columns(raw)
                self.assertEqual(audit_mapped(raw, **APPROVED), expected)
                self.assertEqual(audit_mapped(raw, **APPROVED), expected)

    def test_reordered_new_export_and_no_echo(self):
        raw = ('\ufeffПолучатель\tПлатёж\tЗаметка\tКод\r'
               'one@example.test\t0,25\t"private\r\ntext;"\t012\r'
               ' ONE@example.test \t-5\t=secret\t999\r'
               'two@example.test\t3.145\tx\tA\r').encode()
        report = audit_mapped(raw, headers=["Код", "Платёж", "Заметка", "Получатель"],
                              email="получатель", amount=" ПЛАТЁЖ ")
        self.assertEqual(report, "record;checks\n1;email_repeated\n"
                         "2;amount_invalid|email_repeated\n3;amount_invalid\n")

    def test_schema_drift_and_ambiguity(self):
        for head in ("Статья;Выручка;Клиент", "Выручка;Адрес клиента",
                     "Статья;Выручка;Адрес клиента;extra",
                     "Статья;Выручка;Адрес клиента; СТАТЬЯ ",
                     "Статья;Выручка;Выручка", ";Выручка;Адрес клиента",
                     "Статья,Выручка;Адрес клиента", '"Статья\n";Выручка;Адрес клиента'):
            with self.subTest(head=head), self.assertRaises(ValueError):
                audit_mapped((head + "\nx;5;a@example.test").encode(), **APPROVED)

    def test_no_fallback_or_conflicting_alias(self):
        raw = next(examples(UNKNOWN))[0]
        for change in (dict(email="выручка"), dict(amount="Цена"), dict(email=2),
                       dict(amount=""), dict(headers=None), dict(headers=("x", "X"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit_mapped(raw, **(APPROVED | change))
        for headers, address, total in ((("email", "Почта", "Цена"), "email", "Цена"),
                                        (("Код", "Сумма", "Цена"), "Код", "Цена"),
                                        (("email", "amount"), "amount", "email")):
            table = ";".join(headers) + "\n" + ";".join(["1"] * len(headers))
            with self.assertRaises(ValueError):
                audit_mapped(table.encode(), headers=headers, email=address, amount=total)

    def test_input_limits_and_redacted_errors(self):
        mapping = dict(headers=("Contact", "Price"), email="Contact", amount="Price")
        head = b"Contact;Price\n"
        row = b"private@example.test;14\n"
        self.assertEqual(audit_mapped(head + row * 500, **mapping).splitlines()[-1],
                         "500;email_repeated")
        for raw in (b"", head, head + row * 501, head + row + b"private;\xff",
                    head + row + b'"private;1', head + b"private;1\0",
                    head + row + b"private;1;x", head + b"x" * 16384 + b";1"):
            with self.assertRaises(ValueError) as error:
                audit_mapped(raw, **mapping)
            self.assertNotIn("private", str(error.exception))
            self.assertNotIn("Contact", str(error.exception))

    def test_conservative_address_check_and_duplicate_counts(self):
        raw = ("Contact;Price\na..a@example.test;5\na@-example.test;6\n"
               "a@example._test;7\na.@example.test;0\n.a@example.test;8\n"
               "alice+one@ex-ample.test;9\nAlice+one@EX-AMPLE.test;10\n"
               "почта@пример.рф;4\n;5\na@exam\u200bple.test;6\n"
               + "b" * 65 + "@example.test;1\n").encode()
        result = audit_mapped(raw, headers=["Contact", "Price"], email="Contact", amount="Price")
        self.assertEqual(result.splitlines()[1:], [
            "1;email_format", "2;email_format", "3;email_format",
            "4;email_format|amount_invalid", "5;email_format",
            "6;email_repeated", "7;email_repeated", "8;ok", "9;email_missing",
            "10;email_format", "11;email_format"])
