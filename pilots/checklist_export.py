"""Offline, in-memory Word and PDF editions of the CRM audit checklist.

Edit by resubmitting corrected row flags and a new revision number. No source
table, free text or existing office file is accepted. Run in a local worker
with python-docx, ReportLab and the system DejaVu Sans fonts installed.
"""
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .crm_document import _group


_TITLE = "Проверка CRM перед импортом"
_HEADER = ("Запись", "Электронная почта", "Сумма")
_ACTIONS = {
    "email_missing": (1, "Заполнить адрес"),
    "email_format": (1, "Проверить формат"),
    "email_repeated": (1, "Сверить повторы"),
    "amount_missing": (2, "Заполнить сумму"),
    "amount_invalid": (2, "Проверить формат и знак"),
}
_PER_PAGE = 24
_WIDTHS = (76, 220, 208)  # points, left to right
_HEIGHT = 25
_FONTS = Path("/usr/share/fonts/truetype/dejavu")


def _pages(report, revision):
    if type(revision) is not int or not 1 <= revision <= 999999:
        raise ValueError("Expected a revision from 1 to 999999")
    total, clean, groups = _group(report)
    rows = [[str(n), "В порядке", "В порядке"] for n in range(1, total + 1)]
    for flag, numbers in groups.items():
        column, action = _ACTIONS[flag]
        for number in numbers:
            rows[int(number) - 1][column] = action

    summary = (f"Всего записей — {total}. Требуют проверки — {total - clean}. "
               f"Без замечаний — {clean}.")
    count = (total + _PER_PAGE - 1) // _PER_PAGE
    for page in range(count):
        start = page * _PER_PAGE
        label = f"Версия {revision}   /   Страница {page + 1} из {count}   /   Нумерация с 1 без заголовка"
        yield label, summary, [_HEADER, *rows[start:start + _PER_PAGE]]


def _word(pages):
    from docx import Document
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.shared import Mm, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = Pt(44)
    section.left_margin = section.right_margin = Pt(45)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "DejaVu Sans", Pt(10)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.0
    for number, (label, summary, rows) in enumerate(pages):
        if number:
            doc.add_page_break()
        for text, size, color in ((label, 10, "185C69"), (_TITLE, 18, "173650"),
                                  (summary, 11, "233C50")):
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(9)
            run = p.add_run(text)
            run.font.size, run.font.bold = Pt(size), text != summary
            run.font.color.rgb = RGBColor.from_string(color)

        table = doc.add_table(rows=0, cols=3, style="Light Shading Accent 1")
        table.autofit = False
        for column, width in zip(table.columns, _WIDTHS):
            column.width = Pt(width)
        for values in rows:
            row = table.add_row()
            row.height = Pt(_HEIGHT)
            for cell, value in zip(row.cells, values):
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                cell.text = value

    # python-docx stamps ZIP members with wall time. Normalize for exact retries.
    source, result = BytesIO(), BytesIO()
    doc.save(source)
    with ZipFile(source) as package, ZipFile(result, "w") as output:
        for name in sorted(package.namelist()):
            output.writestr(ZipInfo(name), package.read(name), compress_type=ZIP_DEFLATED)
    return result.getvalue()


def _pdf(pages):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    for face in ("DejaVuSans", "DejaVuSans-Bold"):
        data = (_FONTS / (face + ".ttf")).read_bytes()
        pdfmetrics.registerFont(TTFont(face, BytesIO(data)))
    result = BytesIO()
    pdf = Canvas(result, pagesize=A4, invariant=1, pageCompression=1)
    pdf.setTitle(_TITLE)
    left = (A4[0] - sum(_WIDTHS)) / 2
    for label, summary, rows in pages:
        for text, offset, size, color in ((label, 54, 10, "#185C69"),
                                          (_TITLE, 83, 18, "#173650"),
                                          (summary, 107, 11, "#233C50")):
            pdf.setFont("DejaVuSans" if text == summary else "DejaVuSans-Bold", size)
            pdf.setFillColor(color)
            pdf.drawString(left, A4[1] - offset, text)

        for index, values in enumerate(rows):
            y = A4[1] - 124 - (index + 1) * _HEIGHT
            if not index or index % 2 == 0:
                pdf.setFillColor("#185C69" if not index else "#ECF3F7")
                pdf.rect(left, y, sum(_WIDTHS), _HEIGHT, stroke=0, fill=1)
            pdf.setFillColor("#233C50" if index else "#FFFFFF")
            pdf.setFont("DejaVuSans" if index else "DejaVuSans-Bold", 10)
            x = left
            for value, width in zip(values, _WIDTHS):
                pdf.drawString(x + 8, y + 9, value)
                x += width
        pdf.showPage()
    pdf.save()
    return result.getvalue()


