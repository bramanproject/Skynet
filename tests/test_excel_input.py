"""Independent OOXML fixtures. No spreadsheet engine required by CI."""
from io import BytesIO
import struct
import unittest
from zipfile import ZIP_DEFLATED, ZipFile

from pilots.csv_mapping import audit_mapped
from pilots.excel_input import table_csv

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006"
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml"
BOOK = "xl/workbook.xml"
LINKS = "xl/_rels/workbook.xml.rels"
TYPES = "[Content_Types].xml"
SHARED = "xl/sharedStrings.xml"
NOTES = "xl/worksheets/sheet1.xml"
DATA = "xl/worksheets/sheet2.xml"
PARTS = {
    TYPES: f'''<Types xmlns="{PKG}/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/{BOOK}" ContentType="{MIME}.sheet.main+xml"/>
      <Override PartName="/{SHARED}" ContentType="{MIME}.sharedStrings+xml"/>
      <Override PartName="/{DATA}" ContentType="{MIME}.worksheet+xml"/>
      <Override PartName="/{NOTES}" ContentType="{MIME}.worksheet+xml"/>
    </Types>''',
    "_rels/.rels": f'''<Relationships xmlns="{PKG}/relationships">
      <Relationship Id="rId1" Type="{REL}/officeDocument" Target="{BOOK}"/>
    </Relationships>''',
    LINKS: f'''<Relationships xmlns="{PKG}/relationships">
      <Relationship Id="rId7" Type="{REL}/worksheet" Target="/{DATA}"/>
      <Relationship Id="rId8" Type="{REL}/sharedStrings" Target="sharedStrings.xml"/>
      <Relationship Id="rId1" Type="{REL}/worksheet" Target="worksheets/sheet1.xml"/>
    </Relationships>''',
    BOOK: f'''<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>
      <sheet name="Cover" sheetId="3" r:id="rId1"/>
      <sheet name="Продажи" sheetId="9" r:id="rId7"/>
    </sheets></workbook>''',
    SHARED: f'''<sst xmlns="{MAIN}" count="5" uniqueCount="4">
      <si><t>Адрес</t></si><si><t>Итого</t></si><si><t>Код</t></si>
      <si><t>one@example.test</t></si>
    </sst>''',
    NOTES: f'''<worksheet xmlns="{MAIN}"><sheetData><row r="1">
      <c r="A1" t="inlineStr"><is><t>Private</t></is></c>
    </row></sheetData></worksheet>''',
    DATA: f'''<worksheet xmlns="{MAIN}"><dimension ref="A1:C4"/><sheetData>
      <row r="1"><c r="A1" t="s"><v>2</v></c><c r="B1" t="s"><v>1</v></c>
        <c r="C1" t="s"><v>0</v></c></row>
      <row r="2"><c r="A2" t="inlineStr"><is><t>007</t></is></c>
        <c r="B2"><v>1.25</v></c><c r="C2" t="s"><v>3</v></c></row>
      <row r="3"><c r="B3" t="n"><v>-2</v></c><c r="C3" t="s"><v>3</v></c></row>
      <row r="4"><c r="A4" t="inlineStr"><is><t> &amp;;&quot;&#10; </t></is></c>
        <c r="B4" t="inlineStr"/></row>
    </sheetData></worksheet>''',
}


def pack(parts=PARTS):
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path, xml in parts.items():
            archive.writestr(path, xml)
    return output.getvalue()


