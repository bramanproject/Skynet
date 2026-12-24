"""In-memory inverse of csv_workbook for local CRM checks only."""
import csv
from io import BytesIO, StringIO
import re
import struct
from xml.sax.saxutils import unescape
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
import zlib

from .crm_audit import MAX_BYTES, MAX_ROWS
from .csv_workbook import workbook

_SHEET = "xl/worksheets/sheet1.xml"
_NAMES = ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
          "xl/_rels/workbook.xml.rels", _SHEET)
_TEXT = re.compile(r'<t xml:space="preserve">([^<]*)</t>')


def _parts(raw):
    # Five plain central directory entries, no comments, extensions or extra archives.
    directory_size = sum(46 + len(name) for name in _NAMES)
    end = len(raw) - directory_size - 22
    if end < 0:
        raise ValueError
    trailer = struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, 5, 5, directory_size, end, 0)
    if not raw.endswith(_SHEET.encode() + trailer):
        raise ValueError
    parts = {}
    offset = 0
    with ZipFile(BytesIO(raw)) as archive:
        if tuple(archive.namelist()) != _NAMES:
            raise ValueError
        for info in archive.infolist():
            limit = 8 * MAX_BYTES if info.filename == _SHEET else 4096
            if (info.compress_type != ZIP_DEFLATED or info.file_size > limit
                    or info.flag_bits or info.extra or info.comment or info.header_offset != offset):
                raise ValueError
            header = info.FileHeader()
            if not raw.startswith(header, offset):
                raise ValueError
            offset += len(header)
            # Bound actual inflation even if the declared size is false.
            stream = zlib.decompressobj(-zlib.MAX_WBITS)
            data = stream.decompress(raw[offset:offset + info.compress_size], info.file_size + 1)
            if (not stream.eof or stream.unused_data or len(data) != info.file_size
                    or zlib.crc32(data) != info.CRC):
                raise ValueError
            parts[info.filename] = data
            offset += info.compress_size
    if offset != end:
        raise ValueError
    return parts


def table_csv(raw: bytes) -> bytes:
    """Return semicolon CSV for in-memory mapping. Never evaluate or open XML."""
    if type(raw) is not bytes or len(raw) > 2 * MAX_BYTES:
        raise ValueError("Invalid local workbook")
    try:
        parts = _parts(raw)
        sheet = parts[_SHEET].decode("utf-8")
        if not 2 <= sheet.count("</row>") <= MAX_ROWS + 1:
            raise ValueError
        output = StringIO(newline="")
        for number, row in enumerate(sheet.split("</row>")[:-1]):
            if not 1 <= row.count("</t>") <= 64:
                raise ValueError
            cells = [unescape(text, {"&#13;": "\r"}) for text in _TEXT.findall(row)]
            if not cells or any(len(cell) > 32767 for cell in cells):
                raise ValueError
            if number == 0:
                header = cells
            # Quote a literal leading BOM so a UTF-8-sig reader keeps it.
            bom = number == 0 and cells[0].startswith("\ufeff")
            quote = csv.QUOTE_ALL if bom else csv.QUOTE_MINIMAL
            csv.writer(output, delimiter=";", quoting=quote).writerow(cells)
        source = output.getvalue()
        result = source.encode("utf-8")
        # Only the writer's exact XML is accepted. This also checks coordinates,
        # row widths, unique headers, relationships and absence of executable cells.
        if len(result) > MAX_BYTES or _parts(workbook(source, header)) != parts:
            raise ValueError
        return result
    except (ValueError, BadZipFile, zlib.error, struct.error, NotImplementedError, csv.Error):
        raise ValueError("Invalid local workbook") from None
