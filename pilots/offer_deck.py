"""Audit 34. Deterministic local proposal from aggregate counts and integer kopecks.

No customer fields, recipient, payment, approval or transmission. Only verify
editions generated here, never a user-supplied document for arbitrary editing.
"""
from io import BytesIO

from .checklist_export import _FONTS


_SIZE = (960, 540)
_INK, _TEAL, _MINT = "#102F40", "#086359", "#81E4CC"
_PAPER, _SLATE, _LIGHT = "#F7F9F7", "#476174", "#C4DAD9"
_WHITE, _GOLD = "#FFFFFF", "#FFBC71"


def _money(value):
    whole, fraction = divmod(value, 100)
    rubles = f"{whole:,}".replace(",", " ")
    return f"{rubles},{fraction:02d} ₽"


def _draw(*, records, flagged, repeats, contacts, amounts, base, rate, hours,
          revisions, revision):
    bounds = ((records, 1, 500), (flagged, 0, 500), (repeats, 0, 500),
              (contacts, 0, 500), (amounts, 0, 500), (base, 0, 99999999),
              (rate, 1, 999999), (hours, 1, 720), (revisions, 0, 9), (revision, 1, 9999))
    # A row can have an address problem or a repeated address, plus a bad amount.
    if any(type(v) is not int or not low <= v <= high for v, low, high in bounds):
        raise ValueError("Invalid CRM totals or offer terms")
    address_flags = repeats + contacts
    if repeats == 1 or not max(address_flags, amounts) <= flagged <= min(records, address_flags + amounts):
        raise ValueError("Impossible CRM totals or offer terms")

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    for face in ("DejaVuSans", "DejaVuSans-Bold"):
        pdfmetrics.registerFont(TTFont(face, BytesIO((_FONTS / (face + ".ttf")).read_bytes())))
    out = BytesIO()
    pdf = Canvas(out, pagesize=_SIZE, invariant=1, pageCompression=1)
    pdf.setTitle("Проверка таблицы перед импортом в CRM")
    pages = []

    def box(x, y, w, h, color):
        pdf.setFillColor(color)
        pdf.rect(x, y, w, h, stroke=0, fill=1)

    def text(x, y, content, size, color=_INK, bold=False, *, width=None, align="left"):
        face = "DejaVuSans-Bold" if bold else "DejaVuSans"
        value = str(content)
        length = pdfmetrics.stringWidth(value, face, size)
        if width is not None and length > width:
            raise ValueError("Offer text does not fit")
        x -= {"left": 0, "center": length / 2, "right": length}[align]
        if not (0 < x <= _SIZE[0] - length and size < y < _SIZE[1] - size):
            raise ValueError("Offer text outside slide")
        pdf.setFont(face, size)
        pdf.setFillColor(color)
        pdf.drawString(x, y, value)
        pages[-1].append(value)

    def header(topic, dark=False):
        pages.append([])
        box(0, 0, *_SIZE, _INK if dark else _PAPER)
        accent = _MINT if dark else _TEAL
        for index, height in enumerate((8, 13, 19)):
            box(55 + 7 * index, 486, 4, height, accent)
        text(87, 487, f"SKYNET    /    {topic}", 14, accent, True)
        text(905, 487, f"Демонстрация   ·   Версия {revision}    /    0{len(pages)}",
             14, _LIGHT if dark else _SLATE, align="right")

    header("АНАЛИЗ ТАБЛИЦЫ", dark=True)
    text(54, 385, "Проверка таблицы", 38, _WHITE, True, width=520)
    text(54, 334, "перед импортом в CRM", 38, _WHITE, True, width=520)
    text(55, 274, "Сверяем адреса, отмечаем повторы", 22, _LIGHT)
    text(55, 243, "и проверяем формат сумм.", 22, _LIGHT)
    for x, number, label, color in ((55, records, "Всего записей", _WHITE),
                                    (296, records - flagged, "Без замечаний", _MINT)):
        box(x, 178, 205, 2, color)
        text(x, 104, number, 52, color, True)
        text(x, 67, label, 17, _LIGHT)
    pdf.setLineWidth(20)
    pdf.setStrokeColor(_MINT)
    pdf.circle(744, 283, 125)
    if flagged:
        pdf.setStrokeColor(_GOLD)
        pdf.arc(619, 158, 869, 408, 90, -360 * flagged / records)
    text(744, 274, flagged, 65, _GOLD if flagged else _MINT, True, align="center")
    text(744, 236, "с замечаниями", 17, _WHITE, align="center")
    text(744, 67, "Каждая запись учтена один раз.", 16, _LIGHT, align="center")
    pdf.showPage()

    header("РЕЗУЛЬТАТЫ")
    text(54, 411, "Что проверить до импорта", 38, _INK, True)
    text(55, 371, "Длина полосы показывает долю от общего числа записей.", 18, _SLATE)
    for index, (label, action, number) in enumerate((
        ("Повторы адреса", "Сравнить сделки до объединения.", repeats),
        ("Ошибки в почте", "Заполнить адрес или уточнить формат.", contacts),
        ("Ошибки в сумме", "Уточнить сумму, её знак или формат.", amounts),
    )):
        y = 300 - 90 * index
        text(55, y, label, 22, _INK, True)
        text(55, y - 30, action, 16, _SLATE)
        box(452, y - 15, 350, 16, "#DDE9E6")
        if number:
            box(452, y - 15, 350 * number / records, 16, _TEAL)
        text(905, y - 17, number, 30, _TEAL, True, align="right")
    text(55, 36, "У одной записи могут быть замечания и к адресу, и к сумме.", 17, _SLATE)
    pdf.showPage()

    header("КОММЕРЧЕСКОЕ ПРЕДЛОЖЕНИЕ")
    text(54, 414, "Проверка одной таблицы CSV или XLSX", 34, _INK, True)
    subtotal = records * rate
    for y, label, value in ((329, "Разовая подготовка", base),
                            (261, f"{records} × {_money(rate)}", subtotal)):
        text(55, y, label, 18, _SLATE, width=240)
        text(564, y, _money(value), 20, _INK, True, width=260, align="right")
        box(55, y - 22, 509, 1, "#BDCDCA")
    text(55, 178, "Итого", 21, _INK, True)
    text(564, 178, _money(base + subtotal), 33, _TEAL, True, width=385, align="right")
    box(602, 116, 303, 256, _INK)
    for y, label, value in ((337, "Срок от получения таблицы", f"{hours} ч"),
                            (261, "Включено правок", revisions),
                            (185, "Форматы отчёта", "CSV, DOCX и PDF")):
        text(625, y, label, 15, _LIGHT, width=258)
        text(625, y - 33, value, 22, _MINT, True, width=258)
    text(55, 76, "В отчёте будут номера записей и рекомендации по исправлению.", 17, _SLATE)
    text(55, 43, "Исходная таблица остаётся без изменений. Отправка отключена.", 17, _SLATE)
    pdf.showPage()
    pdf.save()
    return out.getvalue(), pages