def export(report: str, *, revision: int) -> tuple[bytes, bytes]:
    """Return (DOCX, PDF) for 1–500 audited rows. Neither file is persisted."""
    pages = list(_pages(report, revision))
    return _word(pages), _pdf(pages)


def _word_blocks(data, ns, page_count):
    """Bound and reopen our own DOCX before checking the contents of its pages."""
    from docx import Document
    from xml.etree import ElementTree as ET
    from zipfile import BadZipFile
    from zlib import error as ZlibError

    required = {"[Content_Types].xml", "_rels/.rels", "word/document.xml",
                "word/_rels/document.xml.rels", "word/styles.xml"}
    try:
        with ZipFile(BytesIO(data)) as package:
            names = package.namelist()
            if (len(names) > 32 or len(names) != len(set(names)) or not required.issubset(names)
                    or sum(entry.file_size for entry in package.infolist()) > 4_000_000
                    or package.testzip() is not None):
                raise ValueError("Invalid checklist document")
        # A matching word/document.xml alone says nothing about the actual
        # main part chosen through the package relationships.
        doc = Document(BytesIO(data))
        if doc.part.partname != "/word/document.xml":
            raise ValueError("Unexpected main part")
        xml = ET.fromstring(doc.part.blob)
    except (KeyError, BadZipFile, ET.ParseError, SyntaxError, ZlibError, RuntimeError,
            IndexError, AttributeError, TypeError):
        raise ValueError("Unreadable checklist document") from None
    # The loop in verify_editions also requires a hard break at every boundary.
    # Counting all of them catches extra breaks inside a heading, cell or run.
    if (xml.tag != ns + "document" or len(xml) != 1 or xml[0].tag != ns + "body"
            or len(xml.findall(".//" + ns + "br")) != page_count - 1
            or len(xml.findall(".//" + ns + "sectPr")) != 1
            or xml.find(".//" + ns + "pageBreakBefore") is not None):
        raise ValueError("Changed document pagination")
    return list(xml[0])


def verify_editions(report, revision, docx, pdf):
    """Reopen both trusted renderer outputs before publishing a single archive."""
    from pypdf import PdfReader

    if (type(docx) is not bytes or not docx.startswith(b"PK")
            or type(pdf) is not bytes or not pdf.startswith(b"%PDF-")
            or len(docx) > 2_000_000 or len(pdf) > 2_000_000):
        raise ValueError("Missing or invalid checklist edition")
    expected = list(_pages(report, revision))
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    blocks = _word_blocks(docx, ns, len(expected))
    pages = PdfReader(BytesIO(pdf), strict=True).pages
    if len(pages) != len(expected) or len(blocks) != 5 * len(expected):
        raise ValueError("Unexpected checklist page count")
    for i, (label, summary, rows) in enumerate(expected):
        titles = [label, _TITLE, summary]
        start = i * 5
        headings = blocks[start:start + 3]
        table, end = blocks[start + 3:start + 5]
        if (any(p.tag != ns + "p" for p in headings)
                or ["".join(p.itertext()) for p in headings] != titles
                or table.tag != ns + "tbl"):
            raise ValueError("Changed document heading")
        grid = [tuple("".join(c.itertext()) for c in row.findall(ns + "tc"))
                for row in table.findall(ns + "tr")]
        if grid != list(map(tuple, rows)):
            raise ValueError("Changed document table")
        if i + 1 == len(expected):
            if end.tag != ns + "sectPr":
                raise ValueError("Missing document boundary")
        else:
            br = end.find(".//" + ns + "br")
            if end.tag != ns + "p" or br is None or br.get(ns + "type") != "page":
                raise ValueError("Missing page break")
        lines = titles + [value for row in rows for value in row]
        if pages[i].extract_text().splitlines() != lines:
            raise ValueError("Changed PDF page")
