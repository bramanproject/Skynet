"""Read a small, explicitly chosen XLSX table for in-memory CRM checks only."""
import csv
from io import BytesIO, StringIO
import re
import struct
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib

from .column_learning import names
from .crm_audit import MAX_BYTES, MAX_ROWS
from .csv_workbook import _MAIN, _MIME, _PACKAGE, _REL, _column

_TYPES = "[Content_Types].xml"
_BOOK = "xl/workbook.xml"
_LINKS = "xl/_rels/workbook.xml.rels"
_STRINGS = "xl/sharedStrings.xml"
_WORKSHEET = re.compile(r"xl/worksheets/sheet[1-9][0-9]*\.xml")
_COLUMNS = {_column(i): i for i in range(1, 33)}
_LIMIT = 16384  # csv_mapping.audit_mapped
# Permitted part -> (content type, relationship type).
_PARTS = {
    _BOOK: (_MIME + ".sheet.main+xml", _REL + "/officeDocument"),
    _STRINGS: (_MIME + ".sharedStrings+xml", _REL + "/sharedStrings"),
    "xl/styles.xml": (_MIME + ".styles+xml", _REL + "/styles"),
    "xl/theme/theme1.xml": ("application/vnd.openxmlformats-officedocument.theme+xml",
                            _REL + "/theme"),
    "docProps/core.xml": ("application/vnd.openxmlformats-package.core-properties+xml",
                          _PACKAGE + "/relationships/metadata/core-properties"),
    "docProps/app.xml": ("application/vnd.openxmlformats-officedocument.extended-properties+xml",
                         _REL + "/extended-properties"),
}


def _xml(data):
    # Force UTF-8 before checking markup. Allow only an optional XML declaration.
    text = data.decode("utf-8-sig")
    content = text
    if text.startswith("<?xml "):
        declaration, _, content = text.partition("?>")
        if "encoding" in declaration and not re.search(
                r"""encoding\s*=\s*["']utf-8["']""", declaration, re.I):
            raise ValueError
    if "\0" in text or "<!" in text or "<?" in content or text.count("<") > 110000:
        raise ValueError
    root = ET.fromstring(text)
    for item in root.iter():
        if item.tag.rsplit("}", 1)[-1] in {
            "f", "formula", "formula1", "formula2", "definedName", "oleObject",
            "externalReference", "hyperlink", "control", "extLst", "AlternateContent",
        }:
            raise ValueError
    return root


def _package(raw):
    # Require contiguous ordinary entries. Check actual inflation, not only the
    # directory size, since a truncated prefix can itself have a matching CRC.
    sig, disk, start, count, total, size, end, comment = struct.unpack("<4s4H2IH", raw[-22:])
    if (sig != b"PK\x05\x06" or disk or start or comment or count != total
            or not 5 <= count <= 24 or size > 4096 or end + size + 22 != len(raw)):
        raise ValueError
    parts = {}
    offset = expanded = 0
    with ZipFile(BytesIO(raw)) as archive:
        if len(archive.infolist()) != count:
            raise ValueError
        for info in archive.infolist():
            name = info.filename
            expanded += info.file_size
            if (name in parts or info.orig_filename != name or info.header_offset != offset
                    or info.flag_bits or info.extra or info.comment or expanded > 4 * MAX_BYTES
                    or info.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
                    or not (name in (_TYPES, "_rels/.rels", _LINKS) or name in _PARTS
                            or _WORKSHEET.fullmatch(name))):
                raise ValueError
            header = info.FileHeader()
            if not raw.startswith(header, offset):
                raise ValueError
            offset += len(header)
            data = raw[offset:offset + info.compress_size]
            offset += info.compress_size
            if info.compress_type == ZIP_DEFLATED:
                stream = zlib.decompressobj(-zlib.MAX_WBITS)
                data = stream.decompress(data, info.file_size + 1)
                if not stream.eof or stream.unused_data:
                    raise ValueError
            if len(data) != info.file_size or zlib.crc32(data) != info.CRC:
                raise ValueError
            parts[name] = _xml(data)
    if offset != end:
        raise ValueError
    return parts


def _relationships(root, expected, prefix=""):
    ns = "{" + _PACKAGE + "/relationships}"
    if root.tag != ns + "Relationships":
        raise ValueError
    links = {}
    for rel in root:
        key, target = rel.attrib["Id"], rel.attrib["Target"]
        path = target[1:] if target.startswith("/") else prefix + target
        if (rel.tag != ns + "Relationship" or len(rel) or not key or key in links
                or rel.get("TargetMode", "Internal") != "Internal"
                or rel.attrib["Type"] != expected.pop(path)):
            raise ValueError
        links[key] = path
    if expected:
        raise ValueError
    return links


