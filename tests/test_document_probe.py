from dataclasses import replace
import unittest

from pilots.document_probe import REFERENCE, probe


class Documentation(unittest.TestCase):
    def test_repeatable_difference(self):
        row = probe(REFERENCE)
        self.assertTrue(row["verified"])
        self.assertEqual(row["baseline"],1)
        self.assertEqual(row["observed"],(("title",0),("short",2),("size",3)))
        self.assertEqual(probe(REFERENCE),row)

    def test_disagreement_is_not_evidence(self):
        for fields in (dict(ordinary=1),dict(generated=(3,2)),dict(omitted_by_info=False)):
            self.assertFalse(probe(replace(REFERENCE,**fields))["verified"])

    def test_untrusted_source_or_type(self):
        for fields in (dict(source=REFERENCE.source+".invalid"),dict(ordinary=False),
                       dict(generated=(2,"3")),dict(reviewed="unknown")):
            with self.assertRaises(ValueError):
                probe(replace(REFERENCE,**fields))

    def test_equal_object_cannot_stand_in_for_date(self):
        class Equal:
            def __eq__(self,other):
                return True
        with self.assertRaises(ValueError):
            probe(replace(REFERENCE,reviewed=Equal()))
