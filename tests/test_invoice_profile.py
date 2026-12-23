import json
import unittest

from pilots.invoice_review import reconcile
from pilots.invoice_profile import learn, review


SOURCE = ("Код;Цена;Кол-во;Ед;Итого\n"
          "ITEM-A;20;3;кг;60\nITEM-B;8;4;шт;32\n").encode()
REFERENCE = ("sku;unit;qty;price;amount\n"
             "ITEM-A;кг;3;20;60\nITEM-B;шт;4;8;32\n").encode()
NEXT = ('\ufeff ЕД ,Кол-во,Код,Итого,Цена\r\n'
        'кг,2,"BOX,7",11,"5,50"\r\nшт,3,BOX8,19,6\r\n').encode()


class ProfileTests(unittest.TestCase):
    def test_purchase_review_on_fresh_reordered_invoice(self):
        ranges = {("BOX,7", "кг"): ("5", "6"), ("BOX8", "шт"): ("3", "5")}
        with self.assertRaises(ValueError):
            reconcile(NEXT, "30", ranges)
        saved = json.dumps(learn(SOURCE, REFERENCE), ensure_ascii=False)
        for word in ("ITEM-A", "кг", "Код", "Итого"):
            self.assertNotIn(word, saved)
        profile = json.loads(saved)
        result = review(profile, NEXT, "30", ranges, delimiter=",")
        self.assertEqual(result, {"records": 2, "total_status": "matches",
                                  "review": [{"line": 2, "flags": ["math", "range"]}]})
        self.assertEqual(review(profile, NEXT, "29", ranges, delimiter=",")["total_status"],
                         "mismatch")
        self.assertEqual(profile, json.loads(saved))

    def test_keep_duplicates_and_unparseable_amounts(self):
        profile = learn(SOURCE, REFERENCE)
        raw = ("Итого\tЕд\tКод\tЦена\tКол-во\n"
               "6\tшт\tD\t2\t3\n6\tшт\tD\t2\t3\n?\tшт\tD\t2\t3").encode()
        result = review(profile, raw, "12", {("D", "шт"): ("2", "2")}, delimiter="\t")
        self.assertEqual(result["total_status"], "unknown")
        self.assertEqual([x["flags"] for x in result["review"]],
                         [["repeat"], ["repeat"], ["field"]])

    def test_need_unambiguous_matching_records(self):
        for source in (SOURCE.split(b"ITEM-B")[0], SOURCE.replace(b";8;", b";7;"),
                       SOURCE.replace(b";20;", b";60;").replace(b";8;", b";32;"),
                       SOURCE + b"bad\n", SOURCE.replace(b"ITEM-A", b"")):
            with self.assertRaises(ValueError):
                learn(source, REFERENCE)
        with self.assertRaises(ValueError):
            learn(SOURCE.replace(b";3;", b";20;").replace(b";4;", b";8;"),
                  REFERENCE.replace(b";3;", b";20;").replace(b";4;", b";8;"))

    def test_schema_or_input_change_stops_review(self):
        profile = learn(SOURCE, REFERENCE)
        for raw in (SOURCE.replace("Код".encode(), " Код2".encode()),
                    SOURCE.replace("Ед".encode(), " КОД ".encode()),
                    SOURCE.replace(b"\n", b";extra\n"), b"", b"\xff", b"\0",
                    SOURCE + b'"open', SOURCE + b"x" * 130, SOURCE + b"\n",
                    SOURCE + b"a;b;c;d;e\n" * 499):
            with self.assertRaises(ValueError):
                review(profile, raw, "0", {})

    def test_reject_invalid_profile_and_delimiter(self):
        profile = learn(SOURCE, REFERENCE)
        for invalid in (None, {}, dict(profile, version=True), dict(profile, version=2),
                        dict(profile, fields=profile["fields"][:1] * 5),
                        dict(profile, fields=[{}] * 5), dict(profile, extra="text")):
            with self.assertRaises(ValueError):
                review(invalid, SOURCE, "0", {})
        with self.assertRaises(ValueError):
            review(profile, SOURCE, "0", {}, delimiter="|")
