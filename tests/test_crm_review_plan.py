import json
import unittest

from pilots.crm_recheck import compare
from pilots.crm_review_plan import plan


HEAD = "id;email;amount\n"
BASE = HEAD + "A;a@example.test;5"


class ReviewPlanTests(unittest.TestCase):
    def test_unmatched_rows_also_need_field_checks(self):
        after = BASE + "\nPrivateId;bad;0"
        self.assertEqual(compare(BASE, after)["changes"], [])
        result = plan(BASE, after)
        self.assertEqual(result["tasks"], {
            "membership": {"added": [2], "removed": []},
            "contacts": [(2, "email_format")],
            "amounts": [(2, "amount_invalid")],
        })
        self.assertEqual(result["next"], "membership")
        self.assertEqual(plan(BASE, after, waiting=("membership",))["next"], "contacts")
        self.assertEqual(plan(BASE, after, waiting=("membership", "contacts"))["next"],
                         "amounts")
        self.assertNotIn("PrivateId", json.dumps(result))

    def test_group_actual_duplicates_without_disclosing_keys(self):
        data = (BASE + "\nB;x@example.test;12001\nC;A@example.test;3"
                "\nD;X@example.test;4\nE;x@example.test;5")
        result = plan(data, data)
        self.assertEqual(result["tasks"], {"duplicates": [(1, 3), (2, 4, 5)]})
        self.assertEqual(result["next"], "duplicates")
        for value in ("example", "@", "12001"):
            self.assertNotIn(value, json.dumps(result))

    def test_removal_cannot_certify_resolution_of_repeat(self):
        before = BASE + "\nB;A@example.test;6"
        result = plan(before, BASE, waiting=("membership",))
        self.assertIsNone(result["next"])
        self.assertEqual(result["tasks"]["membership"]["removed"], [2])
        self.assertEqual(result["tasks"]["verify"], [(1, 1, (), ("email_repeated",))])
        self.assertEqual(result["requires"]["verify"], ("membership",))

    def test_new_contact_and_amount_checks_block_dependent_verification(self):
        before = BASE + "\nB;b@example.test;10"
        after = HEAD + "B;a@example.test;12\nA;a@example.test;"
        result = plan(before, after)
        self.assertEqual(result["tasks"]["verify"],
                         [(1, 2, ("amount",), ()), (2, 1, ("email", "amount"), ())])
        self.assertEqual(result["tasks"]["duplicates"], [(1, 2)])
        self.assertEqual(result["tasks"]["amounts"], [(2, "amount_missing")])
        self.assertEqual(set(result["requires"]["verify"]), {"amounts", "duplicates"})
        self.assertEqual(result["next"], "amounts")
        self.assertEqual(plan(before, after, waiting=("amounts",))["next"], "duplicates")

    def test_recompute_from_snapshots_and_do_not_infer_approval(self):
        data = BASE + "\nB;b@example.test;7"
        fixed = HEAD + "B;B@example.test;7,00\nA;a@example.test;5"
        self.assertEqual(plan(data, fixed), {"tasks": {}, "requires": {}, "next": None})
        self.assertEqual(plan(BASE, BASE.replace(";5", ";6"))["next"], "verify")
        with self.assertRaises(ValueError):
            plan(BASE, BASE, waiting=("verify",))
        with self.assertRaises(ValueError):
            plan(BASE, BASE + "\nA;other@example.test;8")
