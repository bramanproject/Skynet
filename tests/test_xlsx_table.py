import csv
from io import BytesIO, StringIO
import struct
import unittest
from zipfile import ZIP_DEFLATED, ZipFile

from pilots.csv_workbook import workbook
from pilots.xlsx_table import table_csv

SHEET = "xl/worksheets/sheet1.xml"
LINKS = "xl/_rels/workbook.xml.rels"
SAMPLE = workbook("ID;Inbox;Net\n007;sample@example.test;1,50", ["Net", "ID", "Inbox"])


def repack(parts):
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for name, body in parts.items():
            archive.writestr(name, body)
    return out.getvalue()


class LocalXlsx(unittest.TestCase):
    def setUp(self):
        with ZipFile(BytesIO(SAMPLE)) as archive:
            self.parts = {name: archive.read(name) for name in archive.namelist()}

    def reject(self, data):
        with self.assertRaisesRegex(ValueError, "^Invalid local workbook$"):
            table_csv(data)

    def test_preserves_order_escaping_empty_cells_and_line_breaks(self):
        raw = 'Код;А & Б;Сумма\n001;" x;""<f>&#13;\r\ny ";7,00\n002;=2+2;'
        data = workbook(raw, ["Сумма", "А & Б", "Код"])
        result = StringIO(table_csv(data).decode(), newline="")
        self.assertEqual(list(csv.reader(result, delimiter=";")), [
            ["Сумма", "А & Б", "Код"], ["7,00", ' x;"<f>&#13;\r\ny ', "001"],
            ["", "=2+2", "002"]])

    def test_reordered_header_retains_literal_bom(self):
        data = workbook("ID;\ufeffKey\n007;a", ["\ufeffKey", "ID"])
        text = table_csv(data).decode("utf-8-sig")
        self.assertEqual(next(csv.reader(StringIO(text), delimiter=";")), ["\ufeffKey", "ID"])

    def test_identical_members_can_use_different_compression(self):
        self.assertEqual(table_csv(repack(self.parts)),
                         b"Net;ID;Inbox\r\n1,50;007;sample@example.test\r\n")

    def test_rejects_altered_sheet_and_external_relationships(self):
        for old, new in ((b"<worksheet", b'<!DOCTYPE x [<!ENTITY x "secret">]><worksheet'),
                         (b"1,50", b"&#49;,50"), (b"1,50", b"\xff"), (b"B2", b"C2"),
                         (b"<is>", b"<f>1+1</f><is>"), (b"Inbox", b" net "),
                         (b"</row>", b"<!-- secret --></row>")):
            self.reject(repack({**self.parts, SHEET: self.parts[SHEET].replace(old, new)}))
        self.reject(repack({**self.parts, LINKS: self.parts[LINKS].replace(
            b'Target="worksheets/', b'TargetMode="External" Target="https://example.test/')}))

    def test_rejects_wrong_members_sizes_and_corruption(self):
        duplicate = BytesIO(SAMPLE)
        with ZipFile(duplicate, "a") as archive, self.assertWarns(UserWarning):
            archive.writestr(SHEET, self.parts[SHEET], compress_type=ZIP_DEFLATED)
        for raw in (None, "secret", b"secret", SAMPLE[:-2], b"extra" + SAMPLE, SAMPLE + b"extra",
                    duplicate.getvalue(), repack({**self.parts, "../extra": b"secret"}),
                    repack({name: data for name, data in self.parts.items() if name != LINKS}),
                    SAMPLE.replace(b"xl/workbook.xml", b"xl/\0orkbook.xml"),
                    repack({**self.parts, SHEET: b"x" * (8 * 1024 * 1024 + 1)}),
                    repack({**self.parts, LINKS: b"x" * 8192})):
            self.reject(raw)

    def test_rejects_false_size_even_if_crc_matches_truncated_sheet(self):
        # A ZIP reader that trusts the directory can return just the valid prefix.
        enlarged = repack({**self.parts, SHEET: self.parts[SHEET] + b"hidden"})
        with ZipFile(BytesIO(enlarged)) as new, ZipFile(BytesIO(SAMPLE)) as old:
            actual, prefix = new.getinfo(SHEET), old.getinfo(SHEET)
        def sizes(info):
            return struct.pack("<III", info.CRC, actual.compress_size, info.file_size)
        self.reject(enlarged.replace(sizes(actual), sizes(prefix)))