def export_offer(*, records, flagged, repeats, contacts, amounts, base, rate, hours,
                 revisions, revision):
    """Return a three-slide PDF. A unit rate applies to every input record."""
    return _draw(records=records, flagged=flagged, repeats=repeats, contacts=contacts,
                 amounts=amounts, base=base, rate=rate, hours=hours, revisions=revisions,
                 revision=revision)[0]


def verify_offer(pdf, **terms):
    """Reject stale terms, changed graphics and unreadable text before publication."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    if type(pdf) is not bytes or not pdf.startswith(b"%PDF-") or len(pdf) > 2_000_000:
        raise ValueError("Invalid offer PDF")
    canonical, expected = _draw(**terms)
    if pdf != canonical:
        raise ValueError("Changed offer or mismatched terms")
    try:
        pages = PdfReader(BytesIO(pdf), strict=True).pages
        if len(pages) != 3:
            raise ValueError("Incorrect offer length")
        for page, lines in zip(pages, expected):
            if (tuple(page.mediabox) != (0, 0, *_SIZE) or page.cropbox != page.mediabox
                    or page.rotation or page.extract_text().splitlines() != lines):
                raise ValueError("Incorrect slide geometry or text")
    except PdfReadError as exc:
        raise ValueError("Unreadable offer PDF") from exc
