import unittest
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from pilots.csv_workbook import workbook


def read(data):
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
        return {k: ET.fromstring(archive.read(k)) for k in archive.namelist()}


class Workbook(unittest.TestCase):
    def test_select_reorder_preserve_text_and_drop_unrequested_columns(self):
        source = '\ufeff"Артист, группа";скрыто;Код;Сумма\n"А & Б; дуэт";omit;0012;7,50\n"X\nY";omit;0003;'
        parts = read(workbook(source, ["Код", "Артист, группа", "Сумма"]))
        sheet = parts["xl/worksheets/sheet1.xml"]
        self.assertEqual([x.text or "" for x in sheet.findall(".//{*}t")],
                         ["Код", "Артист, группа", "Сумма", "0012", "А & Б; дуэт",
                          "7,50", "0003", "X\nY", ""])
        for root in parts.values():
            self.assertNotIn("omit", "".join(root.itertext()))

    def test_formula_like_text_and_spaces(self):
        raw = 'id,content\n1,=1+2\n2, +7 \n3,@test\n4,</t><f>1</f>'
        parts = read(workbook(raw, ["content"], delimiter=","))
        sheet = parts["xl/worksheets/sheet1.xml"]
        self.assertEqual([c.attrib["t"] for c in sheet.findall(".//{*}c")], ["inlineStr"]*5)
        self.assertEqual([c.text for c in sheet.findall(".//{*}t")],
                         ["content", "=1+2", " +7 ", "@test", "</t><f>1</f>"])
        self.assertFalse(sheet.findall(".//{*}f"))
        self.assertFalse(any(el.get("TargetMode") == "External"
                             for root in parts.values() for el in root.iter()))

    def test_tab_and_columns_beyond_z(self):
        names = [f"field{i}" for i in range(28)]
        raw = "\t".join(names) + "\n" + "\t".join(["0"]*28)
        a = workbook(raw, names, delimiter="\t")
        self.assertEqual(a, workbook(raw, names, delimiter="\t"))
        sheet = read(a)["xl/worksheets/sheet1.xml"]
        self.assertEqual(sheet.findall(".//{*}c")[-1].get("r"), "AB2")

    def test_reject_ambiguity_partial_data_and_silent_coercion(self):
        for raw in ("", "a", "a;b\n1", "a; A\n1;2", "a;\n1;2", 'a\n"bad',
                    "a\n\x01", "a\n_x0041_", "a\n" + "x"*32768, "a\n" + "X\n"*501):
            with self.assertRaises(ValueError):
                workbook(raw, ["a"])
        for columns in ([], ["missing"], ["a", "a"], "a", [None]):
            with self.assertRaises(ValueError):
                workbook("a\n1", columns)
