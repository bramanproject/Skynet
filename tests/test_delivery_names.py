import unittest

from pilots.delivery_names import infer
from pilots.file_pairs import learn


TRAIN = (("brief_01_ru.txt", "ru_01_final.pdf"),
         ("brief_01_en.txt", "en_01_final.pdf"),
         ("brief_02_ru.txt", "ru_02_final.pdf"))
EXAM = (("brief_08_fr.txt", "fr_08_final.pdf"),
        ("brief_09_en.txt", "en_09_final.pdf"))


class DeliveryNames(unittest.TestCase):
    def test_correct_pair_but_wrong_delivery_stage(self):
        left, right = zip(*TRAIN)
        pair = learn([(left, right, (((1,), (1,)), ((2,), (2,)), ((3,), (3,)))),
                      (["brief_03_ru.txt"], ["en_03_final.pdf"], (((1,), ()), ((), (1,))))])
        inputs = ["brief_004_it.txt", "brief_4_it.txt"]
        got = ["it_4_final.pdf", "it_004_draft.pdf"]
        self.assertEqual(pair(inputs, got), (((1,), (2,)), ((2,), (1,))))
        rule = infer(TRAIN, EXAM)
        self.assertEqual(rule(inputs), ("it_004_final.pdf", "it_4_final.pdf"))
        self.assertEqual(rule.check(inputs, got), ((1,), (2,)))
        self.assertEqual(rule.check(inputs, rule(inputs)[::-1]), ((), ()))
        self.assertEqual(rule.check(inputs, []), ((1, 2), ()))
        self.assertNotIn("brief", repr(rule))

    def test_another_layout_copies_three_fields_and_repeats_one(self):
        rule = infer([("A-1-x.csv", "1_A_x_1.html"), ("A-2-y.csv", "2_A_y_2.html"),
                      ("B-2-x.csv", "2_B_x_2.html")],
                     [("C-3-z.csv", "3_C_z_3.html"), ("D-4-w.csv", "4_D_w_4.html")],
                     source_sep="-")
        self.assertEqual(rule(["Q-07-k.csv"]), ("07_Q_k_07.html",))

    def test_never_use_exam_to_fit_a_rule(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            infer([("a_a.txt", "a.pdf"), ("b_b.txt", "b.pdf"), ("c_c.txt", "c.pdf")],
                  [("d_x.txt", "d.pdf"), ("e_y.txt", "e.pdf")])
        for bad in (TRAIN[:2], (("other_01_RU.txt", "RU_01_final.pdf"), EXAM[0]),
                    (EXAM[0], ("brief_09_en.txt", "en_09_draft.pdf")), EXAM[:1]):
            with self.assertRaises(ValueError):
                infer(TRAIN, bad)

    def test_refuse_collisions_schema_drift_and_paths(self):
        rule = infer(TRAIN, EXAM)
        for names in (["x_07_ru.txt", "y_07_RU.txt"], ["../brief_07_ru.txt"],
                      ["brief_07_ru.csv"], ["brief_ru.txt"], [False], [],
                      ["a_01_ru.txt"] * 501):
            with self.assertRaises(ValueError):
                rule(names)
        with self.assertRaises(ValueError):
            rule.check(["x_07_ru.txt"], ["ru_07_final.pdf", "ru_07_final.PDF"])
        with self.assertRaises(ValueError):
            infer(TRAIN, EXAM, target_sep="/")