def _manifest(parts):
    # Validate all targets and MIME types, including sheets not selected.
    ns = "{" + _PACKAGE + "/content-types}"
    types = parts[_TYPES]
    if types.tag != ns + "Types":
        raise ValueError
    defaults = {"xml": "application/xml",
                "rels": "application/vnd.openxmlformats-package.relationships+xml"}
    files = {name: _PARTS[name] for name in parts if name in _PARTS}
    for name in parts:
        if _WORKSHEET.fullmatch(name):
            files[name] = (_MIME + ".worksheet+xml", _REL + "/worksheet")
    overrides = {"/" + name: mime for name, (mime, _) in files.items()}
    for item in types:
        if item.tag == ns + "Default":
            mime = defaults.pop(item.attrib["Extension"])
        elif item.tag == ns + "Override":
            mime = overrides.pop(item.attrib["PartName"])
        else:
            raise ValueError
        if len(item) or item.get("ContentType") != mime:
            raise ValueError
    if defaults or overrides:
        raise ValueError
    top, inner = {}, {}
    for name, (_, kind) in files.items():
        if name == _BOOK or name.startswith("docProps/"):
            top[name] = kind
        else:
            inner[name] = kind
    _relationships(parts["_rels/.rels"], top)
    return _relationships(parts[_LINKS], inner, "xl/")


def _main(root, tag):
    ns = "{" + _MAIN + "}"
    if root.tag != ns + tag:
        raise ValueError
    for item in root.iter():
        if not item.tag.startswith(ns):
            raise ValueError
        item.tag = item.tag[len(ns):]
        if ((item.tag not in ("t", "v") and (item.text or "").strip())
                or (item.tail or "").strip()):
            raise ValueError
    return root


def _sheets(parts, links, selected):
    book = _main(parts[_BOOK], "workbook")
    group, = book.findall("sheets")
    if any(item.tag not in {"fileVersion", "workbookPr", "workbookProtection", "bookViews",
                             "sheets", "definedNames", "calcPr"} for item in book):
        raise ValueError
    if len(group) != len(book.findall(".//sheet")):
        raise ValueError
    ids, titles, sheets = set(), set(), {}
    for item in group:
        title = item.attrib["name"]
        key = title.strip().casefold()
        ident = item.attrib["sheetId"]
        path = links[item.attrib["{" + _REL + "}id"]]
        state = item.get("state", "visible")
        if (item.tag != "sheet" or len(item) or not key or key in titles or len(title) > 31
                or re.search(r"[\\/:?*\[\]\r\n]|_[xX][0-9A-Fa-f]{4}_", title)
                or not re.fullmatch("[1-9][0-9]{0,9}", ident) or ident in ids
                or not _WORKSHEET.fullmatch(path) or path in sheets
                or state not in ("visible", "hidden", "veryHidden")):
            raise ValueError
        ids.add(ident)
        titles.add(key)
        sheets[path] = title == selected and state == "visible"
    if not any(sheets.values()) or set(sheets) != {p for p in parts if _WORKSHEET.fullmatch(p)}:
        raise ValueError
    return sheets


def _text(item):
    child, = item
    value = child.text or ""
    if (child.tag != "t" or len(child) or len(value.encode("utf-16-le")) > 65534
            or re.search(r"_[xX][0-9A-Fa-f]{4}_", value)):
        raise ValueError
    return value


def _value(cell, strings):
    kind = cell.get("t", "n")
    if (cell.tag != "c" or cell.get("s", "0") != "0"
            or set(cell.attrib) - {"r", "s", "t"}):
        raise ValueError
    if not len(cell) and kind in ("inlineStr", "n"):
        return ""  # openpyxl writes an empty inline cell for an empty string
    child, = cell
    if kind == "inlineStr" and child.tag == "is":
        return _text(child)
    if child.tag != "v" or len(child):
        raise ValueError
    value = child.text or ""
    if kind == "s" and re.fullmatch(r"0|[1-9][0-9]{0,5}", value):
        return strings[int(value)]
    if kind == "n" and re.fullmatch(r"-?[0-9]{1,64}(?:\.[0-9]{1,64})?", value):
        return value
    raise ValueError


