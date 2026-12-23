import unittest

from pilots.file_pairs import learn


# A project number and a language together identify one deliverable.
# Both dimensions repeat. Labels are one-based positions, never filenames.
CLEAN = (
    ("brief_01_ru.txt", "brief_01_en.txt", "brief_02_ru.txt"),
    ("ru_02_final.pdf", "ru_01_final.pdf", "en_01_final.pdf"),
    (((1,), (2,)), ((2,), (3,)), ((3,), (1,))),
)
BROKEN = (
    ("brief_07_en.txt", "brief_07_ru.txt"),
    ("ru_07_copy.pdf", "ru_07_final.pdf"),
    (((1,), ()), ((2,), (1, 2))),
)


class FilePairs(unittest.TestCase):
    def test_equal_counts_hide_a_missing_file_and_two_candidates(self):
        left, right, expected = BROKEN
        self.assertEqual(len(left), len(right))
        self.assertNotEqual(tuple(((i,), (i,)) for i in (1, 2)), expected)
        self.assertEqual(learn([CLEAN, BROKEN])(left, right), expected)

    def test_unseen_delivery_and_orphan_do_not_expose_names(self):
        compare = learn([BROKEN, CLEAN])
        result = compare(
            ["draft_009_fr.txt", "draft_9_fr.txt", "draft_9_es.txt", "copy_9_es.txt"],
            ["es_9_final.pdf", "fr_009_final.pdf", "it_9_other.pdf"])
        self.assertEqual(result, (((1,), (2,)), ((2,), ()), ((3, 4), (1,)), ((), (3,))))
        self.assertNotIn("draft", str(result))
        self.assertNotIn("009", str(result))

    def test_other_layout_and_mutated_examples(self):
        left = ["A-note.md", "B-note.md"]
        compare = learn([
            (left, ["done-B.html", "done-A.html"], (((1,), (2,)), ((2,), (1,)))),
            (["D-note.md"], ["done-E.html"], (((1,), ()), ((), (1,)))),
        ], separator="-")
        left.clear()
        self.assertEqual(compare(["P-input.md"], ["output-P.html"]), (((1,), (1,)),))
        self.assertEqual(compare(["P-input.md"], []), (((1,), ()),))

    def test_ambiguous_evidence_is_not_a_rule(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            learn([
                (["A_A.txt", "B_B.txt"], ["A.pdf", "B.pdf"], (((1,), (1,)), ((2,), (2,)))),
                (["C_C.txt"], ["D.pdf"], (((1,), ()), ((), (1,)))),
            ])
        for examples in ([CLEAN], [CLEAN, CLEAN], [BROKEN, BROKEN],
                         [CLEAN, (BROKEN[0], BROKEN[1], (((1,), ()),))]):
            with self.assertRaises(ValueError):
                learn(examples)

    def test_reject_paths_case_collisions_and_schema_drift(self):
        compare = learn([CLEAN, BROKEN])
        for bad in ("../brief_07_en.txt", "brief_07_en.exe", "brief__en.txt",
                    "brief_07_en_extra.txt", "brief_07_en.txt.pdf", "brief_07_*.txt"):
            with self.assertRaises(ValueError):
                compare([bad], BROKEN[1])
        with self.assertRaises(ValueError):
            compare(["brief_07_EN.txt"], ["en_07_final.pdf"])
        with self.assertRaises(ValueError):
            compare([], [])
        with self.assertRaises(ValueError):
            compare(["brief_01_ru.txt"] * 501, [])

    def test_positions_cannot_be_booleans_or_floats(self):
        for value in (True, 1.0, "1"):
            with self.assertRaises(ValueError):
                learn([CLEAN, (BROKEN[0], BROKEN[1], (((value,), ()), ((2,), (1, 2))))])

    def test_full_manifest_with_one_gap_and_one_duplicate(self):
        compare = learn([CLEAN, BROKEN])
        left = [f"brief_{n:03}_it.txt" for n in range(500)]
        right = [f"it_{n:03}_out.pdf" for n in reversed(range(500))]
        right[0] = "it_000_copy.pdf"
        groups = compare(left, right)
        self.assertEqual(groups[0], ((1,), (1, 500)))
        self.assertEqual(groups[-1], ((500,), ()))
        self.assertEqual(sum(len(a) == len(b) == 1 for a, b in groups), 498)
