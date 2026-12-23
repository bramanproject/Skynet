import unittest
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from pilots.crm_audit import MAX_BYTES, MAX_ROWS, audit
from pilots.crm_packet import packet


def texts(data, part):
    with ZipFile(BytesIO(data)) as archive:
        root = ElementTree.fromstring(archive.read(part))
    return [element.text for element in root.iterfind(".//{*}t")]


class CrmPacket(unittest.TestCase):
    def test_custom_headers_need_explicit_mapping(self):
        raw = "Тариф;Получатель;Итого\nA;a@example.test;5\n".encode()
        with self.assertRaises(ValueError):
            audit(raw)
        with ZipFile(BytesIO(packet(raw, email="Получатель", amount="Итого"))) as archive:
            sheet = texts(archive.read("checks.xlsx"), "xl/worksheets/sheet1.xml")
        self.assertEqual(sheet, ["record", "checks", "1", "ok"])

    def test_explicit_projection_and_consistent_reports(self):
        raw = ('\ufeff"Итого, руб.",Тариф,Получатель\r\n'
               '"01,05","A,\r\nB",one@example.test\r\n'
               '0,=1+1,ONE@example.test\r\n'
               ',X,\r\n'
               '5,Y,two@example.test\r\n').encode()
        data = packet(raw, email=" получатель ", amount="ИТОГО, РУБ.", delimiter=",")
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(sorted(archive.namelist()),
                             ["checks.xlsx", "review.docx", "summary.html"])
            sheet = texts(archive.read("checks.xlsx"), "xl/worksheets/sheet1.xml")
            self.assertEqual(sheet, [
                "record", "checks", "1", "email_repeated", "2",
                "amount_invalid|email_repeated", "3", "email_missing|amount_missing",
                "4", "ok",
            ])
            paragraphs = texts(archive.read("review.docx"), "word/document.xml")
            self.assertIn("Всего строк — 4. Требуют проверки — 3. Без замечаний — 1.", paragraphs)
            self.assertIn("1, 2", paragraphs)
            self.assertIn("<strong>3 из 4</strong>", archive.read("summary.html").decode())

    def test_source_data_does_not_change_archive_for_equivalent_flags(self):
        first = packet(b"other;to;net\n=1+1;a@example.test;5\nfoo;bad;0\n",
                       email="to", amount="net")
        second = packet(b"sum\tdest\n99\tb@example.test\n-1\t<script>\n",
                        email="dest", amount="sum", delimiter="\t")
        self.assertEqual(first, second)

    def test_selected_fields_round_trip_csv_quoting(self):
        data = packet(b'addr,cost\n"bad;\r\nfield",2\nx@example.test,"1;2"\n',
                      email="addr", amount="cost", delimiter=",")
        with ZipFile(BytesIO(data)) as archive:
            sheet = texts(archive.read("checks.xlsx"), "xl/worksheets/sheet1.xml")
        self.assertEqual(sheet[2:], ["1", "email_format", "2", "amount_invalid"])

    def test_invalid_mapping(self):
        for email, amount in [("a", " A "), ("b", "missing"), (None, "b"), ("", "b")]:
            with self.assertRaises(ValueError):
                packet(b"a;b\nx;2", email=email, amount=amount)
        with self.assertRaises(ValueError):
            packet(b"a|b\nx|2", email="a", amount="b", delimiter="|")

    def test_bad_input_never_returns_a_partial_packet(self):
        for raw in (b"a;b\n", b"a;b; A\nx;1;y", b"a;b;\nx;1;y", b"a;b\nx;1\nx",
                    b"a;b\nx;1\ny;2;3", b'a;b\n"x;1', b"a;b\nx;\xff",
                    b"a;b;c\nx;1;\0", b"a;b\n" + b"x;1\n" * (MAX_ROWS + 1),
                    b"a;b\n" + b"x" * MAX_BYTES, b"a;b\n\"x\"junk;2"):
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                packet(raw, email="a", amount="b")

    def test_bounds(self):
        for width in (32, 33):
            header = ";".join(str(i) for i in range(width)) + "\n"
            raw = (header + ("a@example.test;1" + ";" * (width - 2) + "\n") * MAX_ROWS).encode()
            if width == 33:
                with self.assertRaises(ValueError):
                    packet(raw, email="0", amount="1")
            else:
                with ZipFile(BytesIO(packet(raw, email="0", amount="1"))) as archive:
                    sheet = texts(archive.read("checks.xlsx"), "xl/worksheets/sheet1.xml")
                self.assertEqual(sheet[-2:], [str(MAX_ROWS), "email_repeated"])
