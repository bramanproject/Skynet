"""Produce a one-sheet XLSX in memory from explicitly selected CSV columns."""
import csv
from io import BytesIO, StringIO
import re
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml"
_TYPES = f"""<Types xmlns="{_PACKAGE}/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="{_MIME}.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{_MIME}.worksheet+xml"/>
</Types>"""
_BOOK = f"""<workbook xmlns="{_MAIN}" xmlns:r="{_REL}">
<sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>"""


def _link(kind, target):
    return (f'<Relationships xmlns="{_PACKAGE}/relationships">'
            f'<Relationship Id="rId1" Type="{_REL}/{kind}" Target="{target}"/>'
            '</Relationships>')


def _column(n):
    label = ""
    while n:
        n, offset = divmod(n-1, 26)
        label = chr(65+offset) + label
    return label


def _cell(value, ref):
    if (re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]|_[xX][0-9a-fA-F]{4}_", value)
            or len(value.encode("utf-16-le")) > 2*32767):
        raise ValueError("Unrepresentable Excel text")
    text = escape(value).replace("\r", "&#13;")
    return (f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">'
            f'{text}</t></is></c>')


def workbook(source, columns, *, delimiter=";"):
    """Keep exact text, including amounts and IDs. Never infer formulas or URLs."""
    if (type(source) is not str or len(source) > 1_048_576 or delimiter not in (";", ",", "\t")
            or type(columns) not in (list, tuple) or not 1 <= len(columns) <= 64
            or not all(type(name) is str for name in columns) or len(set(columns)) != len(columns)):
        raise ValueError("Invalid selection")
    reader = csv.reader(StringIO(source.removeprefix("\ufeff"), newline=""),
                        delimiter=delimiter, strict=True)
    rows = []
    try:
        header = next(reader, [])
        keys = [name.strip().casefold() for name in header]
        if (not 1 <= len(header) <= 64 or not all(keys) or len(set(keys)) != len(keys)
                or not set(columns).issubset(header)):
            raise ValueError("Unknown or ambiguous columns")
        indices = [header.index(name) for name in columns]
        rows.append(columns)
        for row in reader:
            if len(row) != len(header) or len(rows) > 500:
                raise ValueError("Invalid table dimensions")
            rows.append([row[i] for i in indices])
    except csv.Error:
        raise ValueError("Malformed CSV") from None
    if len(rows) < 2:
        raise ValueError("Missing data")

    sheet = [f'<worksheet xmlns="{_MAIN}"><sheetData>']
    for number, row in enumerate(rows, 1):
        sheet.append(f'<row r="{number}">')
        sheet.extend(_cell(value, f"{_column(i)}{number}") for i, value in enumerate(row, 1))
        sheet.append('</row>')
    sheet.append('</sheetData></worksheet>')
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, xml in (
            ("[Content_Types].xml", _TYPES),
            ("_rels/.rels", _link("officeDocument", "xl/workbook.xml")),
            ("xl/workbook.xml", _BOOK),
            ("xl/_rels/workbook.xml.rels", _link("worksheet", "worksheets/sheet1.xml")),
            ("xl/worksheets/sheet1.xml", "".join(sheet)),
        ):
            archive.writestr(ZipInfo(name), xml, compress_type=ZIP_DEFLATED)
    return out.getvalue()
