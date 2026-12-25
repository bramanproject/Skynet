import unittest
from pilots.lesson_director import crm_lesson, choose as select_lesson


def choose(rows):
    return select_lesson((case,cause,passed,case.encode()) for case,cause,passed in rows)


class Curriculum(unittest.TestCase):
    def test_two_recurring_causes(self):
        rows = [("a","type",False),("b","repeat",False)]
        self.assertIsNone(choose(rows*3))
        rows += [("c","repeat",False),("d","type",False),("e","repeat",False)]
        self.assertEqual(choose(rows).category,"repeat")
        self.assertEqual(choose(rows).target,3)
        rows += [(str(n),"repeat",True) for n in range(3)]
        self.assertEqual(choose(rows).category,"type")
        self.assertEqual(choose(rows),choose(rows*2))

    def test_new_examples_reset_and_stop(self):
        rows = [("a","stale",False),("b","stale",False),("c","stale",True)]
        self.assertEqual(choose(rows*4).consecutive,1)
        rows += [("d","stale",False),("e","stale",True),("f","stale",True)]
        self.assertEqual(choose(rows).consecutive,2)
        rows += [("g","stale",True)]
        self.assertIsNone(choose(rows*2))
        self.assertIsNone(choose(rows+[("h","stale",False)]))

    def test_invalid_or_conflicting_result(self):
        for row in [("a","type",True),("b","type",1),("bad id","type",True),("x","unknown",False)]:
            with self.assertRaises(ValueError):
                choose([("a","type",False),row])

    def test_new_delivery_ids_cannot_duplicate_samples(self):
        rows = [("a","type",False,b"A"),("b","type",False,b"B")]
        rows += [(str(i),"type",True,b"C") for i in range(3)]
        self.assertEqual(select_lesson(rows).consecutive,1)
        with self.assertRaises(ValueError):
            select_lesson(rows+[("x","type",False,b"C")])
        with self.assertRaises(ValueError):
            select_lesson(rows+[("a","type",False,b"D")])
        self.assertIsNone(select_lesson(rows+[("x","type",True,b"D"),("y","type",True,b"E")]))

    def test_crm_observations(self):
        self.assertEqual(crm_lesson(0).category,"csv")
        self.assertIsNone(crm_lesson(7))
