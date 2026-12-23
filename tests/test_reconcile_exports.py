import unittest

from pilots.crm_audit import audit
from pilots.reconcile_exports import learn, repair


# Labels specify the expected discrepancies only. Neither column positions
# nor source identifiers are supplied to the learner.
LEFT = "code;value;info\nA;10;x\nB;2;y\nA;5;z\n"
RIGHT = "price;ref;label\n15;A;a\n3;B;b\n"
TRAIN = (
    (LEFT, RIGHT, (((1, 3), (1,), ("repeat_left",)), ((2,), (2,), ("total",)))),
    ("code;value;info\nC;10;x\nD;5;y\n", "price;ref;label\n5;D;l\n10;C;m\n", ()),
)


class ReconcileExports(unittest.TestCase):
    def test_a_pair_of_clean_exports_can_disagree(self):
        for value in ("1", "2"):
            raw = f"email;amount\na@example.test;{value}\n".encode()
            self.assertEqual(audit(raw), "record;checks\n1;ok\n")
        compare = learn(TRAIN)
        self.assertEqual(compare("code;value;info\nA;1;x", "price;ref;label\n2;A;y"),
                         (((1,), (1,), ("total",)),))

    def test_holdout_reordered_headers_and_multiple_discrepancies(self):
        compare = learn(TRAIN)
        left = ("info;value;code\nPRIVATE;0,10;K\nx;9;L\ny;0.20;K\nz;4;M\nw;8;P\n")
        right = ("ref;label;price\nP;q;8\nK;l;0.30\nM;m;1\nN;n;5\nM;o;2\n")
        self.assertEqual(compare(left, right), (
            ((1, 3), (2,), ("repeat_left",)),
            ((2,), (), ("missing_right",)),
            ((4,), (3, 5), ("repeat_right", "total")),
            ((), (4,), ("missing_left",)),
        ))

    def test_reject_ambiguous_learned_columns_and_schema_drift(self):
        ambiguous = []
        for a, b, result in TRAIN:
            header, *rows = a.splitlines()
            clone = [header + ";copy"] + [r + ";" + r.split(";")[0] for r in rows]
            ambiguous.append(("\n".join(clone), b, result))
        with self.assertRaisesRegex(ValueError, "ambiguous evidence"):
            learn(ambiguous)
        compare = learn(TRAIN)
        with self.assertRaisesRegex(ValueError, "Ambiguous identifier"):
            compare("code;value;info\na;1;x", RIGHT)
        for invalid in ("code;value;value\nA;1;2", "id;value;info\nA;1;2",
                        "code;value;info\n;1;x", "code;value;info\nA;1.001;x",
                        "code;value;info\nA;=1+1;x", "code;value;info\nA;1"):
            with self.assertRaises(ValueError):
                compare(invalid, RIGHT)

    def test_numeric_keys_and_a_different_schema(self):
        changed = (((1,), (2,), ("total",)),)
        compare = learn((
            ("qty;sku\n12;001\n22;002", "item;sum\n002;22\n001;13", changed),
            ("qty;sku\n42;003\n7;004", "item;sum\n004;7\n003;42", ()),
        ))
        self.assertEqual(compare("sku;qty\n001;3\n1;4", "sum;item\n4;1\n3;001"), ())
        self.assertEqual(compare("qty;sku\n0;1", "item;sum\n01;0"),
                         (((1,), (), ("missing_right",)), ((), (1,), ("missing_left",))))


class SeparateHoldout(unittest.TestCase):
    base = (
        ("code;price;count;note\nA;1.25;1;x", "code;total\nA;1.25", ()),
        ("code;price;count;note\nB;2;1;y", "code;total\nB;3",
         (((1,), (1,), ("total",)),)),
    )
    failure = ("code;price;count;note\nK;1.50;3;x\nL;2;2;y",
               "code;total\nK;4.50\nL;4", ())

    def test_reformatting_or_unused_columns_cannot_create_new_evidence(self):
        for holdout in (
            ('COUNT;price;note;code\r\n2;02;z;L\r\n3;"1,5";u;K\r\n',
             "total;code\n4;L\n04.50;K", ()),
            ("code;price;count;note\nA;1,25;1;other", "code;total\nA;1.25", ()),
            ("code;price;count;note\nB;2.00;1;x", "total;code\n3;B", self.base[1][2]),
        ):
            with self.assertRaisesRegex(ValueError, "separate holdout"):
                repair(self.base, self.failure, holdout)

    def test_distinct_inputs_with_equal_totals_remain_usable(self):
        for left in ("K;2.25;2;x\nL;2;2;y", "K;1.50;1;x\nK;1.50;2;x\nL;2;2;y"):
            flags = (((1, 2), (1,), ("repeat_left",)),) if left.count("K;") == 2 else ()
            holdout = ("code;price;count;note\n" + left, self.failure[1], flags)
            compare = repair(self.base, self.failure, holdout)
            self.assertEqual(compare(*holdout[:2]), flags)

    def test_swapping_sides_keeps_the_same_guard(self):
        base = tuple((right, left, expected) for left, right, expected in self.base)
        failure = (self.failure[1], self.failure[0], ())
        changed = (failure[0], failure[1].replace("1.50", "1,5"), ())
        with self.assertRaisesRegex(ValueError, "separate holdout"):
            repair(base, failure, changed)
