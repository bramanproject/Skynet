"""Build a Word checklist in memory from the row flags emitted by crm_audit."""
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .crm_audit import MAX_ROWS


_TASKS = {
    "email_missing": "Заполнить пропущенный адрес",
    "email_format": "Проверить формат адреса",
    "email_repeated": "Сверить повторяющиеся адреса по номерам сделок до объединения",
    "amount_missing": "Заполнить пропущенную сумму",
    "amount_invalid": "Проверить формат суммы и убедиться, что она больше нуля",
}
_TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/word/document.xml"
 ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_LINK = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Target="word/document.xml"
 Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
</Relationships>"""


def _group(report):
    if type(report) is not str or len(report) > 64 * (MAX_ROWS + 1):
        raise ValueError("Invalid report")
    lines = report.splitlines()
    if not 2 <= len(lines) <= MAX_ROWS + 1 or lines[0] != "record;checks":
        raise ValueError("Expected audit output")
    groups = {flag: [] for flag in _TASKS}
    clean = 0
    for index, row in enumerate(lines[1:], 1):
        number, _, value = row.partition(";")
        if number != str(index):
            raise ValueError("Missing or repeated row")
        if value == "ok":
            clean += 1
            continue
        flags = value.split("|")
        if (not set(flags) <= groups.keys()
                or len({flag.split("_")[0] for flag in flags}) != len(flags)):
            raise ValueError("Unexpected flags")
        for flag in flags:
            groups[flag].append(str(index))
    if len(groups["email_repeated"]) == 1:
        raise ValueError("Incomplete duplicate group")
    return len(lines) - 1, clean, groups


def _paragraph(text, *, heading=False, size=22):
    style = '<w:keepNext/>' if heading else ''
    emphasis = '<w:b/><w:color w:val="164E63"/>' if heading else ''
    return (f'<w:p><w:pPr>{style}<w:spacing w:after="140"/></w:pPr>'
            f'<w:r><w:rPr>{emphasis}<w:sz w:val="{size}"/></w:rPr>'
            f'<w:t>{escape(text)}</w:t></w:r></w:p>')


def document(report):
    """Return DOCX bytes. Input fields are never copied into the package."""
    total, clean, groups = _group(report)
    body = [
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>',
        _paragraph("Проверка CRM перед импортом", heading=True, size=32),
        _paragraph(f"Всего строк — {total}. Требуют проверки — {total-clean}. Без замечаний — {clean}."),
    ]
    if total != clean:
        body.append(_paragraph("Нумерация с 1 без заголовка. У одной строки может быть несколько замечаний."))
        for flag, numbers in groups.items():
            if numbers:
                body.append(_paragraph(_TASKS[flag], heading=True, size=24))
                for start in range(0, len(numbers), 25):
                    body.append(_paragraph(", ".join(numbers[start:start+25])))
    body.append(_paragraph("Проверены только адреса и суммы. Исходная таблица не изменена."))
    body.append('</w:body></w:document>')
    result = BytesIO()
    with ZipFile(result, "w") as archive:
        for path, content in (("[Content_Types].xml", _TYPES), ("_rels/.rels", _LINK),
                              ("word/document.xml", "".join(body))):
            archive.writestr(ZipInfo(path), content, compress_type=ZIP_DEFLATED)
    return result.getvalue()