def _positive(value):
    # Ordinary decimal dimensions only. Hidden cells can also use zero sizes.
    return (re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,16})?", value)
            and any(ch in "123456789" for ch in value))


def _rows(root, strings, selected):
    _main(root, "worksheet")
    if any(item.tag not in {"sheetPr", "dimension", "sheetViews", "sheetFormatPr",
                             "sheetData", "pageMargins", "cols", "pageSetup"} for item in root):
        raise ValueError
    for fmt in root.iter("sheetFormatPr"):
        if (fmt.get("zeroHeight", "0") not in ("0", "false") or
                any(not _positive(fmt.get(key, "1")) for key in
                    ("defaultRowHeight", "defaultColWidth", "baseColWidth"))):
            raise ValueError
    for col in root.iter("col"):
        if (col.get("hidden", "0") not in ("0", "false") or col.get("style", "0") != "0"
                or not _positive(col.get("width", "1"))):
            raise ValueError
    data, = root.findall("sheetData")
    if (len(data) > MAX_ROWS + 1 or (selected and len(data) < 2)
            or len(data) != len(root.findall(".//row"))
            or sum(map(len, data)) != len(root.findall(".//c"))):
        raise ValueError
    width = 0
    for number, row in enumerate(data, 1):
        if (row.tag != "row" or row.get("r") != str(number) or row.get("hidden", "0") not in ("0", "false")
                or not _positive(row.get("ht", "1"))
                or row.get("s", "0") != "0" or not 1 <= len(row) <= 32):
            raise ValueError
        cells = []
        for cell in row:
            match = re.fullmatch(r"([A-Z]{1,2})([1-9][0-9]{0,2})", cell.attrib["r"])
            if not match or match[2] != str(number):
                raise ValueError
            if selected and number == 1 and cell.get("t") not in ("inlineStr", "s"):
                raise ValueError
            column = _COLUMNS[match[1]]
            if column <= len(cells) or (selected and number > 1 and column > width):
                raise ValueError
            cells.extend([""] * (column - len(cells) - 1))
            cells.append(_value(cell, strings))
        if selected:
            if number == 1:
                names(cells)
                if any("\r" in v or "\n" in v for v in cells):
                    raise ValueError
                width = len(cells)
            yield cells + [""] * (width - len(cells))
    if selected and root.findall("dimension"):
        dim, = root.findall("dimension")
        if dim.get("ref") != f"A1:{_column(width)}{len(data)}":
            raise ValueError


def table_csv(raw: bytes, *, sheet: str) -> bytes:
    """Return data for audit_mapped, never for opening in a spreadsheet application."""
    try:
        if type(raw) is not bytes or len(raw) > 2 * MAX_BYTES or type(sheet) is not str:
            raise ValueError
        parts = _package(raw)
        sheets = _sheets(parts, _manifest(parts), sheet)
        if "xl/styles.xml" in parts:
            styles = _main(parts["xl/styles.xml"], "styleSheet")
            formats, = styles.findall("cellXfs")
            if not len(formats) or formats[0].tag != "xf" or formats[0].get("numFmtId") != "0":
                raise ValueError
        strings = []
        if _STRINGS in parts:
            table = _main(parts[_STRINGS], "sst")
            references = sum(cell.get("t") == "s" for path in sheets
                             for cell in parts[path].iter("{" + _MAIN + "}c"))
            if table.get("count", str(references)) != str(references):
                raise ValueError
            for item in table:
                if item.tag != "si":
                    raise ValueError
                strings.append(_text(item))
            if table.get("uniqueCount", str(len(strings))) != str(len(strings)):
                raise ValueError
        result = bytearray()
        for path, chosen in sheets.items():
            for row in _rows(parts[path], strings, chosen):
                if sum(map(len, row)) > _LIMIT:
                    raise ValueError
                line = StringIO(newline="")
                quote = csv.QUOTE_ALL if not result and row[0].startswith("\ufeff") else csv.QUOTE_MINIMAL
                csv.writer(line, delimiter=";", quoting=quote).writerow(row)
                result.extend(line.getvalue().encode("utf-8"))
                if len(result) > _LIMIT:
                    raise ValueError
        return bytes(result)
    except (ValueError, KeyError, IndexError, ET.ParseError, BadZipFile, zlib.error,
            struct.error, NotImplementedError, csv.Error):
        raise ValueError("Invalid Excel table") from None
