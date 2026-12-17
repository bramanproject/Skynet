import tempfile
import unittest
from pathlib import Path
from tender_radar import load_rows, rank, render

class TenderRadarTests(unittest.TestCase):
    def test_rank_and_exclude(self):
        rows = [
            {"id":"1","title":"Поставка серверного оборудования","customer":"А","price":"1","deadline":"2027-01-01","url":"u1","description":"серверы"},
            {"id":"2","title":"Услуги уборки","customer":"Б","price":"2","deadline":"2027-01-02","url":"u2","description":"офис"},
            {"id":"3","title":"Поставка серверов б/у","customer":"В","price":"3","deadline":"2027-01-03","url":"u3","description":"сервер"},
        ]
        got = rank(rows, ["серверного", "оборудования"], ["б/у"])
        self.assertEqual([x.row["id"] for x in got], ["1"])
        self.assertEqual(got[0].score, 6)

    def test_csv_and_dedupe(self):
        body = "id,title,customer,price,deadline,url,description\n1,Сервер,А,100,2027-01-01,u,сервер\n1,Сервер,А,100,2027-01-01,u,сервер\n"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"in.csv"
            f.write_text(body, encoding="utf-8")
            self.assertEqual(len(load_rows(f)), 1)

    def test_conflicting_duplicate(self):
        body = "id,title,customer,price,deadline,url,description\n1,Сервер,А,100,2027-01-01,u,сервер\n1,Другое,А,100,2027-01-01,u,сервер\n"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"in.csv"
            f.write_text(body, encoding="utf-8")
            with self.assertRaises(ValueError): load_rows(f)

    def test_digest_marks_dry_run(self):
        out = render([], "test.csv")
        self.assertIn("No bids, messages, payments", out)

if __name__ == "__main__": unittest.main()
