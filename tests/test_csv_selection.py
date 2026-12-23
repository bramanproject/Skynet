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
