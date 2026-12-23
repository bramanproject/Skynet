import unittest
from skynet_runtime import capability_gap as gap
from pilots import column_learning as learner


class LearnProjection(unittest.TestCase):
    def test_new_composition_matches_independent_cases(self):
        for layout in (gap.UNKNOWN,gap.Layout(("Код","Адрес","Сумма в ₽","Город"),1,2,"\t")):
            sample=[["left","right","x","y"][:len(layout.headers)],
                    ["w","z","q","r"][:len(layout.headers)]]
            labels=[(row[layout.email],row[layout.amount]) for row in sample]
            learned=learner.infer(layout.headers,sample,labels)
            self.assertEqual(gap.diagnose(layout,[("learned",learned)])["state"],"available")

    def test_ambiguity_refused(self):
        for rows,labels in [([["a","a","b"],["c","c","d"]],[("a","b"),("c","d")]),
                            ([["a","b","d"]],[("a","b")]),
                            ([["a","b","c"],["d","e","f"]],[("a","b"),("e","f")])]:
            with self.assertRaises(ValueError):
                learner.infer(("x","y","z"),rows,labels)

    def test_holdout_value_and_schema_drift(self):
        learned=learner.infer(("Первое","Второе","Код"),
            [["P","A","T"],["Z","B","W"]],[("A","P"),("B","Z")])
        self.assertEqual(learned('Код;Первое;Второе\nK;5;new@example.test'.encode()),
                         b'email;amount\r\nnew@example.test;5\r\n')
        for wrong in ("Код;Первое;Третье","Код;Первое;Первое","Код;Первое;Второе;Доп"):
            with self.assertRaises(ValueError):
                learned((wrong+"\na;b;c").encode())
