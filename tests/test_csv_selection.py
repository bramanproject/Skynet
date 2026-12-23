import unittest
from skynet_runtime import crm_worker


class SelectedColumns(unittest.TestCase):
    def test_explicit_multicolumn_and_unmodified_legacy(self):
        raw='Регион;Сумма сделки;Почта;Код\n"Тест;А";15;demo@example.test;01\nТест;0;DEMO@example.test;02'
        self.assertEqual(crm_worker.process(raw),crm_worker.HELP)
        result=crm_worker.process("select\n"+raw)
        self.assertIn("Повтор адреса — 1, 2",result)
        self.assertIn("Проверь сумму — 2",result)
        for hidden in ["demo@", "DEMO@", "Тест"]:
            self.assertNotIn(hidden,result)

    def test_ambiguous_malformed_or_partial_input(self):
        for raw in ["email;amount;почта\na;1;b","email;amount;x\na;1",
                    "email;amount;\na;1;b","email;phone\na;4",
                    "email,amount;field\na,1;f","email;amount;x\na;2;bad\x00data",
                    "amount;email\n5;a\n6;b;c"]:
            self.assertEqual(crm_worker.process("select\n"+raw),crm_worker.HELP)

    def test_quoted_amount_bom_and_tab(self):
        self.assertIn("Без замечаний — 1",crm_worker.process(
            'select\n\ufeffкод,СУММА,email\nB,"7,50",a@example.test'))
        self.assertIn("Нет суммы — 1",crm_worker.process(
            'select\nПродукт\te-mail\tamount\nA\tx@example.test\t\n'))

    def test_select_line_and_table_can_use_different_endings(self):
        for command in ("\n", "\r", "\r\n"):
            for ending in ("\n", "\r", "\r\n"):
                with self.subTest(command=command, ending=ending):
                    table = ending.join(("\ufeffКод;Почта;Сумма", "1;a@example.test;5,25",
                                         "2;A@example.test;0"))
                    result = crm_worker.process("select" + command + table)
                    self.assertIn("Повтор адреса — 1, 2", result)
                    self.assertIn("Проверь сумму — 2", result)
                    self.assertNotIn("@", result)

    def test_do_not_discard_the_real_header_before_a_later_lf(self):
        for header in ("wrong", "email;email", "email;amount;extra"):
            text = "select\r" + header + "\nemail;amount\na@example.test;5"
            self.assertEqual(crm_worker.process(text), crm_worker.HELP)

    def test_cr_and_quoted_line_break_in_unused_field(self):
        raw = 'Почта\tСумма\tЗаметка\ra@example.test\t"0,25"\t"x\r\ny;z"\r'
        self.assertEqual(crm_worker.select_columns(raw.encode()),
                         b"email;amount\r\na@example.test;0,25\r\n")