class ExcelInput(unittest.TestCase):
    def reject(self, raw, sheet="Продажи"):
        with self.assertRaisesRegex(ValueError, "^Invalid Excel table$"):
            table_csv(raw, sheet=sheet)

    def change(self, path, old, new):
        self.assertIn(old, PARTS[path])
        self.reject(pack({**PARTS, path: PARTS[path].replace(old, new)}))

    def test_explicit_relationship_order_sparse_cells_and_mapping(self):
        raw = pack()
        result = table_csv(raw, sheet="Продажи")
        self.assertEqual(result, ('Код;Итого;Адрес\r\n007;1.25;one@example.test\r\n'
                                  ';-2;one@example.test\r\n" &;""\n ";;\r\n').encode())
        self.assertEqual(result, table_csv(raw, sheet="Продажи"))
        report = audit_mapped(result, headers=["Адрес", "Код", "Итого"],
                              email="Адрес", amount="Итого")
        self.assertEqual(report, "record;checks\n1;email_repeated\n"
                         "2;amount_invalid|email_repeated\n3;email_missing|amount_missing\n")

    def test_inline_only_xml_with_last_column_and_row_limits(self):
        parts = {k: v for k, v in PARTS.items() if k != SHARED}
        for path in (TYPES, LINKS):
            parts[path] = "\n".join(line for line in parts[path].splitlines()
                                    if "sharedStrings" not in line)
        columns = "A B C D E F G H I J K L M N O P Q R S T U V W X Y Z AA AB AC AD AE AF"
        header = "".join(f'<c r="{c}1" t="inlineStr"><is><t>{c}</t></is></c>'
                         for c in columns.split())
        body = (f'<worksheet xmlns="{MAIN}"><sheetData><row r="1">{header}</row>'
                '<row r="2"><c r="AF2"><v>15</v></c></row></sheetData></worksheet>')
        result = table_csv(pack({**parts, DATA: body}), sheet="Продажи")
        self.assertEqual(result, (columns.replace(" ", ";") + "\r\n" + ";" * 31 + "15\r\n").encode())
        header = header[:header.index('<c r="C1"')]
        rows = [f'<row r="{i}"><c r="B{i}"><v>0</v></c></row>' for i in range(2, 503)]
        for count in (500, 501):
            parts[DATA] = (f'<worksheet xmlns="{MAIN}"><sheetData><row r="1">{header}</row>'
                           + "".join(rows[:count]) + "</sheetData></worksheet>")
            if count == 500:
                self.assertEqual(table_csv(pack(parts), sheet="Продажи"), b"A;B\r\n" + b";0\r\n" * 500)
            else:
                self.reject(pack(parts))

    def test_exact_visible_unique_sheet(self):
        for title in (None, "", "продажи", " Продажи ", "Cover", "Unknown"):
            self.reject(pack(), title)
        for old, new in (("Cover", "ПРОДАЖИ"), ('sheetId="9"', 'sheetId="3"'),
                         ("rId7", "rId1"), ("rId7", "rId8"), ("rId7", "rId0"),
                         ('name="Продажи"', 'name="Продажи" state="hidden"')):
            self.change(BOOK, old, new)

    def test_package_external_active_and_formula_cells(self):
        for path, old, new in (
            (SHARED, 'count="5"', 'count="0"'),
            (DATA, "<worksheet", '<?xml version="1.0" encoding="UTF-16"?><worksheet'),
            (LINKS, "rId7", "rId1"), (LINKS, 'Target="/xl/', 'Target="../xl/'),
            ("_rels/.rels", "Target=", 'TargetMode="External" Target='),
            (LINKS, "Target=", 'TargetMode="External" Target='),
            (TYPES, MIME + ".sheet.main", "application/vnd.ms-excel.sheet.macroEnabled.main"),
            (DATA, "<v>1.25", "<f>1+1</f><v>1.25"),
            (NOTES, "<is>", "<f>1+1</f><is>"),
            (BOOK, "</sheets>", "</sheets><definedNames><definedName>1</definedName></definedNames>"),
            (NOTES, "<worksheet", '<!DOCTYPE x [<!ENTITY x "private">]><worksheet'),
            (DATA, "<sheetData>", "<mergeCells/><sheetData>"),
        ):
            with self.subTest(path=path, old=old):
                self.change(path, old, new)
        for path in ("xl/vbaProject.bin", "xl/externalLinks/externalLink1.xml", "../extra"):
            self.reject(pack({**PARTS, path: "<extra/>"}))

    def test_invalid_references_formats_and_bounds(self):
        for old, new in (("A1:C4", "A1:C5"), ("B2", "D2"), ("B2", "A2"), ("B2", "B3"),
                         ("C1", "AG1"), ('r="3"', 'r="4"'), ('r="2"', 'r="2" hidden="1"'),
                         ("<v>3", "<v>4"), ("<v>3", "<v>-1"), ("1.25", "NaN"),
                         ("1.25", "1,25"), ('t="n"', 's="1"'), ('t="n"', 't="d"'),
                         ("007", "_x0041_"), ("007", "x" * 16384)):
            with self.subTest(old=old, new=new[:12]):
                self.change(DATA, old, new)
        for new in ("", " ИТОГО ", "x\ny", "x" * 32768):
            self.change(SHARED, "Адрес", new)
        self.change(SHARED, "<t>Код</t>", "<r><t>Код</t></r>")
        self.change(SHARED, "one@example.test", "x" * 8200)

    def test_zip_xml_corruption_and_false_sizes(self):
        source = pack()
        for raw in (b"", source[:-1], source + b"x", b"x" + source, b"x" * 2097153,
                    pack({**PARTS, DATA: b"\xff"}), pack({**PARTS, BOOK: "<broken>"}),
                    pack({**PARTS, SHARED: PARTS[SHARED].encode("utf-16")}),
                    pack({**PARTS, NOTES: "x" * 4194304})):
            self.reject(raw)
        duplicate = BytesIO(source)
        with ZipFile(duplicate, "a") as archive, self.assertWarns(UserWarning):
            archive.writestr(DATA, PARTS[DATA])
        self.reject(duplicate.getvalue())
        enlarged = pack({**PARTS, DATA: PARTS[DATA] + "hidden"})
        with ZipFile(BytesIO(enlarged)) as new, ZipFile(BytesIO(source)) as old:
            actual, prefix = new.getinfo(DATA), old.getinfo(DATA)
        def fields(info):
            return struct.pack("<III", info.CRC, actual.compress_size, info.file_size)
        self.reject(enlarged.replace(fields(actual), fields(prefix)))

    def test_zero_dimensions_rejected_even_without_hidden_attribute(self):
        for prior, replacement in (
            ('<sheetData>', '<cols><col min="1" max="1" width="0.00"/></cols><sheetData>'),
            ('<sheetData>', '<sheetFormatPr defaultRowHeight="15" zeroHeight="1"/><sheetData>'),
            ('<sheetData>', '<sheetFormatPr defaultColWidth="0"/><sheetData>'),
            ('<row r="2">', '<row r="2" ht="0">'),
        ):
            self.change(DATA, prior, replacement)

    def test_both_visible_boolean_spellings(self):
        reference = table_csv(pack(), sheet="Продажи")
        for value in ("false", "0", "true", "1", "unknown"):
            edits = [("<sheetData>", f'<sheetFormatPr zeroHeight="{value}"/><sheetData>'),
                     ("<sheetData>", f'<cols><col min="1" max="2" hidden="{value}"/></cols><sheetData>'),
                     ('<row r="2">', f'<row r="2" hidden="{value}">')]
            for before, after in edits:
                source = pack({**PARTS, DATA: PARTS[DATA].replace(before, after)})
                if value in ("false", "0"):
                    self.assertEqual(table_csv(source, sheet="Продажи"), reference)
                else:
                    self.reject(source)
